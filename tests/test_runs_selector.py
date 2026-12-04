"""Tests for the RunsSelector composite widget.

``RunsSelector`` packages pyoncatng's ``OncatLogin`` + ``IPTSRunGroupFrozenTable``. The tests
use NiceGUI's in-process ``user`` simulation; the ``fake_agent`` fixture patches
``pyoncatng.core.service.build_agent`` so the login card (and the table it feeds)
run against a scriptable agent. A test reaches the live element through
``user.find`` and scripts ``Run.list`` before loading.
"""

import asyncio
from types import SimpleNamespace

import pytest
from nicegui.testing import User
from pyoncatng.widgets.iptsrungroupfrozentable import IPTSRunGroupFrozenTable
from pyoncatng.widgets.login import OncatLogin

from usansemble.enums import MeasurementType
from usansemble.widgets.role_cast_table import RoleCastTable
from usansemble.widgets.runs_selector import (
    CLEAR_BUTTON_LABEL,
    FETCH_BUTTON_LABEL,
    FETCHED_MESSAGE,
    FIRST_RUN_COLUMN,
    ID_COLUMN,
    NO_SELECTION_MESSAGE,
    PROCESSING_VARIABLES,
    SELECTION_HELP,
    SUMMARY_COLUMNS,
    TITLE_COLUMN,
    RunsSelector,
)

# A sample run as returned by ONCat with a flat, dot-path projection. USANS runs
# expose metadata under datafiles.raw.metadata.entry.*.
FIRST_RUN_PATH = "datafiles.raw.statistics.entry.daslogs.bl1a:cs:scan:usans:firstrun.last_value"
SAMPLE_RUN = {
    "id": 33221,
    FIRST_RUN_PATH: 33221,
    "datafiles.raw.metadata.entry.title": "Align:0 stop rheometer",
    "datafiles.raw.metadata.entry.start_time": "2020-11-24T06:33:53.879457667-05:00",
    "datafiles.raw.metadata.entry.total_counts": 258881,
}


# The event NiceGUI sends when the user changes the selection; a Load sends empty args instead.
USER_SELECTION = SimpleNamespace(args={"source": "rowClicked"})


def _selector(user: User) -> RunsSelector:
    return next(iter(user.find(RunsSelector).elements))


def _row(run_id: int, title: str = "Align:500 10min cure with SI") -> dict:
    """A run row as ``IPTSRunGroupFrozenTable`` builds it, for the given run number."""
    return {
        "ID": run_id,
        "Title": title,
        "FirstRun": run_id,
        "Start Time": "2020-11-23T20:31:23.874765-05:00",
        "Total Counts": 261607,
    }


def _stub_selection(selector: RunsSelector, rows: list) -> None:
    """Make the table report ``rows`` as selected.

    ``selected_source_rows`` round-trips to AG Grid in the browser, which the
    in-process simulation cannot do, so it is replaced with an async stub.
    """

    async def _selected_rows():
        return list(rows)

    selector.table.selected_source_rows = _selected_rows


def _inner_grid(selector: RunsSelector):
    """The grid of the current inner table, which every Load replaces."""
    return selector.table._table._table


def _stub_group_selection(selector: RunsSelector, *group_indexes: int) -> None:
    """Make the current grid report the groups ``group_indexes`` as selected."""

    async def _selected_rows():
        return [{"_group_index": index} for index in group_indexes]

    _inner_grid(selector).get_selected_rows = _selected_rows


async def _load(selector: RunsSelector, fake_agent, runs: list) -> None:
    fake_agent.run_result = runs
    selector.table._ipts_input.value = "38077"
    await selector.table._on_load()


_RUN_ITSELF = object()


def _run(run_id: int, title: str, first_run=_RUN_ITSELF) -> dict:
    """A run as returned by ONCat, for the given run number, title and first run of its sequence.

    The first run defaults to the run itself, so that a run is its own sequence. ``None`` stands
    for a run whose ONCat record has no value, so the run lacks the field.
    """
    run = {**SAMPLE_RUN, "id": run_id, "datafiles.raw.metadata.entry.title": title}
    if first_run is _RUN_ITSELF:
        run[FIRST_RUN_PATH] = run_id
    elif first_run is None:
        del run[FIRST_RUN_PATH]
    else:
        run[FIRST_RUN_PATH] = first_run
    return run


async def test_runs_selector_renders(user: User, fake_agent) -> None:
    fake_agent.tokened = False
    await user.open("/runs")
    await user.should_see(kind=RunsSelector)
    await user.should_see(kind=OncatLogin)
    await user.should_see(kind=IPTSRunGroupFrozenTable)
    await user.should_see("IPTS:")
    await user.should_see("Load")
    await user.should_see("Connect")


async def test_runs_selector_exposes_login_and_table(user: User, fake_agent) -> None:
    await user.open("/runs")
    selector = _selector(user)
    assert isinstance(selector.login, OncatLogin)
    assert isinstance(selector.table, IPTSRunGroupFrozenTable)
    # The table shares the login's agent; both are the injected fake.
    assert selector.agent is selector.login.agent
    assert selector.table._agent is fake_agent
    assert selector.table._processing_variables == list(PROCESSING_VARIABLES)
    assert selector.table.group_column == FIRST_RUN_COLUMN == "FirstRun"
    assert selector.table.summary_columns == SUMMARY_COLUMNS


async def test_runs_selector_load_populates_table(user: User, fake_agent) -> None:
    await user.open("/runs")
    selector = _selector(user)
    table = selector.table
    fake_agent.run_result = [SAMPLE_RUN]
    table._ipts_input.value = "38077"

    await table._on_load()

    # The IPTS number was normalized and the fixed facility/instrument were sent.
    assert fake_agent.run_kwargs["experiment"] == "IPTS-38077"
    assert fake_agent.run_kwargs["facility"] == "SNS"
    assert fake_agent.run_kwargs["instrument"] == "USANS"
    # The inner grid carries one row for the run's title group.
    assert _inner_grid(selector).options["rowData"] == [
        {
            "FirstRun": 33221,
            "Title": "Align:0 stop rheometer",
            "Last": 33221,
            "Size": 1,
            "_group_index": 0,
        }
    ]


@pytest.mark.usefixtures("fake_agent")
async def test_runs_selector_shows_selection_help(user: User) -> None:
    await user.open("/runs")
    await user.should_see(SELECTION_HELP)

    # The caption belongs to the table card, so it stays with the table if the
    # surrounding layout changes.
    selector = _selector(user)
    assert selector._selection_help.parent_slot.parent is selector.table


async def test_runs_selector_on_connection_change_is_forwarded(user: User, fake_agent) -> None:
    fake_agent.tokened = False
    await user.open("/runs")
    selector = _selector(user)
    seen: list[bool] = []
    selector.on_connection_change(seen.append)

    # Firing the login's state notification reaches callbacks registered on the
    # composite widget (the pass-through contract).
    selector.login._update_connection_status()

    assert seen == [selector.login.is_connected]


@pytest.mark.usefixtures("fake_agent")
async def test_fetch_button_starts_disabled(user: User) -> None:
    await user.open("/runs")
    await user.should_see(FETCH_BUTTON_LABEL)
    await user.should_see(CLEAR_BUTTON_LABEL)
    selector = _selector(user)

    # Nothing is loaded yet, so there is nothing to fetch.
    assert selector._fetch_button.enabled is False
    assert selector._clear_button.enabled is False
    # Both buttons belong to the RunsSelector column, not the table card, so
    # they render below the table next to each other.
    assert selector._selection_buttons.parent_slot.parent is selector
    assert selector._fetch_button.parent_slot.parent is selector._selection_buttons
    assert selector._clear_button.parent_slot.parent is selector._selection_buttons


@pytest.mark.usefixtures("fake_agent")
async def test_clear_selection_deselects_rows_and_disables_fetch(user: User, monkeypatch) -> None:
    await user.open("/runs")
    selector = _selector(user)
    calls = []

    async def deselect_all(name):
        calls.append(name)

    monkeypatch.setattr(_inner_grid(selector), "run_grid_method", deselect_all)
    selector._fetch_button.set_enabled(True)

    await selector._on_clear_selection()

    assert calls == ["deselectAll"]
    assert selector._fetch_button.enabled is False
    assert selector._clear_button.enabled is False


@pytest.mark.usefixtures("fake_agent")
async def test_fetch_button_follows_the_selection(user: User) -> None:
    await user.open("/runs")
    selector = _selector(user)

    _stub_selection(selector, [_row(33221)])
    await selector._on_selection_change(USER_SELECTION)
    assert selector._fetch_button.enabled is True
    assert selector._clear_button.enabled is True

    _stub_selection(selector, [])
    await selector._on_selection_change(USER_SELECTION)
    assert selector._fetch_button.enabled is False
    assert selector._clear_button.enabled is False

    # A run without a title is fetched like any other.
    untitled = _row(33222)
    untitled[TITLE_COLUMN] = " "
    _stub_selection(selector, [untitled])
    await selector._on_selection_change(USER_SELECTION)
    assert selector._fetch_button.enabled is True
    assert selector._clear_button.enabled is True


@pytest.mark.usefixtures("fake_agent")
async def test_fetch_runs_sorts_by_decreasing_id(user: User) -> None:
    await user.open("/runs")
    selector = _selector(user)
    # ``selected_source_rows`` orders the runs by group, which is not necessarily
    # run-number order.
    _stub_selection(selector, [_row(33219), _row(33221), _row(33220)])

    await selector._on_fetch()

    assert [row[ID_COLUMN] for row in selector.fetched_runs] == [33221, 33220, 33219]


@pytest.mark.usefixtures("fake_agent")
async def test_fetch_runs_takes_rows_without_titles(user: User) -> None:
    await user.open("/runs")
    selector = _selector(user)
    untitled = _row(33222)
    untitled[TITLE_COLUMN] = ""
    missing_title = _row(33220)
    del missing_title[TITLE_COLUMN]
    _stub_selection(selector, [untitled, _row(33221), missing_title])

    await selector._on_fetch()

    assert [row[ID_COLUMN] for row in selector.fetched_runs] == [33222, 33221, 33220]


@pytest.mark.usefixtures("fake_agent")
async def test_fetched_runs_is_a_copy(user: User) -> None:
    await user.open("/runs")
    selector = _selector(user)
    _stub_selection(selector, [_row(33221)])
    await selector._on_fetch()

    # Both levels: dropping a row from the returned list, and editing a row in
    # it, must leave the captured runs untouched.
    returned = selector.fetched_runs
    returned[0][TITLE_COLUMN] = "mutated"
    returned.clear()

    assert [row[ID_COLUMN] for row in selector.fetched_runs] == [33221]
    assert selector.fetched_runs[0][TITLE_COLUMN] != "mutated"


@pytest.mark.usefixtures("fake_agent")
async def test_fetched_runs_copies_nested_values(user: User) -> None:
    await user.open("/runs")
    selector = _selector(user)
    # A row carries whatever the ONCat projection returned, which a metadata path
    # may report as a list rather than a scalar.
    row = _row(33221)
    row["Total Counts"] = [1, 2, 3]
    _stub_selection(selector, [row])
    await selector._on_fetch()

    selector.fetched_runs[0]["Total Counts"].append(4)

    assert selector.fetched_runs[0]["Total Counts"] == [1, 2, 3]


@pytest.mark.usefixtures("fake_agent")
async def test_fetch_callbacks_get_independent_rows(user: User) -> None:
    await user.open("/runs")
    selector = _selector(user)
    seen: list[list[dict]] = []
    selector.on_runs_fetched(seen.append)
    _stub_selection(selector, [_row(33221)])
    await selector._on_fetch()

    # A callback editing its payload must not change what later readers see.
    seen[0][0][TITLE_COLUMN] = "mutated"

    assert selector.fetched_runs[0][TITLE_COLUMN] != "mutated"


@pytest.mark.usefixtures("fake_agent")
async def test_fetch_runs_notifies_and_reports(user: User) -> None:
    await user.open("/runs")
    selector = _selector(user)
    seen: list[list[dict]] = []
    selector.on_runs_fetched(seen.append)
    _stub_selection(selector, [_row(33220), _row(33221)])

    await selector._on_fetch()

    assert [row[ID_COLUMN] for row in seen[0]] == [33221, 33220]
    await user.should_see(FETCHED_MESSAGE.format(n=2))


@pytest.mark.usefixtures("fake_agent")
async def test_fetch_runs_without_a_selection_keeps_the_previous_runs(user: User) -> None:
    await user.open("/runs")
    selector = _selector(user)
    _stub_selection(selector, [_row(33221)])
    await selector._on_fetch()

    # The buttons guard against this, but their state can be stale (a Load sends its
    # reset event asynchronously), so an empty fetch must not discard the runs.
    _stub_selection(selector, [])
    await selector._on_fetch()

    assert [row[ID_COLUMN] for row in selector.fetched_runs] == [33221]
    # Both buttons reflect the corrected state, not just the one that was clicked.
    assert selector._fetch_button.enabled is False
    assert selector._clear_button.enabled is False
    await user.should_see(NO_SELECTION_MESSAGE)


@pytest.mark.usefixtures("fake_agent")
async def test_loading_new_runs_disables_the_fetch_button(user: User) -> None:
    await user.open("/runs")
    selector = _selector(user)
    _stub_selection(selector, [_row(33221)])
    await selector._on_selection_change(USER_SELECTION)
    await selector._on_fetch()
    assert selector._fetch_button.enabled is True

    # A Load replaces the table, dropping the selection; the table then sends an
    # event with empty args, which must disable the buttons without asking the grid.
    async def _unreachable():
        raise AssertionError("the grid must not be queried after a Load")

    selector.table.selected_source_rows = _unreachable
    await selector._on_selection_change(SimpleNamespace(args={}))

    assert selector._fetch_button.enabled is False
    assert selector._clear_button.enabled is False
    # The runs captured before the reload are kept.
    assert [row[ID_COLUMN] for row in selector.fetched_runs] == [33221]


async def test_a_real_load_disables_the_buttons(user: User, fake_agent) -> None:
    await user.open("/runs")
    selector = _selector(user)
    await _load(selector, fake_agent, [_run(1, "A")])
    selector._fetch_button.set_enabled(True)
    selector._clear_button.set_enabled(True)

    # The second Load replaces the inner table, which sends the reset event through
    # NiceGUI's own callback dispatch. The handler runs as a background task.
    await _load(selector, fake_agent, [_run(2, "B")])
    await asyncio.sleep(0.1)

    assert selector._fetch_button.enabled is False
    assert selector._clear_button.enabled is False


async def test_load_shows_one_row_per_sequence(user: User, fake_agent) -> None:
    await user.open("/runs")
    selector = _selector(user)

    # The runs of the sequence that starts at run 1 are not contiguous, yet form one group, and
    # the title shown is that of its earliest run.
    runs = [_run(3, "A later", first_run=1), _run(2, "B"), _run(1, "A first", first_run=1)]
    await _load(selector, fake_agent, runs)

    assert _inner_grid(selector).options["rowData"] == [
        {"FirstRun": 1, "Title": "A first", "Last": 3, "Size": 2, "_group_index": 0},
        {"FirstRun": 2, "Title": "B", "Last": 2, "Size": 1, "_group_index": 1},
    ]


async def test_load_groups_runs_like_ipts_38077(user: User, fake_agent) -> None:
    await user.open("/runs")
    selector = _selector(user)

    # Two runs outside a sequence (-1), a sequence of five starting at 50387, then two more
    # runs outside a sequence, as in the recorded runs of IPTS-38077.
    runs = [_run(n, "outside", first_run=-1) for n in (50385, 50386)]
    runs += [_run(n, f"scan {n}", first_run=50387) for n in range(50387, 50392)]
    runs += [_run(n, "outside", first_run=-1) for n in (50392, 50393)]
    await _load(selector, fake_agent, runs)

    rows = _inner_grid(selector).options["rowData"]
    assert [(row["FirstRun"], row["Title"], row["Last"], row["Size"]) for row in rows] == [
        (-1, "outside", 50393, 4),
        (50387, "scan 50387", 50391, 5),
    ]


async def test_fetch_takes_every_run_of_the_selected_groups(user: User, fake_agent) -> None:
    await user.open("/runs")
    selector = _selector(user)
    seen: list[list[dict]] = []
    selector.on_runs_fetched(seen.append)
    await _load(selector, fake_agent, [_run(3, "B"), _run(1, "A", first_run=1), _run(2, "A", first_run=1)])
    _stub_group_selection(selector, 1)

    await selector._on_fetch()

    # Plain dicts, by decreasing run number.
    assert [row[ID_COLUMN] for row in selector.fetched_runs] == [2, 1]
    assert all(type(row) is dict for row in selector.fetched_runs)
    assert [row[ID_COLUMN] for row in seen[0]] == [2, 1]
    await user.should_see(FETCHED_MESSAGE.format(n=2))


async def test_fetch_does_not_share_rows_with_the_table(user: User, fake_agent) -> None:
    await user.open("/runs")
    selector = _selector(user)
    await _load(selector, fake_agent, [_run(2, "A", first_run=1), _run(1, "A", first_run=1)])
    _stub_group_selection(selector, 0)
    await selector._on_fetch()

    # The table holds the dictionaries of its rows themselves, so changing a fetched run, or
    # adding a key to it, must leave the rows of the table as they were.
    table_rows = [dict(row) for row in selector.table.rows]
    for fetched in selector.fetched_runs:
        fetched[TITLE_COLUMN] = "mutated"
        fetched["added"] = True

    assert [dict(row) for row in selector.table.rows] == table_rows
    assert all(not any(fetched is row for row in selector.table.rows) for fetched in selector.fetched_runs)


async def test_groups_outside_a_sequence_are_fetchable(user: User, fake_agent) -> None:
    await user.open("/runs")
    selector = _selector(user)
    # No value in ONCat, 0 and -1 give the groups None, 0 and -1, beside a real sequence.
    runs = [_run(4, "A", first_run=4), _run(3, "", first_run=-1), _run(2, "", first_run=0), _run(1, "", first_run=None)]
    await _load(selector, fake_agent, runs)
    rows = _inner_grid(selector).options["rowData"]
    assert [row["FirstRun"] for row in rows] == [4, -1, 0, None]

    # Selected alone, any of these groups can be fetched, and its runs are taken.
    _stub_group_selection(selector, 1, 2, 3)
    await selector._on_selection_change(USER_SELECTION)
    assert selector._fetch_button.enabled is True
    await selector._on_fetch()
    assert [row[ID_COLUMN] for row in selector.fetched_runs] == [3, 2, 1]


async def test_clear_selection_reaches_the_table_replaced_by_a_load(user: User, fake_agent, monkeypatch) -> None:
    await user.open("/runs")
    selector = _selector(user)
    await _load(selector, fake_agent, [_run(1, "A")])
    first_grid = _inner_grid(selector)
    await _load(selector, fake_agent, [_run(2, "B")])
    grid = _inner_grid(selector)
    assert grid is not first_grid
    calls = []

    async def deselect_all(name):
        calls.append(name)

    monkeypatch.setattr(grid, "run_grid_method", deselect_all)
    selector._fetch_button.set_enabled(True)

    await selector._on_clear_selection()

    assert calls == ["deselectAll"]
    assert selector._fetch_button.enabled is False


def test_fetch_sorts_on_the_table_key_column() -> None:
    # The table prepends the key column itself, so a rename there would silently
    # break the sort; ID_COLUMN aliases that constant.
    assert ID_COLUMN == "ID"
    assert ID_COLUMN not in [label for label, _ in PROCESSING_VARIABLES]


async def test_fetched_sequences_share_a_role_in_the_role_table(user: User, fake_agent) -> None:
    # The page wires the role table to the grouping function of the selector's table.
    await user.open("/sequences")
    selector = _selector(user)
    role_table = next(iter(user.find(RoleCastTable).elements))
    # Runs 1 and 2 are one sequence under different titles; run 3 has the title of run 1 in another sequence.
    runs = [_run(3, "a", first_run=3), _run(2, "b", first_run=1), _run(1, "a", first_run=1)]
    await _load(selector, fake_agent, runs)
    _stub_group_selection(selector, 0, 1)
    await selector._on_selection_change(USER_SELECTION)
    await selector._on_fetch()

    assert [(row["ID"], row["Group"]) for row in role_table.table.options["rowData"]] == [(3, 3), (2, 1), (1, 1)]

    async def _selected_rows():
        return [{"ID": 1, "Name": "a"}]

    role_table.table.get_selected_rows = _selected_rows
    await role_table._on_assign(MeasurementType.BACKGROUND)

    roles = {row["ID"]: row["_role"] for row in role_table.table.options["rowData"]}
    assert roles == {3: "sample", 2: "background", 1: "background"}
