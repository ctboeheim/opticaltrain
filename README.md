# Optical Train

A Python project for planning telescope assemblies. See [DESIGN.md](DESIGN.md) for the design and open questions.

## Local development

From the repository root, use Python 3.11 or newer with the standard library SQLite module.

```sh
python3 -m venv ~/venvs/opticaltrain
source ~/venvs/opticaltrain/bin/activate
python -m pip install -e .
```

## Build an optical train

Run `python -m scripts.stack_builder` from the project root with the environment
active. Both desktop applications accept an optional SQLite file path.

- Choose an existing stack or click New. Duplicate copies the current draft,
  including edits, under a new name. Save writes the selected stack. Delete
  removes only that stack and its placements.
- Choose **Diagram** to open or bring forward a separate, resizable window.
  The placement table and catalog stay in the builder.
  Click a part or use the left/right arrows to select it, and double-click
  to edit. Hover over a joint for its status and connections. The bracket
  spans the backfocus interval. Lengths are optical contributions in mm.
  The illustration uses symbolic housings and spacing, with no ray tracing.
  Close the diagram independently. The builder remembers its size, position
  and whether it was open when the builder closed.
  Use `python -m scripts.stack_builder --diagram` to open both windows.
- Select an upper row, choose before or after, then select a catalog part and
  click Insert. Compatible only checks both neighbors and offers Insert flipped
  when a reversible part fits only in reverse. Disable it to place an unverified part.
- Use Up, Down, Flip and Remove to edit placements. The joint column describes
  the connection to the preceding row. Hover for the reason or matching pairs.
  Stock shows the total shortage for each overused part.
- Set **Backfocus (mm)** in the component editor for a telescope, reducer or
  other reference component. Entering a requirement assigns the Start role.
  Leave it blank for an unknown requirement. Set the sensor role to End.
- **Auto planes** picks the last End and nearest upstream Start. Before a
  sensor is inserted, the last Start supplies a provisional target. Choosing
  either plane manually pins the pair until Auto planes is checked again.
- **Auto target** uses the selected Start’s requirement. Type a different
  target to override it for this stack, then Save. Check Auto target again
  to clear the override. New stacks start with both options enabled.
- Actual distance excludes the Start and includes the End. Δ is actual minus
  target. Missing requirements leave the automatic target unset. Total
  length includes all parts.
- Double-click a component in either pane to edit its shared definition.
  Component saves take effect immediately and independently of stack saves.
  This first editor handles flat stacks. It does not check physical clearance.

## Browse components

With the environment active, run `python -m scripts.catalog` from this directory.
The PySide6 browser reads `data/opticaltrain.sqlite` and writes on Save or confirmed deletion. Supply another
database path as an optional argument. On a fresh checkout, import the
Backfocus JSON first using the instructions below.

Press Cmd+F on macOS or Ctrl+F elsewhere to search. Try `zwo 21 m42`.
Terms can occur in any order. Combine them with the brand, type and ownership
filters. Click a heading to sort or select a row to inspect its stored connections
and notes. Asterisks mark default pitches. A− and A+ adjust the table text.
Window geometry, column widths and text size are saved on close.

Both windows open **My Catalog**. Use **New** beside the catalog selector for a blank part or **Duplicate**
to start with an existing part’s specifications. Each new record starts with
Owned set to zero for planning. Delete is blocked for parts used in saved
stacks or the current builder draft.

Select **Backfocus · Read only** in the catalog menu to search the full
reference list. Double-click a row or choose **Copy to My Catalog**, review
the specifications and save. This creates an independent local part. Only
local parts can be inserted into stacks.

In My Catalog, double-click a component or select it and click Edit. Use + Add connection
for coexisting threads and − to remove a connection. A blank pitch uses the
displayed default where available. Leave measurements blank for unknown.
Save updates the shared component in all referencing stacks. Cancel or Esc
discards edits. Rebuilding from Backfocus discards local edits.

## Layout

- `data/` holds the local SQLite database and its companion files. Git ignores the contents except for the directory placeholder.
- `lib/` holds reusable classes in separate modules by concern.
- `scripts/` holds top-level entry points. Run them from the repository root with `python -m scripts.<module_name>` so they can import from `lib`.

## Using the model

```python
from lib import Component, Stack

spacer = Component("M42 spacer", optical_length=10, mass=16, qty=1)
train = Stack("Imaging", [spacer, spacer])
assert train.length() == 20
assert train.shortages() == {spacer: 1}
spacer.mass_g = 20
assert train.mass() == 40
```

Reuse the same component instance across stacks. Assign arrays of connection strings to
`tel` and `cam` and check `train.joints()` for compatibility in optical order.
Lengths use millimetres and masses use grams. Unknown totals return `None`.
Run the tests with `python -m unittest discover -v`.

## Import Backfocus JSON

From the project root with the environment active, preview the conversion,
then choose a new database path to save it.

```sh
python -m scripts.import_backfocus ../backfocus/backfocus_data.json
python -m scripts.import_backfocus ../backfocus/backfocus_data.json -o data/opticaltrain.sqlite
```

For an existing single-catalog database, close the app and run the following
once with the original source. A sibling `opticaltrain.before-catalog-split.sqlite`
backup is created before the split. Owned, edited, unmatched and stack-linked
parts stay in My Catalog.

```sh
python -m scripts.import_backfocus ../backfocus/backfocus_data.json -o data/opticaltrain.sqlite --migrate
```

To update just the Backfocus list while preserving My Catalog and all stacks, run

```sh
python -m scripts.import_backfocus ../backfocus/backfocus_data.json -o data/opticaltrain.sqlite --refresh-reference
```

To **discard local changes and stacks** and recreate all five tables, run

```sh
python -m scripts.import_backfocus ../backfocus/backfocus_data.json -o data/opticaltrain.sqlite --rebuild
```

Without an explicit mode, an existing output file is protected.

For in-memory use, call `lib.backfocus.load_backfocus(path)`. Its result
contains components, connection observations, stacks, configuration settings and warnings.
To save the audit and warnings separately, supply a new report filename.
Omit the database output option to leave the live database untouched.

```sh
python -m scripts.import_backfocus ../backfocus/backfocus_data.json --report data/import-report.md
```

- Match exact brand and name. For duplicates prefer the fewest specification
  differences, then owned stock, then the fewest remaining differences.
  Ambiguous, missing and ghost entries get separate definitions with zero stock.
- Shared catalog values take precedence. Review the import report for discrepancies.
  Each placement records the stack ID, zero-based position, component ID and flip flag.
  Stack settings retain the original target, indices and notes.
- Lengths and masses are stored in mm and g regardless of display preferences.
  The importer keeps unspecified metric pitches blank. It interprets the
  standard SC and CS labels as SCT:24 and CS:32 in threads per inch.
- For 1.25-inch and 2-inch fittings the importer assumes Backfocus uses
  reversed barrel/sleeve genders except on eyepieces. Check custom parts.
  The SQLite snapshot represents flat Backfocus configurations only.

## Connection arrays

```python
from lib import Component, Stack

adapter = Component("Adapter", cam=["M48:0.75:male", "M42:0.75:female"])
camera = Component("Camera", tel=["M42:0.75:male"])
joint = Stack("Example", [adapter, camera]).joints()[0]
assert joint.match.pairs == (("M42:0.75:female", "M42:0.75:male"),)
```

Each end is a JSON array of `interface:pitch:gender` strings. An empty array
means no recorded interface. `M42::female` uses the M42 default and `M42::`
also lacks gender. `Eyepiece125::male` describes an unthreaded insertion barrel.
Run `python -m scripts.extract_mechs` to read the source audit. The report
combines Backfocus connection counts with the default standards from the importer. Each label has one default standard.
`Connection.pitch` retains the supplied value. `effective_pitch()` resolves a
blank metric pitch from the project database, or the seed defaults before
database creation. Explicit pitches override defaults. Missing defaults leave
thread compatibility unknown. Rebuilding restores the seed defaults.
See [MECHS.md](MECHS.md) for the source counts.

## macOS launcher

Double-click Optical Train on the Desktop or open it from ~/Applications.
To pin it, Control-click its running Dock icon and select Options → Keep in Dock.

For a fresh installation with the project venv and Xcode Command Line Tools
installed, run `./macos/install.sh`. It builds and locally signs a native launcher
and creates the Desktop shortcut if available. The app loads the current project
code at launch. Keep the project and ~/venvs/opticaltrain in place. After moving
the project or changing Python minor versions, move the old app out of
~/Applications and rerun the installer.
