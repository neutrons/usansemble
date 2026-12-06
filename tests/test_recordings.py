"""Tests of the recordings of ONCat responses in ``tests/data/oncat`` and of how ``RecordedAgent`` answers requests
that no recording can serve."""

import re

import pytest
from pyoncatng.core.records import RecordedAgent, RecordingNotFoundError, read_recording, recording_name

# Entries such as ``user1`` hold the name and the facility user ID of a member of the experiment team.
PERSONAL_ENTRY_KEY = re.compile(r"user\d+")

IPTS_38077 = {"facility": "SNS", "instrument": "USANS", "experiment": "IPTS-38077"}

# Requests that no recording serves: a wrong IPTS, a wrong instrument, a wrong facility, and a bare number.
WRONG_REQUESTS = [
    pytest.param({**IPTS_38077, "experiment": "IPTS-99999"}, id="wrong-ipts"),
    pytest.param({**IPTS_38077, "instrument": "CNCS"}, id="wrong-instrument"),
    pytest.param({**IPTS_38077, "facility": "HFIR"}, id="wrong-facility"),
    pytest.param({**IPTS_38077, "experiment": "38077"}, id="bare-number"),
]


def test_recording_of_ipts_38077_is_present(recordings_directory) -> None:
    # Without this check, the content test passes on an empty directory.
    assert (recordings_directory / recording_name("SNS", "USANS", "IPTS-38077")).is_file()
    assert len(RecordedAgent(recordings_directory).Run.list(**IPTS_38077)) == 104


def test_recording_content(recordings_directory) -> None:
    paths = sorted(recordings_directory.glob("*.json.gz"))

    assert paths
    for path in paths:
        runs = read_recording(path)["runs"]
        assert runs, path.name
        for run in runs:
            for category in (run.get("datafiles") or {}).values():
                entry = ((category or {}).get("metadata") or {}).get("entry") or {}
                assert not [key for key in entry if PERSONAL_ENTRY_KEY.fullmatch(key)], path.name


@pytest.mark.parametrize("request_", WRONG_REQUESTS)
def test_wrong_request_raises(request_, recordings_directory) -> None:
    with pytest.raises(RecordingNotFoundError):
        RecordedAgent(recordings_directory).Run.list(**request_)


@pytest.mark.parametrize("request_", WRONG_REQUESTS)
def test_wrong_request_is_empty_when_missing_is_empty(request_, recordings_directory) -> None:
    assert RecordedAgent(recordings_directory, on_missing="empty").Run.list(**request_) == []
