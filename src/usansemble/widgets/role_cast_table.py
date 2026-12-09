"""A NiceGUI widget for assigning a role to each fetched group of runs.

``RoleCastTable`` collects the groups of the runs captured by **Fetch Runs** in a pyoncatng
:class:`~pyoncatng.widgets.runtable.RunTable`, one row per group. Each fetch adds the groups
that are not in the table yet; groups already there are kept as they are. A new group starts as a sample.
The user selects any subset of rows and clicks **Set as Sample**, **Set as Background** or **Set as Empty Cell**
to reassign them. **Remove Groups** removes the selected groups, with all their runs. The buttons are
enabled only while the table holds a selection. Runs outside any sequence are not added; a status line
reports how many were skipped.

Each row is colored by its role: white for sample, pale amber for background,
light green for empty cell. AG Grid's ``rowClassRules`` give a row one CSS class
per role, testing the hidden ``_role`` value rather than the display label, and
:data:`ROLE_CSS` colors those classes. The Title and Name columns are given most of the table width,
and Name shows the full name in a tooltip.

A :class:`~usansemble.role_cast.RoleCast` is the single source of truth: the grid
is a view of it, refreshed from :meth:`RoleCast.group_rows` after every change. A
refresh replaces only the grid's rows, so column widths, column order and the
scroll position set by the user are kept; it drops the selection, and the
buttons are disabled again. Groups are listed by decreasing first run, the order
in which the grouped table of ``RunsSelector`` opens.
"""

import asyncio
import functools
from collections.abc import Callable, Hashable, Sequence
from typing import Any

from nicegui import ui
from pyoncatng.widgets.runtable import Row, RunTable

from usansemble.enums import ROLE_LABELS, MeasurementType
from usansemble.role_cast import (
    GroupAssignment,
    RoleCast,
)
from usansemble.widgets.role_group_table import RoleGroupTable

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
    def table(self) -> RunTable:
        """The grid of the groups."""
        return self._group_table.grid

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
        self._refresh()
        self._set_status(SKIPPED_MESSAGE.format(n=added.skipped) if added.skipped else "")
        self._notify()

    def on_assignment_change(self, callback: Callable[[list[GroupAssignment]], None]) -> None:
        """Register a callback fired with the assignments after every change.

        It fires after :meth:`add_runs` and after each button click. Each
        callback receives its own deep copy of the assignments. Callbacks are
        synchronous, matching ``RunsSelector.on_runs_fetched``.
        """
        self._callbacks.append(callback)

    # -- UI construction ----------------------------------------------------

    def _build_ui(self) -> None:
        self.classes("w-full")
        with self:
            self._group_table = RoleGroupTable(table_height=self._table_height)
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

    # -- state --------------------------------------------------------------

    def _refresh(self) -> None:
        """Show the model's rows in the grid without rebuilding it.

        An in-place update keeps the selection, so it is cleared explicitly:
        after any button, no group is selected and the buttons are disabled.
        """
        self._group_table.set_rows(self._cast.group_rows())
        self._group_table.deselect_all()
        self._set_selection_buttons_enabled(False)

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
        self._set_selection_buttons_enabled(bool(await self._group_table.selected_keys()))

    def _on_table_rebuilt(self, _event: Any = None) -> None:
        """Disable the buttons whenever the grid is rebuilt."""
        self._set_selection_buttons_enabled(False)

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
            self._refresh()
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
            self._refresh()
            self._set_status(REMOVED_MESSAGE.format(n=len(removed)))
            self._notify()
