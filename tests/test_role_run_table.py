"""Tests for the RoleRunTable widget.

The column definitions come from a pure function, tested without a ``user`` fixture. The widget is tested with NiceGUI's
in-process ``user`` simulation on the ``/role-runs`` page, which mounts a bare ``RoleRunTable``.
"""

import pytest
from nicegui.testing import User
from pyoncatng.widgets.runtable import TIMESTAMP_MIN_WIDTH
from pyoncatng.widgets.sorting import NUMBER_COMPARATOR, TEXT_COMPARATOR, TIMESTAMP_COMPARATOR, TIMESTAMP_FORMATTER

from usansemble.widgets.role_run_table import (
    DEFAULT_WIDTH,
    GROUP_COLUMNS,
    RUN_WIDTHS,
    RoleRunTable,
    build_run_column_defs,
)

COLUMNS = ["ID", "FirstRun", "Title", "Start Time", "Total Counts"]


def _columns(columns=COLUMNS) -> dict[str, dict]:
    return {column["field"]: column for column in build_run_column_defs(columns, "ID", GROUP_COLUMNS)}


def test_excluded_is_the_second_column() -> None:
    defs = build_run_column_defs(COLUMNS, "ID", GROUP_COLUMNS)
    assert [column["field"] for column in defs] == ["ID", "Excluded", "FirstRun", "Title", "Start Time", "Total Counts"]


def test_the_key_column_comes_first_wherever_it_is_given() -> None:
    defs = build_run_column_defs(["Title", "ID"], "ID", [])
    assert [column["field"] for column in defs] == ["ID", "Excluded", "Title"]


def test_excluded_must_not_be_given() -> None:
    with pytest.raises(ValueError, match="Excluded"):
        build_run_column_defs(["ID", "Excluded"], "ID", GROUP_COLUMNS)


def test_excluded_shows_a_checkbox_that_is_read_only_for_now() -> None:
    excluded = _columns()["Excluded"]
    assert excluded["cellRenderer"] == "agCheckboxCellRenderer"
    assert excluded["cellEditor"] == "agCheckboxCellEditor"
    assert not excluded.get("editable")
    assert ":comparator" not in excluded


def test_every_column_has_a_fixed_width_and_none_flexes() -> None:
    columns = _columns(COLUMNS + ["Other"])
    assert {field: column["width"] for field, column in columns.items()} == {
        **RUN_WIDTHS,
        "Total Counts": DEFAULT_WIDTH,
        "Other": DEFAULT_WIDTH,
    }
    assert not any("flex" in column or "maxWidth" in column for column in columns.values())


def test_start_time_is_shown_in_local_time_and_wide_enough() -> None:
    start = _columns()["Start Time"]
    assert start[":valueFormatter"] == TIMESTAMP_FORMATTER
    assert start[":comparator"] == TIMESTAMP_COMPARATOR
    assert start["width"] >= TIMESTAMP_MIN_WIDTH
    assert start["minWidth"] == TIMESTAMP_MIN_WIDTH


def test_numbers_sort_as_numbers_and_other_columns_as_text() -> None:
    comparators = {field: column.get(":comparator") for field, column in _columns().items()}
    assert comparators == {
        "ID": NUMBER_COMPARATOR,
        "Excluded": None,
        "FirstRun": NUMBER_COMPARATOR,
        "Title": TEXT_COMPARATOR,
        "Start Time": TIMESTAMP_COMPARATOR,
        "Total Counts": NUMBER_COMPARATOR,
    }


def test_the_group_columns_start_hidden() -> None:
    hidden = {field for field, column in _columns().items() if column.get("hide")}
    assert hidden == {"FirstRun", "Title"}
    assert not any(column.get("hide") for column in build_run_column_defs(COLUMNS, "ID", []))


def test_column_ids_are_the_field_names() -> None:
    assert not any("colId" in column for column in _columns().values())


def _widget(user: User) -> RoleRunTable:
    return next(iter(user.find(RoleRunTable).elements))


async def test_the_run_table_renders_without_rows_and_without_selection(user: User) -> None:
    await user.open("/role-runs")
    options = _widget(user).grid.options

    assert options["rowData"] == []
    assert "rowSelection" not in options
    assert "autoSizeStrategy" not in options
    assert options["rowClassRules"].keys() == {
        ":usansemble-role-sample",
        ":usansemble-role-background",
        ":usansemble-role-empty-cell",
        ":usansemble-excluded",
    }
    assert options[":getRowId"] == '(params) => String(params.data["ID"])'


async def test_set_runs_replaces_the_rows_without_rebuilding_the_grid(user: User, monkeypatch) -> None:
    await user.open("/role-runs")
    widget = _widget(user)
    updates: list = []
    grid_calls: list = []
    monkeypatch.setattr(widget.grid, "update", lambda: updates.append(True))
    monkeypatch.setattr(widget.grid, "run_grid_method", lambda name, *args: grid_calls.append((name, *args)))
    rows = [{"ID": 2, "Excluded": False, "_role": "sample"}, {"ID": 1, "Excluded": True, "_role": "sample"}]

    widget.set_runs(rows)

    assert updates == []
    assert grid_calls == [("setGridOption", "rowData", rows)]
    assert widget.grid.options["rowData"] == rows


async def test_show_group_columns_toggles_the_live_grid_and_the_options(user: User, monkeypatch) -> None:
    await user.open("/role-runs")
    widget = _widget(user)
    updates: list = []
    grid_calls: list = []
    monkeypatch.setattr(widget.grid, "update", lambda: updates.append(True))
    monkeypatch.setattr(widget.grid, "run_grid_method", lambda name, *args: grid_calls.append((name, *args)))

    def hidden() -> set:
        return {column["field"] for column in widget.grid.options["columnDefs"] if column.get("hide")}

    assert hidden() == {"FirstRun", "Title"}
    widget.show_group_columns(True)
    assert hidden() == set()
    widget.show_group_columns(False)
    assert hidden() == {"FirstRun", "Title"}

    assert grid_calls == [
        ("setColumnsVisible", ["FirstRun", "Title"], True),
        ("setColumnsVisible", ["FirstRun", "Title"], False),
    ]
    assert updates == []


async def test_show_group_columns_sends_nothing_when_the_visibility_does_not_change(user: User, monkeypatch) -> None:
    await user.open("/role-runs")
    widget = _widget(user)
    grid_calls: list = []
    monkeypatch.setattr(widget.grid, "run_grid_method", lambda name, *args: grid_calls.append((name, *args)))

    widget.show_group_columns(False)
    widget.show_group_columns(True)
    widget.show_group_columns(True)

    assert grid_calls == [("setColumnsVisible", ["FirstRun", "Title"], True)]
