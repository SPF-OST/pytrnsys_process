"""Steps for components of the pytrnsys ddck library.

Default column names follow the current ddck templates in pytrnsys_gui
(``data/ddck``). They are all parameters, so a renamed variable only needs a
different argument, and :class:`~pytrnsys_process.steps.MissingColumnsError`
names the column and suggests close matches when one is gone.
"""

import typing as _tp

from pytrnsys_process.plot import plot_wrappers as _pw
from pytrnsys_process.process import data_structures as _ds
from pytrnsys_process.steps import base as _base
from pytrnsys_process.steps import plots as _plots


class LinePlot(_base.Step):
    """Line plot of a fixed list of columns.

    Parameters
    __________
    name: str
        Name for the log and the exported file.

    columns: list of str

    resolution: "monthly" | "hourly" | "step", default "hourly"

    ylabel: str, optional

    plot_kwargs:
        Passed on to :func:`api.line_plot`.
    """

    step_type = "line_plot"

    def __init__(  # pylint: disable=too-many-arguments
        self,
        name: str,
        columns: list[str],
        *,
        resolution: _base.Resolution = "hourly",
        ylabel: str | None = None,
        plot_kwargs: dict[str, _tp.Any] | None = None,
        **step_kwargs: _tp.Any,
    ) -> None:
        super().__init__(**step_kwargs)
        self._name = name
        self.columns = list(columns)
        self.resolution = resolution
        self.ylabel = ylabel
        self.plot_kwargs = plot_kwargs or {}

    @property
    def name(self) -> str:
        return self._name

    def required_columns(
        self, sim: _ds.Simulation
    ) -> dict[_base.Resolution, list[str]]:
        return {self.resolution: self.columns}

    def run(self, sim: _ds.Simulation) -> None:
        fig, ax = _pw.line_plot(
            getattr(sim, self.resolution), self.columns, **self.plot_kwargs
        )
        if self.ylabel:
            ax.set_ylabel(self.ylabel)
        ax.grid(True)
        self.save(fig, sim, f"{self.name}-{self.resolution}")


class TankStratification(LinePlot):
    """Node temperatures of a stratified storage tank (``T<i>_<tes>``).

    Parameters
    __________
    tes: str, default "Tes1"
        Name of the storage in the diagram.

    n_nodes: int, default 10
        Number of printed temperature nodes.

    column_template: str, default "T{node}_{tes}"
        Format of the node temperature names.
    """

    step_type = "tank_stratification"

    def __init__(
        self,
        tes: str = "Tes1",
        *,
        n_nodes: int = 10,
        column_template: str = "T{node}_{tes}",
        **kwargs: _tp.Any,
    ) -> None:
        columns = [
            column_template.format(node=i, tes=tes)
            for i in range(n_nodes, 0, -1)  # top node first in the legend
        ]
        kwargs.setdefault("ylabel", "temperature [°C]")
        super().__init__(f"tank_stratification_{tes}", columns, **kwargs)
        self.tes = tes


class SolarCollector(_base.Step):
    """Solar collector field: yield, efficiency, stagnation and plots.

    Defaults follow ``Solar_Library/EN12975/Type1357_NightCoolingEq.ddck``
    (power from the real loop flow, ``P_kW_calc``) and the stagnation
    controller ``Controllers_for_solar_collectors/Stagnation.ddck``. Column
    arguments may contain ``{name}``, which is replaced by the collector name.

    Results in ``sim.scalar`` (energies in kWh):

    - ``<power>_Tot``, ``<irradiation>_Tot``: yearly totals
    - ``<name>Q_kWh_m2``, ``<name>IT_kWh_m2``: per m² of aperture
    - ``<name>Eff``: yearly efficiency (heat / irradiation)
    - ``<stagnation>StagDays``, ``<stagnation>StagHours``: with stagnation

    Plots (in ``plots_folder_name``, default ``"solar"``): ``power-hourly``,
    ``temp-hourly``, ``stagnation-hourly``, ``energy-monthly`` (gains and
    losses when ``<power>_pos``/``_neg`` are printed) and ``q_t``.

    Parameters
    __________
    name: str, default "Coll"
        Name of the collector in the diagram (ddck prefix).

    power, irradiation, t_in, t_out: str
        Hourly/monthly columns, default ``{name}P_kW_calc``, ``{name}IT_kW``,
        ``{name}TIn``, ``{name}TOut``.

    area: str, default "{name}ACollAp"
        Scalar (deck constant) with the aperture area in m².

    stagnation: str or None, default "SolarControl"
        Name of the stagnation controller (``<stagnation>Stag``,
        ``<stagnation>StagDays``); ``None`` if there is none.

    energy_unit: "kWh" | "MWh" | "GWh", default "MWh"
        Unit of the monthly and Q-T plots.
    """

    step_type = "solar_collector"

    def __init__(  # pylint: disable=too-many-arguments
        self,
        name: str = "Coll",
        *,
        power: str = "{name}P_kW_calc",
        irradiation: str = "{name}IT_kW",
        t_in: str = "{name}TIn",
        t_out: str = "{name}TOut",
        area: str = "{name}ACollAp",
        stagnation: str | None = "SolarControl",
        energy_unit: str = "MWh",
        **step_kwargs: _tp.Any,
    ) -> None:
        step_kwargs.setdefault("plots_folder_name", "solar")
        super().__init__(**step_kwargs)
        self.collector = name
        self.power = power.format(name=name)
        self.irradiation = irradiation.format(name=name)
        self.t_in = t_in.format(name=name)
        self.t_out = t_out.format(name=name)
        self.area = area.format(name=name)
        self.stagnation = stagnation
        if energy_unit not in _plots.ENERGY_UNITS:
            raise ValueError(
                f"energy_unit must be one of {list(_plots.ENERGY_UNITS)}"
            )
        self.energy_unit = energy_unit

    @property
    def name(self) -> str:
        return f"solar_collector_{self.collector}"

    def _stagnation_columns(self) -> list[str]:
        if self.stagnation is None:
            return []
        return [f"{self.stagnation}Stag", f"{self.stagnation}StagDays"]

    def required_columns(
        self, sim: _ds.Simulation
    ) -> dict[_base.Resolution, list[str]]:
        return {
            "hourly": [self.power, self.t_in, self.t_out]
            + self._stagnation_columns(),
            "monthly": [self.power, self.irradiation],
            "scalar": [self.area],
        }

    def run(self, sim: _ds.Simulation) -> None:
        self.calculate(sim)
        self.plot(sim)

    # ----------------------------------------------------------- calculations
    def calculate(self, sim: _ds.Simulation) -> None:
        """Yearly results into ``sim.scalar``."""
        c = self.collector
        q = self.add_total(sim, self.power)
        irr = self.add_total(sim, self.irradiation)
        area = float(sim.scalar[self.area].iloc[0])
        self.set_scalar(sim, f"{c}Q_kWh_m2", q / area)
        self.set_scalar(sim, f"{c}IT_kWh_m2", irr / area)
        self.set_scalar(sim, f"{c}Eff", q / irr if irr else float("nan"))

        if self.stagnation is not None:
            stag, stag_days = self._stagnation_columns()
            # StagDays is a counter over the whole run: count from the start
            # of the evaluated period.
            days = sim.hourly[stag_days]
            self.set_scalar(
                sim, stag_days, float(days.iloc[-1] - days.iloc[0])
            )
            self.set_scalar(
                sim,
                f"{self.stagnation}StagHours",
                int((sim.hourly[stag] > 0).sum()),
            )

    # ------------------------------------------------------------------ plots
    def plot(self, sim: _ds.Simulation) -> None:
        """Export the plots of the collector."""
        hourly, monthly = sim.hourly, sim.monthly

        fig, ax = _pw.line_plot(hourly, [self.power], use_legend=False)
        ax.set_ylabel("Power [kW]")
        ax.grid(True)
        self.save(fig, sim, "power-hourly")

        fig, ax = _pw.line_plot(hourly, [self.t_in, self.t_out])
        ax.set_ylabel("Temperature [°C]")
        ax.legend(["Inlet", "Outlet"])
        ax.grid(True)
        self.save(fig, sim, "temp-hourly")

        if self.stagnation is not None:
            fig, ax = _pw.line_plot(
                hourly, [f"{self.stagnation}Stag"], use_legend=False
            )
            ax.set_ylabel("Stagnation on [-]")
            ax.grid(True)
            self.save(fig, sim, "stagnation-hourly")

        gains, losses = f"{self.power}_pos", f"{self.power}_neg"
        factor = _plots.ENERGY_UNITS[self.energy_unit]
        if gains in monthly and losses in monthly:
            fig, ax = _pw.bar_chart(monthly[[gains, losses]] * factor, [gains, losses])
            ax.legend(["Gains", "Losses"])
        else:
            fig, ax = _pw.bar_chart(monthly[[self.power]] * factor, [self.power], use_legend=False)
        ax.set_ylabel(f"Energy [{self.energy_unit}]")
        self.save(fig, sim, "energy-monthly")

        fig, ax = _plots.cumulative_energy_vs_temperature(
            hourly, [(self.power, self.t_out)], self.energy_unit
        )
        ax.set_xlabel("$T_{coll,out}$ [°C]")
        ax.get_legend().remove()
        self.save(fig, sim, "q_t")
