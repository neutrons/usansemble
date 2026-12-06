"""Tests of the recordings of ONCat responses in ``tests/data/oncat`` and of how ``RecordedAgent`` answers requests
that no recording can serve."""

import re

import pytest
from conftest import RECORDINGS_DIRECTORY
from pyoncatng.core.records import RecordedAgent, RecordingNotFoundError, read_recording, recording_name

RECORDINGS = sorted(RECORDINGS_DIRECTORY.glob("*.json.gz"))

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


def test_recording_of_ipts_38077_is_present() -> None:
    # Without this check, the content test passes on an empty directory.
    assert (RECORDINGS_DIRECTORY / recording_name("SNS", "USANS", "IPTS-38077")).is_file()
    assert len(RecordedAgent(RECORDINGS_DIRECTORY).Run.list(**IPTS_38077)) == 104


@pytest.mark.parametrize("path", RECORDINGS, ids=lambda path: path.name)
def test_recording_content(path) -> None:
    runs = read_recording(path)["runs"]

    assert runs
    for run in runs:
        for category in (run.get("datafiles") or {}).values():
            entry = ((category or {}).get("metadata") or {}).get("entry") or {}
            assert not [key for key in entry if PERSONAL_ENTRY_KEY.fullmatch(key)]


@pytest.mark.parametrize("request_", WRONG_REQUESTS)
def test_wrong_request_raises(request_) -> None:
    with pytest.raises(RecordingNotFoundError):
        RecordedAgent(RECORDINGS_DIRECTORY).Run.list(**request_)


@pytest.mark.parametrize("request_", WRONG_REQUESTS)
def test_wrong_request_is_empty_when_missing_is_empty(request_) -> None:
    assert RecordedAgent(RECORDINGS_DIRECTORY, on_missing="empty").Run.list(**request_) == []
