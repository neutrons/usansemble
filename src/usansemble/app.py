"""The usansemble single-page app.

The page mounts a :class:`~usansemble.widgets.runs_selector.RunsSelector`, so a
user can sign in to ONCat and pick a USANS experiment's runs, above a
:class:`~usansemble.widgets.role_cast_table.RoleCastTable` that receives the
fetched runs for role assignment. These are the first two steps of the intended
assemble-config wizard (sign in / pick runs -> assign roles -> export usansred
JSON); the export step lands once its widget is built.
"""

from nicegui import ui

from usansemble.widgets.role_cast_table import RoleCastTable
from usansemble.widgets.runs_selector import RunsSelector

# Width cap of the page. It leaves room for the group grid and the run grid side by side, in the table of
# sequences and in the role table.
PAGE_MAX_WIDTH = "1480px"


@ui.page("/")
def index() -> None:
    """The landing page: a titled RunsSelector feeding a RoleCastTable."""
    with ui.column().classes("q-pa-md").style(f"width: 100%; max-width: {PAGE_MAX_WIDTH}"):
        ui.label("usansemble").classes("text-h5")
        ui.markdown(
            "Sign in to ONCat, then enter an IPTS number (e.g. **38077**) and click "
            "**Load** to fetch its USANS runs, shown one row per sequence. Use the "
            "table's selection gestures to choose sequences, then click **Fetch "
            "Runs** to add every run of those sequences to the role table below. A new "
            "run starts as a sample, or with the role of the "
            "runs already there from the same sequence: select runs in the role table "
            "and click **Set as Background** or **Set as Empty Cell** to reassign "
            "them, or **Set as Sample** to reassign them back. Each of these "
            "buttons reassigns every run of the sequence of a selected run. "
            "**Remove Runs** removes only the selected runs. "
            "Exporting a `usansred` configuration will come next."
        )
        selector = RunsSelector(facility="SNS", instrument="USANS")
        role_table = RoleCastTable(selector.table.grouping_function)
        selector.on_runs_fetched(role_table.add_runs)
