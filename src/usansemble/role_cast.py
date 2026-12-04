"""The role assignment model behind the role table.

A :class:`RoleCast` holds one :class:`RunAssignment` per fetched run, recording
the role that run plays in the reduction (sample, background or empty cell).
It is pure data with no NiceGUI calls, so it is unit-testable without a UI
context, in the same spirit as pyoncatng's ``RunTable.build_options``.

Validation is limited to run-number lookup: ``usansred.ReductionConfig`` will
own validation once ``usansred`` becomes a dependency, so nothing here
anticipates it.
"""

import copy
import math
from collections.abc import Callable, Hashable, Iterable, Sequence
from dataclasses import dataclass

from pyoncatng.core.grouping import guard_grouping_function
from pyoncatng.widgets.iptstable import KEY_COLUMN as ID_COLUMN
from pyoncatng.widgets.iptstable import Row

from usansemble.enums import ROLE_LABELS, MeasurementType

# The column of a ``RunsSelector`` row that seeds a run's name, which is shown for display only.
# It must match ``runs_selector.TITLE_COLUMN``; it is repeated here so the model does not
# import the login widget, and a test checks that the two agree.
TITLE_COLUMN = "Title"

# Keys of the rows emitted by :meth:`RoleCast.as_rows`. ``ROLE_VALUE_KEY`` has
# no matching grid column: it carries the raw enum value for the row-coloring
# rules, which then do not depend on the display label.
NAME_COLUMN = "Name"
GROUP_COLUMN = "Group"
ROLE_COLUMN = "Role"
THICKNESS_COLUMN = "Thickness"
TRANSMISSION_COLUMN = "Transmission"
ROLE_VALUE_KEY = "_role"


@dataclass
class RunAssignment:
    """The role of one run, with the per-run values a reduction needs.

    ``group`` is the key of the group the run belongs to, and the runs of one group share a role.
    ``name`` is the title of the run, for display.
    """

    run_number: int
    name: str
    group: Hashable
    role: MeasurementType = MeasurementType.SAMPLE
    thickness: float | None = None
    transmission: float | None = None


def _row_name(row: Row) -> str:
    """The name of a fetched run row: its title, or ``""`` if it has none or only blanks."""
    title = row.get(TITLE_COLUMN)
    name = "" if title is None else str(title)
    return name if name.strip() else ""


class RoleCast:
    """The role assignments of the fetched runs, keyed by run number.

    Assignments are ordered by decreasing run number, the order in which
    ``RunsSelector`` sorts the runs it fetches, whatever order :meth:`add_runs`
    receives them in. Runs are added by :meth:`add_runs` and
    leave only through :meth:`remove`.

    Runs of one group belong to one USANS measurement, so they always share a
    role: :meth:`assign` sets the role of whole groups, and a newly fetched run
    takes the role of the runs of its group already in the cast. The group of a
    run is the key that the grouping function gives its row, the function the
    ``RunsSelector`` table groups its runs with, so the cast follows whatever the
    runs were grouped by. Keys keep the type that the grouping function gives them,
    and are compared exactly.

    Params
    ------
    grouping_function : Callable[[Row], Hashable]
        Returns the key of the group of a fetched run row. As in the grouped table, a key that is
        a non-text iterable or is unhashable is taken as ``None``.
    """

    def __init__(self, grouping_function: Callable[[Row], Hashable]) -> None:
        # The grouped table guards its grouping function, so the cast guards it too and both give the
        # same key to a run. The guard returns a function that is already guarded as it is.
        self._grouping_function = guard_grouping_function(grouping_function)
        self._assignments: dict[int, RunAssignment] = {}

    @property
    def assignments(self) -> list[RunAssignment]:
        """Deep copies of the assignments, by decreasing run number."""
        return copy.deepcopy(list(self._assignments.values()))

    def add_runs(self, rows: Sequence[Row]) -> list[int]:
        """Add the runs in ``rows`` that are not in the cast yet.

        A run already present keeps its assignment unchanged, and no run is
        dropped. A new run is named after its ``Title`` (``""`` if it has none) and
        takes the role of the runs of its group already in the cast, or starts as
        a sample if there are none. ``int`` makes a run number reported as a string
        match the same run reported as an integer, and keeps the ordering
        numeric.

        Returns
        -------
        list of int
            The run numbers added, by decreasing run number.
        """
        # Runs of one group share a role, so any run of a group gives it.
        group_roles = {assignment.group: assignment.role for assignment in self._assignments.values()}
        assignments = dict(self._assignments)
        added: list[int] = []
        for row in rows:
            run_number = int(row[ID_COLUMN])
            if run_number in assignments:
                continue
            group = self._group_of(row)
            role = group_roles.get(group, MeasurementType.SAMPLE)
            assignments[run_number] = RunAssignment(run_number=run_number, name=_row_name(row), group=group, role=role)
            added.append(run_number)
        self._assignments = dict(sorted(assignments.items(), reverse=True))
        return sorted(added, reverse=True)

    def _group_of(self, row: Row) -> Hashable:
        """The key of the group of ``row``, with a ``NaN`` key taken as ``None``, as the grouped table does.

        Distinct ``NaN`` values never compare equal, so each would otherwise be a group of its own. The
        guarded grouping function has already replaced the keys that are non-text iterables or unhashable.
        """
        key = self._grouping_function(row)
        return None if isinstance(key, float) and math.isnan(key) else key

    def remove(self, run_numbers: Iterable[int]) -> list[int]:
        """Remove the runs in ``run_numbers``, and only those.

        Other runs of the group of a removed run stay, with their role.

        Returns
        -------
        list of int
            The run numbers removed, by decreasing run number.

        Raises
        ------
        KeyError
            If a run number is not present. Every run number is looked up
            before any run is removed, so a failed call removes nothing.
        """
        targets = {self._assignments[int(run_number)].run_number for run_number in run_numbers}
        self._assignments = {n: a for n, a in self._assignments.items() if n not in targets}
        return sorted(targets, reverse=True)

    def assign(self, run_numbers: Iterable[int], role: MeasurementType) -> list[int]:
        """Give ``role`` to every run of the group of a run in ``run_numbers``.

        Selecting any one run of a measurement therefore assigns the role to the
        whole measurement.

        Returns
        -------
        list of int
            The run numbers whose role was set, by decreasing run number.

        Raises
        ------
        KeyError
            If a run number is not present. Every run number is looked up
            before any role changes, so a failed call leaves all roles as they
            were.
        """
        groups = {self._assignments[int(run_number)].group for run_number in run_numbers}
        targets = [assignment for assignment in self._assignments.values() if assignment.group in groups]
        for assignment in targets:
            assignment.role = role
        return [assignment.run_number for assignment in targets]

    def as_rows(self) -> list[Row]:
        """Project the assignments into grid rows, by decreasing run number."""
        return [
            {
                ID_COLUMN: assignment.run_number,
                NAME_COLUMN: assignment.name,
                GROUP_COLUMN: assignment.group,
                ROLE_COLUMN: ROLE_LABELS[assignment.role],
                THICKNESS_COLUMN: assignment.thickness,
                TRANSMISSION_COLUMN: assignment.transmission,
                ROLE_VALUE_KEY: assignment.role.value,
            }
            for assignment in self._assignments.values()
        ]
