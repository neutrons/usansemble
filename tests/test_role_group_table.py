"""Tests for the column definitions of the group grid of the role table.

The definitions are built by a pure function, so these tests need no ``user`` fixture.
"""

import pytest
from pyoncatng.widgets.sorting import NUMBER_COMPARATOR, TEXT_COMPARATOR

from usansemble.widgets.role_group_table import (
    FIXED_WIDTHS,
    FLEX_COLUMN,
    GROUP_COLUMNS,
    NAME_HEADER_TOOLTIP,
    build_group_column_defs,
)
from usansemble.widgets.role_styles import EDITABLE_CELL_CLASS


def _columns() -> dict[str, dict]:
    return {column["field"]: column for column in build_group_column_defs()}


def test_columns_follow_the_group_order() -> None:
    assert [column["field"] for column in build_group_column_defs()] == [
        "FirstRun",
        "Title",
        "Name",
        "Role",
        "Thickness",
        "Transmission",
    ]
    assert list(GROUP_COLUMNS) == [column["field"] for column in build_group_column_defs()]


def test_the_thickness_header_shows_its_unit_and_its_field_is_unchanged() -> None:
    thickness = _columns()["Thickness"]
    assert thickness["headerName"] == "Thickness (cm)"
    assert thickness["field"] == "Thickness"
    assert {name: column["headerName"] for name, column in _columns().items() if name != "Thickness"} == {
        name: name for name in GROUP_COLUMNS if name != "Thickness"
    }


def test_the_groups_open_sorted_by_decreasing_first_run() -> None:
    first = build_group_column_defs()[0]
    assert first["field"] == "FirstRun"
    assert first["sort"] == "desc"
    assert first["lockPosition"] == "left"


@pytest.mark.parametrize("field", ["Title", "Name"])
def test_title_and_name_flex_between_a_minimum_and_a_maximum_width(field: str) -> None:
    column = _columns()[field]
    assert {key: column[key] for key in FLEX_COLUMN} == FLEX_COLUMN
    assert column["minWidth"] < column["maxWidth"]
    assert "width" not in column


@pytest.mark.parametrize("field", list(FIXED_WIDTHS))
def test_the_other_columns_have_a_fixed_width(field: str) -> None:
    column = _columns()[field]
    assert column["width"] == FIXED_WIDTHS[field]
    assert "flex" not in column
    assert "maxWidth" not in column


def test_numbers_sort_as_numbers_and_text_as_text() -> None:
    comparators = {field: column[":comparator"] for field, column in _columns().items()}
    assert comparators == {
        "FirstRun": NUMBER_COMPARATOR,
        "Title": TEXT_COMPARATOR,
        "Name": TEXT_COMPARATOR,
        "Role": TEXT_COMPARATOR,
        "Thickness": NUMBER_COMPARATOR,
        "Transmission": NUMBER_COMPARATOR,
    }


def test_name_is_editable_and_explains_how_a_name_is_taken() -> None:
    name = _columns()["Name"]
    assert name["editable"] is True
    assert name["headerTooltip"] == NAME_HEADER_TOOLTIP
    assert name["tooltipField"] == "Name"
    assert name["cellClass"] == EDITABLE_CELL_CLASS
    for rule in ("starts as the title", "empty name returns to the title", "spaces around", "another group"):
        assert rule in NAME_HEADER_TOOLTIP


@pytest.mark.parametrize("field", ["Thickness", "Transmission"])
def test_the_numeric_cells_are_editable_unless_the_group_is_an_empty_cell(field: str) -> None:
    column = _columns()[field]
    assert "editable" not in column
    assert column[":editable"] == '(params) => params.data?._role !== "empty_cell"'
    assert column["cellEditor"] == "agNumberCellEditor"
    # Only the cells that can be edited carry the mark of an editable cell.
    assert column["cellClassRules"] == {f":{EDITABLE_CELL_CLASS}": column[":editable"]}


@pytest.mark.parametrize("field", ["Thickness", "Transmission"])
def test_the_number_editors_have_no_bounds_so_that_the_model_reports_every_refusal(field: str) -> None:
    # An editor with bounds discards an out-of-range value without an event, and no message would explain it.
    assert "cellEditorParams" not in _columns()[field]


def test_the_other_columns_are_not_editable() -> None:
    columns = _columns()
    for field in ("FirstRun", "Title", "Role"):
        assert not columns[field].get("editable")
        assert ":editable" not in columns[field]
        assert "cellClass" not in columns[field]
