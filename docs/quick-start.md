# Quick start

## Install

Roman Workbench requires Python 3.11 or later and a modern desktop browser (Chrome is recommended). This guide uses Python 3.12 and [uv](https://docs.astral.sh/uv/getting-started/installation/). Install uv first if it is not already available.

Clone the repository, then create an environment and install the package:

```sh
git clone https://github.com/mdbecker/roman_workbench.git
cd roman_workbench
uv venv --python 3.12
source .venv/bin/activate
uv pip install --prerelease allow -e .
roman-explorer --version
```

If you already have a clone, start from its root directory. The base installation includes the viewer and its built-in composite recipes; no separate frontend dependencies, PyTorch installation or model download is required.

## Try the synthetic demo

Generate a small dataset locally, validate it and start the viewer:

```sh
roman-explorer demo --out demo
roman-explorer validate --dataset demo
roman-explorer serve --dataset demo
```

Validation should report `3 samples; 0 errors`. The demo is synthetic and requires no access to astronomical archives.

## Open a dataset

1. Open the loopback URL printed in the terminal.
2. Enter the terminal's pairing code in **Pairing code** and click **Pair REST**.
3. Select the dataset from the registered dataset list and click **Open registered**.

Explore the images, change the composite recipe and try the annotation tools. Registered datasets save reviews to disk. Use **Export reviews** to keep a separate copy; see [annotations and exports](annotations-and-exports.md).

Press Ctrl-C in the terminal to stop the server. To reopen the demo, run only the `serve` command above; the generated files and saved reviews remain in the dataset directory.

## Download Roman observations

The [acquisition guide](acquisition.md#example-datasets) provides three ready-to-use download plans, starting with a small single-filter dataset. Run the extraction command for the example you want, validate the resulting directory, then serve and open it as described above.

Continue with the [viewer guide](viewer.md) or see [troubleshooting](troubleshooting.md) for installation and acquisition problems.
