# Roman Workbench quick start

Start with the generated demo to check the installation, or go straight to HOPS 99 for a small real download. The repository includes the CLI, browser viewer, filter and target definitions, and three frozen acquisition plans. Each user downloads their own Roman pixels from MAST. The LMC renderer and its trained weights are already embedded in the HTML. The base install runs the GUI without PyTorch or a model download.

## Install from a clone

From the repository root, using Python 3.12 on macOS or Linux:

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install --pre -e .
roman-explorer --version
```

## Try the viewer offline

```sh
roman-explorer demo --out demo
roman-explorer validate --dataset demo
roman-explorer serve --dataset demo
```

Validation should report **3 samples, 0 errors**. Open the printed loopback URL in Chrome, click **Open dataset folder**, and select the generated `demo/` directory containing `dataset.json`. For REST control, use **Pair REST** with the code printed in your terminal and select the registered dataset. Press Ctrl-C in the terminal to stop the server. To reopen the same demo, run only the serve command.

## Download a real run

These compressed JSON files freeze the acquisition settings for three example datasets. Each contains the targets, visits, product identifiers, band requirements and sampling needed by extraction. Choose one row. Output sizes below are measured sample directories from the original runs, excluding caches and network overhead.

| Frozen plan in `examples/plans/` | What you get | Local sample files |
|---|---|---:|
| `hops99-f213.json.gz` | One 1024 × 1024 Orion field centered on HOPS 99. F213 only. Smallest first download. | 15 MiB |
| `carina-plane-pair.json.gz` | Five 1024 × 1024 Carina MHO fields. Blink F129 against F213. | 152 MiB |
| `lmc-reference.json.gz` | Five 2048 × 2048 LMC fields, eight filters and three selected visits per field and filter. Includes NGC 1916, N119 and the ESO 56-104 / LEDA 3696977 field. | 2.36 GiB |

All three use 0.11 arcsec/pixel. Run the command for your choice, using a fresh output folder:

```sh
roman-explorer extract --plan examples/plans/hops99-f213.json.gz --n 1 --mode weighted --out runs/hops99
roman-explorer extract --plan examples/plans/carina-plane-pair.json.gz --n 5 --mode weighted --out runs/carina-pair
roman-explorer extract --plan examples/plans/lmc-reference.json.gz --n 5 --mode weighted --out runs/lmc-reference
```

Validate and open the chosen output. For example:

```sh
roman-explorer validate --dataset runs/hops99
roman-explorer serve --dataset runs/hops99
```

Check the accepted sample count against the table as well as the validation error count. Exit code 2 from extraction means fewer samples passed than requested. To continue an interrupted download, repeat the same extraction command with `--resume`, the same output path and the original total `--n`. For a more memory-constrained machine, use `--workers 4 --lookahead 4 --batch 1`.

## Extract a new dataset

For a new scan of the five public LMC release fields, use the supplied release specification. It requests the seven published composite bands across the specified visits. The frozen eight-band reference above uses a smaller visit selection.

```sh
roman-explorer scan --dataset-spec roman_workbench/data/lmc_press_release.json --out runs/my-lmc-plan
```

Review `runs/my-lmc-plan/coverage.csv` for your fields and required filters. Keep the resulting `scan.json` as your frozen plan. Then run:

```sh
roman-explorer extract --plan runs/my-lmc-plan/scan.json --n 5 --mode weighted --out runs/my-lmc
roman-explorer validate --dataset runs/my-lmc
roman-explorer serve --dataset runs/my-lmc
```

For your own coordinates, copy the [release spec](../roman_workbench/data/lmc_press_release.json) and [target CSV](../roman_workbench/data/lmc_press_targets.csv) to a local working directory. Set `objects_csv` relative to the spec and provide `id,ra_deg,dec_deg` for each target. Set the appropriate archive program, visit list, bands, required bands, field size and scale. Scan into a new directory whenever these settings change. Metadata identifies possible coverage. Extraction measures valid pixels, and validation checks the files written to disk.

See the [main README](../README.md) for viewer controls, export formats and REST examples.
