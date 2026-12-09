"""NiceGUI main file executed by the ``user`` fixture to register test pages.

``nicegui.testing`` runs this module via ``runpy`` under the name ``__main__``,
so ``ui.run`` is reached (a ``storage_secret`` is supplied so ``app.storage.user``
works during the simulation). The page body builds the widget lazily, at request
time, so a test can patch the ONCat agent (via the ``fake_agent`` or ``recorded_agent`` fixture)
before opening the page.
"""

from nicegui import ui
from pyoncatng import by_pv

from usansemble.widgets.role_cast_table import RoleCastTable
from usansemble.widgets.role_run_table import RoleRunTable
from usansemble.widgets.runs_selector import RunsSelector


@ui.page("/runs")
def runs_page() -> None:
    # Explicit client_id avoids depending on the config-default fallback; the
    # fake_agent or recorded_agent fixture supplies the agent behind the login card.
    RunsSelector(client_id="0123456489", facility="SNS", instrument="USANS")


@ui.page("/roles")
def roles_page() -> None:
    # The role table needs no ONCat agent; tests feed it rows through add_runs. It groups runs
    # by the FirstRun column, as the application does.
    RoleCastTable(by_pv("FirstRun"))


@ui.page("/role-runs")
def role_runs_page() -> None:
    # A bare run grid, fed by the tests through set_runs.
    RoleRunTable(["ID", "FirstRun", "Title", "Start Time", "Total Counts"])


@ui.page("/sequences")
def sequences_page() -> None:
    # The wiring of the landing page: the role table groups runs as the selector's table does.
    selector = RunsSelector(client_id="0123456489", facility="SNS", instrument="USANS")
    role_table = RoleCastTable(selector.table.grouping_function)
    selector.on_runs_fetched(role_table.add_runs)


if __name__ in {"__main__", "__mp_main__"}:
    ui.run(storage_secret="test secret")
