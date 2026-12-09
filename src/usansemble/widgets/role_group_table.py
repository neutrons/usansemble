"""The grid of the groups of the role table, one row per group.

``RoleGroupTable`` wraps a pyoncatng :class:`~pyoncatng.widgets.runtable.RunTable` with the columns of a group:
FirstRun, Title, Name, Role, Thickness (cm) and Transmission. ``FirstRun`` identifies the group, and the grid opens
sorted by it in descending order. ``Title`` and ``Name`` are flexible between a minimum and a maximum width, so they
take the free width of the panel, and the other columns have fixed widths, so they keep their size when the panel
is resized. A column definition built by ``RunTable`` without rows would sort every column as text, so the
comparators are set here.

The grid is a view of the model: :meth:`RoleGroupTable.set_rows` replaces only its rows, through the AG Grid API, so
column widths, column order and the scroll position that the user set are kept.
"""

import json
from collections.abc import Callable, Sequence
from typing import Any

from nicegui import ui
from pyoncatng.widgets.runtable import Row, RunTable
from pyoncatng.widgets.sorting import NUMBER_COMPARATOR, TEXT_COMPARATOR

from usansemble.enums import MeasurementType
from usansemble.role_cast import (
    FIRST_RUN_COLUMN,
    NAME_COLUMN,
    ROLE_COLUMN,
    ROLE_VALUE_KEY,
    THICKNESS_COLUMN,
    TITLE_COLUMN,
    TRANSMISSION_COLUMN,
)
from usansemble.widgets.grid_rows import set_rows_in_place
from usansemble.widgets.role_styles import EDITABLE_CELL_CLASS, ROLE_CSS, ROW_CLASS, build_row_class_rules

GROUP_COLUMNS = (FIRST_RUN_COLUMN, TITLE_COLUMN, NAME_COLUMN, ROLE_COLUMN, THICKNESS_COLUMN, TRANSMISSION_COLUMN)

# The header of a column when it differs from its field: the thickness is in centimeters.
HEADER_NAMES = {THICKNESS_COLUMN: "Thickness (cm)"}

# Fixed widths, in pixels, of the columns that keep their size.
FIXED_WIDTHS = {FIRST_RUN_COLUMN: 110, ROLE_COLUMN: 130, THICKNESS_COLUMN: 140, TRANSMISSION_COLUMN: 140}

# The flexible columns, which share the free width between a minimum and a maximum width, in pixels.
FLEX_COLUMN = {"flex": 1, "minWidth": 160, "maxWidth": 420}
FLEX_COLUMNS = (TITLE_COLUMN, NAME_COLUMN)

# The tooltip of the header of the Name column, which states how a name is taken.
NAME_HEADER_TOOLTIP = (
    "The name starts as the title. An empty name returns to the title, and the spaces around a name are removed. "
    "A name that another group has is allowed, and is flagged."
)

# An empty cell has no thickness and always has a transmission of 1, so those two cells are not editable for it.
# The test of the hidden role value is the one that colors the rows.
NOT_EMPTY_CELL = f"(params) => params.data?.{ROLE_VALUE_KEY} !== {json.dumps(MeasurementType.EMPTY_CELL.value)}"

# The numeric cells use the number editor without bounds. An editor that has bounds discards an out-of-range value
# without an event, so the model would never report why; without them every typed number reaches the model, which
# is the authority for the range and restores the cell with a message.
NUMBER_EDITOR_COLUMNS = (THICKNESS_COLUMN, TRANSMISSION_COLUMN)

COMPARATORS = {
    FIRST_RUN_COLUMN: NUMBER_COMPARATOR,
    TITLE_COLUMN: TEXT_COMPARATOR,
    NAME_COLUMN: TEXT_COMPARATOR,
    ROLE_COLUMN: TEXT_COMPARATOR,
    THICKNESS_COLUMN: NUMBER_COMPARATOR,
    TRANSMISSION_COLUMN: NUMBER_COMPARATOR,
}


def build_group_column_defs() -> list[dict[str, Any]]:
    """Build the AG Grid ``columnDefs`` of the group grid.

    The key column ``FirstRun`` comes first, locked to the left and sorted by decreasing value, as
    ``RunTable.build_column_defs`` makes it. Every other column keeps the order of :data:`GROUP_COLUMNS`.
    """
    defs = RunTable.build_column_defs(GROUP_COLUMNS, FIRST_RUN_COLUMN)
    for column in defs:
        field = column["field"]
        column["headerName"] = HEADER_NAMES.get(field, field)
        column[":comparator"] = COMPARATORS[field]
        if field in FLEX_COLUMNS:
            column.update(FLEX_COLUMN)
        else:
            column["width"] = FIXED_WIDTHS[field]
        if field == NAME_COLUMN:
            column.update(
                editable=True,
                tooltipField=NAME_COLUMN,
                headerTooltip=NAME_HEADER_TOOLTIP,
                cellClass=EDITABLE_CELL_CLASS,
            )
        elif field in NUMBER_EDITOR_COLUMNS:
            column.update(
                {
                    ":editable": NOT_EMPTY_CELL,
                    "cellEditor": "agNumberCellEditor",
                    "cellClassRules": {f":{EDITABLE_CELL_CLASS}": NOT_EMPTY_CELL},
                }
            )
    return defs


class RoleGroupTable(ui.column):
    """The grid of the groups of the role table.

    Params
    ------
    table_height : str, optional
        CSS height applied to the grid (AG Grid needs a concrete height). Defaults to ``"400px"``.
    """

    def __init__(self, *, table_height: str = "400px") -> None:
        super().__init__()
        self.classes("w-full").style(f"height: {table_height}")
        with self:
            self._table = (
                RunTable(columns=GROUP_COLUMNS, key_column=FIRST_RUN_COLUMN, rows=[])
                .classes("w-full")
                .style("height: 100%")
            )
        self._configure_grid()

    def _configure_grid(self) -> None:
        """Set the columns and the role row colors on the grid options.

        :meth:`set_rows` replaces only ``rowData``, so these options stay in place across every refresh.
        """
        ui.add_css(ROLE_CSS)
        options = self._table.options
        # NiceGUI fits the columns to the grid width in equal shares unless a column uses flex or a width, and
        # that strategy overrides both; drop it so the widths apply.
        options.pop("autoSizeStrategy", None)
        options["columnDefs"] = build_group_column_defs()
        options["rowClass"] = ROW_CLASS
        # Identifying rows by group key lets AG Grid update the changed rows in place when the row data is
        # replaced, keeping the scroll position.
        options[":getRowId"] = f"(params) => String(params.data[{json.dumps(FIRST_RUN_COLUMN)}])"
        options["rowClassRules"] = build_row_class_rules()
        # An edit ends, and is sent, when the cell loses focus as well as on Enter.
        options["stopEditingWhenCellsLoseFocus"] = True
        self._table.update()

    # -- public surface -----------------------------------------------------

    @property
    def grid(self) -> RunTable:
        """The embedded grid."""
        return self._table

    def set_rows(self, rows: Sequence[Row]) -> None:
        """Show ``rows`` in the grid without rebuilding it, so the user's widths and scroll position are kept."""
        set_rows_in_place(self._table, rows)

    def deselect_all(self) -> None:
        """Deselect every row of the grid, without waiting for the browser."""
        self._table.run_grid_method("deselectAll")

    async def selected_keys(self) -> list[Any]:
        """The ``FirstRun`` key of each selected row."""
        return [row[FIRST_RUN_COLUMN] for row in await self._table.get_selected_rows()]

    def on_selection_change(self, callback: Callable[..., Any]) -> None:
        """Register ``callback`` to run whenever the row selection changes."""
        self._table.on_selection_change(callback)

    def on_rebuilt(self, callback: Callable[..., Any]) -> None:
        """Register ``callback`` to run whenever the browser builds the grid.

        NiceGUI rebuilds the grid when it is first shown, when the page is reloaded, and on any aggrid
        ``update()``; a rebuild drops the selection without a ``selectionChanged`` event.
        """
        self._table.on("gridReady", callback)

    def on_cell_edit(self, callback: Callable[[Any, str, Any], None]) -> None:
        """Register ``callback`` to run after the user edits a cell.

        The callback receives the ``FirstRun`` key of the row, the field of the column and the new value. It is also
        called for a change that :meth:`set_cell` makes, with the value that the model already has.
        """

        def handler(event: Any) -> None:
            callback(event.args["data"][FIRST_RUN_COLUMN], event.args["colId"], event.args["newValue"])

        self._table.on("cellValueChanged", handler)

    def set_cell(self, key: Any, field: str, value: Any) -> None:
        """Put ``value`` in one cell of the live grid, and in the rows of the options, without touching the rest."""
        self._table.run_row_method(str(key), "setDataValue", field, value)
        self.store_cell(key, field, value)

    def store_cell(self, key: Any, field: str, value: Any) -> None:
        """Put ``value`` in one cell of the rows of the options only.

        It keeps the rows that a client connecting later builds its grid from in step with a cell that the user
        edited in the live grid, which already shows the value.
        """
        with self._table.props.suspend_updates():
            for row in self._table.options["rowData"]:
                if row[FIRST_RUN_COLUMN] == key:
                    row[field] = value
