# Acquiring Roman observations

Roman Workbench separates archive discovery from image extraction. A metadata scan identifies candidate prompt Level 3 skycell coadds in the Mikulski Archive for Space Telescopes (MAST). Extraction then reads those products and reprojects the data into calibrated, multiband cutouts with accompanying quality layers.

Run the commands below from the repository root with the [uv environment activated](quick-start.md#install). Real-data acquisition requires network access to MAST; catalog and visit-list queries may require access to VizieR and STScI as well.

## Example datasets

The repository includes three prepared acquisition plans in `examples/plans/`. The plans specify the products, coordinates, filters and sampling; they do not contain science pixels. Each user downloads the required archive data.

| Plan | Contents | Approximate local sample files |
|---|---|---:|
| `hops99-f213.json.gz` | One Orion field, 1024 × 1024, F213 | 15 MiB |
| `carina-plane-pair.json.gz` | Five Carina fields, 1024 × 1024, F129 and F213 | 152 MiB |
| `lmc-reference.json.gz` | Five Large Magellanic Cloud fields, 2048 × 2048, eight filters | 2.36 GiB |

All three use a scale of 0.11 arcsec/pixel. The sizes exclude caches and network transfer overhead. Start with the single-field example:

```sh
roman-explorer extract --plan examples/plans/hops99-f213.json.gz --n 1 --mode weighted --out runs/orion-example
roman-explorer validate --dataset runs/orion-example
roman-explorer serve --dataset runs/orion-example
```

Follow [Open a dataset](quick-start.md#open-a-dataset) to view the result. To download either of the larger examples, use the corresponding command:

```sh
roman-explorer extract --plan examples/plans/carina-plane-pair.json.gz --n 5 --mode weighted --out runs/carina-example
roman-explorer extract --plan examples/plans/lmc-reference.json.gz --n 5 --mode weighted --out runs/lmc-example
```

Validate and serve the chosen output directory in the same way. Check the accepted sample count against the table, as well as the validation error count.

## Plan a custom dataset

### Supply field coordinates

Create a CSV file (`fields.csv`, for example) with the following columns:

| Column | Description |
|---|---|
| `id` | Unique field identifier |
| `ra_deg`, `dec_deg` | Right ascension and declination, in decimal degrees (ICRS) |
| `label` | Optional existing classification |
| `group_id` | Optional identifier shared by related fields |
| `extent_arcsec` | Optional angular extent in arcseconds |
| `source`, `coordinate_role` | Optional coordinate provenance and description |

Coordinates must satisfy 0 ≤ RA < 360 and −90 ≤ Dec ≤ 90. A catalog designation or existing label is reference metadata, not a confirmed annotation.

Choose a region appropriate for the coordinates and requested filters:

```sh
roman-explorer scan --region orion --objects fields.csv --size 1024 --out runs/custom-plan
```

The built-in region presets specify an archive program, default filters and, where applicable, an official commissioning visit list:

| Region | Default requested filters |
|---|---|
| `orion` | F062, F106, F146, F158, F213 |
| `carina` | All eight filters |
| `center` (Galactic Center) | F062, F106, F129, F158, F184, F213 |
| `plane` (Galactic plane) | All eight filters |

Use `--bands` to select filters and `--required` to identify those a cutout must contain. Region-based scans require F213 by default; if selecting a different subset, specify its required filters explicitly.

Available imaging filters are F062, F087, F106, F129, F146, F158, F184 and F213. The default field width and scale are 1024 pixels and 0.11 arcsec/pixel. Set `--size` (32–4096 pixels) and `--scale` (greater than zero and at most 1 arcsec/pixel) before generating the plan.

### Use catalog coordinates

Instead of supplying a CSV, omit `--objects` to use the region preset's reference catalog: `orion`, `carina`, `pn` for the Galactic Center or `uwish2` for the Galactic plane. To select a different catalog, specify `--catalog` (repeatable). Supported catalog identifiers are `orion`, `carina`, `proplyds`, `mho`, `pn` and `uwish2`.

Choose catalog positions within the region covered by the requested Roman program. Catalog-based plane scans require `--limit` to cap the number of positions; `--limit` applies before coverage matching in any region. The plane catalog adapter rejects obviously incomplete UWISH2 catalog responses; use `--objects` with a vetted coordinate list when full catalog delivery is unavailable. For VizieR catalogs, `--catalog-mirrors` accepts an alternative mirror configuration JSON.

### Specify an archive program

For a program outside the built-in presets, use a versioned JSON dataset specification. The bundled [Large Magellanic Cloud specification](../roman_workbench/data/lmc_press_release.json) describes five fields from the public release, using seven filters. Generate a new plan for those fields with:

```sh
roman-explorer scan --dataset-spec roman_workbench/data/lmc_press_release.json --out runs/lmc-plan
```

To define your own dataset, copy the specification, provide a coordinate CSV and change the fields below as needed. `--dataset-spec` and `--region` are alternative ways to select an archive program.

| JSON property | Description |
|---|---|
| `schema_version` | Required; must be 1 |
| `program` | Required; integer Roman program ID, 1–99999 |
| `region` | Required; lowercase identifier used to label the dataset |
| `bands` | Required; nonempty list of requested imaging filters |
| `objects_csv` | Coordinate CSV path relative to the specification, or supply `--objects` on the command line |
| `required` | Required filter subset; defaults to all requested bands |
| `size`, `scale` | Field width and pixel scale; defaults to 1024 pixels and 0.11 arcsec/pixel |
| `visit_url` | Optional official public HTTPS visit-list CSV URL (no credentials, query or fragment) |
| `quality`, `split` | Optional provenance and dataset partition labels |

Consult the [Roman commissioning dataset documentation](https://roman-docs.stsci.edu/roman-news-hub/roman-commissioning-datasets) to identify the program and visit subset. Without a visit list, a dataset-spec scan considers the program's prompt skycell products. The CLI can override the field size, scale, requested and required bands, and coordinate CSV when building the plan. The `--seed` option (default 42) controls the deterministic permutation of input fields.

### Archive metadata and coverage

Both region and dataset-spec scans accept `--visits` to supply a local visit CSV with 19-digit Roman visit identifiers (`visit_id`) for the selected program. If an `exposure_type` column is present, only imaging visits are included. `--product-list` supplies a previously obtained MAST product-list CSV containing `uri` and, optionally, an STC-S footprint in `s_region`. Only eligible prompt L3 coadd products from the selected program and applicable visits are used.

Scan results are written to `coverage.csv` and `scan.json` (the `coverage` subcommand is an alias for `scan`). The former summarizes candidate filter coverage for each field; the latter records the plan's coordinates, products and settings for repeatable extraction.

Metadata coverage is a conservative estimate, not a guarantee of image coverage or object visibility. Exact pixel coverage is checked during extraction. Metadata and catalog results are cached where applicable in `.roman-cache/` by default; use `--cache` to change this path or `--refresh` to request refreshed results when scanning.

## Extract and validate

Use the scan plan to extract the desired number of accepted fields. For example, to extract one field from the custom plan above:

```sh
roman-explorer extract --plan runs/custom-plan/scan.json --n 1 --mode weighted --out runs/custom-data
roman-explorer validate --dataset runs/custom-data
```

`weighted` (default) selects one contributing skycell per visit at each pixel and combines compatible visits using relative archive weights. `single` selects the individual product with the best valid coverage, breaking ties by relative weight. Use a separate output directory to compare modes.

Extraction accepts a band only if its central pixel is valid and its valid fraction reaches `--min-valid` (default 0.95). A sample must contain all required filters; nonrequired bands may be missing. The requested sample count (`--n`, default 5) is a target for accepted samples, not attempted fields. Use `roman-explorer extract --help` for all options.

The resulting `dataset.json` records sample metadata and extraction attempts; `samples/` contains the per-band arrays. Check the accepted count and the [validation report](annotations-and-exports.md#validate-and-export-training-data) before opening the dataset. See [scientific methods](scientific-methods.md) for details of reprojection, weighting and uncertainty.

## Storage and memory

Each stored band uses 15 bytes per pixel: three 32-bit floating-point arrays (science, weight and uncertainty), a 16-bit visit count and an 8-bit validity mask. For example, five fully populated bands at 1024 × 1024 require 75 MiB per sample, excluding metadata. Doubling the field width quadruples this storage requirement.

Archive transfers may be much larger than the resulting cutouts: opening a compressed ASDF product can require reading large native arrays. The extractor does not guarantee server-side pixel cutout transfers. Allow space for cached files, and anticipate network use even when processing small fields.

The extraction defaults are eight concurrent product readers (`--workers`), an outstanding-product limit of twice the reader count (`--lookahead`) and field batches of four (`--batch`). Shared products can be reused across several fields in a batch. Memory use depends on the product sizes, output field size and concurrency. On a memory-constrained system, add `--workers 4 --lookahead 4 --batch 1` to an extraction command, or lower the values further. Reducing the requested field size or number of filters requires a new scan plan.

## Resume or retry extraction

A successful extraction exits with code 0. Exit code 2 means fewer samples were accepted than requested; any accepted samples remain on disk. Operational failures generally exit with code 1.

For interrupted or incomplete acquisition, repeat the original extraction command with `--resume`. For example:

```sh
roman-explorer extract --plan runs/custom-plan/scan.json --n 1 --mode weighted --out runs/custom-data --resume
```

Use the same plan, output directory and scientific extraction settings. `--n` specifies the desired **total** accepted count, including existing samples. Completed samples are retained and unaccepted candidates can be retried. To change coordinates, filters, sampling or extraction mode, create a new dataset rather than mixing incompatible data.

If weighted extraction rejects products with missing weights or unknown units, inspect the recorded attempts and consider single mode in a new directory. Do not invent missing calibration metadata.

See [troubleshooting](troubleshooting.md) for archive queries, catalog problems and download failures.
