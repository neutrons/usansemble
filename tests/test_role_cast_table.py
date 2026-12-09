"""Tests for the RoleCastTable widget.

The tests use NiceGUI's in-process ``user`` simulation on the ``/roles`` page,
which mounts a bare ``RoleCastTable``; it needs no ONCat agent, so no login is
involved. Rows are fed through ``add_runs`` in the shape ``RunsSelector``
delivers them.
"""

import asyncio

import pytest
from nicegui import ui
from nicegui.testing import User
from pyoncatng.widgets.runtable import RunTable

from usansemble.enums import ROLE_LABELS, MeasurementType
from usansemble.widgets.role_cast_table import (
    ASSIGNED_MESSAGE,
    BACKGROUND_BUTTON_LABEL,
    DUPLICATE_NAME_MESSAGE,
    EMPTY_CELL_BUTTON_LABEL,
    REMOVE_BUTTON_LABEL,
    REMOVED_MESSAGE,
    RUN_VIEW_COLUMNS,
    SAMPLE_BUTTON_LABEL,
    SKIPPED_MESSAGE,
    RoleCastTable,
)
from usansemble.widgets.role_group_table import GROUP_COLUMNS
from usansemble.widgets.role_styles import ROLE_ROW_CLASSES, ROW_CLASS
from usansemble.widgets.runs_selector import PROCESSING_VARIABLES, RESIZABLE_STYLE


def _widget(user: User) -> RoleCastTable:
    return next(iter(user.find(RoleCastTable).elements))


def _row(run_id: int) -> dict:
    """A fetched row as ``RunsSelector`` emits it."""
    return {
        "ID": run_id,
        "Title": f"title {run_id}",
        "FirstRun": run_id,
        "Start Time": "2020-11-23T20:31:23.874765-05:00",
        "Total Counts": 261607,
    }


def _grid_row(run_id: int) -> dict:
    """A role table row, as the selection reads it back from the grid."""
    return {"FirstRun": run_id, "Name": f"title {run_id}", "Role": "sample", "_role": "sample"}


def _stub_selection(widget: RoleCastTable, rows: list) -> None:
    """Make the table report ``rows`` as selected.

    ``get_selected_rows`` round-trips to AG Grid in the browser, which the
    in-process simulation cannot do, so it is replaced with an async stub.
    """

    async def _selected_rows():
        return list(rows)

    widget.group_table.grid.get_selected_rows = _selected_rows


def _grid_roles(widget: RoleCastTable) -> dict[int, tuple[str, str]]:
    return {row["FirstRun"]: (row["Role"], row["_role"]) for row in widget.group_table.grid.options["rowData"]}


def _buttons(widget: RoleCastTable) -> list:
    """The three role buttons followed by **Remove Groups**."""
    return [*widget._role_buttons.values(), widget._remove_button]


def _buttons_enabled(widget: RoleCastTable) -> list[bool]:
    return [button.enabled for button in _buttons(widget)]


async def test_role_table_renders(user: User) -> None:
    await user.open("/roles")
    await user.should_see(kind=RoleCastTable)
    await user.should_see(kind=RunTable)
    for label in (SAMPLE_BUTTON_LABEL, BACKGROUND_BUTTON_LABEL, EMPTY_CELL_BUTTON_LABEL, REMOVE_BUTTON_LABEL):
        await user.should_see(label)

    widget = _widget(user)
    assert [column["field"] for column in widget.group_table.grid.options["columnDefs"]] == list(GROUP_COLUMNS)
    assert widget.group_table.grid.options["rowData"] == []


async def test_role_buttons_start_disabled(user: User) -> None:
    await user.open("/roles")
    widget = _widget(user)

    assert _buttons_enabled(widget) == [False] * 4
    # The buttons belong to the widget column, below the table.
    assert widget._buttons_row.parent_slot.parent is widget
    for button in _buttons(widget):
        assert button.parent_slot.parent is widget._buttons_row


async def test_role_buttons_follow_the_selection(user: User) -> None:
    await user.open("/roles")
    widget = _widget(user)
    widget.add_runs([_row(1)])

    _stub_selection(widget, [_grid_row(1)])
    await widget._on_selection_change()
    assert _buttons_enabled(widget) == [True] * 4

    _stub_selection(widget, [])
    await widget._on_selection_change()
    assert _buttons_enabled(widget) == [False] * 4


async def test_add_runs_shows_every_group_as_a_sample(user: User) -> None:
    await user.open("/roles")
    widget = _widget(user)

    # The table lists groups highest first, whatever order they are passed in.
    widget.add_runs([_row(1), _row(2)])

    assert widget.group_table.grid.options["rowData"] == [
        {
            "FirstRun": 2,
            "Title": "title 2",
            "Name": "title 2",
            "Role": "sample",
            "Thickness": 0.1,
            "Transmission": 1.0,
            "_role": "sample",
        },
        {
            "FirstRun": 1,
            "Title": "title 1",
            "Name": "title 1",
            "Role": "sample",
            "Thickness": 0.1,
            "Transmission": 1.0,
            "_role": "sample",
        },
    ]


async def test_add_runs_reports_the_runs_outside_any_sequence(user: User) -> None:
    await user.open("/roles")
    widget = _widget(user)

    widget.add_runs([_measurement_row(1, "outside", first_run=-1), _measurement_row(2, "outside", first_run=-1)])

    assert widget.group_table.grid.options["rowData"] == []
    await user.should_see(SKIPPED_MESSAGE.format(n=2))


@pytest.mark.parametrize(
    ("role", "label"),
    [
        (MeasurementType.BACKGROUND, "background"),
        (MeasurementType.EMPTY_CELL, "empty cell"),
        (MeasurementType.SAMPLE, "sample"),
    ],
)
async def test_role_button_assigns_the_selection(user: User, role: MeasurementType, label: str) -> None:
    await user.open("/roles")
    widget = _widget(user)
    widget.add_runs([_row(1), _row(2), _row(3)])
    _stub_selection(widget, [_grid_row(3), _grid_row(1)])
    await widget._on_selection_change()

    await widget._on_assign(role)

    assert _grid_roles(widget) == {
        1: (label, role.value),
        2: ("sample", "sample"),
        3: (label, role.value),
    }
    await user.should_see(ASSIGNED_MESSAGE.format(n=2, role=label))
    # The selection is kept, so the buttons stay enabled and the run view stays visible.
    assert _buttons_enabled(widget) == [True] * 4


def _measurement_row(run_id: int, title: str, first_run: int | None = None) -> dict:
    """A fetched row with the given title, in the sequence that starts at ``first_run`` (itself by default)."""
    row = _row(run_id)
    row["Title"] = title
    if first_run is not None:
        row["FirstRun"] = first_run
    return row


@pytest.mark.parametrize(
    ("role", "label"),
    [
        (MeasurementType.BACKGROUND, "background"),
        (MeasurementType.EMPTY_CELL, "empty cell"),
        (MeasurementType.SAMPLE, "sample"),
    ],
)
async def test_role_button_assigns_the_selected_group_with_all_its_runs(
    user: User, role: MeasurementType, label: str
) -> None:
    await user.open("/roles")
    widget = _widget(user)
    # Runs as recorded in IPTS-38077: a sequence of five runs and a run that starts another sequence.
    widget.add_runs(
        [_measurement_row(50386, "other", first_run=50386)]
        + [_measurement_row(n, f"scan {n}", first_run=50387) for n in range(50387, 50392)]
    )
    # Start from a role other than the one assigned, so SAMPLE is tested too.
    other = MeasurementType.BACKGROUND if role is MeasurementType.SAMPLE else MeasurementType.SAMPLE
    widget.cast.assign([50386, 50387], other)
    _stub_selection(widget, [{"FirstRun": 50387, "Name": "scan 50387"}])

    await widget._on_assign(role)

    roles = _grid_roles(widget)
    assert roles == {50387: (label, role.value), 50386: (ROLE_LABELS[other], other.value)}
    assert {assignment.role for assignment in widget.assignments if assignment.key == 50387} == {role}
    await user.should_see(ASSIGNED_MESSAGE.format(n=1, role=label))


async def test_role_button_click_is_wired(user: User) -> None:
    await user.open("/roles")
    widget = _widget(user)
    widget.add_runs([_row(1)])
    _stub_selection(widget, [_grid_row(1)])
    await widget._on_selection_change()

    user.find(BACKGROUND_BUTTON_LABEL).click()

    await user.should_see(ASSIGNED_MESSAGE.format(n=1, role="background"))
    assert _grid_roles(widget) == {1: ("background", "background")}


async def test_run_reassigned_to_sample_returns_to_sample(user: User) -> None:
    await user.open("/roles")
    widget = _widget(user)
    widget.add_runs([_row(1)])
    _stub_selection(widget, [_grid_row(1)])

    await widget._on_assign(MeasurementType.BACKGROUND)
    await widget._on_assign(MeasurementType.SAMPLE)

    assert _grid_roles(widget) == {1: ("sample", "sample")}


async def test_assign_without_a_selection_changes_nothing(user: User) -> None:
    await user.open("/roles")
    widget = _widget(user)
    widget.add_runs([_row(1)])
    widget._set_selection_buttons_enabled(True)
    _stub_selection(widget, [])

    await widget._on_assign(MeasurementType.BACKGROUND)

    assert _grid_roles(widget) == {1: ("sample", "sample")}
    assert _buttons_enabled(widget) == [False] * 4


async def test_add_runs_again_keeps_every_group_and_clears_the_status(user: User) -> None:
    await user.open("/roles")
    widget = _widget(user)
    widget.add_runs([_row(1), _row(2)])
    _stub_selection(widget, [_grid_row(2)])
    await widget._on_assign(MeasurementType.BACKGROUND)

    # Group 1 is not in this fetch, but a fetch only adds groups.
    widget.add_runs([_row(2), _row(3)])

    assert _grid_roles(widget) == {
        3: ("sample", "sample"),
        2: ("background", "background"),
        1: ("sample", "sample"),
    }
    assert [row["FirstRun"] for row in widget.group_table.grid.options["rowData"]] == [3, 2, 1]
    assert widget._status.visible is False


async def test_table_rebuild_disables_the_role_buttons(user: User) -> None:
    await user.open("/roles")
    widget = _widget(user)
    widget._set_selection_buttons_enabled(True)

    widget._on_table_rebuilt()

    assert _buttons_enabled(widget) == [False] * 4
    handlers = [
        listener.handler
        for listener in widget.group_table.grid._event_listeners.values()
        if listener.type == "gridReady"
    ]
    assert widget._on_table_rebuilt in handlers


async def test_assignment_callbacks_fire_with_independent_copies(user: User) -> None:
    await user.open("/roles")
    widget = _widget(user)
    first: list = []
    second: list = []
    widget.on_assignment_change(first.append)
    widget.on_assignment_change(second.append)

    widget.add_runs([_row(1)])
    _stub_selection(widget, [_grid_row(1)])
    await widget._on_assign(MeasurementType.EMPTY_CELL)

    # One notification for add_runs, one for the button.
    assert [[a.role for a in payload] for payload in first] == [
        [MeasurementType.SAMPLE],
        [MeasurementType.EMPTY_CELL],
    ]
    # A callback editing its payload changes neither the widget nor other callbacks.
    first[-1][0].role = MeasurementType.BACKGROUND
    assert second[-1][0].role is MeasurementType.EMPTY_CELL
    assert widget.assignments[0].role is MeasurementType.EMPTY_CELL


async def test_assignments_are_copies(user: User) -> None:
    await user.open("/roles")
    widget = _widget(user)
    widget.add_runs([_row(1)])

    widget.assignments[0].role = MeasurementType.BACKGROUND

    assert widget.assignments[0].role is MeasurementType.SAMPLE
    assert widget.cast.assignments[0].role is MeasurementType.SAMPLE


async def test_remove_button_removes_the_selected_groups_with_their_runs(user: User) -> None:
    await user.open("/roles")
    widget = _widget(user)
    # The sequence of five runs recorded in IPTS-38077, and two single-run sequences.
    widget.add_runs(
        [_measurement_row(n, f"scan {n}", first_run=50387) for n in range(50387, 50392)]
        + [_measurement_row(50380, "a"), _measurement_row(50381, "b")]
    )
    widget.cast.assign([50380], MeasurementType.BACKGROUND)
    _stub_selection(widget, [{"FirstRun": 50387, "Name": "scan 50387"}, {"FirstRun": 50381, "Name": "b"}])
    await widget._on_selection_change()

    await widget._on_remove()

    assert _grid_roles(widget) == {50380: ("background", "background")}
    assert widget.assignments[0].key == 50380
    await user.should_see(REMOVED_MESSAGE.format(n=2))
    assert _buttons_enabled(widget) == [False] * 4


async def test_remove_button_click_is_wired(user: User) -> None:
    await user.open("/roles")
    widget = _widget(user)
    widget.add_runs([_row(1), _row(2)])
    _stub_selection(widget, [_grid_row(1)])
    await widget._on_selection_change()

    user.find(REMOVE_BUTTON_LABEL).click()

    await user.should_see(REMOVED_MESSAGE.format(n=1))
    assert list(_grid_roles(widget)) == [2]


async def test_overlapping_remove_clicks_are_ignored(user: User) -> None:
    await user.open("/roles")
    widget = _widget(user)
    widget.add_runs([_row(1), _row(2)])
    selection_started = asyncio.Event()
    release_selection = asyncio.Event()
    selection_calls = 0

    async def _selected_rows():
        nonlocal selection_calls
        selection_calls += 1
        selection_started.set()
        await release_selection.wait()
        return [_grid_row(1)]

    widget.group_table.grid.get_selected_rows = _selected_rows
    first_remove = asyncio.create_task(widget._on_remove())
    await selection_started.wait()

    second_remove = asyncio.create_task(widget._on_remove())
    await asyncio.sleep(0)
    release_selection.set()
    await asyncio.gather(first_remove, second_remove)

    assert selection_calls == 1
    assert list(_grid_roles(widget)) == [2]
    await user.should_see(REMOVED_MESSAGE.format(n=1))


async def test_remove_without_a_selection_removes_nothing(user: User) -> None:
    await user.open("/roles")
    widget = _widget(user)
    widget.add_runs([_row(1)])
    widget._set_selection_buttons_enabled(True)
    _stub_selection(widget, [])

    await widget._on_remove()

    assert list(_grid_roles(widget)) == [1]
    assert _buttons_enabled(widget) == [False] * 4


async def test_remove_notifies_the_callbacks(user: User) -> None:
    await user.open("/roles")
    widget = _widget(user)
    widget.add_runs([_row(1), _row(2)])
    seen: list = []
    widget.on_assignment_change(seen.append)
    _stub_selection(widget, [_grid_row(2)])

    await widget._on_remove()

    assert [[a.key for a in payload] for payload in seen] == [[1]]


async def test_rows_get_one_class_per_role(user: User) -> None:
    await user.open("/roles")
    widget = _widget(user)
    options = widget.group_table.grid.options

    # Every row carries the table's own class, which scopes the role CSS.
    assert options["rowClass"] == ROW_CLASS
    # The ":" prefix makes NiceGUI compile each rule into a JS function; each rule
    # tests the hidden raw value, not the display label.
    assert options["rowClassRules"] == {
        ":usansemble-role-sample": '(params) => params.data?._role === "sample"',
        ":usansemble-role-background": '(params) => params.data?._role === "background"',
        ":usansemble-role-empty-cell": '(params) => params.data?._role === "empty_cell"',
    }
    assert set(ROLE_ROW_CLASSES) == set(MeasurementType)


async def test_row_class_rules_survive_a_redraw(user: User) -> None:
    await user.open("/roles")
    widget = _widget(user)
    rules = dict(widget.group_table.grid.options["rowClassRules"])
    widget.add_runs([_row(1)])
    _stub_selection(widget, [_grid_row(1)])

    await widget._on_assign(MeasurementType.BACKGROUND)

    assert widget.group_table.grid.options["rowClassRules"] == rules
    assert widget.group_table.grid.options["rowClass"] == ROW_CLASS
    assert widget.group_table.grid.options["rowData"][0]["_role"] == "background"


async def test_title_and_name_flex_and_the_other_columns_keep_their_width(user: User) -> None:
    await user.open("/roles")
    widget = _widget(user)
    options = widget.group_table.grid.options

    # NiceGUI's fit-to-width strategy overrides flex and widths, so it must be gone.
    assert "autoSizeStrategy" not in options
    columns = {column["field"]: column for column in options["columnDefs"]}
    assert {field for field, column in columns.items() if "flex" in column} == {"Title", "Name"}
    assert all("width" in column for field, column in columns.items() if field not in ("Title", "Name"))
    assert columns["Name"]["tooltipField"] == "Name"
    assert columns["Thickness"]["headerName"] == "Thickness (cm)"


@pytest.mark.parametrize("action", ["assign", "remove", "add_runs"])
async def test_refresh_replaces_rows_without_rebuilding_the_grid(user: User, monkeypatch, action: str) -> None:
    await user.open("/roles")
    widget = _widget(user)
    widget.add_runs([_row(1), _row(2)])
    _stub_selection(widget, [_grid_row(1)])
    updates: list = []
    grid_calls: list = []
    # update() rebuilds the grid in the browser, discarding the column widths,
    # column order and scroll position the user set.
    monkeypatch.setattr(widget.group_table.grid, "update", lambda: updates.append(True))
    monkeypatch.setattr(
        widget.group_table.grid, "run_grid_method", lambda name, *args: grid_calls.append((name, *args))
    )

    if action == "assign":
        await widget._on_assign(MeasurementType.BACKGROUND)
    elif action == "remove":
        await widget._on_remove()
    else:
        widget.add_runs([_row(3)])

    assert updates == []
    expected = [("setGridOption", "rowData", widget.group_table.grid.options["rowData"])]
    # A removal clears the selection, as the removed groups no longer exist; a role change or a fetch keeps it.
    if action == "remove":
        expected.append(("deselectAll",))
    assert grid_calls == expected
    assert widget.group_table.grid.options["rowData"] == widget.cast.group_rows()


async def test_rows_are_identified_by_first_run(user: User) -> None:
    await user.open("/roles")
    widget = _widget(user)

    # With row IDs, replacing the row data updates rows in place and keeps the
    # scroll position.
    assert widget.group_table.grid.options[":getRowId"] == '(params) => String(params.data["FirstRun"])'


def _sequence_rows() -> list[dict]:
    """A sequence of three runs, and another sequence of two runs, as ``RunsSelector`` delivers them."""
    return [_measurement_row(n, f"scan {n}", first_run=10) for n in (10, 11, 12)] + [
        _measurement_row(n, f"other {n}", first_run=20) for n in (20, 21)
    ]


def _shown_ids(widget: RoleCastTable) -> list[int]:
    return [row["ID"] for row in widget.run_table.grid.options["rowData"]]


async def _select(widget: RoleCastTable, *keys: int) -> None:
    """Select the groups with the given keys, as a click in the group grid does."""
    _stub_selection(widget, [{"FirstRun": key} for key in keys])
    await widget._on_selection_change()


def test_run_view_columns_are_columns_of_the_fetched_rows() -> None:
    fetched = {"ID", *(name for name, _ in PROCESSING_VARIABLES)}
    assert set(RUN_VIEW_COLUMNS) <= fetched


async def test_both_grids_sit_in_a_splitter_inside_a_resizable_card(user: User) -> None:
    await user.open("/roles")
    widget = _widget(user)

    card = widget._splitter.parent_slot.parent
    assert isinstance(card, ui.card)
    # The card has the height of the table and the resize handle of the selector's table card.
    assert card.style["height"] == "400px"
    assert card.style["resize"] == "both"
    assert RESIZABLE_STYLE.startswith("resize: both")
    assert widget.group_table.parent_slot.parent is widget._splitter
    assert widget.run_table.parent_slot.parent is widget._splitter
    # The buttons and the status line are below the card, in the widget.
    children = list(widget)
    assert children.index(card) < children.index(widget._buttons_row) < children.index(widget._status)


async def test_run_view_is_empty_without_a_selection(user: User) -> None:
    await user.open("/roles")
    widget = _widget(user)
    widget.add_runs(_sequence_rows())

    assert _shown_ids(widget) == []


async def test_one_selected_group_shows_its_runs_without_the_group_columns(user: User) -> None:
    await user.open("/roles")
    widget = _widget(user)
    widget.add_runs(_sequence_rows())

    await _select(widget, 10)

    assert _shown_ids(widget) == [12, 11, 10]
    assert widget.run_table._group_columns_visible is False


async def test_several_selected_groups_show_their_runs_with_the_group_columns(user: User) -> None:
    await user.open("/roles")
    widget = _widget(user)
    widget.add_runs(_sequence_rows())

    await _select(widget, 10, 20)

    assert _shown_ids(widget) == [21, 20, 12, 11, 10]
    assert widget.run_table._group_columns_visible is True

    await _select(widget, 20)
    assert _shown_ids(widget) == [21, 20]
    assert widget.run_table._group_columns_visible is False


async def test_clearing_the_selection_empties_the_run_view(user: User) -> None:
    await user.open("/roles")
    widget = _widget(user)
    widget.add_runs(_sequence_rows())
    await _select(widget, 10, 20)

    await _select(widget)

    assert _shown_ids(widget) == []
    assert _buttons_enabled(widget) == [False] * 4


async def test_a_selection_of_an_unknown_group_shows_nothing(user: User) -> None:
    await user.open("/roles")
    widget = _widget(user)
    widget.add_runs(_sequence_rows())

    await _select(widget, 99)

    assert _shown_ids(widget) == []


async def test_a_role_change_keeps_the_selection_and_recolors_the_run_view(user: User) -> None:
    await user.open("/roles")
    widget = _widget(user)
    widget.add_runs(_sequence_rows())
    await _select(widget, 10, 20)
    assert {row["_role"] for row in widget.run_table.grid.options["rowData"]} == {"sample"}

    await widget._on_assign(MeasurementType.BACKGROUND)

    roles = {row["ID"]: row["_role"] for row in widget.run_table.grid.options["rowData"]}
    assert set(roles) == {10, 11, 12, 20, 21}
    assert set(roles.values()) == {"background"}
    assert _buttons_enabled(widget) == [True] * 4


async def test_a_fetch_keeps_the_selection_and_the_run_view(user: User) -> None:
    await user.open("/roles")
    widget = _widget(user)
    widget.add_runs(_sequence_rows())
    await _select(widget, 10)

    widget.add_runs([_measurement_row(30, "new", first_run=30)])

    assert _shown_ids(widget) == [12, 11, 10]
    assert _buttons_enabled(widget) == [True] * 4


async def test_a_removal_clears_the_selection_and_empties_the_run_view(user: User) -> None:
    await user.open("/roles")
    widget = _widget(user)
    widget.add_runs(_sequence_rows())
    await _select(widget, 10, 20)

    await widget._on_remove()

    assert _shown_ids(widget) == []
    assert widget.run_table._group_columns_visible is False
    assert _buttons_enabled(widget) == [False] * 4


async def test_a_rebuilt_grid_empties_the_run_view(user: User) -> None:
    await user.open("/roles")
    widget = _widget(user)
    widget.add_runs(_sequence_rows())
    await _select(widget, 10)

    widget._on_table_rebuilt()

    assert _shown_ids(widget) == []


class _Event:
    """The arguments of a ``cellValueChanged`` event, as the browser sends them."""

    def __init__(self, key: int, field: str, value) -> None:
        # The event of the group grid holds the row of a group, and that of the run grid the row of a run.
        row = {"FirstRun": key, "ID": key}
        self.args = {"data": row, "colId": field, "newValue": value}


def _edit(widget: RoleCastTable, key: int, field: str, value) -> list:
    """Make the grid report an edit, and return the cells that the table wrote back to the grid."""
    writes: list = []
    widget.group_table.grid.run_row_method = lambda row_id, name, *args: writes.append((row_id, name, *args))
    handlers = [
        listener.handler
        for listener in widget.group_table.grid._event_listeners.values()
        if listener.type == "cellValueChanged"
    ]
    assert len(handlers) == 1
    handlers[0](_Event(key, field, value))
    return writes


def _cell(widget: RoleCastTable, key: int, field: str):
    return next(row[field] for row in widget.group_table.grid.options["rowData"] if row["FirstRun"] == key)


async def test_editing_ends_when_a_cell_loses_focus(user: User) -> None:
    await user.open("/roles")
    assert _widget(user).group_table.grid.options["stopEditingWhenCellsLoseFocus"] is True


async def test_an_accepted_edit_updates_only_the_model_and_keeps_the_selection(user: User, monkeypatch) -> None:
    await user.open("/roles")
    widget = _widget(user)
    widget.add_runs(_sequence_rows())
    await _select(widget, 10)
    seen: list = []
    widget.on_assignment_change(seen.append)
    grid_calls: list = []
    monkeypatch.setattr(widget.group_table.grid, "run_grid_method", lambda name, *args: grid_calls.append(name))

    writes = _edit(widget, 10, "Thickness", 0.35)

    assert writes == []
    assert grid_calls == []
    # The rows of the options hold the value too, so a page reload shows it.
    assert _cell(widget, 10, "Thickness") == 0.35
    assert next(a for a in widget.assignments if a.key == 10).thickness == 0.35
    assert [len(payload) for payload in seen] == [2]
    assert _buttons_enabled(widget) == [True] * 4
    assert _shown_ids(widget) == [12, 11, 10]


async def test_a_transmission_edit_is_stored(user: User) -> None:
    await user.open("/roles")
    widget = _widget(user)
    widget.add_runs(_sequence_rows())

    _edit(widget, 20, "Transmission", 0.8)

    assert next(a for a in widget.assignments if a.key == 20).transmission == 0.8


@pytest.mark.parametrize("value", [0, -1, "abc", None, float("nan")])
async def test_a_rejected_thickness_is_restored_with_a_message(user: User, value) -> None:
    await user.open("/roles")
    widget = _widget(user)
    widget.add_runs(_sequence_rows())
    seen: list = []
    widget.on_assignment_change(seen.append)

    writes = _edit(widget, 10, "Thickness", value)

    assert writes == [("10", "setDataValue", "Thickness", 0.1)]
    assert _cell(widget, 10, "Thickness") == 0.1
    assert next(a for a in widget.assignments if a.key == 10).thickness == 0.1
    await user.should_see("Thickness must be a number greater than 0.")
    assert seen == []


async def test_a_transmission_above_one_is_rejected_and_restored(user: User) -> None:
    await user.open("/roles")
    widget = _widget(user)
    widget.add_runs(_sequence_rows())

    writes = _edit(widget, 10, "Transmission", 1.5)

    assert writes == [("10", "setDataValue", "Transmission", 1.0)]
    await user.should_see("Transmission must be a number greater than 0 and at most 1.")


async def test_an_edit_of_an_empty_cell_is_refused_and_restored(user: User) -> None:
    await user.open("/roles")
    widget = _widget(user)
    widget.add_runs(_sequence_rows())
    widget.cast.assign([10], MeasurementType.EMPTY_CELL)
    widget.add_runs([])

    writes = _edit(widget, 10, "Thickness", 0.5)

    assert writes == [("10", "setDataValue", "Thickness", None)]
    await user.should_see("An empty cell has no thickness")


async def test_a_name_is_trimmed_and_written_back(user: User) -> None:
    await user.open("/roles")
    widget = _widget(user)
    widget.add_runs(_sequence_rows())

    writes = _edit(widget, 10, "Name", "  my sample ")

    assert writes == [("10", "setDataValue", "Name", "my sample")]
    assert _cell(widget, 10, "Name") == "my sample"
    assert next(a for a in widget.assignments if a.key == 10).name == "my sample"


async def test_an_empty_name_returns_to_the_title(user: User) -> None:
    await user.open("/roles")
    widget = _widget(user)
    widget.add_runs(_sequence_rows())
    _edit(widget, 10, "Name", "other")

    writes = _edit(widget, 10, "Name", "")

    assert writes == [("10", "setDataValue", "Name", "scan 10")]
    assert next(a for a in widget.assignments if a.key == 10).name == "scan 10"


async def test_a_name_used_by_another_group_is_accepted_with_a_warning(user: User) -> None:
    await user.open("/roles")
    widget = _widget(user)
    widget.add_runs(_sequence_rows())
    seen: list = []
    widget.on_assignment_change(seen.append)

    writes = _edit(widget, 20, "Name", "scan 10")

    assert writes == []
    assert _cell(widget, 20, "Name") == "scan 10"
    assert next(a for a in widget.assignments if a.key == 20).name == "scan 10"
    await user.should_see(DUPLICATE_NAME_MESSAGE.format(name="scan 10"))
    assert len(seen) == 1


async def test_the_write_back_of_a_restored_cell_is_ignored(user: User) -> None:
    await user.open("/roles")
    widget = _widget(user)
    widget.add_runs(_sequence_rows())
    seen: list = []
    widget.on_assignment_change(seen.append)

    # The grid reports the value that the model already holds: nothing changes, nothing is notified.
    assert _edit(widget, 10, "Thickness", 0.1) == []
    assert _edit(widget, 10, "Name", "scan 10") == []
    assert seen == []


async def test_an_edit_of_an_unknown_group_or_column_is_ignored(user: User) -> None:
    await user.open("/roles")
    widget = _widget(user)
    widget.add_runs(_sequence_rows())

    assert _edit(widget, 99, "Name", "x") == []
    assert _edit(widget, 10, "Role", "background") == []
    assert next(a for a in widget.assignments if a.key == 10).role is MeasurementType.SAMPLE


def _tick(widget: RoleCastTable, run_number: int, value) -> list:
    """Make the run grid report the tick of a checkbox, and return the rows that the table sent back to the grid."""
    updates: list = []
    widget.run_table.grid.run_grid_method = lambda name, *args: updates.append((name, *args))
    handlers = [
        listener.handler
        for listener in widget.run_table.grid._event_listeners.values()
        if listener.type == "cellValueChanged"
    ]
    assert len(handlers) == 1
    handlers[0](_Event(run_number, "Excluded", value))
    return updates


def _excluded(widget: RoleCastTable) -> set[int]:
    return {run.run_number for group in widget.assignments for run in group.runs if run.excluded}


async def test_ticking_a_checkbox_excludes_the_run_and_updates_only_its_row(user: User) -> None:
    await user.open("/roles")
    widget = _widget(user)
    widget.add_runs(_sequence_rows())
    await _select(widget, 10)
    seen: list = []
    widget.on_assignment_change(seen.append)

    updates = _tick(widget, 11, True)

    assert _excluded(widget) == {11}
    assert updates == [("applyTransaction", {"update": [widget.cast.run_row(11)]})]
    assert widget.cast.run_row(11)["Excluded"] is True
    assert [len(payload) for payload in seen] == [2]
    # The selection, the buttons and the group grid are untouched.
    assert _buttons_enabled(widget) == [True] * 4
    assert _shown_ids(widget) == [12, 11, 10]


async def test_unticking_includes_the_run_again(user: User) -> None:
    await user.open("/roles")
    widget = _widget(user)
    widget.add_runs(_sequence_rows())
    _tick(widget, 11, True)

    _tick(widget, 11, False)

    assert _excluded(widget) == set()


async def test_the_last_included_run_cannot_be_excluded_and_its_checkbox_is_restored(user: User) -> None:
    await user.open("/roles")
    widget = _widget(user)
    widget.add_runs(_sequence_rows())
    seen: list = []
    _tick(widget, 11, True)
    _tick(widget, 12, True)
    widget.on_assignment_change(seen.append)

    updates = _tick(widget, 10, True)

    assert _excluded(widget) == {11, 12}
    assert updates == [("applyTransaction", {"update": [widget.cast.run_row(10)]})]
    assert widget.cast.run_row(10)["Excluded"] is False
    await user.should_see("A group needs at least one included run.")
    assert seen == []


async def test_a_tick_that_equals_the_model_is_ignored(user: User) -> None:
    await user.open("/roles")
    widget = _widget(user)
    widget.add_runs(_sequence_rows())
    seen: list = []
    widget.on_assignment_change(seen.append)

    assert _tick(widget, 11, False) == []
    assert seen == []


async def test_a_tick_of_an_unknown_run_is_ignored(user: User) -> None:
    await user.open("/roles")
    widget = _widget(user)
    widget.add_runs(_sequence_rows())

    assert _tick(widget, 99, True) == []


async def test_an_excluded_run_is_shown_as_excluded_after_a_change_of_selection(user: User) -> None:
    await user.open("/roles")
    widget = _widget(user)
    widget.add_runs(_sequence_rows())
    _tick(widget, 21, True)

    await _select(widget, 20)

    assert {row["ID"]: row["Excluded"] for row in widget.run_table.grid.options["rowData"]} == {21: True, 20: False}
