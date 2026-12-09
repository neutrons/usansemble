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
import json
from collections.abc import Callable, Hashable, Sequence
from typing import Any

from nicegui import ui
from pyoncatng.widgets.runtable import Row, RunTable

from usansemble.enums import ROLE_LABELS, MeasurementType
from usansemble.role_cast import (
    FIRST_RUN_COLUMN,
    NAME_COLUMN,
    ROLE_COLUMN,
    ROLE_VALUE_KEY,
    THICKNESS_COLUMN,
    TITLE_COLUMN,
    TRANSMISSION_COLUMN,
    GroupAssignment,
    RoleCast,
)

COLUMNS = (FIRST_RUN_COLUMN, TITLE_COLUMN, NAME_COLUMN, ROLE_COLUMN, THICKNESS_COLUMN, TRANSMISSION_COLUMN)

# Relative column widths. Titles and names are long (a USANS title), so these two columns
# take most of the width; every other column gets a weight of 1.
COLUMN_FLEX = {TITLE_COLUMN: 2, NAME_COLUMN: 2}

# CSS classes: one on every row of this table, so the styles below cannot reach
# another grid, and one per role, set by ``rowClassRules``.
ROW_CLASS = "usansemble-role-row"
ROLE_ROW_CLASSES = {
    MeasurementType.SAMPLE: "usansemble-role-sample",
    MeasurementType.BACKGROUND: "usansemble-role-background",
    MeasurementType.EMPTY_CELL: "usansemble-role-empty-cell",
}
ROLE_ROW_COLORS = {
    MeasurementType.SAMPLE: "#ffffff",
    MeasurementType.BACKGROUND: "#fff8e1",  # pale amber
    MeasurementType.EMPTY_CELL: "#e8f5e9",  # light green
}
# AG Grid draws the selection as a translucent layer over the row (a ``::before``
# pseudo-element), so the role color shows through it. The theme's layer is too
# faint over a colored row, so a stronger one is used on this table's rows.
SELECTED_ROW_COLOR = "rgba(25, 118, 210, 0.3)"


def build_row_class_rules() -> dict[str, str]:
    """Build the AG Grid ``rowClassRules`` giving each row its role class.

    NiceGUI turns an options key prefixed with ":" into a real JS function,
    here the rule deciding whether a row gets the class named by the key.
    """
    return {
        f":{css_class}": f"(params) => params.data?.{ROLE_VALUE_KEY} === {json.dumps(role.value)}"
        for role, css_class in ROLE_ROW_CLASSES.items()
    }


# Sample rows are set to white explicitly, rather than left to the theme, which
# may shade alternate rows; ``!important`` makes the role colors win over the
# theme's row background.
ROLE_CSS = "\n".join(
    [
        f".ag-row.{ROW_CLASS}.{ROLE_ROW_CLASSES[role]} {{ background-color: {color} !important; }}"
        for role, color in ROLE_ROW_COLORS.items()
    ]
    + [
        f".ag-row.{ROW_CLASS}.ag-row-selected::before {{ "
        f"background-color: {SELECTED_ROW_COLOR} !important; background-image: none !important; }}"
    ]
)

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
        """The embedded run table."""
        return self._table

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
            self._table = (
                RunTable(columns=COLUMNS, key_column=FIRST_RUN_COLUMN, rows=[])
                .classes("w-full")
                .style(f"height: {self._table_height}")
            )
            self._configure_grid()
            with ui.row().classes("items-center") as self._buttons_row:
                self._role_buttons = {
                    role: ui.button(label, on_click=functools.partial(self._on_assign, role))
                    for role, label in ROLE_BUTTON_LABELS.items()
                }
                self._remove_button = ui.button(REMOVE_BUTTON_LABEL, on_click=self._on_remove)
            self._status = ui.label("").classes("text-xs text-gray-500")
        self._set_status("")
        self._set_selection_buttons_enabled(False)
        self._table.on_selection_change(self._on_selection_change)
        # NiceGUI rebuilds the grid when it is first shown, when the page is
        # reloaded, and on any aggrid update(); a rebuild drops the selection
        # without a selectionChanged event, so the buttons are reset on
        # gridReady too.
        self._table.on("gridReady", self._on_table_rebuilt)

    def _configure_grid(self) -> None:
        """Set the column widths and the role row colors on the grid options.

        :meth:`_refresh` replaces only ``rowData``, so these options stay in
        place across every refresh.
        """
        ui.add_css(ROLE_CSS)
        options = self._table.options
        # NiceGUI fits the columns to the grid width in equal shares unless a
        # column uses flex, and that strategy overrides flex; drop it so the
        # flex weights apply.
        options.pop("autoSizeStrategy", None)
        for column in options["columnDefs"]:
            column["flex"] = COLUMN_FLEX.get(column["field"], 1)
            if column["field"] == NAME_COLUMN:
                column["tooltipField"] = NAME_COLUMN
        options["rowClass"] = ROW_CLASS
        # Identifying rows by run number lets AG Grid update the changed rows
        # in place when the row data is replaced, keeping the scroll position.
        options[":getRowId"] = f"(params) => String(params.data[{json.dumps(FIRST_RUN_COLUMN)}])"
        options["rowClassRules"] = build_row_class_rules()
        self._table.update()

    # -- state --------------------------------------------------------------

    def _refresh(self) -> None:
        """Show the model's rows in the grid without rebuilding it.

        ``RunTable.set_rows`` goes through NiceGUI's aggrid ``update()``, which
        destroys and recreates the grid, discarding the column widths, column
        order and scroll position the user set. Instead, the rows are replaced
        in the live grid through the AG Grid API; with ``getRowId``, AG Grid
        updates only the rows that changed. ``options["rowData"]`` is
        kept in step so a client connecting later (a page reload) builds the
        grid with the current rows; the options are observed, so the change is
        made with updates suspended, or it would trigger ``update()`` itself.

        An in-place update keeps the selection, so it is cleared explicitly:
        after any button, no run is selected and the buttons are disabled.
        """
        rows = self._cast.group_rows()
        with self._table.props.suspend_updates():
            self._table.options["rowData"] = rows
        self._table.run_grid_method("setGridOption", "rowData", rows)
        self._table.run_grid_method("deselectAll")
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
        rows = await self._table.get_selected_rows()
        self._set_selection_buttons_enabled(bool(rows))

    def _on_table_rebuilt(self, _event: Any = None) -> None:
        """Disable the buttons whenever the grid is rebuilt."""
        self._set_selection_buttons_enabled(False)

    async def _on_assign(self, role: MeasurementType, _event: Any = None) -> None:
        """Give ``role`` to the selected groups."""
        if self._selection_action_lock.locked():
            return
        async with self._selection_action_lock:
            rows = await self._table.get_selected_rows()
            if not rows:
                # Reaching here means the enabled state was stale, so correct it.
                self._set_selection_buttons_enabled(False)
                return
            assigned = self._cast.assign((row[FIRST_RUN_COLUMN] for row in rows), role)
            self._refresh()
            self._set_status(ASSIGNED_MESSAGE.format(n=len(assigned), role=ROLE_LABELS[role]))
            self._notify()

    async def _on_remove(self, _event: Any = None) -> None:
        """Remove the selected groups, with all their runs, and redraw the table."""
        if self._selection_action_lock.locked():
            return
        async with self._selection_action_lock:
            rows = await self._table.get_selected_rows()
            if not rows:
                # Reaching here means the enabled state was stale, so correct it.
                self._set_selection_buttons_enabled(False)
                return
            removed = self._cast.remove(row[FIRST_RUN_COLUMN] for row in rows)
            self._refresh()
            self._set_status(REMOVED_MESSAGE.format(n=len(removed)))
            self._notify()
