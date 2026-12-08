"""Plots shared by several steps."""

import collections.abc as _cabc

import matplotlib.pyplot as _plt
import pandas as _pd

from pytrnsys_process import config as _conf

#: Factor from kWh to each energy unit.
ENERGY_UNITS = {"kWh": 1.0, "MWh": 1e-3, "GWh": 1e-6}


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
