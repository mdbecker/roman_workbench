# Troubleshooting

Run CLI commands from the repository root in the environment created in the [quick start](quick-start.md). Use `roman-explorer --help` or append `--help` to a subcommand for its supported options.

## Installation

**The command is not found.** Activate the environment with `source .venv/bin/activate` and check `roman-explorer --version`. Complete the installation in the [quick start](quick-start.md) if the command is still unavailable.

**Dependency resolution fails, or the MAST interface is unavailable.** Check that the environment uses the recommended Python 3.12 and that installation permits prereleases. The archive adapter requires Astroquery 0.4.12 or newer with Roman product access. If a suitable release cannot be resolved, consult the [STScI MAST API instructions](https://outerspace.stsci.edu/spaces/Roman/pages/473858402/APIs) rather than downgrading to an incompatible release.

## Acquisition

**The scan returns no candidates.** Check the program, visit list and required filters against MAST. Review `coverage.csv`; a metadata match indicates possible coverage, not usable pixels. For a catalog lookup failure, supply an explicit coordinate CSV with RA and Dec in degrees using `--objects`. For a changed visit list or product metadata schema, use `--visits` or `--product-list` as appropriate. See [Acquisition](acquisition.md) for input formats.

**Extraction accepts fewer samples than requested or stops early.** Exit status 2 indicates an incomplete acquisition. Inspect the accepted samples and attempt records in `dataset.json` and run `roman-explorer validate --dataset PATH` (replace `PATH` with the dataset directory). An interrupted extraction can be resumed with the original plan, output directory and extraction settings as described in [Acquisition](acquisition.md). A validation report of zero errors does not guarantee that the requested sample count was reached.

**Weighted extraction rejects products.** Check the attempt records for missing units, weights or insufficient valid coverage. Inspect the data in single mode in a separate output directory if appropriate; do not assign missing units or weights by assumption. See [Scientific methods](scientific-methods.md) for the differences between extraction modes.

**Downloads consume too much memory or bandwidth.** Large archive products can require reading much more data than the output cutout needs. Reduce the number of fields or requested bands when planning, or reduce the extraction concurrency and batch size. See [Acquisition](acquisition.md) for resource requirements and options.

## Viewer

**The page does not open.** Check that the `serve` command is still running and use the exact loopback URL printed in the terminal. If the port is occupied, stop the existing server or select a free port with `--port`. Export reviews before changing to a different origin because browser storage is origin-specific.

**A dataset is not listed or fails to open.** Check that the server was started with the correct `--dataset` or `--dataset-root`, pair the viewer and select **Refresh datasets**. A registered dataset must contain a supported manifest and have at least one accepted sample to open. If using **Open dataset folder**, select the directory containing `dataset.json`, not an individual sample directory. Validate the dataset if files are missing or corrupt.

**The image is black, incomplete or slow to render.** Verify the availability of the comparison filters and check the validity layer. Reset or adjust the display controls before assuming the science data are missing. Large parent images and multi-panel rendering can increase memory and processing time; use smaller cutouts for more responsive review. See the [Viewer guide](viewer.md).

**The viewer still shows the old interface after installation or an update.** Reload the page, using a hard refresh if necessary, and ensure you are opening the URL of the current server.

## Reviews and exports

**Changes are not being saved.** For persistent disk saves, open the registered dataset in a paired viewer and wait for **Saved to disk**. If a disk conflict appears, use **Export reviews** to preserve the local version before deciding whether to reload the disk reviews or save the local reviews to disk. Browser storage alone is not a substitute for an exported backup. See [Annotations and exports](annotations-and-exports.md).

**An import is rejected.** The review must match the dataset ID. Check that geometry, sky coordinates and confirmed filters refer to the sample and its available bands. Import the review into the original dataset rather than editing the dataset ID to force a match.

**An export contains fewer samples than expected.** Check the requested bands, selected classes, annotation eligibility and review coverage. Synthetic exports require an explicit `--allow-synthetic` flag and are intended for testing only. See [Annotations and exports](annotations-and-exports.md) for export criteria and mask semantics.

**REST requests fail or report stale state.** Verify pairing, the current dataset and sample IDs, and the state revision. Do not blindly repeat a mutation after an interrupted session or unknown outcome. See the [REST API reference](rest-api.md) for authentication, errors and recovery.

## Reporting problems

When opening an issue, include the Workbench and Python versions, the command or viewer steps, the error message, and a minimal reproducible example where possible (the synthetic demo is useful for viewer issues). Remove credentials, pairing codes, signed URLs and sensitive observation or annotation data from reports.
