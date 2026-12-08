"""Energy balance steps."""

import typing as _tp

import pandas as _pd

from pytrnsys_process.plot import plot_wrappers as _pw
from pytrnsys_process.process import data_structures as _ds
from pytrnsys_process.steps import base as _base

Q_SYS_IN = "qSysIn_"
Q_SYS_OUT = "qSysOut_"
EL_SYS_IN = "elSysIn_"
EL_SYS_OUT = "elSysOut_"
Q_IMB = "qImb"

#: Totals below -NEGATIVE_TOLERANCE * (sum of all |totals|) are reported.
NEGATIVE_TOLERANCE = 0.01


class EnergyBalance(_base.Step):
    """Stacked energy balance of explicitly given input and output columns.

    Outputs are given as positive values; they are drawn below zero.
    Without ``q_imb_column`` the imbalance is computed as inputs - outputs.

    Parameters
    __________
    name: str
        Name for the log and the exported file, e.g. ``"balance_tes1"``.

    q_in_columns, q_out_columns: list of str

    q_imb_column: str, optional

    resolution: "monthly" | "hourly" | "step", default "monthly"

    ylabel: str, default "energy [kWh]"

    plot_kwargs:
        Passed on to :func:`api.energy_balance` (``cmap``, ``xlabel``...).
    """

    step_type = "energy_balance"

    def __init__(  # pylint: disable=too-many-arguments
        self,
        name: str,
        q_in_columns: list[str],
        q_out_columns: list[str],
        q_imb_column: str | None = None,
        *,
        resolution: _base.Resolution = "monthly",
        ylabel: str = "energy [kWh]",
        plot_kwargs: dict[str, _tp.Any] | None = None,
        **step_kwargs: _tp.Any,
    ) -> None:
        super().__init__(**step_kwargs)
        self._name = name
        self.q_in_columns = list(q_in_columns)
        self.q_out_columns = list(q_out_columns)
        self.q_imb_column = q_imb_column
        self.resolution = resolution
        self.ylabel = ylabel
        self.plot_kwargs = plot_kwargs or {}

    @property
    def name(self) -> str:
        return self._name

    def columns(
        self, sim: _ds.Simulation
    ) -> tuple[list[str], list[str], str | None]:
        """Input, output and imbalance columns used for this simulation."""
        del sim
        return self.q_in_columns, self.q_out_columns, self.q_imb_column

    def required_columns(
        self, sim: _ds.Simulation
    ) -> dict[_base.Resolution, list[str]]:
        q_in, q_out, q_imb = self.columns(sim)
        return {self.resolution: q_in + q_out + ([q_imb] if q_imb else [])}

    def run(self, sim: _ds.Simulation) -> None:
        q_in, q_out, q_imb = self.columns(sim)
        self.warn_negative_totals(sim, q_in + q_out)
        fig, _ = _pw.energy_balance(
            getattr(sim, self.resolution),
            q_in_columns=q_in,
            q_out_columns=q_out,
            q_imb_column=q_imb,
            ylabel=self.ylabel,
            **self.plot_kwargs,
        )
        self.save(fig, sim, f"{self.name}-{self.resolution}")

    def warn_negative_totals(
        self, sim: _ds.Simulation, columns: list[str]
    ) -> list[str]:
        """Warn about terms whose total is negative.

        Inputs and outputs are expected as positive values (outputs are drawn
        below zero by the plot), so a clearly negative total usually means a
        sign error in the ddck: the term vanishes from the plot and inflates
        the imbalance.
        """
        totals = getattr(sim, self.resolution)[columns].sum()
        scale = totals.abs().sum()
        negative = [
            c for c, total in totals.items() if total < -NEGATIVE_TOLERANCE * scale
        ]
        for column in negative:
            self.logger(sim).warning(
                "%s: %s sums to %.4g, but inputs and outputs should be "
                "positive. Check its sign in the ddck.",
                self.name,
                column,
                totals[column],
            )
        return negative


class SystemEnergyBalance(EnergyBalance):
    """Whole-system balance from the pytrnsys naming standard.

    Finds the columns by prefix (``qSysIn_``, ``qSysOut_`` and, with
    ``include_electricity``, ``elSysIn_``, ``elSysOut_``), as written by the
    pytrnsys GUI and the ddck library, and uses ``qImb`` when present.

    Parameters
    __________
    include_electricity: bool, optional
        Count ``elSysIn_``/``elSysOut_`` as inputs/outputs (e.g. an electric
        auxiliary heater). Projects differ on whether their ``qImb`` contains
        them, so by default (``None``) the step takes the choice that
        reproduces ``qImb``; without ``qImb`` it includes them.

    exclude: list of str, optional
        Columns to leave out of the balance.
    """

    step_type = "system_energy_balance"

    def __init__(
        self,
        name: str = "system_energy_balance",
        *,
        include_electricity: bool | None = None,
        exclude: list[str] | None = None,
        q_imb_column: str | None = Q_IMB,
        **kwargs: _tp.Any,
    ) -> None:
        super().__init__(name, [], [], q_imb_column, **kwargs)
        self.include_electricity = include_electricity
        self.exclude = set(exclude or [])

    def columns(
        self, sim: _ds.Simulation
    ) -> tuple[list[str], list[str], str | None]:
        df = getattr(sim, self.resolution)
        available = [c for c in df.columns if c not in self.exclude]
        q_imb = self.q_imb_column if self.q_imb_column in available else None

        include = self.include_electricity
        if include is None:
            include = _electricity_in_imbalance(df, available, q_imb)

        q_in, q_out = _select_by_prefix(available, include)
        return q_in, q_out, q_imb

    def required_columns(
        self, sim: _ds.Simulation
    ) -> dict[_base.Resolution, list[str]]:
        q_in, q_out, _ = self.columns(sim)
        if not q_in and not q_out:
            # Nothing found by prefix: report the standard as missing.
            return {self.resolution: [f"{Q_SYS_IN}*", f"{Q_SYS_OUT}*"]}
        return super().required_columns(sim)


def _select_by_prefix(
    columns: list[str], include_electricity: bool
) -> tuple[list[str], list[str]]:
    in_prefixes = (Q_SYS_IN, EL_SYS_IN) if include_electricity else (Q_SYS_IN,)
    out_prefixes = (
        (Q_SYS_OUT, EL_SYS_OUT) if include_electricity else (Q_SYS_OUT,)
    )
    q_in = [c for c in columns if c.startswith(in_prefixes)]
    q_out = [c for c in columns if c.startswith(out_prefixes)]
    return q_in, q_out


def _electricity_in_imbalance(
    df: _pd.DataFrame, columns: list[str], q_imb: str | None
) -> bool:
    """Whether ``q_imb`` is reproduced better with the ``elSys`` terms."""
    if q_imb is None or df.empty:
        return True

    def residual(include_electricity: bool) -> float:
        q_in, q_out = _select_by_prefix(columns, include_electricity)
        diff = df[q_in].sum(axis=1) - df[q_out].sum(axis=1) - df[q_imb]
        return float(diff.abs().max())

    return residual(True) <= residual(False)


class SinkEnergyBalance(EnergyBalance):
    """Balance of one ice-storage sink ``QSnk<nr>`` (TESS heat pump sink).

    The step proposed in the pytrnsys_process workshop, tutorial 10.
    Use ``SinkEnergyBalance.for_each([60, 85, 131])`` for several sinks.
    """

    step_type = "sink_energy_balance"

    def __init__(
        self,
        component_nr: int | str,
        *,
        component_name: str = "QSnk",
        **kwargs: _tp.Any,
    ) -> None:
        cid = f"{component_name}{component_nr}"
        super().__init__(
            f"sink_energy_balance_{cid}",
            q_in_columns=[f"{cid}PauxCondSwitch_kW"],
            q_out_columns=[
                f"{cid}P",
                f"{cid}PDhw",
                f"{cid}dQlossTess",
                f"{cid}dQ",
            ],
            q_imb_column=f"{cid}qImbTess",
            **kwargs,
        )
