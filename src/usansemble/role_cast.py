"""The role assignment model behind the role table.

A :class:`RoleCast` holds one :class:`GroupAssignment` per group of fetched runs, recording the role that group
plays in the reduction (sample, background or empty cell). A group is a sequence of runs, such as the runs that
share the value of the process variable ``BL1A:CS:Scan:USANS:FirstRun``. Each group holds its runs as
:class:`RunRecord` objects. It is pure data with no NiceGUI calls, so it is unit-testable without a UI context, in
the same spirit as pyoncatng's ``RunTable.build_options``.

Validation is limited to what the role table needs: ``usansred.ReductionConfig`` will own validation once
``usansred`` becomes a dependency, so nothing here anticipates it.
"""

import copy
import math
from collections.abc import Callable, Hashable, Iterable, Sequence
from dataclasses import dataclass, field

from pyoncatng.core.grouping import guard_grouping_function
from pyoncatng.widgets.iptstable import KEY_COLUMN as ID_COLUMN
from pyoncatng.widgets.iptstable import Row

from usansemble.enums import ROLE_LABELS, MeasurementType

# The column of a ``RunsSelector`` row that seeds the title of a group, which is shown for display only.
# It must match ``runs_selector.TITLE_COLUMN``; it is repeated here so the model does not
# import the login widget, and a test checks that the two agree.
TITLE_COLUMN = "Title"

# The column that holds the key of a group, and the header of the first column of the group grid.
# It must match ``runs_selector.FIRST_RUN_COLUMN``, which a test checks.
FIRST_RUN_COLUMN = "FirstRun"

# The key of the flag that tells that a run is left out, in the rows emitted by :meth:`RoleCast.run_rows`.
EXCLUDED_COLUMN = "Excluded"

# Keys of the rows emitted by :meth:`RoleCast.group_rows`. ``ROLE_VALUE_KEY`` has
# no matching grid column: it carries the raw enum value for the row-coloring
# rules, which then do not depend on the display label.
NAME_COLUMN = "Name"
ROLE_COLUMN = "Role"
THICKNESS_COLUMN = "Thickness"
TRANSMISSION_COLUMN = "Transmission"
ROLE_VALUE_KEY = "_role"

# The keys of the runs that belong to no sequence: a missing value, and the values -1 and 0 that the
# process variable takes outside a sequence. Such runs are not added to the cast by default.
DEFAULT_IGNORED_KEYS = frozenset({None, 0, -1})

# The values of a new group.
DEFAULT_THICKNESS = 0.1
DEFAULT_TRANSMISSION = 1.0

# The messages of the errors that a rejected edit raises, which the widget shows as they are.
THICKNESS_ERROR = "Thickness must be a number greater than 0."
TRANSMISSION_ERROR = "Transmission must be a number greater than 0 and at most 1."
EMPTY_CELL_ERROR = "An empty cell has no thickness and always has a transmission of 1."
LAST_INCLUDED_RUN_ERROR = "A group needs at least one included run. To leave it out, remove the group."


@dataclass
class RunRecord:
    """A run of a group: the row that ONCat returned for it, as fetched.

    ``row`` is a deep copy of the fetched row, and it is never changed. ``excluded`` tells that the user left the
    run out of the reduction.
    """

    row: Row
    excluded: bool = False

    @property
    def run_number(self) -> int:
        """The run number, as an integer even when the row holds it as text."""
        return int(self.row[ID_COLUMN])


@dataclass
class GroupAssignment:
    """The role of one group, with the values a reduction needs.

    ``key`` is the key that the grouping function gives the runs of the group. ``title`` is the title of the
    earliest run of the group and never changes. ``name`` starts as the title. ``runs`` are the runs of the group,
    by decreasing run number. ``thickness`` and ``transmission`` are the values the user entered; the copies
    that :attr:`RoleCast.assignments` returns show the values that apply to the role of the group instead.
    """

    key: Hashable
    title: str
    name: str
    runs: list[RunRecord] = field(default_factory=list)
    role: MeasurementType = MeasurementType.SAMPLE
    thickness: float | None = DEFAULT_THICKNESS
    transmission: float = DEFAULT_TRANSMISSION


@dataclass(frozen=True)
class AddedRuns:
    """The outcome of :meth:`RoleCast.add_runs`.

    ``keys`` are the keys of the groups added, by decreasing key. ``skipped`` is the number of runs that were not
    added because their group is one of the ignored keys.
    """

    keys: list[Hashable]
    skipped: int


def _row_name(row: Row) -> str:
    """The name of a fetched run row: its title, or ``""`` if it has none or only blanks."""
    title = row.get(TITLE_COLUMN)
    name = "" if title is None else str(title)
    return name if name.strip() else ""


def _parse_number(value: object) -> float:
    """The finite number that ``value`` holds, as a float without rounding.

    Raises
    ------
    ValueError
        If ``value`` is not a number or numeric text, or is ``NaN`` or infinite.
    """
    if value is None or isinstance(value, bool):
        raise ValueError(value)
    try:
        number = float(value.strip() if isinstance(value, str) else value)
    except (TypeError, OverflowError):
        # An object that is not a number, or an integer too large for a float.
        raise ValueError(value) from None
    if not math.isfinite(number):
        raise ValueError(value)
    return number


def _displayed(group: GroupAssignment) -> GroupAssignment:
    """``group`` with the thickness and transmission that apply to its role: an empty cell has no thickness."""
    if group.role is MeasurementType.EMPTY_CELL:
        group.thickness, group.transmission = None, 1.0
    return group


def _sort_key(key: Hashable) -> tuple[int, float, str]:
    """Order keys by decreasing value when sorted in reverse: numbers by value, then any other key by its text."""
    if isinstance(key, (int, float)) and not isinstance(key, bool):
        return (1, key, "")
    return (0, 0.0, str(key))


class RoleCast:
    """The role assignments of the fetched groups, keyed by group key.

    Groups are ordered by decreasing key, the order in which the grouped table opens. A group is created by
    :meth:`add_runs` together with all its runs, and it leaves only through :meth:`remove`. The runs of a group
    never change: a fetch that holds a group already present leaves it as it is.

    The group of a run is the key that the grouping function gives its row, the function the ``RunsSelector``
    table groups its runs with. Keys keep the type that the grouping function gives them, and are compared exactly.

    Params
    ------
    grouping_function : Callable[[Row], Hashable]
        Returns the key of the group of a fetched run row. As in the grouped table, a key that is
        a non-text iterable or is unhashable is taken as ``None``.
    ignored_keys : Iterable[Hashable], optional
        The keys of the groups that are not added to the cast. Defaults to :data:`DEFAULT_IGNORED_KEYS`, the
        runs outside any sequence.
    """

    def __init__(
        self,
        grouping_function: Callable[[Row], Hashable],
        ignored_keys: Iterable[Hashable] = DEFAULT_IGNORED_KEYS,
    ) -> None:
        # The grouped table guards its grouping function, so the cast guards it too and both give the
        # same key to a run. The guard returns a function that is already guarded as it is.
        self._grouping_function = guard_grouping_function(grouping_function)
        self._ignored_keys = frozenset(ignored_keys)
        self._groups: dict[Hashable, GroupAssignment] = {}

    @property
    def assignments(self) -> list[GroupAssignment]:
        """Deep copies of the group assignments, by decreasing key, with the values that apply to each role."""
        return [_displayed(group) for group in copy.deepcopy(list(self._groups.values()))]

    def add_runs(self, rows: Sequence[Row]) -> AddedRuns:
        """Add the groups of ``rows`` that are not in the cast yet.

        The rows are partitioned by group key. The runs of an ignored key are only counted. A group already present
        is left unchanged, including any run of it that the cast does not have. Each new group is created with all
        its runs, a title that is the title of its earliest run (``""`` if it has none), a name equal to that
        title, the role sample, and the default thickness and transmission. ``int`` makes a run number reported as
        a string match the same run reported as an integer, and keeps the ordering numeric.
        """
        partition: dict[Hashable, dict[int, Row]] = {}
        skipped = 0
        for row in rows:
            key = self._group_of(row)
            if key in self._ignored_keys:
                skipped += 1
                continue
            partition.setdefault(key, {}).setdefault(int(row[ID_COLUMN]), row)
        added = [key for key in partition if key not in self._groups]
        for key in added:
            runs = [RunRecord(copy.deepcopy(row)) for _, row in sorted(partition[key].items(), reverse=True)]
            title = _row_name(runs[-1].row)
            self._groups[key] = GroupAssignment(key=key, title=title, name=title, runs=runs)
        self._groups = dict(sorted(self._groups.items(), key=lambda item: _sort_key(item[0]), reverse=True))
        return AddedRuns(keys=sorted(added, key=_sort_key, reverse=True), skipped=skipped)

    def _group_of(self, row: Row) -> Hashable:
        """The key of the group of ``row``, with a ``NaN`` key taken as ``None``, as the grouped table does.

        Distinct ``NaN`` values never compare equal, so each would otherwise be a group of its own. The
        guarded grouping function has already replaced the keys that are non-text iterables or unhashable.
        """
        key = self._grouping_function(row)
        return None if isinstance(key, float) and math.isnan(key) else key

    def _lookup(self, keys: Iterable[Hashable]) -> list[GroupAssignment]:
        """The groups with the given keys, in the order of the cast, or ``KeyError`` for an unknown key.

        Every key is looked up before the caller changes anything, so a failed call changes nothing.
        """
        wanted = {self._groups[key].key for key in keys}
        return [group for group in self._groups.values() if group.key in wanted]

    def remove(self, keys: Iterable[Hashable]) -> list[Hashable]:
        """Remove the groups with the given keys, with all their runs, and only those.

        Returns
        -------
        list
            The keys removed, by decreasing key.

        Raises
        ------
        KeyError
            If a key is not present. Every key is looked up before any group is removed, so a failed call
            removes nothing.
        """
        targets = self._lookup(keys)
        for group in targets:
            del self._groups[group.key]
        return [group.key for group in targets]

    def assign(self, keys: Iterable[Hashable], role: MeasurementType) -> list[Hashable]:
        """Give ``role`` to the groups with the given keys.

        Returns
        -------
        list
            The keys whose role was set, by decreasing key.

        Raises
        ------
        KeyError
            If a key is not present. Every key is looked up before any role changes, so a failed call leaves
            all roles as they were.
        """
        targets = self._lookup(keys)
        for group in targets:
            group.role = role
        return [group.key for group in targets]

    def group_rows(self) -> list[Row]:
        """Project the groups into grid rows, by decreasing key."""
        return [
            {
                FIRST_RUN_COLUMN: group.key,
                TITLE_COLUMN: group.title,
                NAME_COLUMN: group.name,
                ROLE_COLUMN: ROLE_LABELS[group.role],
                THICKNESS_COLUMN: shown.thickness,
                TRANSMISSION_COLUMN: shown.transmission,
                ROLE_VALUE_KEY: group.role.value,
            }
            for group, shown in ((group, _displayed(copy.copy(group))) for group in self._groups.values())
        ]

    def run_rows(self, keys: Iterable[Hashable]) -> list[Row]:
        """The runs of the groups with the given keys, as grid rows.

        The groups follow the order of the cast, and the runs of a group follow decreasing run number. Each row is
        a copy of the fetched row with the ``Excluded`` flag and the hidden role value of its group added.

        Raises
        ------
        KeyError
            If a key is not present.
        """
        return [self._project(group, run) for group in self._lookup(keys) for run in group.runs]

    def run_row(self, run_number: int) -> Row:
        """The grid row of one run, as :meth:`run_rows` projects it.

        Raises
        ------
        KeyError
            If no group has the run.
        """
        group, run = self._find_run(int(run_number))
        return self._project(group, run)

    @staticmethod
    def _project(group: GroupAssignment, run: RunRecord) -> Row:
        """The grid row of a run: a copy of the fetched row with its ``Excluded`` flag and the role of its group."""
        return {**copy.deepcopy(run.row), EXCLUDED_COLUMN: run.excluded, ROLE_VALUE_KEY: group.role.value}

    def _find_run(self, run_number: int) -> tuple[GroupAssignment, RunRecord]:
        """The group of a run and the run, or ``KeyError`` if no group has it."""
        for group in self._groups.values():
            for run in group.runs:
                if run.run_number == run_number:
                    return group, run
        raise KeyError(run_number)

    def set_name(self, key: Hashable, text: str | None) -> bool:
        """Set the name of a group to ``text`` without the spaces around it.

        An empty name, or one of only spaces, sets the title of the group.

        Returns
        -------
        bool
            Whether another group has the same name, which is allowed.

        Raises
        ------
        KeyError
            If the key is not present.
        """
        group = self._groups[key]
        group.name = (text or "").strip() or group.title
        return any(other.name == group.name for other in self._groups.values() if other is not group)

    def set_thickness(self, key: Hashable, value: object) -> None:
        """Set the thickness of a group, in cm, to a finite number greater than 0.

        Raises
        ------
        KeyError
            If the key is not present.
        ValueError
            If the value is not a finite number greater than 0, or the group is an empty cell. The thickness
            is unchanged.
        """
        group = self._editable_group(key)
        try:
            number = _parse_number(value)
        except ValueError:
            raise ValueError(THICKNESS_ERROR) from None
        if number <= 0:
            raise ValueError(THICKNESS_ERROR)
        group.thickness = number

    def set_transmission(self, key: Hashable, value: object) -> None:
        """Set the transmission of a group to a finite number greater than 0 and at most 1.

        Raises
        ------
        KeyError
            If the key is not present.
        ValueError
            If the value is not a finite number in that range, or the group is an empty cell. The transmission
            is unchanged.
        """
        group = self._editable_group(key)
        try:
            number = _parse_number(value)
        except ValueError:
            raise ValueError(TRANSMISSION_ERROR) from None
        if not 0 < number <= 1:
            raise ValueError(TRANSMISSION_ERROR)
        group.transmission = number

    def _editable_group(self, key: Hashable) -> GroupAssignment:
        """The group with the given key, if the user may enter its thickness and transmission.

        An empty cell has no thickness and always has a transmission of 1.
        """
        group = self._groups[key]
        if group.role is MeasurementType.EMPTY_CELL:
            raise ValueError(EMPTY_CELL_ERROR)
        return group

    def set_excluded(self, run_number: int, excluded: bool) -> None:
        """Leave a run out of the reduction, or include it again.

        Raises
        ------
        KeyError
            If no group has the run.
        ValueError
            If the run is the last included run of its group. The flag is unchanged.
        """
        group, run = self._find_run(int(run_number))
        if excluded and all(other.excluded for other in group.runs if other is not run):
            raise ValueError(LAST_INCLUDED_RUN_ERROR)
        run.excluded = excluded
