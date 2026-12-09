"""Tests for the styles that the grids of the role table share.

The styles are built by pure functions, so these tests need no ``user`` fixture.
"""

from usansemble.enums import MeasurementType
from usansemble.widgets.role_styles import (
    CELL_CONTAINERS,
    EDITABLE_CELL_CLASS,
    EXCLUDED_ROW_CLASS,
    EXCLUDED_TEXT_COLOR,
    ROLE_CSS,
    ROLE_ROW_CLASSES,
    ROLE_ROW_COLORS,
    ROW_CLASS,
    SELECTED_ROW_OUTLINE,
    build_excluded_row_class_rule,
    build_row_class_rules,
)


def test_role_css_colors_each_role() -> None:
    assert ROLE_ROW_COLORS == {
        MeasurementType.SAMPLE: "#ffffff",
        MeasurementType.BACKGROUND: "#fff8e1",
        MeasurementType.EMPTY_CELL: "#e8f5e9",
    }
    for role, css_class in ROLE_ROW_CLASSES.items():
        # !important wins over the theme's row background, including odd-row shading.
        assert (
            f".ag-row.{ROW_CLASS}.{css_class} {{ background-color: {ROLE_ROW_COLORS[role]} !important; }}" in ROLE_CSS
        )


def test_role_css_marks_a_selected_row_with_a_frame_and_no_fill() -> None:
    # AG Grid fills the cell containers of a selected row; the fill would mix with the role color, so it is removed
    # there and the row gets a frame. Both rules are scoped to this table.
    lines = [line for line in ROLE_CSS.splitlines() if "ag-row-selected" in line]
    fill = next(line for line in lines if "::before" in line)
    for container in CELL_CONTAINERS:
        assert f".ag-row.{ROW_CLASS}.ag-row-selected .{container}::before" in fill
    assert fill.endswith("{ background: none !important; }")
    assert f".ag-row.{ROW_CLASS}.ag-row-selected {{ box-shadow: {SELECTED_ROW_OUTLINE}; }}" in lines


def test_one_rule_per_role_tests_the_hidden_role_value() -> None:
    # The ":" prefix makes NiceGUI compile each rule into a JS function; each rule
    # tests the hidden raw value, not the display label.
    assert build_row_class_rules() == {
        ":usansemble-role-sample": '(params) => params.data?._role === "sample"',
        ":usansemble-role-background": '(params) => params.data?._role === "background"',
        ":usansemble-role-empty-cell": '(params) => params.data?._role === "empty_cell"',
    }
    assert set(ROLE_ROW_CLASSES) == set(MeasurementType)


def test_the_excluded_rule_tests_the_excluded_flag() -> None:
    assert build_excluded_row_class_rule() == {
        f":{EXCLUDED_ROW_CLASS}": "(params) => params.data?.Excluded === true",
    }
    assert EXCLUDED_ROW_CLASS not in ROLE_ROW_CLASSES.values()


def test_excluded_rows_only_mute_the_text_outside_the_excluded_column() -> None:
    rule = next(line for line in ROLE_CSS.splitlines() if EXCLUDED_ROW_CLASS in line)
    assert rule.startswith(f'.ag-row.{ROW_CLASS}.{EXCLUDED_ROW_CLASS} .ag-cell:not([col-id="Excluded"])')
    assert f"color: {EXCLUDED_TEXT_COLOR};" in rule
    # The role keeps the background, and there is no strike-through.
    assert "background" not in rule
    assert "line-through" not in rule


def test_editable_cells_are_marked() -> None:
    rule = next(line for line in ROLE_CSS.splitlines() if EDITABLE_CELL_CLASS in line)
    assert rule.startswith(f".ag-row.{ROW_CLASS} .ag-cell.{EDITABLE_CELL_CLASS} {{")
    assert "box-shadow" in rule
