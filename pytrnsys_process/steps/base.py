"""Base class for reusable processing steps."""

import abc as _abc
import collections.abc as _cabc
import difflib as _difflib
import logging as _logging
import pathlib as _pl
import typing as _tp

import matplotlib.pyplot as _plt
import pandas as _pd

from pytrnsys_process.process import data_structures as _ds
from pytrnsys_process.util import utils as _utils

Resolution = _tp.Literal["monthly", "hourly", "step", "scalar"]

_REGISTRY: dict[str, type["Step"]] = {}

_StepT = _tp.TypeVar("_StepT", bound="Step")


class MissingColumnsError(KeyError):
    """Raised when a step needs columns the simulation does not contain."""

    def __init__(
        self,
        step_name: str,
        resolution: str,
        missing: _cabc.Sequence[str],
        available_columns: _cabc.Sequence[str],
    ) -> None:
        self.step_name = step_name
        self.resolution = resolution
        self.missing = list(missing)
        lines = [
            f"{step_name}: {len(self.missing)} column(s) missing "
            f"in the {resolution} data:"
        ]
        for column in self.missing:
            close = _difflib.get_close_matches(column, available_columns, n=3)
            hint = f" (did you mean: {', '.join(close)}?)" if close else ""
            lines.append(f"  - {column}{hint}")
        super().__init__("\n".join(lines))

    def __str__(self) -> str:
        # KeyError would otherwise wrap the message in quotes.
        return str(self.args[0])


class EmptyDataError(ValueError):
    """Raised when a step needs data the simulation has no rows of."""

    def __init__(self, step_name: str, resolution: str) -> None:
        self.step_name = step_name
        self.resolution = resolution
        super().__init__(
            f"{step_name}: the {resolution} data has no rows "
            "(did the simulation finish?)"
        )


class Step(_abc.ABC):
    """A reusable, parameterised processing step.

    Instances are callables taking a :class:`~pytrnsys_process.api.Simulation`,
    so they can be put directly into a processing scenario::

        scenario = [steps.SystemEnergyBalance(), steps.TankStratification("Tes1")]
        api.process_single_simulation(path, scenario)

    Subclasses implement :meth:`run` and :meth:`required_columns`, and give
    each instance a distinct :attr:`name` (used for the log and the plot file).

    Parameters
    __________
    export: bool, default True
        Save the figures with :func:`api.export_plots_in_configured_formats`.

    show: bool, default False
        Call ``plt.show()`` after each figure. Only meant for interactive use:
        it blocks batch and parallel processing.

    plots_folder_name: str, default "plots"
        Sub-folder of the simulation folder where the figures are saved.
    """

    #: Short name of the step type, used in :func:`available`.
    step_type: _tp.ClassVar[str] = ""

    def __init__(
        self,
        *,
        export: bool = True,
        show: bool = False,
        plots_folder_name: str = "plots",
    ) -> None:
        self.export = export
        self.show = show
        self.plots_folder_name = plots_folder_name

    def __init_subclass__(cls, **kwargs: _tp.Any) -> None:
        super().__init_subclass__(**kwargs)
        if "step_type" in cls.__dict__ and cls.step_type:
            _REGISTRY[cls.step_type] = cls

    # ----------------------------------------------------------------- naming
    @property
    @_abc.abstractmethod
    def name(self) -> str:
        """Instance name, e.g. ``tank_stratification_Tes1``."""

    @property
    def __name__(self) -> str:  # type: ignore[override]
        # The scenario runner logs steps by ``__name__``.
        return self.name

    def __repr__(self) -> str:
        return f"<{type(self).__name__} {self.name}>"

    # ---------------------------------------------------------------- running
    def __call__(self, sim: _ds.Simulation) -> None:
        self.check_columns(sim)
        self.run(sim)

    @_abc.abstractmethod
    def run(self, sim: _ds.Simulation) -> None:
        """Do the actual processing."""

    @_abc.abstractmethod
    def required_columns(
        self, sim: _ds.Simulation
    ) -> dict[Resolution, list[str]]:
        """Columns this step needs, per resolution."""

    def check_columns(self, sim: _ds.Simulation) -> None:
        """Raise :class:`MissingColumnsError` if a needed column is absent,
        or :class:`EmptyDataError` if the needed data has no rows."""
        for resolution, columns in self.required_columns(sim).items():
            df: _pd.DataFrame = getattr(sim, resolution)
            missing = [c for c in columns if c not in df.columns]
            if missing:
                raise MissingColumnsError(
                    self.name, resolution, missing, list(df.columns)
                )
            if columns and df.empty:
                raise EmptyDataError(self.name, resolution)

    @staticmethod
    def logger(sim: _ds.Simulation) -> _logging.Logger:
        """Logger of the simulation (its ``processing.log`` when run by
        ``api.process_*``)."""
        return _logging.getLogger(
            f"simulation_logger.{_pl.Path(sim.path).name}"
        )

    @staticmethod
    def set_scalar(sim: _ds.Simulation, name: str, value: _tp.Any) -> None:
        """Store a result in ``sim.scalar``, so later steps, comparisons
        and ``to_json`` can use it."""
        if sim.scalar.index.empty:
            sim.scalar.loc[0, name] = value
        else:
            sim.scalar[name] = value

    def add_total(
        self,
        sim: _ds.Simulation,
        column: str,
        resolution: Resolution = "monthly",
    ) -> float:
        """Sum ``column`` over the evaluated period into ``<column>_Tot``."""
        total = float(getattr(sim, resolution)[column].sum())
        self.set_scalar(sim, f"{column}_Tot", total)
        return total

    def save(
        self, fig: _plt.Figure, sim: _ds.Simulation, plot_name: str
    ) -> None:
        """Export and/or show a figure according to the step settings."""
        if self.export:
            _utils.export_plots_in_configured_formats(
                fig, sim.path, plot_name, self.plots_folder_name
            )
        if self.show:
            _plt.show()

    # -------------------------------------------------------------- factories
    @classmethod
    def for_each(
        cls: type[_StepT], ids: _tp.Iterable[_tp.Any], **kwargs: _tp.Any
    ) -> list[_StepT]:
        """One step per component id: ``TankStratification.for_each(["Tes1", "Tes2"])``."""
        if isinstance(ids, (str, int)):
            ids = [ids]
        # Subclasses take the component id as first argument.
        # pylint: disable-next=too-many-function-args
        return [cls(i, **kwargs) for i in ids]  # type: ignore[call-arg,misc]


def available() -> dict[str, str]:
    """Registered step types with the first line of their docstring."""
    return {
        name: (cls.__doc__ or "").strip().splitlines()[0]
        for name, cls in sorted(_REGISTRY.items())
    }
