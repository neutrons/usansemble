"""Shared fixtures: point pyoncatng's config loader at a bundled test INI and
inject either a scriptable fake ONCat agent or one that replays recorded ONCat responses.

usansemble reuses pyoncatng's ``OncatLogin``/``IPTSRunGroupFrozenTable``, so the ONCat wiring
under test lives in the ``pyoncatng`` package; the fixtures patch it there. The fake agents and
the patching helper come from ``pyoncatng.core.records``.
"""

import os
from pathlib import Path

import pyoncatng.configuration as configuration
import pytest
from pyoncatng.core.records import FakeAgent, RecordedAgent, patch_build_agent

TEST_CONFIG = os.path.join(os.path.dirname(__file__), "data", "configuration.ini")

# The recordings of ONCat responses. ``pixi run record-oncat`` writes here.
RECORDINGS_DIRECTORY = Path(__file__).parent / "data" / "oncat"


@pytest.fixture(autouse=True)
def _config_path(monkeypatch):
    """Point pyoncatng's configuration loader at the bundled test INI."""
    monkeypatch.setattr(configuration, "CONFIG_PATH_FILE", TEST_CONFIG)


@pytest.fixture
def recordings_directory() -> Path:
    """The directory of the recordings of ONCat responses."""
    return RECORDINGS_DIRECTORY


@pytest.fixture
def fake_agent(monkeypatch):
    """Patch pyoncatng's ``build_agent`` so widgets use a scriptable fake agent.

    ``OncatLogin`` builds its agent through ``pyoncatng.core.service.build_agent``;
    patching it makes ``RunsSelector``'s login (and the ``IPTSRunGroupFrozenTable`` it feeds)
    use the returned :class:`FakeAgent`.
    """
    return patch_build_agent(monkeypatch, FakeAgent())


@pytest.fixture
def recorded_agent(monkeypatch):
    """Patch pyoncatng's ``build_agent`` so widgets use an agent that replays recorded ONCat runs.

    The recordings are those of ``RECORDINGS_DIRECTORY``. A request without a recording raises
    :class:`pyoncatng.core.records.RecordingNotFoundError`.
    """
    return patch_build_agent(monkeypatch, RecordedAgent(RECORDINGS_DIRECTORY))
