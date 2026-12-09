"""A NiceGUI widget for assigning a role to each fetched group of runs.

``RoleCastTable`` shows the groups of the runs captured by **Fetch Runs** in a :class:`RoleGroupTable`, one row per
group, and the runs of the selected groups in a :class:`RoleRunTable` beside it. The two grids sit in a splitter
inside a card that the user can resize. Each fetch adds the groups that are not in the table yet; groups already
there are kept as they are. A new group starts as a sample. The user selects any subset of groups and clicks
**Set as Sample**, **Set as Background** or **Set as Empty Cell** to reassign them. **Remove Groups** removes the
selected groups, with all their runs. The buttons are enabled only while the table holds a selection. Runs outside
any sequence are not added; a status line reports how many were skipped.

The run view shows no ``FirstRun`` and ``Title`` columns while one group is selected, and shows them for several
groups, because they tell the groups apart. It is empty while no group is selected. Both grids color a row by the
role of its group.

A :class:`~usansemble.role_cast.RoleCast` is the single source of truth: the grids are views of it, refreshed
from :meth:`RoleCast.group_rows` and :meth:`RoleCast.run_rows` after every change. A refresh replaces only the
rows of a grid, so column widths, column order and the scroll position set by the user are kept. A role change
keeps the selection, so the run view shows the new colors; **Remove Groups** clears it. Groups are listed by
decreasing first run, the order in which the grouped table of ``RunsSelector`` opens.
"""

import asyncio
import functools
from collections.abc import Callable, Hashable, Sequence
from typing import Any

from nicegui import ui
from pyoncatng.widgets.runtable import Row

from usansemble.enums import ROLE_LABELS, MeasurementType
from usansemble.role_cast import (
    EXCLUDED_COLUMN,
    FIRST_RUN_COLUMN,
    ID_COLUMN,
    NAME_COLUMN,
    THICKNESS_COLUMN,
    TITLE_COLUMN,
    TRANSMISSION_COLUMN,
    GroupAssignment,
    RoleCast,
)
from usansemble.widgets.role_group_table import RoleGroupTable
from usansemble.widgets.role_run_table import RoleRunTable
from usansemble.widgets.runs_selector import RESIZABLE_STYLE

# The columns of the run view, in order. They are columns of the rows that ``RunsSelector`` delivers, and a test
# checks that they are among its columns.
RUN_VIEW_COLUMNS = (ID_COLUMN, FIRST_RUN_COLUMN, TITLE_COLUMN, "Start Time", "Total Counts")

# The splitter between the two grids: the share of the width of the group grid, and its limits, in percent.
SPLITTER_POSITION = 55
SPLITTER_LIMITS = (25, 80)

# One button per role, in the order they are laid out.
SAMPLE_BUTTON_LABEL = "Set as Sample"
BACKGROUND_BUTTON_LABEL = "Set as Background"
EMPTY_CELL_BUTTON_LABEL = "Set as Empty Cell"
ROLE_BUTTON_LABELS = {
    MeasurementType.SAMPLE: SAMPLE_BUTTON_LABEL,
    MeasurementType.BACKGROUND: BACKGROUND_BUTTON_LABEL,
    MeasurementType.EMPTY_CELL: EMPTY_CELL_BUTTON_LABEL,
}

REMOVE_BUTTON_LABEL = "Remove Groups"

ASSIGNED_MESSAGE = "Assigned {n} group(s) as {role}."
REMOVED_MESSAGE = "Removed {n} group(s)."
SKIPPED_MESSAGE = "Skipped {n} run(s) outside any sequence."
DUPLICATE_NAME_MESSAGE = 'The name "{name}" is also used by another group.'


class RoleCastTable(ui.column):
    """A table of fetched groups of runs, with buttons assigning a role to the selected ones.

    Params
    ------
    grouping_function : Callable[[Row], Hashable]
        Returns the key of the group of a fetched run, such as the ``grouping_function``
        of the ``RunsSelector`` table. The runs of one group share a role.
    table_height : str, optional
        CSS height applied to the table (AG Grid needs a concrete height).
        Defaults to ``"400px"``.
    """

    def __init__(self, grouping_function: Callable[[Row], Hashable], *, table_height: str = "400px") -> None:
        super().__init__()
        self._table_height = table_height
        self._cast = RoleCast(grouping_function)
        self._callbacks: list[Callable[[list[GroupAssignment]], None]] = []
        self._selection_action_lock = asyncio.Lock()
        self._build_ui()

    # -- public integration surface ----------------------------------------

    @property
    def group_table(self) -> RoleGroupTable:
        """The grid of the groups."""
        return self._group_table

    @property
    def run_table(self) -> RoleRunTable:
        """The grid of the runs of the selected groups."""
        return self._run_table

    @property
    def cast(self) -> RoleCast:
        """The role assignment model behind the table.

        This is the live model, not a copy. Changing it directly does not
        redraw the table; use :meth:`add_runs` or the buttons instead.
        """
        return self._cast

    @property
    def assignments(self) -> list[GroupAssignment]:
        """Deep copies of the current group assignments, by decreasing key."""
        return self._cast.assignments

    def add_runs(self, rows: Sequence[Row]) -> None:
        """Add the groups of the runs in ``rows`` to the table, keeping the groups already shown.

        Takes the rows :meth:`RunsSelector.on_runs_fetched` delivers, so it can
        be registered directly as that callback.
        """
        added = self._cast.add_runs(rows)
        # A fetch never changes a group that is present, so the selection and the run view stay valid.
        self._refresh(clear_selection=False)
        self._set_status(SKIPPED_MESSAGE.format(n=added.skipped) if added.skipped else "")
        self._notify()

    def on_assignment_change(self, callback: Callable[[list[GroupAssignment]], None]) -> None:
        """Register a callback fired with the assignments after every change.

        It fires after :meth:`add_runs`, after each button click, after an accepted edit of a Name, a Thickness or a
        Transmission, and after an accepted change of an ``Excluded`` checkbox. Each callback receives its own deep
        copy of the assignments. Callbacks are
        synchronous, matching ``RunsSelector.on_runs_fetched``.
        """
        self._callbacks.append(callback)

    # -- UI construction ----------------------------------------------------

    def _build_ui(self) -> None:
        self.classes("w-full")
        with self:
            # The card holds the two grids side by side; its resize handle and its height are those of the
            # selector's table card. The grids fill the height of the splitter.
            with ui.card().classes("w-full column").style(f"height: {self._table_height}; {RESIZABLE_STYLE}"):
                self._splitter = (
                    ui.splitter(value=SPLITTER_POSITION, limits=SPLITTER_LIMITS)
                    .classes("w-full")
                    .style("flex: 1 1 auto; min-height: 0")
                    .props('before-class="q-pr-xs" after-class="q-pl-xs"')
                )
                with self._splitter.before:
                    self._group_table = RoleGroupTable(table_height="100%")
                with self._splitter.after:
                    self._run_table = RoleRunTable(RUN_VIEW_COLUMNS, table_height="100%")
            with ui.row().classes("items-center") as self._buttons_row:
                self._role_buttons = {
                    role: ui.button(label, on_click=functools.partial(self._on_assign, role))
                    for role, label in ROLE_BUTTON_LABELS.items()
                }
                self._remove_button = ui.button(REMOVE_BUTTON_LABEL, on_click=self._on_remove)
            self._status = ui.label("").classes("text-xs text-gray-500")
        self._set_status("")
        self._set_selection_buttons_enabled(False)
        self._group_table.on_selection_change(self._on_selection_change)
        # NiceGUI rebuilds the grid when it is first shown, when the page is
        # reloaded, and on any aggrid update(); a rebuild drops the selection
        # without a selectionChanged event, so the buttons are reset on
        # gridReady too.
        self._group_table.on_rebuilt(self._on_table_rebuilt)
        self._group_table.on_cell_edit(self._on_cell_edit)
        self._run_table.on_exclusion_change(self._on_exclusion_change)

    # -- state --------------------------------------------------------------

    def _refresh(self, *, clear_selection: bool) -> None:
        """Show the model's rows in the group grid without rebuilding it.

        An in-place update keeps the selection. It is kept after a change that leaves the selected groups in place,
        and cleared after one that removes groups, which also empties the run view and disables the buttons.
        """
        self._group_table.set_rows(self._cast.group_rows())
        if clear_selection:
            self._group_table.deselect_all()
            self._set_selection_buttons_enabled(False)
            self._show_runs([])

    def _show_runs(self, keys: Sequence[Hashable]) -> None:
        """Show the runs of the groups with the given keys, and the columns that tell the groups apart if several."""
        try:
            rows = self._cast.run_rows(keys)
        except KeyError:
            # A key of a stale selection: no such group, so there is nothing to show.
            rows, keys = [], []
        self._run_table.set_runs(rows)
        self._run_table.show_group_columns(len(keys) > 1)

    def _notify(self) -> None:
        for callback in self._callbacks:
            callback(self.assignments)

    def _set_status(self, text: str) -> None:
        """Show (or clear, when ``text`` is empty) the status line."""
        self._status.set_text(text)
        self._status.set_visibility(bool(text))

    def _set_selection_buttons_enabled(self, enabled: bool) -> None:
        """Enable or disable the role buttons and **Remove Groups** together.

        Every button acts on the selection, so they are enabled and disabled
        as one.
        """
        for button in (*self._role_buttons.values(), self._remove_button):
            button.set_enabled(enabled)

    # -- event handlers -----------------------------------------------------

    async def _on_selection_change(self, _event: Any = None) -> None:
        """Enable the buttons only while the table has a selection."""
        keys = await self._group_table.selected_keys()
        self._set_selection_buttons_enabled(bool(keys))
        self._show_runs(keys)

    def _on_table_rebuilt(self, _event: Any = None) -> None:
        """Disable the buttons and empty the run view whenever the grid is rebuilt."""
        self._set_selection_buttons_enabled(False)
        self._show_runs([])

    async def _on_assign(self, role: MeasurementType, _event: Any = None) -> None:
        """Give ``role`` to the selected groups."""
        if self._selection_action_lock.locked():
            return
        async with self._selection_action_lock:
            keys = await self._group_table.selected_keys()
            if not keys:
                # Reaching here means the enabled state was stale, so correct it.
                self._set_selection_buttons_enabled(False)
                return
            assigned = self._cast.assign(keys, role)
            # The selection is kept, so the run view shows the new colors.
            self._refresh(clear_selection=False)
            self._show_runs(keys)
            self._set_status(ASSIGNED_MESSAGE.format(n=len(assigned), role=ROLE_LABELS[role]))
            self._notify()

    async def _on_remove(self, _event: Any = None) -> None:
        """Remove the selected groups, with all their runs, and redraw the table."""
        if self._selection_action_lock.locked():
            return
        async with self._selection_action_lock:
            keys = await self._group_table.selected_keys()
            if not keys:
                # Reaching here means the enabled state was stale, so correct it.
                self._set_selection_buttons_enabled(False)
                return
            removed = self._cast.remove(keys)
            self._refresh(clear_selection=True)
            self._set_status(REMOVED_MESSAGE.format(n=len(removed)))
            self._notify()

    def _on_cell_edit(self, key: Hashable, field: str, value: Any) -> None:
        """Pass an edit of a cell to the model, and restore the cell if the model refuses it.

        The model validates every value. An accepted value updates only its cell, so the selection, the scroll
        position and the run view are kept. The rows of the options always take the stored value, so that a page
        reload shows it. The live cell is written again only when the model stored the value differently from the
        typed one (a name without the spaces around it, or one that returned to the title). A change that equals
        what the model holds, such as the write-back of a restored cell, is ignored.
        """
        shown = next((row for row in self._cast.group_rows() if row[FIRST_RUN_COLUMN] == key), None)
        if shown is None or field not in (NAME_COLUMN, THICKNESS_COLUMN, TRANSMISSION_COLUMN) or shown[field] == value:
            return
        duplicate = False
        try:
            if field == NAME_COLUMN:
                duplicate = self._cast.set_name(key, value)
            elif field == THICKNESS_COLUMN:
                self._cast.set_thickness(key, value)
            else:
                self._cast.set_transmission(key, value)
        except ValueError as error:
            self._group_table.set_cell(key, field, shown[field])
            self._set_status(str(error))
            return
        stored = next(row for row in self._cast.group_rows() if row[FIRST_RUN_COLUMN] == key)[field]
        if stored != value:
            self._group_table.set_cell(key, field, stored)
        else:
            self._group_table.store_cell(key, field, stored)
        self._set_status(DUPLICATE_NAME_MESSAGE.format(name=stored) if duplicate else "")
        self._notify()

    def _on_exclusion_change(self, run_number: int, excluded: bool) -> None:
        """Pass the tick of an ``Excluded`` checkbox to the model, and restore the checkbox if it refuses it.

        The model refuses to exclude the last included run of a group. An accepted change updates only its run, so
        the group grid, the selection and the other runs are untouched.
        """
        try:
            row = self._cast.run_row(run_number)
        except KeyError:
            return
        if row[EXCLUDED_COLUMN] == excluded:
            return
        try:
            self._cast.set_excluded(run_number, excluded)
        except ValueError as error:
            self._run_table.update_run(row)
            self._set_status(str(error))
            return
        self._run_table.update_run(self._cast.run_row(run_number))
        self._set_status("")
        self._notify()
