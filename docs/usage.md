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
fetched sequence of runs, called a group, is assigned the role it plays in the
reduction: sample, background or empty cell. The widget is a resizable card
with two grids side by side. The group grid, on the left, has one row per
group. The run grid, on the right, shows the runs of the selected groups.

The group grid has these columns, by decreasing FirstRun:

1. **FirstRun**, the first run of the sequence, which identifies the group.
2. **Title**, the title of the first run.
3. **Name**, which starts as the Title and can be edited.
4. **Role**, set with the buttons below the card.
5. **Thickness (cm)**, which starts at 0.1 and can be edited.
6. **Transmission**, which starts at 1 and can be edited.

The run grid is empty without a selection. Its columns are ID, **Excluded** (a
checkbox), Start Time and Total Counts, and also FirstRun and Title while
several groups are selected. A run row takes the color of the role of its
group, and an excluded run is shown in gray.

1. Click **Fetch Runs** in the `RunsSelector` to add the highlighted sequences
   to the role table. Each fetch adds groups; groups already in the table stay,
   with their role and values. A new group starts as a sample. A run keeps its
   group for good. Runs outside any sequence, that is with a FirstRun of `-1`,
   `0` or none, are skipped, and the status line says how many.
2. Select groups in the group grid: click selects one group, Ctrl/Cmd+click
   toggles a group, and Shift+click selects a range.
3. Click **Set as Background**, **Set as Empty Cell** or **Set as Sample** to
   assign that role to every selected group. The selection is kept.
4. Double-click a Name, Thickness or Transmission cell to edit it (F2 or Enter
   also start an edit). The thickness is a number greater than 0, in cm. The
   transmission is a number greater than 0 and at most 1. A value that is not
   accepted is replaced by the previous one, and the status line says why. The
   spaces around a name are removed, an empty name returns to the Title, and a
   name that another group has is accepted with a warning.
5. Tick **Excluded** in the run grid to leave a run out of its group. A group
   keeps at least one included run: to drop the whole group, remove it.
6. Click **Remove Groups** to take the selected groups out of the table.

The four buttons are enabled only while the group grid has a selection. A
status line below the buttons reports how many groups were assigned or removed.
An empty cell has no thickness and always a transmission of 1, so its Thickness
cell is empty, its Transmission cell shows 1, and both are read-only. The values entered earlier are kept, and
come back when the role changes again.

Each group row is colored by its role: white for sample, pale amber for
background and light green for empty cell.

Exporting the `usansred` JSON configuration is planned for a subsequent
iteration.
