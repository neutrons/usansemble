# Usage

Launch the app with Pixi:

```bash
pixi run start
```

This starts the NiceGUI server on <http://127.0.0.1:8080>. The console script
`usansemble` (installed with the package) and `python -m usansemble.main` are
equivalent entry points. Useful flags:

- `--host` / `--port` — interface and port to bind (default `127.0.0.1:8080`).
- `--storage-secret` — secret used to sign the per-browser cookie that persists
  your ONCat token. A development default is used when omitted; set your own for
  any real deployment.
- `--native` — open in a native desktop window instead of a browser tab.

## The RunsSelector widget

The landing page mounts a `RunsSelector`, a composite widget that packages
pyoncatng's `OncatLogin` and `IPTSRunGroupFrozenTable`:

1. Click **Connect** and approve the ONCat sign-in in your browser.
2. Type an IPTS number (e.g. `38077`) and click **Load** to fetch that
   experiment's USANS runs. The table shows one row per sequence. The runs of
   one sequence share the value of the process variable
   `BL1A:CS:Scan:USANS:FirstRun`, the number of the first run of the sequence,
   and ONCat's last value of it is used. The columns are FirstRun, Title (the
   title of the earliest run of the sequence), Last (the highest run number) and
   Size (the number of runs).
3. Select sequences in the table: click selects one sequence, Ctrl/Cmd+click
   toggles a sequence, and Shift+click selects a range. A selection always
   takes every run of a sequence. Runs outside any sequence have a FirstRun of
   `-1` or `0`, and runs without a value in ONCat have an empty one. Each of
   these values is a group like any other, with its own row.
4. Click **Clear Selection** to deselect all highlighted sequences and start
   over. This button is enabled only while the table has a selection. Clearing
   the selection disables both buttons again.
5. Click **Fetch Runs** to capture every run of the highlighted sequences,
   including the runs of the groups outside a sequence. The button stays
   disabled until the table has a selection, and the captured runs are ordered
   by decreasing run number, regardless of the order the sequences were
   selected in.
   Loading another IPTS clears the selection and disables the button again;
   the runs fetched before it are kept. Each click replaces the previous
   capture, so the widget holds exactly the runs of the sequences highlighted at
   the last click.
   The role table below adds each capture to the runs it already holds; see
   the next section.

## The RoleCastTable widget

Below the `RunsSelector`, the landing page mounts a `RoleCastTable`, where each
fetched run is assigned the role it plays in the reduction: sample, background
or empty cell. The table lists each run's ID, Name (its title, which is empty
for a run without one), Group (its FirstRun value, empty for a run without
one), Role, Thickness and Transmission, by decreasing run number. Runs with
the same Group share one role. Thickness and Transmission are empty for now.

1. Click **Fetch Runs** in the `RunsSelector` to add the highlighted runs to the
   role table. Each fetch adds runs; runs already in the table stay, with their
   role. A new run starts as a sample, unless runs of the same group, that is
   the same row of the `RunsSelector` table, are already in the table, in which
   case it takes their role.
2. Select runs in the role table: click selects one run, Ctrl/Cmd+click toggles
   a run, and Shift+click selects a range.
3. Click **Set as Background**, **Set as Empty Cell** or **Set as Sample** to
   assign that role. The runs of one sequence belong to one group, so a button
   assigns the role to every run of the group of a selected run. Runs of the
   same group therefore always have the same role, whatever their Names. The
   group of a run is its FirstRun value, compared exactly. Runs outside any
   sequence are grouped by their value too: all runs with a FirstRun of `-1`
   share one role, as do all runs with `0` and all runs without a value, across
   every IPTS fetched into the table.
4. Click **Remove Runs** to take the selected runs out of the table. Only the
   selected runs are removed; other runs of the same group stay, with their
   role.

The four buttons are enabled only while the role table has a selection. After
each click the selection is cleared, and a status line below the buttons
reports how many runs were assigned or removed.

Each row is colored by its role: white for sample, pale amber for background
and light green for empty cell.

Exporting the `usansred` JSON configuration is planned for a subsequent
iteration.
