"""A composite NiceGUI widget: sign in to ONCat and browse an experiment's runs.

``RunsSelector`` packages the arrangement that pyoncatng's grouped-table demo wires up
inline -- an :class:`~pyoncatng.widgets.login.OncatLogin` card above an
:class:`~pyoncatng.widgets.iptsrungroupfrozentable.IPTSRunGroupFrozenTable` -- as a single
reusable widget. The user signs in, types an IPTS number, and the table fills with that
experiment's runs for a fixed facility/instrument (USANS by default), one row per sequence: the
runs of one USANS sequence share the value of the process variable ``BL1A:CS:Scan:USANS:FirstRun``,
the number of the first run of the sequence. The columns are FirstRun, Title (the title of the
earliest run of the sequence), Last (the highest run number) and Size (the number of runs).

It is the first building block of usansemble: later steps of the config-assembly flow consume
the authenticated agent and the runs selected here. Groups are selected with AG Grid's stock
click gestures (click/Ctrl+click/Shift+click); the table reads the selection back as the runs
of the selected groups (``selected_source_rows()``).

A **Fetch Runs** button below the table captures the runs of the selected groups. They are
sorted by decreasing run number before being stored, the order in which ONCat lists the runs.
Consumers read them through :attr:`RunsSelector.fetched_runs` or subscribe with
:meth:`RunsSelector.on_runs_fetched`. Every group can be fetched, including the groups ``None``,
``0`` and ``-1`` that gather the runs outside any sequence. The table card can be resized by dragging
its bottom-right corner. A **Clear Selection** button beside the fetch button deselects all highlighted rows. Both buttons are enabled only while the
table holds a selection; clearing the selection or loading another IPTS disables them again.
"""

import copy
from collections.abc import Sequence
from typing import Any, Callable, List, Optional

from nicegui import ui
from pyoncatng import by_pv, max_id, value_of_first
from pyoncatng.configuration import get_data
from pyoncatng.widgets.iptsrungroupfrozentable import IPTSRunGroupFrozenTable

# ``IPTSRunGroupFrozenTable`` always prepends its key column (the run number) to the caller's
# processing variables, so the ID column name is not in PROCESSING_VARIABLES
# below; alias the widget's own constant to stay in step with it.
from pyoncatng.widgets.iptstable import KEY_COLUMN as ID_COLUMN
from pyoncatng.widgets.iptstable import Row
from pyoncatng.widgets.login import OncatLogin

# The row-dict key and the header of the title of a run.
TITLE_COLUMN = "Title"

# The column whose value groups the runs of one sequence. It is the row-dict key of the
# first run of the sequence and the header of the group column.
FIRST_RUN_COLUMN = "FirstRun"

PROCESSING_VARIABLES = (
    (TITLE_COLUMN, "datafiles.raw.metadata.entry.title"),
    ("Start Time", "datafiles.raw.metadata.entry.start_time"),
    ("Total Counts", "datafiles.raw.metadata.entry.total_counts"),
    # The last value of the log is the first run of the sequence, as usansred reads it. It is -1
    # or 0 for a run outside any sequence, and missing where ONCat has no statistics for the run.
    (FIRST_RUN_COLUMN, "datafiles.raw.statistics.entry.daslogs.bl1a:cs:scan:usans:firstrun.last_value"),
)

# The columns shown after the group column, in display order. The title is that of the
# earliest run of the group.
SUMMARY_COLUMNS = (
    (TITLE_COLUMN, value_of_first(TITLE_COLUMN)),
    ("Last", max_id()),
    ("Size", len),
)

# CSS that lets the user drag the bottom-right corner of the table card to resize it. The grids
# inside follow the card. ``max-width`` keeps the card within its parent, and ``min-width`` and
# ``min-height`` keep it usable.
RESIZABLE_STYLE = "resize: both; overflow: auto; max-width: 100%; min-width: 480px; min-height: 300px"

# Gesture cheat-sheet captioning the table. The gestures come from AG Grid's multi-row
# selection, and Ctrl/Cmd are both named because AG Grid treats Cmd as Ctrl on macOS.
SELECTION_HELP = (
    "Click selects a sequence · Ctrl/Cmd+click toggles · Shift+click selects a range · "
    "Fetch Runs takes every run of the selected sequences"
)

# The button capturing the selection, and the two outcomes it reports.
FETCH_BUTTON_LABEL = "Fetch Runs"
CLEAR_BUTTON_LABEL = "Clear Selection"
FETCHED_MESSAGE = "Fetched {n} run(s)."
NO_SELECTION_MESSAGE = "Select at least one sequence first."


def _copy_rows(rows: Sequence[Row]) -> List[Row]:
    """Deep-copy ``rows`` into a new list, so nothing in it is shared with the caller.

    ``IPTSRunGroupFrozenTable`` hands out its own row dictionaries, not copies, and a column
    may hold nested values such as lists. Copying them keeps a consumer from changing the
    rows of the table through the runs it fetched.
    """
    return copy.deepcopy(list(rows))


class RunsSelector(ui.column):
    """An ``OncatLogin`` card above an ``IPTSRunGroupFrozenTable``, packaged as one widget.

    Params
    ------
    client_id : str, optional
        Explicit ONCat client ID for the login card. When both ``client_id`` and
        ``key`` are omitted, the ID is read from the ``[login.oncat]`` section of
        the pyoncatng configuration (``get_data("login.oncat", "client_id")``).
    key : str, optional
        Config key used by ``OncatLogin`` to look up the client ID as
        ``<key>_id`` in the ``[login.oncat]`` section.
    facility : str, optional
        Facility passed to the ``IPTSRunGroupFrozenTable``. Defaults to ``"SNS"``.
    instrument : str, optional
        Instrument passed to the ``IPTSRunGroupFrozenTable``. Defaults to ``"USANS"``.
    table_height : str, optional
        CSS height applied to the table (AG Grid needs a concrete height).
        Defaults to ``"600px"``.
    login_orientation : str, optional
        Orientation of the login card's buttons, ``"row"`` or ``"column"``.
        Defaults to ``"row"``.
    """

    def __init__(
        self,
        *,
        client_id: Optional[str] = None,
        key: Optional[str] = None,
        facility: str = "SNS",
        instrument: str = "USANS",
        table_height: str = "600px",
        login_orientation: str = "row",
    ) -> None:
        super().__init__()
        # Fall back to the configured client ID only when the caller gives no
        # explicit credential, mirroring the tutorial's OncatLogin construction.
        if client_id is None and key is None:
            client_id = get_data("login.oncat", "client_id")
        self._client_id = client_id
        self._key = key
        self._facility = facility
        self._instrument = instrument
        self._table_height = table_height
        self._login_orientation = login_orientation
        self._fetched_runs: List[Row] = []
        self._fetch_callbacks: List[Callable[[List[Row]], None]] = []
        self._build_ui()

    # -- public integration surface ----------------------------------------

    @property
    def login(self) -> OncatLogin:
        """The embedded ONCat login card."""
        return self._login

    @property
    def table(self) -> IPTSRunGroupFrozenTable:
        """The embedded table of runs grouped by the first run of their sequence."""
        return self._table

    @property
    def agent(self):
        """The authenticated ONCat agent, for consumers to query."""
        return self._login.agent

    @property
    def fetched_runs(self) -> List[Row]:
        """The runs captured by the last **Fetch Runs**, by decreasing run number.

        Each **Fetch Runs** click replaces this with the runs of the sequences
        highlighted at the time; nothing else does. Loading another IPTS or signing out leaves
        the last capture in place, so it stays available to the later steps of
        the config-assembly flow until the user fetches again.

        Deep copies of the stored rows, so mutating the result cannot change the
        captured selection. Empty until the button is first clicked with a
        selection.
        """
        return _copy_rows(self._fetched_runs)

    def on_connection_change(self, callback: Callable[[bool], None]) -> None:
        """Register a callback fired with the connected bool on every change.

        A thin pass-through to :meth:`OncatLogin.on_connection_change` so
        consumers can react to sign-in without reaching into ``login``.
        """
        self._login.on_connection_change(callback)

    def on_runs_fetched(self, callback: Callable[[List[Row]], None]) -> None:
        """Register a callback fired with the fetched runs on every fetch.

        The callback receives the same sorted list :attr:`fetched_runs` returns.
        Callbacks are synchronous, matching ``on_connection_change``.
        """
        self._fetch_callbacks.append(callback)

    # -- UI construction ----------------------------------------------------

    def _build_ui(self) -> None:
        self.classes("w-full")
        with self:
            # The agent is created once by the login card and reused; passing it
            # to the table now is fine even though it starts disconnected -- it
            # becomes usable after sign-in.
            self._login = OncatLogin(
                client_id=self._client_id,
                key=self._key,
                orientation=self._login_orientation,
            )
            self._table = (
                IPTSRunGroupFrozenTable(
                    agent=self._login.agent,
                    grouping_function=by_pv(FIRST_RUN_COLUMN),
                    group_column=FIRST_RUN_COLUMN,
                    facility=self._facility,
                    instrument=self._instrument,
                    processing_variables=PROCESSING_VARIABLES,
                    summary_columns=SUMMARY_COLUMNS,
                )
                .classes("w-full")
                .style(f"height: {self._table_height}; {RESIZABLE_STYLE}")
            )
            self._add_selection_help()
            self._add_fetch_button()

    def _add_selection_help(self) -> None:
        """Caption the table with the click gestures it supports.

        ``IPTSRunGroupFrozenTable`` is a ``ui.card`` and NiceGUI elements are re-enterable
        context managers, so this appends the caption as the card's last child --
        below the table, inside the card.
        """
        with self._table:
            self._selection_help = ui.label(SELECTION_HELP).classes("text-xs text-gray-500")

    def _add_fetch_button(self) -> None:
        """Add the selection buttons and status line below the table.

        Built in the ``RunsSelector`` column rather than inside the table card,
        so they sit under the card. Both buttons stay disabled until the table
        has a selection; their enabling is driven by the table's
        selection-change hook.
        """
        with ui.row().classes("items-center") as self._selection_buttons:
            self._fetch_button = ui.button(FETCH_BUTTON_LABEL, on_click=self._on_fetch)
            self._fetch_button.set_enabled(False)
            self._clear_button = ui.button(CLEAR_BUTTON_LABEL, on_click=self._on_clear_selection)
            self._clear_button.set_enabled(False)
        self._fetch_status = ui.label("").classes("text-xs text-gray-500")
        self._fetch_status.set_visibility(False)
        self._table.on_selection_change(self._on_selection_change)

    # -- fetching -----------------------------------------------------------

    def _set_fetch_status(self, text: str) -> None:
        """Show (or clear, when ``text`` is empty) the fetch status line."""
        self._fetch_status.set_text(text)
        self._fetch_status.set_visibility(bool(text))

    def _update_selection_buttons(self, rows: List[Row]) -> None:
        """Set both selection buttons from the selected ``rows``.

        Both buttons are enabled while any row is highlighted. Every path that reacts to the
        selection goes through here, so the two buttons cannot drift into disagreeing about what
        is selected. No rows disables both.
        """
        self._fetch_button.set_enabled(bool(rows))
        self._clear_button.set_enabled(bool(rows))

    async def _on_selection_change(self, event: Any) -> None:
        """Enable the selection buttons only while the table has a selection.

        After every Load the table sends this callback an event with empty ``args``: the
        new table has no selection, and its grid may not be mounted in the browser yet, so
        the buttons are disabled without asking the grid. Loading another IPTS replaces the
        runs, so a selection must not survive it. Already-fetched runs are kept: they were
        captured deliberately, and the status line still describes them. The event parameter
        has no default because NiceGUI passes the event only to a callback that requires it.
        """
        if not event.args:
            self._update_selection_buttons([])
            return
        self._update_selection_buttons(await self._table.selected_source_rows())

    async def _on_clear_selection(self, _event: Any = None) -> None:
        """Deselect every highlighted row and disable fetching immediately.

        ``IPTSRunGroupFrozenTable.clear_selection()`` acts on the table the latest Load
        created, so the click needs no knowledge of the table's internals.
        """
        await self._table.clear_selection()
        self._update_selection_buttons([])

    async def _on_fetch(self, _event: Any = None) -> None:
        """Capture the selected runs, ordered by decreasing run number.

        ``selected_source_rows()`` returns the runs of the selected groups, ordered by
        group, so the rows are sorted here into the order in which ONCat lists them.
        ``int`` keeps the ordering numeric should ONCat ever report the run number as a
        string.
        """
        rows = await self._table.selected_source_rows()
        if not rows:
            # Reaching here means the enabled state was stale, so correct it and
            # report the reason. Any previously fetched runs are left intact.
            self._update_selection_buttons(rows)
            self._set_fetch_status(NO_SELECTION_MESSAGE)
            return
        self._fetched_runs = sorted(_copy_rows(rows), key=lambda row: int(row[ID_COLUMN]), reverse=True)
        self._set_fetch_status(FETCHED_MESSAGE.format(n=len(self._fetched_runs)))
        for callback in self._fetch_callbacks:
            callback(self.fetched_runs)
