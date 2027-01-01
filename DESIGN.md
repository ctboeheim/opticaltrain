# Optical Train

Optical Train is a local desktop application for planning a single optical path from telescope to camera or eyepiece. It checks adjacent interfaces, totals length and mass, compares spacing with a backfocus target, and identifies parts in short supply. A draft can be saved even when joints are incompatible, stock is insufficient or measurements are unknown.

This document describes the implemented design. The calibration plan and future work are separate sections. See [README.md](README.md) for installation, commands and operating instructions.

## Application structure

Python 3.11 or newer, PySide6 Qt Widgets and SQLite provide the desktop application and local storage. The domain classes and import logic have no Qt dependency.

| Layer | Modules | Responsibility |
| --- | --- | --- |
| Domain | `lib/optical_object.py`, `component.py`, `connection.py`, `stack.py` | Shared equipment definitions, orientation, compatibility, totals and stock |
| Plans | `lib/stack_plan.py` | Editable drafts, reference planes, insertion choices and transactional stack saves |
| Catalog | `lib/catalog.py`, `catalog_model.py`, `catalog_view.py`, `component_editor.py` | SQLite queries, sorting, filtering and editing shared definitions |
| Builder | `lib/stack_view.py`, `path_diagram.py`, `instruments.py` | Synchronized table and schematic views of a draft |
| Import | `lib/backfocus.py`, `database.py`, `reference_sizes.py` | Backfocus JSON conversion, schema creation, default standards and diagnostics |

The standalone catalog and stack builder have separate entry points in `scripts/`. Both use the same catalog widget. The optional [macOS launcher](macos/launcher.c) hosts Python in an app bundle and loads the builder from the project using the existing virtual environment. Qt settings retain window and display preferences separately from equipment data.

## Editing and display

### Catalog

**My Catalog** opens by default and is the sole source of stack placements. New creates a blank definition. Duplicate starts with a local definition. Both create a new UUID on Save. Quantity zero means a candidate for purchase. Deletion requires confirmation and is blocked for parts in saved stacks or the current builder draft.

**Backfocus** loads on demand. Double-click opens a copy for review with quantity zero. Saving returns to My Catalog with a new local definition. The optional `source_id` records its origin and is never used to look up specifications. Refreshing Backfocus replaces only the reference rows in one transaction. No foreign key ties a local definition to a particular version of Backfocus.

The catalog loads rows into memory through a read-only SQLite connection. A Qt table model supplies display values and numeric sort keys. A proxy combines case-insensitive, order-independent search terms with brand, type and owned-only filters. Search covers names, connections, measurements and notes. Ownership means a positive quantity.

Double-clicking a component in My Catalog or a train opens the same editor. It edits an existing record by ID, including both connection arrays, dimensions, quantity, role, backfocus, reversibility and notes. A component save commits independently of a stack save. The builder refreshes affected occurrences immediately. Discarding a draft leaves those edits in place.

### Stack builder

The upper pane shows the selected draft. The lower catalog supplies parts for insertion before or after the selected occurrence. The user can create, duplicate, rename, save or delete a stack and reorder, flip or remove occurrences. Duplicate copies the current draft under a new ID. Leaving a modified draft prompts for a decision. Deleting a stack leaves its catalog components intact.

The table and catalog stay in the builder. The optional diagram opens in a separate window and shares selection, order, orientation and calculations with the table. Each table row reports the joint with its predecessor. The diagram draws representative housings with Qt's painter, labels each end and optical length, marks each joint and brackets the backfocus interval. Thin rings remain visible even at zero extension. Click or use arrow keys to select a part. Hover for connection details. Drawing proportions are schematic and cannot establish physical clearance or optical performance.

## Identity, placement and inventory

| Object | Responsibility |
| --- | --- |
| `OpticalObject` | Common interface for `length()`, `mass()`, `tel` and `cam` |
| `Component` | One shared equipment definition with a stable ID, editable specifications and owned quantity |
| `Plan` and `Entry` | Editable flat sequence of component IDs and flip flags, with reference markers attached to individual occurrences |
| `Stack` and `Placement` | Resolved objects used for calculations. A placement combines a component with its orientation. |
| `Connection` | Canonical string value with parsing, effective pitch, mate and compatibility behavior |

Brand and name are editable labels. The builder resolves every occurrence of a given ID to the same component instance. Repeating a 10 mm spacer twice adds 20 mm. If only one is owned, the stack is short by one. The stock column shows the total shortage for each overused part. Saving alternatives reserves no inventory, so imaging and Barlow plans can share a camera.

The domain model also supports nested stacks in memory. It rejects containment cycles, expands repeated uses in order, exposes the first and last outward interfaces and checks joints across subassembly boundaries. The editor and SQLite placements support flat stacks only.

## Mechanical compatibility

Each end holds an array of `interface:pitch:gender` strings. An adapter with concentric threads might expose `["M48:0.75:male", "M42:0.75:female"]` on one end. An empty array means no recorded interface. Empty fields preserve missing data. A flip swaps whole arrays for one occurrence and retains physical genders. Only reversible components can be flipped.

- Metric diameters and pitches use millimetres. A blank pitch uses the working default for that label when available. The catalog marks assumed pitches with an asterisk. For example, `M42::male` matches `M42:0.75:female` under the supplied default and conflicts with `M42:1:female`. Explicit pitches take precedence.
- SCT and CS use threads per inch in connection strings. Their defaults are 24 and 32 respectively. The reference table expresses their pitch in mm per thread.
- Unthreaded barrels use physical gender. `Eyepiece125::male` is a 1.25-inch insertion barrel and `Eyepiece125::female` is its sleeve. Bayonets require the same mount label and opposite genders. Equal diameters alone cannot establish compatibility.
- Compare all pairs across the left placement's camera end and the right placement's telescope end. Return all compatible pairs. If none fit, an unresolved possibility yields **unknown**. Examples include missing gender, missing effective pitch, unverified bolt patterns and empty internal ends. Otherwise the joint is **incompatible**.

**Compatible only** checks both neighbors at the chosen insertion point. It prefers normal orientation and offers a flipped insertion when necessary. It finds individual candidates. It does not search for multi-part chains. A compatible joint says nothing about housing interference, rotation, cables or thread engagement. An off-axis guider contributes its inline measurements only.

## Length, mass and backfocus

Length in millimetres and mass in grams sum independently over placements. A missing measurement makes that total unknown. Zero is meaningful. Optical length represents the extension between seated reference surfaces. For example, a 4 mm thick recessed ring can add 0 mm when flush. Each component currently has one effective length regardless of which connection pair mates.

The builder separates the measured interval from its desired value. New drafts enable both automatic controls.

| Control | Automatic behavior | Manual behavior |
| --- | --- | --- |
| Auto planes | Select the last End and nearest preceding Start. Until an End exists, the last Start can supply a provisional target. | Selecting either plane pins the pair. Markers move with their occurrences and clear when those occurrences are removed. |
| Auto target | Use the selected Start component's nullable `backfocus` value. An unknown requirement leaves the target unset. | A numeric override belongs to this stack. Re-enabling Auto target clears it. |

The component editor assigns the Start role when a requirement is entered. The End role represents the sensor. Actual distance sums the placements **after Start through End**, counting the camera's flange-to-sensor offset once. For a valid interval, Δ equals actual minus target. A positive value means excess spacing. Missing measurements, missing planes or a missing target prevent a numeric comparison. Total train length remains independent of this interval.

## Storage and import

The default database is `data/opticaltrain.sqlite`. Git excludes local equipment data, generated diagnostics and app builds. The database has five application tables.

| Table | Contents |
| --- | --- |
| `components` | Primary key `objectid`, brand, name, type, optical length, mass, quantity, reversibility, backfocus role and requirement, notes, and JSON arrays `tel` and `cam`, and optional `source_id` |
| `reference_components` | Read-only Backfocus definitions with quantity fixed at zero on import. IDs may overlap local IDs. |
| `reference_sizes` | One standard per label, with kind, diameter, pitch and source. See [MECHS.md](MECHS.md) for the source audit. |
| `stacks` | Primary key `objectid`, name and JSON settings including marker indices, `auto_planes`, optional `target_backfocus` override and imported notes |
| `placements` | Primary key `(stack_id, position)`, component ID and flip flag. Positions start at zero. Both IDs are foreign keys. |

Component and stack saves compare the stored record with the original read before writing. A stale edit is rejected. Stack saves replace the ordered placements within one transaction. Disabling reversibility is blocked while a saved placement uses that component flipped.

### Backfocus conversion

The importer reads the source JSON without launching Backfocus. It converts saved copies into references so a catalog correction applies to all plans. The source expresses lengths and masses in mm and g even when the display uses other units.

1. Import catalog definitions, retaining separate IDs for duplicate brand/name pairs. IDs generated at import depend on the source keys and occurrence order.
2. Resolve saved parts by exact brand and name. Rank duplicates by specification differences, owned stock and remaining differences. Ambiguous, absent and ghost parts receive separate zero-stock definitions.
3. Use catalog specifications for resolved references. Preserve orientation, stack settings and source marker indices. Imported numeric targets remain overrides unless explicitly changed.
4. Convert 1.25-inch and 2-inch barrel genders using the Backfocus convention, retaining the original gender for eyepieces. Review custom parts. Leave missing metric pitches blank.
5. Report discrepancies and source counts outside SQLite. Previewing or exporting a report leaves the database untouched. Creating a database seeds the reference sizes. An explicit rebuild replaces all five tables and discards local edits.
6. Seed My Catalog with owned and placed definitions. Keep the full source parts list in Backfocus. Unresolved stack-only parts stay local.
7. For a legacy database, back up the original under a write lock. Compare all component fields against a fresh conversion of the original source, including quantity. Remove only unchanged, unowned, unplaced rows from My Catalog. Preserve local IDs, stacks, placement order, flips and settings.

## Verification examples

The [test suite](tests/) exercises domain calculations, source conversion, SQLite transactions, Qt editing and schematic behavior. These examples describe expected results.

| Scenario | Expected result |
| --- | --- |
| Correct a shared spacer from 16 g to 20 g | Each occurrence adds 4 g to its stack. Renaming preserves references. |
| Insert a reversible ring that fits only backwards | The compatibility filter offers it flipped. Reversing it again recomputes both joints. |
| Give a ring two matching thread pairs | Both pairings are returned. A missing pitch on one alternative cannot veto a valid match. |
| Insert a 105 mm reducer between a 120 mm Start and the sensor | Auto planes and Auto target switch to 105 mm. Removing the reducer restores 120 mm. A manual target takes precedence. |
| Place a 10 mm spacer and a camera with 6.5 mm offset after Start | The interval is 16.5 mm. A 17 mm target gives Δ = −0.5 mm. |
| Fail to save a placement with a missing component ID | The transaction rolls back and the previous stack remains intact. |

## Focal length and backfocus calibration

**Deferred until plate-solved images are available.** Use **2,000 mm at nominal f/10** as the native baseline for the 8-inch Meade 2080. The [Meade manual](https://www.cise.ufl.edu/~jnw/meade2080-2120manual.pdf#page=12) gives the focal length. We have no verified rear-cell-to-sensor distance at which this particular telescope delivers exactly 2,000 mm. Leave its native `backfocus` requirement unset.

The 2080 focuses by moving the primary mirror. Changing the sensor position and refocusing changes the mirror separation, secondary magnification and effective focal length. Several rear-cell spacings may reach focus. The [Celestron f/6.3 reducer/corrector](https://www.celestron.com/blogs/knowledgebase/understanding-focal-reducers) has its own **105 mm** working distance measured from its camera-side rear threads. Keep that target specific to the reducer.

### Proposed native calibration

The first question is how effective focal length varies with rear-cell-to-sensor distance on this telescope.

1. Assemble the native train without a reducer or Barlow. Identify a repeatable seating surface on the rear cell and record exactly which surface was used. Measure from there to the sensor, including the camera flange-to-sensor offset once.
2. Focus on a star field and plate-solve an exposure. Record the image identifier, solved scale in arcseconds per pixel, sensor pixel pitch in micrometres, binning, filter and the assembled configuration. Use an unresampled image so the pixel pitch and solved scale describe the same pixels.
3. Calculate **effective focal length (mm) ≈ 206.265 × effective pixel pitch (µm) / solved scale (arcsec/pixel)**. For 2×2 binning, use twice the physical pixel pitch. Effective focal ratio is focal length divided by clear aperture in the same units.
4. Change only the spacer length, measure the new distance, refocus and repeat. Sample several distances across the range used in practice. Repeat a setting to check reproducibility.

*Proposed use.* Keep the measured distance and solved scale with each observation so later catalog edits cannot change the calibration. Associate the series with the individual telescope. Plot effective focal length against spacing and start with interpolation between observed points. If the data bracket 2,000 mm, estimate the corresponding rear-cell spacing. Label estimates separately from measurements and leave predictions outside the measured range unknown.

### Reducers, Barlows and combined trains

A spacing can be a design target for optical correction, a variable that controls magnification, or both. For a conventional Barlow, the lens-to-sensor spacing affects amplification. [Baader's example](https://www.baader-planetarium.com/en/downloads/dl/file/id/240/product/1062/calculating_different_magnifications_with_the_vip_barlow.pdf) illustrates the dependence for the VIP model. The Hyperion Barlow needs its own measurements.

Preserve **SCT → reducer → spacer → Barlow → adapter → camera** as a real observing configuration. The Barlow intercepts the reducer's converging beam and moves the final focus. The existing Start/End calculation reports one mechanical interval. It cannot establish the reducer's optical working distance through the Barlow. Multiplying the nominal factors gives a rough illustration (`2,000 × 0.63 × 2.25 = 2,835 mm`), with actual performance still to be measured.

Calibrate reducer-only, Barlow-only and combined configurations separately. Record element order and individual spacings, especially reducer-to-Barlow and Barlow-to-sensor. Equal total lengths can give different results. Keep the native calibration separate.

*Future option.* If optical prescriptions become available, explore a separate paraxial ray-transfer (ABCD matrix) model for propagation through spacers and powered elements, with focus constrained at the sensor. Validate it against the measured trains before using it to predict focal length, focal ratio and image scale or suggest inventory combinations for a desired focal length.

## Other future work

- Decide whether selecting a particular mating pair should change the seating depth and optical length of a placement.
- Evaluate a separate filter-glass allowance and how to display it alongside a manual target.
- Consider simultaneous inventory allocation, saved subassemblies and multi-part adapter searches if actual assemblies require them.

## Discussion sources

- [Telescope equipment](https://chatgpt.com/c/6afc8635-4e68-83e9-a0c5-6724126e921f) — pinned discussion of inventory reuse, mechanical interfaces, shared object behavior, nested stacks and the final simplification to a linear model.
- [Review backfocus handoff](codex://threads/01a2c8d7-f652-79c0-934d-6dd1fa04dc8e) — Backfocus project discussion of local corrections, usability, alternative interfaces and the move to a clean project.
- [Backfocus handoff](../backfocus/backfocus-handoff.md) — supporting examples for search, seating depth and the Meade configurations.
