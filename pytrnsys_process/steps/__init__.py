"""Library of reusable processing steps.

Import the module and pick steps from it::

    from pytrnsys_process import api

    scenario = [
        api.steps.SystemEnergyBalance(),
        api.steps.TankStratification("Tes1"),
        api.steps.SolarCollector("Coll"),
        api.steps.HeatPump("Hp"),
        *api.steps.SinkEnergyBalance.for_each([60, 85, 131]),
    ]
    api.process_single_simulation(path, scenario)

``api.steps.available()`` lists the step types. New steps subclass
:class:`Step`, implement ``name``, ``required_columns`` and ``run``, and set
``step_type`` to appear in that list.
"""

from pytrnsys_process.steps.base import (
    EmptyDataError,
    MissingColumnsError,
    Resolution,
    Step,
    available,
)
from pytrnsys_process.steps.energy_balance import (
    EnergyBalance,
    SinkEnergyBalance,
    SystemEnergyBalance,
)
from pytrnsys_process.steps.components import (
    HeatPump,
    count_starts,
    LinePlot,
    SolarCollector,
    TankStratification,
)
from pytrnsys_process.steps.plots import (
    ENERGY_UNITS,
    cumulative_energy_vs_temperature,
    labelled_energy_balance,
)

__all__ = [
    "Step",
    "MissingColumnsError",
    "EmptyDataError",
    "Resolution",
    "available",
    "EnergyBalance",
    "SystemEnergyBalance",
    "SinkEnergyBalance",
    "LinePlot",
    "TankStratification",
    "SolarCollector",
    "HeatPump",
    "count_starts",
    "ENERGY_UNITS",
    "cumulative_energy_vs_temperature",
    "labelled_energy_balance",
]
