# REST API

Roman Workbench provides a local HTTP API for reading registered datasets, controlling the paired viewer, inspecting its displays and managing reviews. Commands execute in the active viewer tab, using the same image and annotation state as the interactive controls. The server does not run archive acquisition jobs.

## Connect to the viewer

Start the server with one or more dataset directories:

```sh
roman-explorer serve --dataset demo --dataset runs/my-dataset
```

Alternatively, use `--dataset-root runs` to register immediate child directories containing schema-v2 dataset manifests, including datasets created after startup.

The server binds only to the IPv4 loopback address (default port 8765; change with `--port`). Open its advertised URL, enter the pairing code printed in the terminal, and select **Pair REST**. Only one tab can be paired at a time. Use **Disconnect REST** to end the session.

API clients authenticate with the same pairing code in the header `Authorization: Bearer <token>`. To supply your own secret, set the environment variable `ROMAN_VIEWER_TOKEN` before starting the server; in this case the code is not printed. Keep the code private. POST bodies must be JSON objects with `Content-Type: application/json`. Use the advertised host and port; cross-origin requests are rejected.

The paired tab receives a separate session credential for its internal protocol. API clients should use the operator credential above rather than impersonating the tab.

## Resources and requests

All paths below are relative to `/api/v1`.

| Method and path | Response or purpose |
| --- | --- |
| GET `/capabilities` | API version, supported read/write/display actions, revision guard names, limits, object argument schemas and human-control status. |
| GET `/taxonomy` | Canonical object classification taxonomy and class codes. |
| GET `/datasets` | Registered dataset IDs, directory names, accepted sample counts and extraction attempt records. |
| GET `/datasets/{dataset_id}/manifest` | Schema-v2 dataset manifest. |
| GET `/datasets/{dataset_id}/layers/{file}` | Binary contents of a layer listed in the manifest. URL-encode the relative layer filename. |
| GET `/datasets/{dataset_id}/reviews` | Persisted review JSON and version receipt. |
| POST `/datasets/{dataset_id}/reviews` | Version-guarded disk review write (see [Persistence](#persistence)). |
| GET `/state` | Current target, revisions, readiness, crop, effective display settings, warnings, review and save state. |
| GET `/objects` | Active sample's objects with target and revision information. |
| POST `/actions` | Submit an action to the paired tab. Returns HTTP 202 and its operation ID. |
| GET `/operations/{id}` | Operation status, result or error. |
| GET `/captures/{frame_id}.png` | Captured PNG image. |
| GET `/reviews` | Active dataset's current review export (including unsaved local changes). |
| GET `/candidates.csv` | Active dataset's candidate coordinate export. |

Dataset manifest, layer and disk-review reads do not require a paired tab. Refresh the dataset registry before opening a newly created dataset. State reports `connected: false, ready: false` when no tab is paired; live object, review and candidate requests require a paired tab.

## Submitting actions

An action has an operation ID, a type and an arguments object. For example, to select an available display recipe:

```json
{
  "id": "display-1",
  "type": "set_display",
  "expected_revision": 12,
  "dataset_id": "DATASET_ID",
  "sample_id": "SAMPLE_ID",
  "args": {"preset": "all"}
}
```

Use canonical IDs and the current revision returned by `GET /state`, not the example values. The server accepts operation IDs of 1–128 ASCII letters, digits, underscores, periods or hyphens, not beginning with an underscore.

### Target and revision guards

All mutations require an integer revision guard. The simplest guard is `expected_revision`, which must equal the global `revision` in the current state. All mutations except `open_dataset` also require the active `dataset_id` and `sample_id` at the top level. The requested destination of an `open_dataset` or `select_sample` action belongs in `args`.

Alternatively, omit `expected_revision` and use scoped guards from the latest state:

- Supply `session_epoch` and `display_revision` for actions listed in `display_actions` by the capabilities endpoint.
- Supply `session_epoch` and `annotation_revision` for other mutations.
- Supply all three for `open_dataset`, `select_sample` and `navigate`.

Read actions (`capture`, `probe`, `preview_import`) can also include target and revision guards. Scoped reads require an epoch and at least one scoped revision. Do not mix global and scoped revisions in one request.

Poll the operation endpoint until its status changes from `pending` to `succeeded`, `failed` or `outcome_unknown`. A successful mutation returns the resulting state. Read the state again before sending a new action, particularly when another person is using the viewer. A stale revision or mismatched target fails rather than modifying the wrong sample.

## Inspection and display actions

| Action | Arguments |
| --- | --- |
| `open_dataset` | `dataset_id`: registered ID or unique directory name. |
| `select_sample` | `sample_id`: sample ID or unique object name in the dataset. |
| `navigate` | `direction`: `-1` or `1` (previous or next sample in the queue). |
| `set_queue` | `search` and/or `queue`. Queue values: `all`, `needs_review`, `visible`, `partial`, `uncertain`, `not_visible`, `unusable`. |
| `set_display` | One or more display settings (see table below). |
| `set_viewport` | `width` in parent pixels (parent width/32 through full width); optional `center: [x,y]`, default center of field. |
| `inspect_tile` | `width` (same bounds as viewport), `overlap` (fraction, 0–0.75), zero-based `index`; optional `blind: true` hides the catalog marker. Defaults: width up to 256 pixels, 0.25 overlap, index 0. State includes the current tile center and opened-tile progress. |
| `set_blink` | `enabled`: boolean. |
| `probe` | `x`, `y` in parent pixels. Returns sky coordinate, science values and available quality values (validity, weight, visit coverage) at the nearest pixel, for the loaded bands. |
| `capture` | `mode`: `workspace` (default, displayed panes), `comparison` (current comparison pane) or `blink_pair` (fixed A and B at identical settings); optional `clean: true` hides annotation overlays. Returns frame IDs and display state. |

Shape and probe coordinates are continuous zero-based parent-image pixels, not screen pixels. The valid range for shape and probe points is 0 through width − 1 and height − 1.

### Display settings

The keys below belong inside `set_display.args`. This table uses API values rather than GUI labels; the [viewer guide](viewer.md) explains their interpretation.

| Key | Values |
| --- | --- |
| `preset` | `lmc_press` (LMC), `orion_press` (Orion), `orion` (NASA Orion), `carina` (NASA Carina), `plane` (F129 / F213), `infrared` (F106 / F158 / F213), `jet` (F213 grayscale), `pn` (PN wavelength composite), `all` (Wavelength order), `custom`. |
| `a`, `b` | Available filter names for Comparison A and B. |
| `mapping` | Object mapping filter names to four RGB/luminance weights in that order (0–10 each); selects the custom recipe. |
| `stretch` | `asinh`, `linear`, `sqrt`, `log`. |
| `contrastScope` | `global` (parent image), `local` (current viewport), `locked` (fixed numerical per-band bounds for the active sample). |
| `balance` | `per` (per-band), `shared` (shared scale, identical known units required). |
| `layout` | `four`, `two`, `one`. |
| `secondPanel` | `orion`, `wavelength`, `comparison`. |
| `derived` | `comparison_a`, `comparison_b`, `context` (requires F062), `difference`, `ratio`, `weight`, `coverage`, `uncertainty`, `valid`. |
| `black`, `white` | Black and white percentiles: 0–10 and 90–100 respectively. |
| `strength`, `sat` | Stretch strength (1–40) and saturation (0–2). |
| `alpha` | Residual scale, 0–100. |
| `mark`, `mask`, `low`, `pressEnhance` | Booleans: catalog marker, validity overlay, low-weight overlay and Press release enhancements. |
| `exposureMode`, `exposureCompensation` | `fixed` or `dataset`; exposure compensation in stops (−4 to +4). |

Inspect `state.display` for effective values, including `locked_bounds`, `press_bands` (the substituted R/G/B/luminance filters when applicable) and `exposure` (calibration status and midpoint adjustment). Display controls do not change the extracted science or quality arrays.

### Captures

Wait until the desired dataset and sample are loaded and the viewer reports readiness. Submit a capture and poll its operation. On success, use `result.frames[n].id` as `frame_id` in the capture endpoint. The PNGs reproduce rendered panes and include their labels and visible overlays; they are not science arrays. With `clean: true` the object annotation overlay is hidden, but other display overlays may remain.

## Review and object actions

Retrieve the taxonomy for label codes and `GET /objects` for stable object IDs. Prefer object-ID operations over array-index operations. For review fields and training eligibility, see [Annotations and exports](annotations-and-exports.md).

| Action | Arguments |
| --- | --- |
| `set_review` | Sample-level `visibility`, `classification`, `confidence`, `features`, `notes`; supply only fields being changed. |
| `add_shape` | `kind` (`point`, `box`, `line`, `polygon`, `candidate`), `points` (pixel coordinate pairs), optional `label`. |
| `undo_shape`, `clear_shapes` | No arguments for undo; `confirm: true` for clear. |
| `set_shape_review` | Shape `index`, `morphology`, `association`, `artifact_risk`, `eligibility`; optional `label`, `confirmed_bands`, `morphology_confidence`, `truncated`, `reviewer`. |
| `import_reviews` | The complete schema-v2 review export as the arguments object. Imports review records for the matching dataset. |
| `batch_create`, `append_objects` | `objects`: list of provisional shapes, each with `kind` and `points`, optional `label`. Candidate coordinate markers are not supported in these batches; use `add_shape`. |
| `preview_import` | `objects`: validate the shape list without importing it; result contains `count` and `valid`. |
| `select_objects` | `object_ids`: list of unique IDs (empty list clears selection). |
| `patch_object`, `bulk_patch` | `object_id` or `object_ids` respectively, and `patch`: object containing fields to update (see below). |
| `update_geometry` | `object_id`, `points`. Recomputes sky coordinates and invalidates previous evidence. |
| `duplicate_object`, `delete_objects` | `object_id` or list of `object_ids`, respectively. |
| `undo_edit`, `redo_edit` | No arguments. |
| `set_object_lock`, `set_object_visibility` | `object_ids` and boolean `locked` or `hidden`, respectively. |
| `isolate_objects` | `object_ids`. |
| `focus_object`, `restore_view` | `object_id` for focus; no arguments for restore. |
| `set_overlay` | `mode`: `hidden`, `numbered`, `labels`, `geometry`. |
| `set_tool` | `tool`: `pan`, `select`, `point`, `box`, `line`, `polygon`, `candidate`. |
| `set_workspace` | `mode`: `Explore`, `Annotate`, `Review`. |
| `set_label_preferences` | Optional `label` (class code) and `repeat` (boolean). |
| `set_loupe` | Optional `enabled` (boolean), `scale` (1–32) and `center: [x,y]`. |
| `set_object_filter` | `query`: search string. |
| `next_unresolved` | No arguments. Selects next candidate object. |
| `mark_region` | `points`, `classes` (unique class codes), `status`, optional `kind` (`box`, default, or `polygon`) and `reviewer`. |
| `save`, `save_reviews` | No arguments. Saves the current review, waits for the pending disk writes and reports any disk conflict. |

Geometry requires one point for a point or candidate, two corners for a box with nonzero area, at least two vertices for a line and at least three vertices for a polygon (at most 10,000 vertices per line or polygon). New objects begin as candidates, not training-ready detections.

The object patch accepts `label`, `morphology`, `morphology_confidence` (integer 1–5), `truncated` (boolean), `association` (`uncertain`, `supported`, `unrelated`, `independent`), `artifact_risk` (`unknown`, `low`, `moderate`, `high`), `eligibility` (`candidate`, `eligible`, `excluded`), `confirmed_bands`, `reviewer`, `visibility` (`uncertain`, `visible`, `partial`, `not_visible`), `notes`, `morphology_tags`, `model_id` and `system_id`. For object patches, an eligible object must have a known class, supported association or independent verification, and a nonempty list of confirmed bands. Classes requiring external evidence need independent association and a note. Confirmed bands must be unique filters available in the sample; an empty list confirms none. For `set_shape_review`, passing `null` removes the restriction and omitting the field preserves it. Changing a class or geometry resets eligibility and confirmed-band evidence.

Review regions (`mark_region`) have status `unsearched`, `partially_searched`, `fully_searched`, `adjudicated` or `excluded`. Only an excluded region may have an empty class list.

## Persistence

A dataset opened through the registry saves reviews atomically to its own `reviews.json`. The disk endpoint returns:

```json
{"version": null, "reviews": null}
```

A missing file has a null version; an existing file returns the SHA-256 hash of its contents and the parsed review export. A disk write accepts `{"version": ..., "reviews": ...}` and returns the new version, or HTTP 409 if the supplied version is stale. A write is not permitted with the operator credential while a viewer is paired; use guarded live review actions instead.

Review writes require schema version 2, a matching dataset ID, known sample IDs, unique object/geometry IDs when supplied and matching pixel and sky coordinates (within 0.01 source pixel). Review regions and confirmed-band restrictions are also validated. The viewer retains its local edits when saving fails or disk contents conflict. Reconcile explicitly in the UI before further edits or exports. Folder-picker-only reviews use browser storage rather than this disk endpoint.

## Reliability and errors

An HTTP error response contains `{"error":{"code":"...","message":"..."}}`. An accepted command may still fail inside the paired viewer; inspect its operation status and error.

| Response or operation error | Action |
| --- | --- |
| HTTP 400 | Correct invalid arguments, missing guards or malformed JSON. |
| HTTP 401 / 403 | Verify the bearer credential, URL, authorization and origin. |
| HTTP 404 | Check the dataset, operation or resource ID. |
| HTTP 409 | Resolve conflicting operation IDs, review versions or human takeover before proceeding. |
| HTTP 410 | Operation or capture no longer retained. Inspect current state before retrying. |
| HTTP 413 / 415 | Check request size, batch size and content type. |
| HTTP 429 | Wait for the queue to drain or reconnect if the session ID limit has been reached. |
| HTTP 503 / 504 | Check that the viewer is paired and responsive. |
| Operation error `stale_state` | Refresh state and confirm the target before submitting a new command. |
| Operation error `not_ready` | Wait for loading or rendering to finish. |

Within a session, retry exactly the same body with the same operation ID if delivery was uncertain. Reusing that ID for a different action is an error. A disconnect can leave a previously pending operation with status `outcome_unknown`; inspect the current state and saved reviews before attempting it again. Results are retained for a bounded number of operations and capture bytes (see capabilities), not permanently. Download required PNGs promptly. Batch operations accept at most 100 items.

The user can select **Pause & take over** to block external mutations and cancel queued writes. An already active command may complete. Resume external writes using **Resume agent**. Clients should check state after either change.

## Example client

After pairing and opening a registered dataset, set `ROMAN_VIEWER_TOKEN` privately in the client shell. Inspect the available datasets and the current state:

```sh
api=http://127.0.0.1:8765/api/v1
auth="Authorization: Bearer $ROMAN_VIEWER_TOKEN"
curl -fsS -H "$auth" "$api/datasets"
curl -fsS -H "$auth" "$api/state"
```

Once state indicates that the sample is ready, submit a read-only workspace capture with a new operation ID. Poll its status until it is no longer pending; on success, use the returned frame ID to retrieve the PNG.

```sh
curl -fsS -H "$auth" -H 'Content-Type: application/json' "$api/actions" \
  --data '{"id":"capture-1","type":"capture","args":{"mode":"workspace"}}'
curl -fsS -H "$auth" "$api/operations/capture-1"
# After succeeded, if result.frames[0].id is capture-1-0:
curl -fsS -H "$auth" "$api/captures/capture-1-0.png" -o workspace.png
```

The repository includes a [Python HTTP client](../examples/rest_object_review.py) that handles revision checks and polls submitted operations. Run it against the explicitly selected dataset and sample:

```sh
python examples/rest_object_review.py --dataset DATASET_ID --sample SAMPLE_ID
```

Omitting its optional `--write-fixture` flag makes it read-only. Use that flag only on a disposable registered dataset: it adds provisional objects and saves the review. No external Python HTTP dependencies are needed by the example.
