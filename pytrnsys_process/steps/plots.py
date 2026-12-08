"""Plots shared by several steps."""

import collections.abc as _cabc

import matplotlib.pyplot as _plt
import pandas as _pd

from pytrnsys_process.plot import plot_wrappers as _pw

from pytrnsys_process import config as _conf

#: Factor from kWh to each energy unit.
ENERGY_UNITS = {"kWh": 1.0, "MWh": 1e-3, "GWh": 1e-6}


def check_energy_unit(energy_unit: str) -> str:
    """Return ``energy_unit`` if known, else raise ``ValueError``."""
    if energy_unit not in ENERGY_UNITS:
        raise ValueError(f"energy_unit must be one of {list(ENERGY_UNITS)}")
    return energy_unit


def cumulative_energy_vs_temperature(
    df: _pd.DataFrame,
    pairs: _cabc.Sequence[tuple[str, str]],
    energy_unit: str = "MWh",
) -> tuple[_plt.Figure, _plt.Axes]:
    """Cumulative energy versus temperature ("Q vs T").

    For each (power in kW, temperature in °C) pair of hourly columns, the
    absolute power is sorted by the temperature and accumulated, so the curve
    shows how much energy is transferred below each temperature.
    """
    factor = ENERGY_UNITS[energy_unit]
    fig, ax = _plt.subplots(
        figsize=_conf.PlotSizes.A4.value, layout="constrained"
    )
    for power, temperature in pairs:
        df_pair = _pd.DataFrame(
            {"q": df[power].abs() * factor, "t": df[temperature]}
        ).sort_values(by="t")
        ax.plot(
            df_pair["t"],
            df_pair["q"].cumsum(),
            label=f"{power}({temperature})",
        )
    ax.set_xlabel("Temperature [°C]")
    ax.set_ylabel(f"Cumulative energy [{energy_unit}]")
    ax.grid(True)
    ax.legend()
    return fig, ax


def labelled_energy_balance(
    df: _pd.DataFrame,
    inputs: dict[str, str],
    outputs: dict[str, str],
    energy_unit: str = "MWh",
    imbalance_label: str = "Imbalance",
) -> tuple[_plt.Figure, _plt.Axes]:
    """Energy balance of a component with readable legend entries.

    ``inputs`` and ``outputs`` map columns (energies in kWh, outputs
    positive) to their legend labels. The columns are renamed before
    plotting, because the plot draws its legend on a separate axis and a
    later ``ax.legend([...])`` would add a second, shifted one.
    """
    factor = ENERGY_UNITS[check_energy_unit(energy_unit)]
    labelled = (df[list(inputs) + list(outputs)] * factor).rename(
        columns={**inputs, **outputs}
    )
    q_in, q_out = list(inputs.values()), list(outputs.values())
    labelled[imbalance_label] = labelled[q_in].sum(axis=1) - labelled[
        q_out
    ].sum(axis=1)
    fig, ax = _pw.energy_balance(
        labelled,
        q_in_columns=q_in,
        q_out_columns=q_out,
        q_imb_column=imbalance_label,
        xlabel="",
    )
    ax.set_ylabel(f"Energy [{energy_unit}]")
    return fig, ax
