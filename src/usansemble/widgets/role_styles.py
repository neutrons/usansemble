"""The colors and CSS classes that the group grid and the run grid of the role table share.

Both grids color a row by the role of its group, with the same colors and rules. AG Grid's ``rowClassRules`` give a
row one CSS class per role, testing the hidden ``_role`` value rather than the display label, and :data:`ROLE_CSS`
colors those classes. A run that the user excluded gets a second class that only mutes its text, so the role color
stays visible. The cells that the user can edit get a class that marks them.
"""

import json

from usansemble.enums import MeasurementType
from usansemble.role_cast import EXCLUDED_COLUMN, ROLE_VALUE_KEY

# CSS classes: one on every row of the role table, so the styles below cannot reach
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
# AG Grid draws the selection as a translucent fill, a ``::before`` pseudo-element of each
# cell container of the row. A fill mixes with the role color and hides which role the row
# has, so the fill is removed and the selection is marked by a blue frame inside the row.
SELECTED_ROW_OUTLINE = "inset 0 0 0 2px #1976d2"
CELL_CONTAINERS = ("ag-grid-pinned-left-cells", "ag-grid-scrolling-cells", "ag-grid-pinned-right-cells")

# The class of a row whose run is excluded, and the muted gray of its text.
EXCLUDED_ROW_CLASS = "usansemble-excluded"
EXCLUDED_TEXT_COLOR = "#9e9e9e"

# The class of a cell that the user can edit, and the underline that marks it.
EDITABLE_CELL_CLASS = "usansemble-editable-cell"
EDITABLE_CELL_MARK = "inset 0 -2px 0 rgba(25, 118, 210, 0.35)"


def build_row_class_rules() -> dict[str, str]:
    """Build the AG Grid ``rowClassRules`` giving each row its role class.

    NiceGUI turns an options key prefixed with ":" into a real JS function,
    here the rule deciding whether a row gets the class named by the key.
    """
    return {
        f":{css_class}": f"(params) => params.data?.{ROLE_VALUE_KEY} === {json.dumps(role.value)}"
        for role, css_class in ROLE_ROW_CLASSES.items()
    }


def build_excluded_row_class_rule() -> dict[str, str]:
    """Build the AG Grid ``rowClassRules`` entry giving the row of an excluded run its class."""
    return {f":{EXCLUDED_ROW_CLASS}": f"(params) => params.data?.{EXCLUDED_COLUMN} === true"}


# Sample rows are set to white explicitly, rather than left to the theme, which
# may shade alternate rows; ``!important`` makes the role colors win over the
# theme's row background. An excluded row only changes the color of its text, and not in the
# ``Excluded`` column, so the checkbox keeps its contrast.
ROLE_CSS = "\n".join(
    [
        f".ag-row.{ROW_CLASS}.{ROLE_ROW_CLASSES[role]} {{ background-color: {color} !important; }}"
        for role, color in ROLE_ROW_COLORS.items()
    ]
    + [
        ", ".join(f".ag-row.{ROW_CLASS}.ag-row-selected .{container}::before" for container in CELL_CONTAINERS)
        + " { background: none !important; }",
        f".ag-row.{ROW_CLASS}.ag-row-selected {{ box-shadow: {SELECTED_ROW_OUTLINE}; }}",
        f'.ag-row.{ROW_CLASS}.{EXCLUDED_ROW_CLASS} .ag-cell:not([col-id="{EXCLUDED_COLUMN}"]) '
        f"{{ color: {EXCLUDED_TEXT_COLOR}; }}",
        f".ag-row.{ROW_CLASS} .ag-cell.{EDITABLE_CELL_CLASS} {{ box-shadow: {EDITABLE_CELL_MARK}; }}",
    ]
)
