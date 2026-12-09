"""The grid of the runs of the selected groups of the role table.

``RoleRunTable`` wraps a pyoncatng :class:`~pyoncatng.widgets.runtable.RunTable` that lists the runs it is given.
The ``Excluded`` column is inserted second, after the run ID, and shows a checkbox. Every column has a fixed width, so
showing or hiding the columns that tell the groups apart does not change the size or the position of the others.
``Start Time`` is shown in the local time of the browser. A row has the color of the role of its group, and the rows of
excluded runs have muted text. The rows of the grid are not selectable.

The grid is a view of the model: :meth:`RoleRunTable.set_runs` replaces only its rows, through the AG Grid API, so
the widths that the user dragged and the scroll position are kept.
"""

import json
from collections.abc import Callable, Sequence
from typing import Any

from nicegui import ui
from pyoncatng.widgets.runtable import TIMESTAMP_MIN_WIDTH, Row, RunTable
from pyoncatng.widgets.sorting import NUMBER_COMPARATOR, TIMESTAMP_COMPARATOR, TIMESTAMP_FORMATTER

from usansemble.role_cast import EXCLUDED_COLUMN, FIRST_RUN_COLUMN, ID_COLUMN, TITLE_COLUMN
from usansemble.widgets.grid_rows import set_rows_in_place
from usansemble.widgets.role_styles import ROLE_CSS, ROW_CLASS, build_excluded_row_class_rule, build_row_class_rules

START_TIME_COLUMN = "Start Time"

# The columns that tell the groups apart: shown only when the runs of several groups are shown.
GROUP_IDENTIFYING_COLUMNS = (FIRST_RUN_COLUMN, TITLE_COLUMN)

# Fixed widths, in pixels, by column. A column that is not listed gets ``DEFAULT_WIDTH``. ``Start Time`` must be
# at least ``TIMESTAMP_MIN_WIDTH`` wide, the minimum that ``RunTable`` gives a column of timestamps.
DEFAULT_WIDTH = 140
RUN_WIDTHS = {ID_COLUMN: 100, EXCLUDED_COLUMN: 100, FIRST_RUN_COLUMN: 110, TITLE_COLUMN: 220, START_TIME_COLUMN: 190}

# The columns that sort as numbers. ``Start Time`` sorts by instant.
NUMBER_COLUMNS = (ID_COLUMN, FIRST_RUN_COLUMN, "Total Counts")


def build_run_column_defs(
    columns: Sequence[str], key_column: str, identifying_columns: Sequence[str]
) -> list[dict[str, Any]]:
    """Build the AG Grid ``columnDefs`` of the run grid.

    The key column comes first, then ``Excluded``, then the other columns in the order given. The columns of
    ``identifying_columns`` start hidden.

    Raises
    ------
    ValueError
        If ``columns`` holds ``Excluded``, which the widget inserts itself.
    """
    if EXCLUDED_COLUMN in columns:
        raise ValueError(f"The {EXCLUDED_COLUMN!r} column is added by the widget; it must not be in the columns.")
    ordered = [key_column, EXCLUDED_COLUMN, *(column for column in columns if column != key_column)]
    defs = RunTable.build_column_defs(ordered, key_column)
    for column in defs:
        field = column["field"]
        column["width"] = RUN_WIDTHS.get(field, DEFAULT_WIDTH)
        if field in NUMBER_COLUMNS:
            column[":comparator"] = NUMBER_COMPARATOR
        elif field == START_TIME_COLUMN:
            column[":comparator"] = TIMESTAMP_COMPARATOR
            column[":valueFormatter"] = TIMESTAMP_FORMATTER
            column["minWidth"] = TIMESTAMP_MIN_WIDTH
        elif field == EXCLUDED_COLUMN:
            del column[":comparator"]
            column["cellRenderer"] = "agCheckboxCellRenderer"
            column["cellEditor"] = "agCheckboxCellEditor"
            # RunTable makes every column read-only; the checkbox is the one cell that the user can change.
            column["editable"] = True
        if field in identifying_columns:
            column["hide"] = True
    return defs


class RoleRunTable(ui.column):
    """The grid of the runs of the selected groups.

    Params
    ------
    columns : Sequence[str]
        The columns to show, in order, including the key column. ``Excluded`` is added by the widget.
    key_column : str, optional
        The column that holds the run ID. Defaults to ``"ID"``.
    identifying_columns : Sequence[str], optional
        The columns that tell the groups apart, which start hidden. Defaults to ``FirstRun`` and ``Title``.
    table_height : str, optional
        CSS height applied to the grid (AG Grid needs a concrete height). Defaults to ``"400px"``.
    """

    def __init__(
        self,
        columns: Sequence[str],
        *,
        key_column: str = ID_COLUMN,
        identifying_columns: Sequence[str] = GROUP_IDENTIFYING_COLUMNS,
        table_height: str = "400px",
    ) -> None:
        defs = build_run_column_defs(columns, key_column, identifying_columns)
        super().__init__()
        self.classes("w-full").style(f"height: {table_height}")
        self._key_column = key_column
        self._identifying_columns = tuple(identifying_columns)
        self._group_columns_visible = False
        with self:
            self._table = (
                RunTable(columns=[column["field"] for column in defs], key_column=key_column, rows=[])
                .classes("w-full")
                .style("height: 100%")
            )
        self._configure_grid(defs)

    def _configure_grid(self, defs: list[dict[str, Any]]) -> None:
        """Set the columns, the row colors and the row identity on the grid options.

        :meth:`set_runs` replaces only ``rowData``, so these options stay in place across every refresh.
        """
        ui.add_css(ROLE_CSS)
        options = self._table.options
        # NiceGUI fits the columns to the grid width in equal shares, which overrides the fixed widths.
        options.pop("autoSizeStrategy", None)
        # Nothing acts on selected runs, so a click on a row, or on a checkbox, must not select it.
        options.pop("rowSelection", None)
        options["columnDefs"] = defs
        options["rowClass"] = ROW_CLASS
        options["rowClassRules"] = {**build_row_class_rules(), **build_excluded_row_class_rule()}
        options[":getRowId"] = f"(params) => String(params.data[{json.dumps(self._key_column)}])"
        self._table.update()

    # -- public surface -----------------------------------------------------

    @property
    def grid(self) -> RunTable:
        """The embedded grid."""
        return self._table

    def set_runs(self, rows: Sequence[Row]) -> None:
        """Show ``rows`` in the grid without rebuilding it, so the user's widths and scroll position are kept."""
        set_rows_in_place(self._table, rows)

    def show_group_columns(self, visible: bool) -> None:
        """Show or hide the columns that tell the groups apart, without rebuilding the grid.

        The ``hide`` flags of the column definitions are kept in step, so a client connecting later (a page
        reload) builds the grid in the same state. Nothing is sent when the visibility does not change.
        """
        if visible == self._group_columns_visible:
            return
        self._group_columns_visible = visible
        with self._table.props.suspend_updates():
            for column in self._table.options["columnDefs"]:
                if column["field"] in self._identifying_columns:
                    column["hide"] = not visible
        self._table.run_grid_method("setColumnsVisible", list(self._identifying_columns), visible)

    def on_exclusion_change(self, callback: Callable[[int, bool], None]) -> None:
        """Register ``callback`` to run after the user ticks or unticks an ``Excluded`` checkbox.

        The callback receives the run number and the new value of the checkbox.
        """

        def handler(event: Any) -> None:
            if event.args["colId"] == EXCLUDED_COLUMN:
                callback(int(event.args["data"][self._key_column]), bool(event.args["newValue"]))

        self._table.on("cellValueChanged", handler)

    def update_run(self, row: Row) -> None:
        """Replace one row of the live grid, and of the rows of the options, with ``row``.

        The grid evaluates the row class rules again for the row, so a change of ``Excluded`` shows in its style.
        """
        self._table.run_grid_method("applyTransaction", {"update": [row]})
        with self._table.props.suspend_updates():
            rows = self._table.options["rowData"]
            for index, shown in enumerate(rows):
                if shown[self._key_column] == row[self._key_column]:
                    rows[index] = row
