"""Tests for the ``RoleCast`` role assignment model.

The model has no NiceGUI calls, so these tests need no ``user`` fixture. Input
rows have the shape ``RunsSelector`` hands to ``on_runs_fetched`` callbacks.
"""

import pytest
from pyoncatng import by_pv

from usansemble import role_cast
from usansemble.enums import MeasurementType
from usansemble.role_cast import DEFAULT_IGNORED_KEYS, AddedRuns, RoleCast
from usansemble.widgets import runs_selector

_RUN_ITSELF = object()


def _row(run_id, title: str = "scan", first_run=_RUN_ITSELF) -> dict:
    """A fetched row as ``RunsSelector`` emits it, with an integer FirstRun, or ``None`` for a run without one.

    The first run defaults to the run itself.
    """
    return {
        "ID": run_id,
        "Title": title,
        "FirstRun": run_id if first_run is _RUN_ITSELF else first_run,
        "Start Time": "2020-11-23T20:31:23.874765-05:00",
        "Total Counts": 261607,
    }


def _cast(*first_runs: int) -> RoleCast:
    """A cast of one group per given first run, each of a single run titled after it."""
    cast = RoleCast(by_pv("FirstRun"))
    cast.add_runs([_row(run_id, title=f"title {run_id}") for run_id in first_runs])
    return cast


def _roles(cast: RoleCast) -> dict:
    return {group.key: group.role for group in cast.assignments}


def _runs(cast: RoleCast) -> dict:
    return {group.key: [run.run_number for run in group.runs] for group in cast.assignments}


def _sequences() -> RoleCast:
    """Two sequences of three runs each, plus a run that is a sequence of its own."""
    cast = RoleCast(by_pv("FirstRun"))
    cast.add_runs(
        [_row(n, title="cure", first_run=10) for n in (10, 11, 12)]
        + [_row(n, title="empty", first_run=20) for n in (20, 21, 22)]
        + [_row(30, title="align")]
    )
    return cast


def test_columns_agree_with_runs_selector() -> None:
    assert role_cast.ID_COLUMN == runs_selector.ID_COLUMN
    assert role_cast.TITLE_COLUMN == runs_selector.TITLE_COLUMN
    assert role_cast.FIRST_RUN_COLUMN == runs_selector.FIRST_RUN_COLUMN


def test_new_cast_is_empty() -> None:
    cast = RoleCast(by_pv("FirstRun"))
    assert cast.assignments == []
    assert cast.group_rows() == []


def test_add_runs_creates_one_group_with_all_its_runs() -> None:
    cast = RoleCast(by_pv("FirstRun"))

    added = cast.add_runs([_row(n, title=f"scan {n}", first_run=50387) for n in (50389, 50387, 50388)])

    assert added == AddedRuns(keys=[50387], skipped=0)
    (group,) = cast.assignments
    assert group.key == 50387
    assert [run.run_number for run in group.runs] == [50389, 50388, 50387]
    assert group.role is MeasurementType.SAMPLE
    assert (group.thickness, group.transmission) == (0.1, 1.0)


def test_title_is_that_of_the_earliest_run_and_the_name_starts_as_the_title() -> None:
    cast = RoleCast(by_pv("FirstRun"))

    cast.add_runs([_row(12, "late", first_run=10), _row(10, "first", first_run=10), _row(11, "middle", first_run=10)])

    (group,) = cast.assignments
    assert (group.title, group.name) == ("first", "first")


@pytest.mark.parametrize("title", [None, "", " "])
def test_a_group_without_a_title_has_an_empty_title_and_name(title) -> None:
    cast = RoleCast(by_pv("FirstRun"))
    missing = {key: value for key, value in _row(3).items() if key != "Title"}

    cast.add_runs([_row(2, title=title), missing])

    assert [(group.key, group.title, group.name) for group in cast.assignments] == [(3, "", ""), (2, "", "")]


def test_runs_follow_their_group_not_their_title() -> None:
    cast = RoleCast(by_pv("FirstRun"))
    # Runs 1 and 2 belong to the sequence of run 1, whatever their titles; run 3 starts another
    # sequence under the title of run 1.
    cast.add_runs([_row(1, "a", first_run=1), _row(2, "b", first_run=1), _row(3, "a", first_run=3)])

    assert _runs(cast) == {3: [3], 1: [2, 1]}


def test_groups_are_ordered_by_decreasing_key() -> None:
    cast = _cast(10, 30, 20)
    assert [group.key for group in cast.assignments] == [30, 20, 10]
    assert [row["FirstRun"] for row in cast.group_rows()] == [30, 20, 10]


def test_groups_are_ordered_numerically() -> None:
    cast = RoleCast(by_pv("FirstRun"))
    cast.add_runs([_row(9), _row(10)])
    assert [group.key for group in cast.assignments] == [10, 9]


def test_a_new_group_is_added_in_order_among_the_present_ones() -> None:
    cast = _cast(10, 30)
    cast.add_runs([_row(20)])
    assert [group.key for group in cast.assignments] == [30, 20, 10]


@pytest.mark.parametrize("key", [-1, 0, None])
def test_runs_outside_a_sequence_are_not_added_and_are_counted(key) -> None:
    cast = RoleCast(by_pv("FirstRun"))

    added = cast.add_runs([_row(1, first_run=key), _row(2, first_run=key), _row(3, first_run=3)])

    assert added == AddedRuns(keys=[3], skipped=2)
    assert [group.key for group in cast.assignments] == [3]


def test_ignored_keys_default_to_none_zero_and_minus_one() -> None:
    assert DEFAULT_IGNORED_KEYS == {None, 0, -1}


def test_ignored_keys_are_a_parameter() -> None:
    cast = RoleCast(by_pv("FirstRun"), ignored_keys=[7])

    added = cast.add_runs([_row(1, first_run=7), _row(2, first_run=-1), _row(3, first_run=None)])

    assert added == AddedRuns(keys=[-1, None], skipped=1)
    assert {group.key for group in cast.assignments} == {-1, None}


def test_float_keys_equal_to_an_ignored_key_are_ignored() -> None:
    cast = RoleCast(by_pv("FirstRun"))
    assert cast.add_runs([_row(1, first_run=-1.0), _row(2, first_run=0.0)]).skipped == 2


def test_runs_with_a_nan_first_run_are_ignored_like_runs_without_one() -> None:
    cast = RoleCast(by_pv("FirstRun"))
    added = cast.add_runs([_row(1, first_run=float("nan")), _row(2, first_run=float("nan")), _row(3, first_run=None)])
    assert added == AddedRuns(keys=[], skipped=3)


@pytest.mark.parametrize("key", [(1, 2), [1, 2], {"a": 1}, {1, 2}, b"ab"], ids=lambda key: type(key).__name__)
def test_a_key_that_is_not_a_scalar_is_taken_as_none(key) -> None:
    # The grouped table gives such a key to the group None, and the cast must agree with it. An
    # unhashable key would otherwise raise TypeError, and a tuple would form a group of its own.
    cast = RoleCast(lambda row: key if row["ID"] != 3 else None)
    assert cast.add_runs([_row(1), _row(2), _row(3)]) == AddedRuns(keys=[], skipped=3)


def test_add_runs_again_leaves_a_present_group_as_it_is() -> None:
    cast = _sequences()
    cast.assign([10], MeasurementType.BACKGROUND)

    # Run 13 belongs to group 10, but a present group never gains a run.
    added = cast.add_runs([_row(n, title="cure", first_run=10) for n in (10, 11, 12, 13)] + [_row(40)])

    assert added == AddedRuns(keys=[40], skipped=0)
    assert _runs(cast)[10] == [12, 11, 10]
    assert _roles(cast)[10] is MeasurementType.BACKGROUND


def test_add_runs_again_keeps_the_existing_name_and_title() -> None:
    cast = RoleCast(by_pv("FirstRun"))
    cast.add_runs([_row(1, title="first")])
    cast.add_runs([_row(1, title="retitled")])
    (group,) = cast.assignments
    assert (group.title, group.name) == ("first", "first")


def test_add_runs_returns_the_added_groups() -> None:
    cast = RoleCast(by_pv("FirstRun"))
    assert cast.add_runs([_row(1), _row(3), _row(2)]).keys == [3, 2, 1]
    assert cast.add_runs([_row(2), _row(3)]).keys == []
    assert cast.add_runs([]) == AddedRuns(keys=[], skipped=0)


def test_a_repeated_run_in_one_fetch_is_added_once() -> None:
    cast = RoleCast(by_pv("FirstRun"))
    cast.add_runs([_row(1, "a", first_run=1), _row(1, "b", first_run=1)])
    assert _runs(cast) == {1: [1]}
    assert cast.assignments[0].title == "a"


def test_run_numbers_given_as_strings_are_integers() -> None:
    cast = RoleCast(by_pv("FirstRun"))
    cast.add_runs([_row("9", first_run=9), _row("10", first_run=9)])
    assert _runs(cast) == {9: [10, 9]}


def test_the_fetched_rows_are_copied() -> None:
    cast = RoleCast(by_pv("FirstRun"))
    row = _row(1)
    cast.add_runs([row])

    row["Title"] = "changed"
    cast.assignments[0].runs[0].row["Title"] = "changed"

    assert cast.assignments[0].runs[0].row["Title"] == "scan"


def test_assign_overwrites_and_returns_to_sample() -> None:
    cast = _cast(1, 2, 3)

    cast.assign([2, 3], MeasurementType.BACKGROUND)
    cast.assign([3], MeasurementType.EMPTY_CELL)
    assert _roles(cast) == {
        1: MeasurementType.SAMPLE,
        2: MeasurementType.BACKGROUND,
        3: MeasurementType.EMPTY_CELL,
    }

    cast.assign([2, 3], MeasurementType.SAMPLE)
    assert set(_roles(cast).values()) == {MeasurementType.SAMPLE}


def test_assign_returns_the_keys_by_decreasing_key() -> None:
    cast = _sequences()
    assert cast.assign([10, 30], MeasurementType.EMPTY_CELL) == [30, 10]
    assert _roles(cast) == {
        30: MeasurementType.EMPTY_CELL,
        20: MeasurementType.SAMPLE,
        10: MeasurementType.EMPTY_CELL,
    }


def test_assign_accepts_any_iterable() -> None:
    cast = _cast(1, 2)
    cast.assign((n for n in [1, 2]), MeasurementType.BACKGROUND)
    assert set(_roles(cast).values()) == {MeasurementType.BACKGROUND}


def test_assign_compares_group_keys_exactly() -> None:
    # The grouping function is a parameter, so the cast can group by title as well as by first run.
    cast = RoleCast(by_pv("Title"))
    cast.add_runs([_row(1, title="cure"), _row(2, title="Cure"), _row(3, title="cure ")])

    assert cast.assign(["cure"], MeasurementType.BACKGROUND) == ["cure"]
    assert _roles(cast) == {
        "cure ": MeasurementType.SAMPLE,
        "cure": MeasurementType.BACKGROUND,
        "Cure": MeasurementType.SAMPLE,
    }


def test_the_grouping_function_decides_which_runs_share_a_group() -> None:
    rows = [_row(1, title="cure", first_run=1), _row(2, title="cure", first_run=2), _row(3, "align", first_run=1)]

    by_title = RoleCast(by_pv("Title"))
    by_title.add_runs(rows)
    by_first_run = RoleCast(by_pv("FirstRun"))
    by_first_run.add_runs(rows)

    assert _runs(by_title) == {"cure": [2, 1], "align": [3]}
    assert _runs(by_first_run) == {2: [2], 1: [3, 1]}


def test_assign_unknown_group_raises_and_changes_nothing() -> None:
    cast = _sequences()

    with pytest.raises(KeyError, match="99"):
        cast.assign([10, 99], MeasurementType.BACKGROUND)

    assert set(_roles(cast).values()) == {MeasurementType.SAMPLE}


def test_assign_nothing_changes_nothing() -> None:
    cast = _sequences()
    assert cast.assign([], MeasurementType.BACKGROUND) == []
    assert set(_roles(cast).values()) == {MeasurementType.SAMPLE}


def test_remove_removes_the_groups_with_all_their_runs() -> None:
    cast = _sequences()
    cast.assign([20], MeasurementType.BACKGROUND)

    removed = cast.remove([10, 30])

    assert removed == [30, 10]
    assert _runs(cast) == {20: [22, 21, 20]}
    assert _roles(cast) == {20: MeasurementType.BACKGROUND}


def test_remove_unknown_group_raises_and_removes_nothing() -> None:
    cast = _cast(1, 2)

    with pytest.raises(KeyError, match="99"):
        cast.remove([1, 99])

    assert list(_roles(cast)) == [2, 1]


def test_remove_nothing_removes_nothing() -> None:
    cast = _cast(1)
    assert cast.remove([]) == []
    assert list(_roles(cast)) == [1]


def test_removed_group_added_again_starts_with_the_defaults() -> None:
    cast = _sequences()
    cast.assign([10], MeasurementType.EMPTY_CELL)
    cast.remove([10])

    cast.add_runs([_row(n, title="cure", first_run=10) for n in (10, 11, 12)])

    assert _roles(cast)[10] is MeasurementType.SAMPLE
    assert _runs(cast)[10] == [12, 11, 10]


def test_assignments_are_copies() -> None:
    cast = _cast(1)
    cast.assignments[0].role = MeasurementType.BACKGROUND
    cast.assignments[0].runs.clear()
    assert _roles(cast) == {1: MeasurementType.SAMPLE}
    assert _runs(cast) == {1: [1]}


def test_group_rows_project_the_groups() -> None:
    cast = _cast(1, 2)
    cast.assign([1], MeasurementType.EMPTY_CELL)

    assert cast.group_rows() == [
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
            "Role": "empty cell",
            "Thickness": 0.1,
            "Transmission": 1.0,
            "_role": "empty_cell",
        },
    ]


def test_group_rows_are_copies() -> None:
    cast = _cast(1)
    cast.group_rows()[0]["_role"] = "background"
    assert cast.group_rows()[0]["_role"] == "sample"
