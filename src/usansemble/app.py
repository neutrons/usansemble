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
            "Runs** to add those sequences to the role table below, one row per "
            "sequence. A new sequence starts as a sample. Select sequences in the "
            "role table to see their runs beside it, then click **Set as "
            "Background**, **Set as Empty Cell** or **Set as Sample** to assign "
            "their role. Double-click a Name, Thickness or Transmission to edit it, "
            "and tick **Excluded** to leave a run out of its sequence. "
            "**Remove Groups** removes the selected sequences. "
            "Exporting a `usansred` configuration will come next."
        )
        selector = RunsSelector(facility="SNS", instrument="USANS")
        role_table = RoleCastTable(selector.table.grouping_function)
        selector.on_runs_fetched(role_table.add_runs)
