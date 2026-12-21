# Annotations and exports

Use the viewer to record classifications and spatial annotations on astronomical cutouts. Reviews are stored separately from the extracted science data. See [using the viewer](viewer.md) for opening a dataset and inspecting the images.

## Review a sample

The **Scientific review** sidebar records sample-level visibility, classification, confidence (1–5), morphology features and notes. Record visibility separately from class: a catalog entry that is not detectable is not necessarily a verified negative. Historical catalog classifications are context, not confirmed annotations.

## Annotate individual objects

Use **Spatial annotation → Tool** to draw on any linked pane.

| Tool | Action |
|---|---|
| Bounding box | Drag between opposite corners. |
| Polygon | Click at least three vertices and choose **Finish shape** or press Enter. |
| Centerline | Click at least two vertices and finish the shape. |
| Keypoint | Click a position. |
| New candidate coordinate | Click a position to record a marker for follow-up acquisition. |
| Select / edit object | Click an existing object to select it. Drag vertices, or Alt-drag inside its bounds to move unlocked geometry. |

Press Escape to discard an unfinished draft. **Undo**, **Redo** and **Clear shapes** manage edits; clearing all shapes requires confirmation. Select an annotation by clicking the numbered object list or its geometry. Shift-click list entries for multiple selection. Use **Hide/show**, **Lock/unlock**, **Isolate**, **Duplicate**, **Delete** and **Next unresolved** to manage the annotations. Locked objects cannot be moved or deleted until unlocked. **Overlays** controls how geometry and labels are displayed.

The shape coordinates are continuous, zero-based pixels of the full parent image, not coordinates of the zoomed viewport. Each shape also stores its corresponding ICRS sky coordinates in degrees. Distinct object and geometry IDs identify individual annotations.

### Record evidence

New objects start as candidates with no confirmed bands, independent of the sample-level classification. Select an object and use the inspector to record:

- **Shape class**, **Object visibility**, observed morphology and morphology confidence;
- association with the source (**uncertain**, **supported**, **unrelated**, or **Independently verified**), truncation, artifact risk and notes;
- reviewer or provenance, and the filters in which the object is confirmed;
- **Training status**: candidate, eligible or excluded.

The inspector reports valid-pixel fractions in the bounding region for each available band. This is a measure of pixel support, not a confidence score. Use **Restrict training to confirmed bands** to select the bands providing morphological evidence. Choose **Apply evidence** to save the evidence and training status. A known class and supported association or independent verification are required for eligibility. Confirmed filter evidence is also required for exporting newly created objects as detections. For classes requiring external evidence, record the independent verification and supporting notes.

Use **Search classes** to find a class by name or alias in the full taxonomy when paired. Its codes and stable numeric IDs are defined in [object_taxonomy.json](../roman_workbench/data/object_taxonomy.json). **Repeat class** with **Apply class to new shapes** sets the initial class of new objects. It does not verify them. Changing geometry or class invalidates previous eligibility and confirmed-band evidence; re-review the object and apply evidence again.

### Record reviewed regions

For training exports that include background, mark the area reviewed for each relevant class. Expand **Review region**, enter the class codes separated by commas, choose a coverage status and click **Record current view coverage**.

Only areas marked **adjudicated** for every selected training class are treated as safe background. Partially or fully searched regions do not by themselves establish a negative. Excluded regions can apply to specified classes or to all classes (leave class codes blank). Changing object geometry or class can clear review coverage; check the coverage again after edits.

### Record candidate coordinates

The **New candidate coordinate** tool records a provisional sky position instead of a detection geometry. **Export candidate CSV** writes coordinates, IDs, group, source and region. Use the CSV as a target list with `scan --objects` and the corresponding region or dataset specification; see [acquisition](acquisition.md#supply-field-coordinates). Keep different archive programs in separate input lists. The tool does not confirm new astronomical objects.

## Saving reviews

Reviews autosave to browser storage when available, keyed by dataset ID. Prefer opening a registered dataset in the paired [local server](viewer.md#open-a-dataset), which additionally writes the review atomically to `reviews.json` in that dataset's directory. Check the save status in the review sidebar before closing the viewer or changing datasets.

A version check protects against overwriting a review written by another session. If the disk and browser versions differ or disk saving fails, local changes are retained. Export local changes before choosing **Reload disk reviews** (replace the browser version) or **Save local reviews to disk** (replace the disk version). Use the latter only after checking the current disk copy. Reconnect before reconciling a disconnected session.

**Export reviews** downloads schema-v2 review JSON containing annotations, candidate positions and the dataset ID. **Import reviews** accepts reviews for the current dataset only; imported sample entries replace the corresponding local entries. Review loading and disk writes check geometry and consistency of sky coordinates with the parent cutout, including a tolerance of 0.01 source pixel, and reject duplicate or unavailable confirmed filters.

In folder-picker mode there is no disk autosave. Use a consistent local viewer origin for browser storage, and export JSON regularly as a backup, particularly when changing origins or if browser storage is unavailable or full. **Save & next** saves the review and advances to the next sample.

## Validate and export training data

From the activated environment, validate the source dataset before exporting. For example, after reviewing a registered real dataset:

```sh
roman-explorer validate --dataset runs/my-dataset
roman-explorer export --dataset runs/my-dataset \
  --annotations runs/my-dataset/reviews.json \
  --bands F213 --out training/my-dataset
```

Use the downloaded review JSON in place of `reviews.json` if necessary. Validation checks the manifest schema, required filters, layer paths and sizes, and the agreement between finite science pixels and validity masks. It writes `quality_report.json` to the dataset. It does not independently verify astronomical classifications or calibration.

Select the input filters with `--bands` (default F213) in the desired order. Samples missing a requested band are skipped. Use `--classes` to select taxonomy class codes explicitly; otherwise classes are inferred from eligible detections. Synthetic exports require the explicit `--allow-synthetic` option for testing only.

### Detection eligibility and background

- Box and polygon detections require valid geometry, a known class, eligible training status and supported association or independent verification. For objects created in the viewer or through the object API, confirm at least one of the requested export bands. For coverage-aware reviews, the class must be exportable according to the taxonomy.
- Point, line and candidate markers remain review geometry in JSON; they are not detection boxes or polygons.
- For class-specific coverage, background is included only where all selected classes have adjudicated coverage. Unreviewed or excluded areas are ignored; invalid pixels in any exported band are also ignored.
- Ineligible or unselected box and polygon regions are rasterized into an ignore mask. Eligible detections take precedence over overlapping ignored shapes, except explicit review-region exclusions and invalid pixels in coverage-aware reviews.
- Earlier reviews without per-shape eligibility retain sample-level visible/partial classification rules. An explicit empty confirmed-band list excludes detection geometry, while missing or null band restrictions may be accepted for earlier shapes. The exporter will not infer negatives from non-detections. Update older reviews with class-specific coverage before using them as background.

### Output files

| File | Contents |
|---|---|
| One `.npz` per exported sample | `science`: float32 array with shape (bands, height, width); `valid`: same-shape boolean finite-pixel mask; `bands`: ordered filter names; `ignore`: 2D boolean loss mask (`True` means exclude from loss). |
| `training_manifest.json` | Source dataset, sample and file IDs, WCS, group and split, selected bands, annotations, ignored shapes, taxonomy version and class-to-numeric-ID mapping. |
| `coco.json` | COCO-style detection annotations and geometry referencing the NPZ arrays, not conventional RGB files. |

Use the validity mask when handling missing pixel values. Training code must explicitly consume the ignore mask: ordinary COCO readers do not apply it automatically.

```python
import numpy as np
from pathlib import Path

path = next(Path("training/my-dataset").glob("*.npz"))
with np.load(path) as sample:
    science = np.where(sample["valid"], sample["science"], 0)
    valid = sample["valid"]
    ignore = sample["ignore"]  # True means exclude from loss
    bands = sample["bands"]
```

To use optional ML analysis libraries (PyTorch, Zarr and PyArrow), install the extra in the active environment with `uv pip install --prerelease allow -e '.[ml]'`. The exporter itself requires no training framework.

The exporter preserves group and split assignments and rejects inconsistent split assignments for the same group or physical system. Review groups and split definitions before using the data for training or evaluation. Merge class mappings by semantic class code rather than assuming older exports use the same numeric category IDs. No model is trained by the exporter.
