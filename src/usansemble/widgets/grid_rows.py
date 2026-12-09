"""Replace the rows of a ``RunTable`` in the live grid, shared by the grids of the role table."""

from collections.abc import Sequence

from pyoncatng.widgets.runtable import Row, RunTable


def set_rows_in_place(table: RunTable, rows: Sequence[Row]) -> None:
    """Show ``rows`` in ``table`` without rebuilding the grid.

    ``RunTable.set_rows`` goes through NiceGUI's aggrid ``update()``, which destroys and recreates the grid,
    discarding the column widths, column order and scroll position the user set. Instead, the rows are replaced
    in the live grid through the AG Grid API; with ``getRowId``, AG Grid updates only the rows that changed.
    ``options["rowData"]`` is kept in step so a client connecting later (a page reload) builds the grid with the
    current rows; the options are observed, so the change is made with updates suspended, or it would trigger
    ``update()`` itself.
    """
    rows = list(rows)
    with table.props.suspend_updates():
        table.options["rowData"] = rows
    table.run_grid_method("setGridOption", "rowData", rows)
