# Roman Workbench 1.0.0

**Start here → [Quick start](docs/quick-start.md)** to install the app, open a synthetic demo, or download one of three real observing fields or field sets.

Roman Workbench is an independent, local-first toolkit for exploring Roman Space Telescope images. Extract calibrated multiband cutouts from MAST, compare display recipes, annotate objects, and export reviewed examples with their sky coordinates and validity masks.

## Three composite recipes on the same sky

Read down each column to compare the same test crop. **LMC (Native T9f)** uses the viewer’s trained color model. **Orion** maps F213, F106, and F062 to red, green, and blue and uses F146 for brightness in these fields. **Wavelength order (W4 + L2)** maps shorter wavelengths toward blue and longer wavelengths toward red, giving each normalized band equal weight in the displayed intensity.

| Recipe | N120C · Large Magellanic Cloud · 8 bands | SMZ 29 field · Orion · 5 bands | MHO 1647 field · Carina · 8 bands |
|---|---|---|---|
| **LMC** | ![N120C with a pale violet band of nebulosity across the star field](docs/recipe-gallery/n120c-native-t9f.webp) | ![Orion with a bright curved rim against pale blue nebulosity](docs/recipe-gallery/orion-smz29-native-t9f.webp) | ![Carina with a scalloped violet edge bordering warm brown clouds](docs/recipe-gallery/carina-mho1647-native-t9f.webp) |
| **Orion** | ![N120C with gold stars across a muted blue-green band of nebulosity](docs/recipe-gallery/n120c-orion.webp) | ![SMZ 29 field with a peach-colored curved rim against a blue-gray background](docs/recipe-gallery/orion-smz29-orion.webp) | ![Carina with a rust-colored cloud edge and a bright star along its boundary](docs/recipe-gallery/carina-mho1647-orion.webp) |
| **Wavelength order** | ![The same N120C field with dimmer nebulosity and more prominent stars](docs/recipe-gallery/n120c-wavelength-order.webp) | ![The same curved rim in yellow against a blue and green background](docs/recipe-gallery/orion-smz29-wavelength-order.webp) | ![The same scalloped edge in blue against a much darker cloud](docs/recipe-gallery/carina-mho1647-wavelength-order.webp) |

In Orion, follow the curved rim near the center. Its position matches in all three views while its color and contrast change. In Carina, the dark cloud edge passes through the same bright star in all three. These are false-color display renderings of Roman observations from MAST. The 384 × 384 LMC and Wavelength order previews come from their final test contact sheets. The Orion previews use the same fields rendered with the viewer’s Orion recipe, Dataset auto exposure, 0 EV compensation, and enhancements enabled.

## Quick start — Apple Silicon Mac, 128 GB unified memory

Use an ARM64 Python 3.12 environment. If you have Homebrew, `brew install uv` is a convenient way to obtain a native environment; if you already have Python 3.12, a standard venv works. In Terminal, from this directory:

```sh
uv venv --python 3.12
source .venv/bin/activate
uv pip install --prerelease allow -e .
roman-explorer --version
```

Alternative: `python3.12 -m venv .venv`, activate, `python -m pip install --upgrade pip`, then `python -m pip install --pre -e .`. The current archive interface requires Astroquery **0.4.12+**. If PyPI cannot satisfy it, use the [official MAST installation guidance](https://outerspace.stsci.edu/spaces/Roman/pages/473858402/APIs) for its current beta branch, rather than downgrading. Freeze the successfully resolved environment with `python -m pip freeze > environment-lock.txt` (uv environments without pip: `uv pip freeze > environment-lock.txt`). The dependencies are not pinned to untested exact release numbers. The original package was tested in Linux with NumPy/SciPy and Chromium. The subsequent Roman extraction benchmarks were run against real MAST products on Apple Silicon.

### Open the demo before downloading anything

```sh
roman-explorer demo --out demo
open -a 'Google Chrome' viewer/index.html
```

Choose **Open dataset folder**, then select the generated `demo/` folder. The yellow banner identifies it as synthetic, not Roman. No cloud account, JavaScript dependencies, Node, or backend is needed. A local server is optional if browser file-origin storage is restricted:

```sh
python -m http.server 8765 --bind 127.0.0.1
# Open http://127.0.0.1:8765/viewer/index.html in Chrome
```

The browser uses localStorage where available; always export reviews. Opening from a stable local HTTP origin is more reliable for autosave than `file://`. All science pixels are loaded from your chosen folder, not sent elsewhere.

### First actual Roman run: metadata only

```sh
roman-explorer scan --region orion --out runs/orion_scan
roman-explorer scan --region carina --out runs/carina_scan
```

The scan downloads the small historical catalog table (Carina's 24 coordinates are bundled), official commissioning visit CSV, and MAST metadata, not science imagery. Inspect `coverage.csv` and `scan.json`. The scan uses a conservative circumscribed footprint when available or a visit-center search radius otherwise. **It is a candidate count, not exact verified object coverage or a visibility count.** Native GWCS and pixel weight/context support are checked in extraction.

### First small real samples

```sh
roman-explorer extract --plan runs/orion_scan/scan.json --n 5 --mode weighted --out runs/orion5
roman-explorer extract --plan runs/carina_scan/scan.json --n 5 --mode weighted --out runs/carina5
```

If the weighted mode rejects a product because a unit/weight is missing, inspect it with single mode in a separate folder, never silently assume unknown weights or units:

```sh
roman-explorer extract --plan runs/orion_scan/scan.json --n 3 --mode single --out runs/orion_fast
```

A return code of 2 means fewer samples passed than requested. The partial dataset remains available for validation or a retry with `--resume`.

## Large Magellanic Cloud release fields

From the repository root, run:

```sh
.venv/bin/roman-explorer scan \
  --dataset-spec roman_workbench/data/lmc_press_release.json \
  --out runs/lmc_release_plan

.venv/bin/roman-explorer extract --plan runs/lmc_release_plan/scan.json \
  --out runs/lmc_release --n 5 --mode weighted \
  --workers 8 --lookahead 16 --batch 4 --min-valid 0.95

.venv/bin/roman-explorer validate --dataset runs/lmc_release
```

The [LMC dataset spec](roman_workbench/data/lmc_press_release.json) uses MAST program 1006 and the official [STScI Dataset Q visit list](https://roman-docs.stsci.edu/roman-news-hub/roman-commissioning-datasets/photometric-and-astrometric-performance-datasets). It bundles five fields based on [NASA’s release](https://science.nasa.gov/asset/roman/large-magellanic-cloud/) and SIMBAD positions: NGC 1916, N119, N127A, N120C, and a joint field centered between ESO 56-104 and LEDA 3696977. The default 2048×2048 cutouts cover 225.28″ at 0.11″/pixel. Extraction requires all seven filters used in the published composite. To acquire all eight archive filters, add `--bands F062 F087 F106 F129 F146 F158 F184 F213` to the scan command and use a fresh output path.

The output contains north-up calibrated per-filter arrays with quality layers. The framing and color processing of the published JPEGs differ. The fields are public development references. The first scan enumerates the program’s metadata in two stages. The dataset page counter uses the MAST count when available. The product-list counter reports batches of 100 skycell datasets. Neither stage reads science pixels. The scan records the resolved targets, products and settings in `scan.json`. Reuse that file for extraction and retries.

The viewer opens datasets with **LMC**, the frozen Native T9f recipe. It interpolates calibrated wavelength channels, computes dataset statistics and adapts exposure using a 384-pixel preview, then renders at native resolution with the shared model and a selected specialist. The weights are bundled in the standalone HTML and inference runs in a client-side worker with a SIMD WebAssembly convolution kernel and JavaScript fallback. Existing display-only hole repair is available through Press release enhancements. The earlier analytic LMC recipe remains available as a fallback during loading or unsupported inference.

### Planning another Roman release

Copy the LMC spec and replace its program, field list and filters. Use the same `scan --dataset-spec` and `extract --plan` commands for each release. The dataset spec uses `schema_version: 1` and requires a MAST `program`, a lowercase `region` label for provenance, and `bands`. The region label needs no CLI registration and can be shared by different releases.

- Set `objects_csv` relative to the spec, or supply `--objects` at scan time. A target CSV needs `id,ra_deg,dec_deg`.
- Set `visit_url` to the official HTTPS visit CSV when the release uses a subset of a program. You can also supply a local `--visits` file. Without a visit list the scan considers the program’s prompt skycell products.
- Set optional `size`, `scale`, `required`, `quality` and `split`. The defaults are 1024 pixels, 0.11″/pixel, all requested filters, and an unassigned split. Scan flags can override size, scale and bands before the plan is frozen.

For each new release:

1. Confirm the MAST program, visit subset and available prompt skycell products in the official Roman archive documentation. For a press-image comparison, record which filters NASA used in that image and choose field centers and sizes that cover the published features. A release can use a subset of the filters available in the archive.
2. Run `scan --dataset-spec` into a new plan directory. Check `coverage.csv` for every target and required filter. Metadata identifies candidate products. Pixel coverage is measured during extraction.
3. Run `extract --plan` with the intended accepted sample count and a new dataset output path. Run `validate --dataset` and check the accepted count and per-sample bands and coverage. Reuse the frozen plan for retries. Make a new plan when the input fields, visits, filters or sampling change.
4. For visual comparisons, preserve the calibrated arrays and record the crop, filter-to-color mapping and display stretch separately. Use publicly inspected fields for development and visual reference.

Existing `scan --region` commands and saved plans continue to work.

## Custom fields

Supply your own CSV with `id,ra_deg,dec_deg`. Choose a region and filters covered by the corresponding archive program. Review `coverage.csv` before extraction.

```sh
roman-explorer scan --region orion --objects fields.csv --size 1024 --out runs/my-plan
roman-explorer extract --plan runs/my-plan/scan.json --n 1 --out runs/my-field
roman-explorer validate --dataset runs/my-field
```

A frozen plan records the field geometry and filters. Change those settings by creating a new plan. The view-size control in the GUI crops the existing parent image.

### Acquisition performance

Extraction defaults to eight readers, a bounded lookahead of 16 products, and batches of four fields. Fields that share a product can reuse the same read. Accumulation remains ordered by visit. For a lower-concurrency baseline use `--workers 4 --lookahead 4 --no-group-products`. Increasing batch size or lookahead can increase peak memory use.

### Memory and storage on M4 Max / M4-family 128 GB

- Run native arm64 Python. Each reader opens one Roman product at a time; reuse that product across each object batch. Default batch 4 is conservative; try 8 at 1024² after inspecting memory/network use. For 2048 use 2–4. No need to fill all 128 GB. ASDF compressed blocks can require entire large native arrays to be read even for a small cutout. The software does **not** promise server-side pixel cutout transfers.
- Each stored band has 15 bytes/pixel: 4 science + 4 relative weight + 4 approximate uncertainty + 2 visit count + 1 validity. 1024²×5 = 75 MiB per object; 2048²×5 = 300 MiB per object. 100 five-band 1024² samples ≈7.32 GiB plus metadata. Use external SSD for large runs. Repeated runs reuse cached metadata, not full Roman images. Native prompt files are not intentionally retained by this tool; Astroquery/ASDF may cache internally.
- Browser loads science arrays for one sample and quality maps for the selected comparison A; use Chrome and 1024 by default. Canvas rendering is CPU-based (cached pan/zoom); 2048–4096 can be slow. Use smaller samples for quick labels. Not GPU/WebGL accelerated.
- Optional ML libraries: `uv pip install -e '.[ml]' --prerelease allow`. PyTorch supports Apple Metal/MPS where operations permit; check `torch.backends.mps.is_available()`. No CUDA requirement, no training model included. Keep ML training separate from the scientific exporter. For large survey-wide work the Roman Research Nexus avoids repeatedly transferring archive data to your laptop.

## UI labeling workflow

1. Datasets open with **LMC** (upper left), **Orion** (upper right), Wavelength order (lower left), and F213 grayscale (lower right, or the longest available wavelength). Two-panel mode shows LMC and Orion; one-panel mode shows LMC by default. Use the primary recipe, Second panel and Derived panel controls to change the choices. Blink temporarily replaces the second composite with A/B grayscale. The Orion recipe uses fixed MJy/sr offsets, gains, luminance and chroma calibrated against 20 matched NASA fields. It is independent of percentile/stretch controls, which remain available for grayscale inspection. The published Orion mapping is F062 blue, F106 green, F213 red and F146 luminance; **F158 is excluded from that composite only**, and remains available individually. Carina maps F062+F087 blue, F106+F129 green, F158+F184+F213 red. Custom RGB/L weights preserve fixed assignments. Press release enhancements are enabled by default. Enclosed invalid display-hole interpolation applies to all science composites and individual-filter grayscale views. Orion additionally uses conservative coherent row/column offset corrections and fitted multiscale contrast. Quality maps and derived residual or ratio panels retain their diagnostic rendering. These are presentation estimates, never science or training values. The parent rendering is cached independently of viewport and grayscale stretch. The calibrated press recipe approximates the published Orion rendering; the original NASA Orion preset remains available with adjustable contrast. The calibration is not validated on other regions.
2. Choose two available filters to blink, pan/zoom all views together, inspect faint and conservative stretch presets, switch the derived panel to weights, visit count, uncertainty or validity. Overlay masks correspond to comparison A, not a guarantee of other bands' coverage. Composite requires valid values in each participating band. All display processing is nondestructive.
3. A−αB and ratio are diagnostic **broadband** images; with flux from across each filter passband. Require same known science units; the browser does not match PSFs or backgrounds. The ratio uses positive pixels and a percentile floor, not a measured S/N threshold. Inspect individual bands before assigning physical meaning. For a more controlled Gaussian approximation, see `roman-explorer residual --help` (you must supply measured FWHMs in output pixels; this is not a replacement for STPSF or empirical PSF kernels).
4. Separate visibility and class. An object not visible in Roman is not a confirmed negative. Label difficult negatives explicitly: spikes, detector artifacts, diffuse nebulosity, background galaxies. Record morphology, confidence and notes. Use box (drag), polygon or centerline (click vertices then Finish/Enter), keypoint, undo, clear. Pixel coordinates are continuous zero-based on full parent; sky coordinates are saved with each shape. Annotations are preserved across navigation and exported with dataset ID. Export before closing/switching folders; imported reviews must match dataset ID. Keep development and evaluation fields disjoint.
5. Candidate tool marks uncataloged coordinates on existing cutouts. Export candidate CSV and feed it to `--objects` with the corresponding region. This is targeted candidate browsing, not a full sky atlas or automatic discovery engine. Include `id,ra_deg,dec_deg,label,group_id,extent_arcsec,source,coordinate_role` columns in custom CSVs; only first three are required. Region supplied separately; do not combine different programs in a single candidate CSV.

### Reviewing local data

Pan, crop, blink, change contrast, and inspect quality maps directly from an extracted dataset. Register the dataset on a stable loopback origin for durable saves. Export reviews before changing datasets.

## Combining data and scientific limits

The weighted mode projects each prompt L3 onto the same north-up/east-left TAN grid. It selects one contributing skycell per visit per pixel (higher supplied weight) so overlapping copies of the same exposure are not counted twice. It combines different visits by relative weight with matching science-unit strings. It saves separate coverage, mask, uncertainty and weight maps. The single mode picks by coverage then relative weight. The uncertainty is approximate: interpolated source sigma combined assuming independent visits; covariance, sky offsets and instrumental systematics are not propagated. No claim of precision photometry. Source units must be present in weighted mode. The code doesn't guarantee relative archive weights are inverse variance. It does not run background matching, cross-visit outlier rejection, DQ-bit projection, or exact exposure-level deduplication across visits. For science confirmation use the official pipeline's mosaic level with L2 associations, sky matching and outlier rejection. Do not interpret visualization residuals as clean H₂ maps. The optional `residual` command uses a Gaussian approximation to measured FWHMs, explicitly not a physically calibrated PSF kernel; use empirical PSFs or STPSF/photutils for final analysis. No synthetic image repairs are applied.

## Validate and export for ML

```sh
roman-explorer validate --dataset runs/orion5
roman-explorer export --dataset runs/orion5 --annotations ~/Downloads/REVIEW_FILE.json --bands F213 --out training/orion
```

The output includes fixed-order NPZ arrays (`science`, `valid`, `bands`, and a 2D boolean `ignore` loss mask) and training manifest with group IDs, split and annotations. `coco.json` is COCO-style geometry referencing NPZ, not conventional RGB image files; use a custom loader or convert to PNG for off-the-shelf COCO trainers. Explicit eligible shapes require a known label and supported/independent association; legacy geometry still uses visible/partial sample classification. No automatic negatives. Optional shape `confirmed_bands` restricts eligibility: at least one requested band must be confirmed (an empty list excludes the shape; absent/null retains legacy behavior). Candidate, excluded, and band-ineligible boxes/polygons are retained in `ignored_shapes` and rasterized into the NPZ `ignore` mask. Eligible geometry takes precedence over overlap. A trainer must explicitly consume this mask; COCO-only readers do not automatically ignore these regions. Missing required export bands are skipped. Point/line annotations stay in JSON. No model is trained. Exports retain recorded split and group assignments. Review candidate group IDs before train/test split. Synthetic exports are blocked unless `--allow-synthetic` is explicitly requested.

```python
import numpy as np
import torch
from pathlib import Path
f = next(Path('training/orion').glob('*.npz'))
with np.load(f) as d:
    x = torch.from_numpy(np.nan_to_num(d['science'], nan=0.0))
    mask = torch.from_numpy(d['valid'])
    ignore = torch.from_numpy(d['ignore'])  # True = exclude from loss
```

## Open-source packages (avoid reimplementing astronomy infrastructure)

Core: Astroquery (MAST/VizieR), Astropy (catalog coordinates and tables), ASDF + roman_datamodels + GWCS (official file model and coordinate transforms), SciPy and NumPy (local interpolation, masks, diagnostic Gaussian smoothing). Optional science extra: romancal (official mosaic pipeline), STPSF (PSF simulation), Jdaviz (visual/astrometric cross-checks), reproject and photutils (scientific reprojection and empirical PSF work). These extras are listed for use in dedicated notebooks; they are **not** mandatory or claimed as integrated features. Optional ML extra includes torch/Zarr/PyArrow for later work. A standalone HTML with canvas needs no frontend dependency. A proper web worker or WebGL renderer could be useful later; don't add a heavyweight UI framework for this first pass.

## Verification and troubleshooting

Offline test suite: `uv pip install pytest` then `python -m pytest -q`. Generate fresh synthetic demo in a **new** directory: `roman-explorer demo --out runs/demo_test`. The tests exercise TAN projection round trips including RA wrap, 24 bundled rows, product filename/visit parsing, conservative footprint matching, mask support, weighted visit deduplication, unit rejection, Gaussian diagnostic, synthetic multi-visit 7-band extraction, dataset validation and annotation/COCO-style export. Browser tested with Chromium loading generated folder, rendering, changing recipes/derived layer, annotation, export, navigation. The original development environment blocked live MAST/VizieR/PyPI DNS and file/localhost browser navigation, so the original browser tests injected HTML into a Chromium page. Subsequent local Apple Silicon acquisition trials verified real Orion products and exact output parity for the tested optimizations. LocalStorage persistence across browser restarts and science equivalence outside the tested cohort still need independent validation.

- If archive query returns no data, verify Astroquery >=0.4.12 and official MAST WFI UI `Show API Query`. Search program 1083 / COM / Skycell, then compare returned dataset name and URI format. The product selection is intentionally strict. If the live schema is different, send the returned column names (not credentials), use `--product-list`, or update the archive adapter. No download of raw detector ramps should occur.
- If coordinates/labels fail, inspect catalog table and use CSV fallback with explicit RA/Dec degrees. If official visit URLs change, use `--visits`. If weighted yields no usable samples, inspect attempts and try `--mode single`; don't change unknown science units by guessing.
- If data transfer is too high, run only F213, `--limit 5`, `--batch 1`, or move to Roman Research Nexus. An L3 file may cover much more than the cutout; remotely opening ASDF is not guaranteed byte-range cutout service. A metadata scan is cheap; extraction can read many files when only visit-center metadata is present.
- `--resume` keeps accepted samples and retries failed ones. Keep the original scan plan and scientific extraction settings. For `extract` and `benchmark`, the default is eight readers and lookahead twice the reader count (see [acquisition performance](#acquisition-performance)). Each reader holds one product open at a time; the lookahead window bounds queued and completed outstanding futures, so additional readers or lookahead can increase memory and network use.
- Product reads use the remote archive directly. Archive failures log exception types to avoid exposing signed URLs. Source catalog rows and file metadata may contain truncated large arrays or complex objects in JSON. Preserve original ASDF provenance for final research.

Do not use demo samples as astronomical evidence.

## Control the live viewer over REST

Run the server on the machine that has the viewer and data. Register each dataset you want to open through REST.

```bash
roman-explorer serve --dataset demo --dataset runs/my-dataset
```

Open the printed loopback URL and enter the terminal's pairing code in **Pair REST**. Supply the same code as an HTTP bearer token to a local client. For scripted tests, set `ROMAN_VIEWER_TOKEN` in the server's environment to a generated secret. The viewer remains usable by hand while paired. **Disconnect REST** ends the current tab session. The standalone folder picker continues to work.

Use the existing `127.0.0.1:8765` origin if it holds your browser autosaves. When changing origins, export reviews from the old viewer first and import them on the new origin. Check the save status and export JSON if browser autosave fails.

### Example inspection

With the token available in your shell as `ROMAN_VIEWER_TOKEN`, list datasets and then open one using its returned ID and the revision from `state`.

```bash
api=http://127.0.0.1:8765/api/v1
auth="Authorization: Bearer $ROMAN_VIEWER_TOKEN"
curl -fsS -H "$auth" "$api/datasets"
curl -fsS -H "$auth" "$api/state"
curl -fsS -H "$auth" -H 'Content-Type: application/json' "$api/actions" \
  --data '{"id":"open-1","type":"open_dataset","expected_revision":0,"args":{"dataset_id":"REPLACE_WITH_DATASET_ID"}}'
curl -fsS -H "$auth" "$api/operations/open-1"
```

The revision `0` in this example assumes a freshly opened tab with no manual changes. Poll the operation endpoint until it leaves `pending`. After setting the crop and comparison bands, submit a capture and download the PNG using the ID returned in `result.frames`.

```bash
curl -fsS -H "$auth" -H 'Content-Type: application/json' "$api/actions" \
  --data '{"id":"blink-1","type":"capture","args":{"mode":"blink_pair"}}'
curl -fsS -H "$auth" "$api/operations/blink-1"
curl -fsS -H "$auth" "$api/captures/blink-1-0.png" -o band-a.png
```

### Action arguments

Send `id`, `type`, and `args` to `POST /api/v1/actions`. For mutations, include the current `expected_revision` and, except for `open_dataset`, the active `dataset_id` and `sample_id` at the top level. Reads can include those guards too. Get current IDs, revision, crop, effective display settings and warnings from `GET /api/v1/state`.

| Type | Arguments |
|---|---|
| `open_dataset`, `select_sample` | `dataset_id` or `sample_id` respectively. A unique display name also resolves. |
| `navigate`, `set_queue` | `direction` of -1 or 1, or `search` and/or `queue`. |
| `set_display` | Any of `a`, `b`, `preset`, `mapping` (band to four RGB/L weights), `stretch`, `contrastScope`, `balance`, `layout`, `secondPanel`, `black`, `white`, `strength`, `sat`, `alpha`, `derived`, `mark`, `mask`, `low`, `pressEnhance`. Values use the current viewer control options. |
| `set_viewport`, `set_blink` | `width` and optional `center: [x,y]` in full-cutout pixels, or boolean `enabled`. The view is centered when `center` is omitted. |
| `probe`, `capture` | `x` and `y` for a probe. Capture `mode` is `workspace` (visible science panes), `comparison` (current blink pane), or `blink_pair` (fixed A and B at identical settings). PNGs contain pane labels, masks, annotations and scale bars. |
| `set_review`, `import_reviews` | Review fields `visibility`, `classification`, `confidence`, `features`, `notes`, or the schema-v2 review JSON object. |
| `add_shape`, `undo_shape`, `clear_shapes` | `kind` of `point`, `box`, `line`, `polygon`, or `candidate` and full-cutout pixel `points`; no args for undo; `confirm: true` for clear. |
| `set_shape_review` | Shape index, label, morphology, association, artifact risk, eligibility, confidence and reviewer metadata; optional `confirmed_bands` (unique available filter names, `[]` confirms none, `null` clears restriction, omitted preserves existing value). |

The **PN inspection** button uses the shortest available filter as primary, longest as comparison, the `pn` wavelength composite (shortest blue, middle green, longest red; available-band fallback), global faint contrast, four panes and validity. It retains the short/long comparison while navigating within that dataset. REST clients can choose the same settings via `set_display` with `preset: "pn"`, available `a` and `b`, `contrastScope: "global"`, and the usual stretch arguments.

Contrast scope is `global` (parent image, default), `local` (finite science pixels inside the current viewport; falls back to parent bounds if no finite pixels), or `locked` (freezes per-band numerical bounds from the preceding scope for the current sample). Quality maps remain global and binary validity independent of stretch. The REST snapshot exposes `locked_bounds`. Scope changes do not modify science arrays. Unlock before adjusting percentile bounds; locked bounds reset on sample change.

Download exports with authenticated GET requests to `/api/v1/reviews` and `/api/v1/candidates.csv`. Retry the exact same body with the same operation ID in the current session if delivery is uncertain. Fetch fresh state before changing or resubmitting a stale command. After a disconnect or an `outcome_unknown` result, reconcile current annotations before retrying with a new ID. Operation results and images are retained for a bounded period of activity within the session. Download images you need promptly.

Run the focused acceptance checks with `python -m unittest discover -s tests -p test_live_viewer.py`. The default suite uses a browser-free Node runtime harness and does not launch Chromium. Node can be supplied with ROMAN_TEST_NODE or reused from the optional Playwright Python package's bundled runtime in the project virtual environment. The visual-only Playwright test is opt-in (ROMAN_RUN_BROWSER_TESTS=1), never required for default validation.

## Review and discovery workflow update

Start the loopback viewer with an authorized dataset directory, then pair it once.

```sh
.venv/bin/roman-explorer serve --port 8765 --dataset-root runs
```

The registered dataset selector and REST `GET /api/v1/datasets` discover immediate
children containing schema-v2 manifests, including newly extracted runs. Select
**Open registered** (or use the existing `open_dataset` action) to enable durable
review saves. The registry reports accepted samples and extraction attempt records;
empty datasets report the recorded rejection reasons. Folder-picker-only mode
continues to use browser storage. No archive jobs run inside the server.

Registered reviews are atomically saved in each dataset's existing `reviews.json`.
The API exposes `GET/POST /api/v1/datasets/{dataset_id}/reviews` with a version
receipt. POST accepts `{"version":receipt.version,"reviews":reviewExport}`; a
stale receipt returns 409. Browser/disk disagreements retain the local copy and
require explicit reconciliation. Imported annotations and disk API writes reject
invalid or inconsistent sky coordinates (tolerance 0.01 source pixel) and
confirmed-band restrictions containing unavailable or duplicate filters. A reconnect never blindly replays an interrupted
action; inspect state before retrying. Existing pairing and target/revision guards
remain in effect.

Start tiled review at 256 pixels (25% overlap) or call the revision-guarded
`inspect_tile` action with `width`, `overlap`, `index`, and optional `blind:true`.
Tiles span the parent field; the latter hides the catalog marker. Tile progress
counts opened tiles, not independently verified inspection. For a truly blind
experiment give reviewers only captures without catalog identifiers or metadata.
Use **Focus shape** to inspect an off-center structure; the 128-pixel crop is
available for compact features.

New shapes start as candidates. Select a shape to set its own label, observed
morphology, association, artifact risk and training status. The bounding-region
valid fraction is calculated per band. An eligible shape requires a known class
and supported association or independent verification. Legacy shapes remain readable and retain prior
sample-level export rules, except unknown/invalid geometries are omitted. New
candidate-only images cannot become implicit negatives. Export includes the
source WCS and filters out ineligible geometry.

To freeze and score an experiment without downloading data:

```sh
# Create a JSON settings file describing the condition being tested.
.venv/bin/roman-explorer experiment-plan --name native-blind --dataset runs/my-dataset --settings settings.json --out native-plan.json
.venv/bin/roman-explorer experiment-score --plan native-plan.json --observations observations.json --out native-score.json
```

The plan freezes manifest hashes, case IDs/order, physical group and split, and
settings. Keep the case mapping private during blind review. Observations are a
JSON array of records containing `case_id`, `status` (visible, partial, uncertain,
not_visible, unusable), `seconds`, and `searched_fraction` (0–1). Optional fields
are `known_positive`, `recovered`, `confirmed_candidates`, `false_candidates`, and
`unknown_candidates`. Only use known-positive or adjudicated candidate counts
after independent verification. Scores report case-level recall, adjudicated
precision, unknowns, elapsed time and searched case area; overlapping cutouts
do not imply independent sky area.

The Orion Press Release composite is available across datasets. With the original
F213/F106/F062/F146 calibrated bands and validity maps, it uses the unchanged
Orion recipe. Missing bands use the nearest available calibrated Roman filter
by nominal wavelength (for example F158 replaces F146 in Galactic center
fields). The displayed note and REST display.press_bands identify the four
effective channels in R/G/B/luminance order. Single-band calibrated data displays
in grayscale. When no calibrated bands with validity maps are available, the
recipe uses a normalized wavelength-order display and reports that fallback.
The adaptation is a presentation approximation, not a validated new press
calibration. Science and quality arrays remain unchanged.

### Press Release exposure

**Dataset auto** is the default. It samples valid luminance pixels from up to
16 parent images and uses the median field P10, P50 and P99 to adapt shadows,
midtones and highlights to the Orion reference. Calibration is shared across
the dataset. While it is pending, or if the sample is insufficient, the
viewer uses the fixed recipe as its baseline.

Use **Exposure compensation** to adjust luminance in stops and **Reset
exposure** to return to 0 EV. Through REST, use `set_display` with
`exposureMode` set to `fixed` or `dataset`, and `exposureCompensation`
between −4 and +4. The viewer indicates when Fixed is active. Read the mode,
manual EV and calibration status from the display state. The stops reported
under `display.exposure` describe the midpoint adjustment. Shadow and
highlight slopes are computed separately.

## Multi-object labeling and REST control

The object inspector uses separate object and geometry IDs on shape records. Existing
schema-v2 entries retain their historical fields; the canonical taxonomy is
`roman_workbench/data/object_taxonomy.json`. Use the object list to select an
annotation, and the inspector to review its class and evidence. Box, polygon,
line and point annotations remain separate from discovery markers. New objects
start as candidates without confirmed wavelength evidence.

The REST interface retains `expected_revision`. Query `GET /api/v1/capabilities`
and `GET /api/v1/taxonomy` to discover new commands and label codes.
`GET /api/v1/objects` returns the active sample's objects. Keep canonical dataset
and sample guards on mutations. An agent can create multiple provisional objects
in one `batch_create` command, with `objects` containing kind, points and label.
Use `patch_object` with object_id and patch to update its evidence. Use
`select_objects` with object_ids to select independently of array order.
Read the latest state before each command. Save through the paired viewer, and
compare the disk review version and content before exporting. The human takeover
control stops external mutations until resumed.

On a disposable registered sample only, run the HTTP-only example after pairing
and opening the intended sample:

```sh
.venv/bin/python examples/rest_object_review.py --dataset DATASET_ID --sample SAMPLE_ID --write-fixture
```

Set ROMAN_VIEWER_TOKEN privately. The example adds provisional objects and does
not assert scientific truth. Omit --write-fixture to read state without editing.

The CLI exporter uses stable numeric category IDs and records the taxonomy
version and class mapping in the manifest. Historical numeric IDs were
encounter-order dependent; combine exports by semantic class code, not historical
numeric ID. Use `--classes galaxy` to explicitly choose the training
classes. For coverage-aware reviews, background loss is restricted to regions
adjudicated for every selected class; absent coverage supplies no safe
background. Confirmed positives, validity masks, unresolved-region exclusions and
the additional run-specific loss-mask policies still apply. Untouched legacy
reviews preserve historical behavior.




### Browser-free validation

Run the default suite without starting a browser:

```sh
.venv/bin/python -m unittest discover -s tests -q
```

The test harness executes the real script from viewer/index.html in Node with a
small DOM test double constructed from the viewer's HTML controls. It exercises
object commands, actual event handlers, guards, evidence validation, revision
state and typed-array pixel processing. A second test sends commands through the
real authenticated loopback server, delivers them to the same JavaScript
executor, and checks the saved review and training exporter on a disposable
registered dataset. No host installation or browser download is necessary.
If the bundled runtime is unavailable, point ROMAN_TEST_NODE at an existing Node
executable in an isolated environment. This validates behavior and scientific
data handling; it cannot verify actual layout, canvas appearance, focus or
foreground frame timing.

## License

Required Notice: Copyright (c) 2026 Michael Becker

Roman Workbench is source-available under PolyForm Noncommercial 1.0.0 with project-specific permissions and conditions. [Full licensing terms](LICENSE)

- **Universities and nonprofits.** University research is free, including industry-sponsored work. Any legally organized nonprofit may use Workbench free of charge for any purpose, including profit-generating activities.
- **Outputs.** Authors may publish, license or sell their images, catalogs and annotations, even if they planned to sell them from the start. Creators may use Workbench to make and regularly sell self-directed finished works. A company may buy and use those outputs. Rights in third-party inputs and any software copied into an output still apply.
- **Commercial software use.** Individuals and businesses need a commercial license to sell custom processing or analysis services to clients, subject to the university and nonprofit permissions above. A for-profit business needs a separate written license to run Workbench for internal commercial R&D, paid consulting or a commercial hosted service. Contact [mike@beckerfuffle.com](mailto:mike@beckerfuffle.com).
- **Attribution and forks.** Truthful attribution is welcome. Obtain written permission before implying endorsement. Identify distributed forks and changed files as modified and include the complete license.

Citation is optional. Release metadata is in [CITATION.cff](CITATION.cff). For patches, see the [contribution terms and acceptance statement](CONTRIBUTING.md).
