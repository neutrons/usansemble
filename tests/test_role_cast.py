"""Tests for the ``RoleCast`` role assignment model.

The model has no NiceGUI calls, so these tests need no ``user`` fixture. Input
rows have the shape ``RunsSelector`` hands to ``on_runs_fetched`` callbacks.
"""

import pytest
from pyoncatng import by_pv

from usansemble import role_cast
from usansemble.enums import MeasurementType
from usansemble.role_cast import (
    DEFAULT_IGNORED_KEYS,
    EMPTY_CELL_ERROR,
    LAST_INCLUDED_RUN_ERROR,
    THICKNESS_ERROR,
    TRANSMISSION_ERROR,
    AddedRuns,
    RoleCast,
)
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
            "Thickness": None,
            "Transmission": 1.0,
            "_role": "empty_cell",
        },
    ]


def test_group_rows_are_copies() -> None:
    cast = _cast(1)
    cast.group_rows()[0]["_role"] = "background"
    assert cast.group_rows()[0]["_role"] == "sample"


def _values(cast: RoleCast, key) -> tuple:
    group = next(group for group in cast.assignments if group.key == key)
    return group.name, group.thickness, group.transmission


@pytest.mark.parametrize("value", [0.3, 1, "0.25", " 2 ", "1e-3", 1e6])
def test_set_thickness_accepts_a_finite_number_above_zero(value) -> None:
    cast = _cast(1)
    cast.set_thickness(1, value)
    assert _values(cast, 1)[1] == float(value)


@pytest.mark.parametrize(
    "value",
    [
        0,
        0.0,
        -1,
        "-0.5",
        float("nan"),
        float("inf"),
        "inf",
        "nan",
        "",
        " ",
        "abc",
        None,
        True,
        [1],
        {},
        1j,
        10**400,
        -(10**400),
    ],
)
def test_set_thickness_rejects_anything_else_and_keeps_the_value(value) -> None:
    cast = _cast(1)
    cast.set_thickness(1, 0.4)

    with pytest.raises(ValueError, match=THICKNESS_ERROR):
        cast.set_thickness(1, value)

    assert _values(cast, 1)[1] == 0.4


def test_set_thickness_keeps_the_value_as_typed() -> None:
    cast = _cast(1)
    cast.set_thickness(1, "0.123456789012")
    assert _values(cast, 1)[1] == 0.123456789012


@pytest.mark.parametrize("value", [0.5, 1, 1.0, "0.9", 1e-6])
def test_set_transmission_accepts_a_number_above_zero_and_at_most_one(value) -> None:
    cast = _cast(1)
    cast.set_transmission(1, value)
    assert _values(cast, 1)[2] == float(value)


@pytest.mark.parametrize(
    "value", [0, -0.1, 1.0000001, 1.5, 2, float("nan"), float("inf"), "", "abc", None, False, 10**400]
)
def test_set_transmission_rejects_anything_else_and_keeps_the_value(value) -> None:
    cast = _cast(1)
    cast.set_transmission(1, 0.8)

    with pytest.raises(ValueError, match=TRANSMISSION_ERROR):
        cast.set_transmission(1, value)

    assert _values(cast, 1)[2] == 0.8


def test_set_thickness_and_transmission_of_an_unknown_group_raise_key_error() -> None:
    cast = _cast(1)
    with pytest.raises(KeyError):
        cast.set_thickness(2, 0.3)
    with pytest.raises(KeyError):
        cast.set_transmission(2, 0.3)


@pytest.mark.parametrize("role", [MeasurementType.SAMPLE, MeasurementType.BACKGROUND])
def test_sample_and_background_have_the_same_defaults_and_are_editable(role) -> None:
    cast = _cast(1)
    cast.assign([1], role)

    assert _values(cast, 1)[1:] == (0.1, 1.0)
    cast.set_thickness(1, 0.2)
    cast.set_transmission(1, 0.7)
    assert _values(cast, 1)[1:] == (0.2, 0.7)


def test_an_empty_cell_refuses_thickness_and_transmission_and_keeps_them() -> None:
    cast = _cast(1)
    cast.set_thickness(1, 0.3)
    cast.set_transmission(1, 0.6)
    cast.assign([1], MeasurementType.EMPTY_CELL)

    with pytest.raises(ValueError, match=EMPTY_CELL_ERROR):
        cast.set_thickness(1, 0.2)
    with pytest.raises(ValueError, match=EMPTY_CELL_ERROR):
        cast.set_transmission(1, 0.5)

    cast.assign([1], MeasurementType.SAMPLE)
    assert _values(cast, 1)[1:] == (0.3, 0.6)


def test_an_empty_cell_shows_no_thickness_and_a_transmission_of_one() -> None:
    cast = _cast(1, 2)
    cast.set_thickness(1, 0.3)
    cast.set_transmission(1, 0.6)
    cast.assign([1], MeasurementType.EMPTY_CELL)

    shown = {row["FirstRun"]: (row["Thickness"], row["Transmission"]) for row in cast.group_rows()}
    assert shown == {2: (0.1, 1.0), 1: (None, 1.0)}
    assert _values(cast, 1)[1:] == (None, 1.0)
    # The model keeps what the user entered: returning to a sample restores it.
    cast.assign([1], MeasurementType.BACKGROUND)
    assert _values(cast, 1)[1:] == (0.3, 0.6)
    assert {row["FirstRun"]: (row["Thickness"], row["Transmission"]) for row in cast.group_rows()}[1] == (0.3, 0.6)


def test_set_name_trims_the_text() -> None:
    cast = _cast(1)
    assert cast.set_name(1, "  my sample \t") is False
    assert _values(cast, 1)[0] == "my sample"


@pytest.mark.parametrize("text", ["", "   ", None])
def test_an_empty_name_returns_to_the_title(text) -> None:
    cast = _cast(1)
    cast.set_name(1, "other")

    cast.set_name(1, text)

    assert _values(cast, 1)[0] == "title 1"


def test_set_name_reports_a_name_shared_with_another_group_and_accepts_it() -> None:
    cast = _cast(1, 2)

    assert cast.set_name(2, "shared") is False
    assert cast.set_name(1, " shared ") is True

    assert [group.name for group in cast.assignments] == ["shared", "shared"]


def test_set_name_back_to_a_title_shared_by_two_groups_reports_it() -> None:
    cast = RoleCast(by_pv("FirstRun"))
    cast.add_runs([_row(1, "same"), _row(2, "same")])
    assert cast.set_name(1, "") is True


def test_set_name_of_an_unknown_group_raises_key_error() -> None:
    with pytest.raises(KeyError):
        _cast(1).set_name(2, "x")


def test_set_excluded_flags_the_run_and_includes_it_again() -> None:
    cast = _sequences()

    cast.set_excluded(11, True)
    assert [(run.run_number, run.excluded) for run in cast.assignments[2].runs] == [
        (12, False),
        (11, True),
        (10, False),
    ]

    cast.set_excluded("11", False)
    assert not any(run.excluded for group in cast.assignments for run in group.runs)


def test_set_excluded_is_idempotent() -> None:
    cast = _sequences()
    cast.set_excluded(11, True)
    cast.set_excluded(11, True)
    assert sum(run.excluded for group in cast.assignments for run in group.runs) == 1


def test_the_last_included_run_of_a_group_cannot_be_excluded() -> None:
    cast = _sequences()
    cast.set_excluded(10, True)
    cast.set_excluded(11, True)

    with pytest.raises(ValueError, match=LAST_INCLUDED_RUN_ERROR):
        cast.set_excluded(12, True)

    assert [run.excluded for run in cast.assignments[2].runs] == [False, True, True]


def test_a_group_of_one_run_cannot_exclude_it() -> None:
    cast = _cast(1)
    with pytest.raises(ValueError, match=LAST_INCLUDED_RUN_ERROR):
        cast.set_excluded(1, True)


def test_the_last_included_run_rule_is_per_group() -> None:
    cast = _sequences()
    for run_number in (10, 11):
        cast.set_excluded(run_number, True)
    cast.set_excluded(20, True)
    assert [run.excluded for run in cast.assignments[1].runs] == [False, False, True]


def test_set_excluded_of_an_unknown_run_raises_key_error() -> None:
    with pytest.raises(KeyError, match="99"):
        _sequences().set_excluded(99, True)


def test_excluded_runs_are_in_the_assignment_copies_only_as_flags() -> None:
    cast = _sequences()
    cast.set_excluded(11, True)
    cast.assignments[2].runs[1].excluded = False
    assert cast.assignments[2].runs[1].excluded is True


def test_run_rows_list_the_runs_of_the_given_groups_in_the_order_of_the_cast() -> None:
    cast = _sequences()
    cast.assign([20], MeasurementType.BACKGROUND)
    cast.set_excluded(21, True)

    rows = cast.run_rows([10, 20])

    assert [(row["ID"], row["Excluded"], row["_role"]) for row in rows] == [
        (22, False, "background"),
        (21, True, "background"),
        (20, False, "background"),
        (12, False, "sample"),
        (11, False, "sample"),
        (10, False, "sample"),
    ]
    assert rows[0] == {**_row(22, title="empty", first_run=20), "Excluded": False, "_role": "background"}


def test_run_rows_of_nothing_is_empty_and_of_an_unknown_group_raises() -> None:
    cast = _sequences()
    assert cast.run_rows([]) == []
    with pytest.raises(KeyError):
        cast.run_rows([10, 99])


def test_run_rows_are_copies_and_the_fetched_rows_stay_clean() -> None:
    cast = _sequences()
    cast.run_rows([10])[0]["Title"] = "changed"
    cast.run_rows([10])[0]["Excluded"] = True

    assert cast.assignments[2].runs[0].row == _row(12, title="cure", first_run=10)
    assert cast.run_rows([10])[0]["Title"] == "cure"
    assert cast.run_rows([10])[0]["Excluded"] is False


def test_run_row_is_the_projection_of_one_run() -> None:
    cast = _sequences()
    cast.assign([20], MeasurementType.BACKGROUND)
    cast.set_excluded(21, True)

    assert cast.run_row(21) == {**_row(21, title="empty", first_run=20), "Excluded": True, "_role": "background"}
    assert cast.run_row("11")["Excluded"] is False
    assert cast.run_row(11) == cast.run_rows([10])[1]


def test_run_row_of_an_unknown_run_raises_key_error() -> None:
    with pytest.raises(KeyError, match="99"):
        _sequences().run_row(99)
