# Roman Workbench

Roman Workbench is an independent toolkit for exploring images from the Nancy Grace Roman Space Telescope. It downloads calibrated observations from the Mikulski Archive for Space Telescopes (MAST), extracts multiband image cutouts, and provides an interactive browser viewer for comparing filters, annotating astronomical objects, and preparing labeled datasets for further analysis.

The command-line tools and viewer run locally. Archive access requires an internet connection; visualization and annotation of downloaded data do not. It is not an official NASA or STScI product.

[Getting started](docs/quick-start.md) · [Documentation](docs/README.md) · [Example datasets](docs/acquisition.md)

## Color composites

Three false-color renderings of the same Roman field in each of three regions (observations from MAST).

| Recipe | Large Magellanic Cloud | Orion | Carina |
|---|---|---|---|
| **LMC** | ![LMC composite of the Large Magellanic Cloud](docs/recipe-gallery/large-magellanic-cloud-lmc.webp) | ![LMC composite of Orion](docs/recipe-gallery/orion-lmc.webp) | ![LMC composite of Carina](docs/recipe-gallery/carina-lmc.webp) |
| **Orion** | ![Orion composite of the Large Magellanic Cloud](docs/recipe-gallery/large-magellanic-cloud-orion.webp) | ![Orion composite of Orion](docs/recipe-gallery/orion-orion.webp) | ![Orion composite of Carina](docs/recipe-gallery/carina-orion.webp) |
| **Wavelength order** | ![Wavelength-order composite of the Large Magellanic Cloud](docs/recipe-gallery/large-magellanic-cloud-wavelength-order.webp) | ![Wavelength-order composite of Orion](docs/recipe-gallery/orion-wavelength-order.webp) | ![Wavelength-order composite of Carina](docs/recipe-gallery/carina-wavelength-order.webp) |

See the [viewer guide](docs/viewer.md) for the available recipes and display controls.

## Features

- Find observations using archive metadata, supported catalogs, or custom lists of sky coordinates.
- Extract calibrated cutouts on a common sky grid, with per-filter validity, relative weights, visit counts, and approximate uncertainties.
- Compare synchronized image panels, color composites, individual filters, and quality maps; blink between filters and adjust contrast without modifying the science arrays.
- Annotate multiple objects using boxes, polygons, lines, and points. Record classifications, confidence, wavelength evidence, and notes with pixel and celestial coordinates.
- Export reviews and candidate coordinates, or prepare multiband NumPy datasets with validity masks, loss masks, and COCO-style detection annotations.
- Automate image inspection and annotation through an authenticated local REST API.

## Installation

The package requires Python 3.11 or later; Python 3.12 is recommended. Install [uv](https://docs.astral.sh/uv/) and use the following commands in a terminal from a clone of this repository:

```sh
uv venv --python 3.12
source .venv/bin/activate
uv pip install --prerelease allow -e .
roman-explorer --version
```

Chrome is recommended for the viewer. The base installation does not require a separate JavaScript toolchain or machine learning framework. See [Getting started](docs/quick-start.md) for requirements and setup details.

## Try the demo

Generate a small synthetic dataset before downloading observations:

```sh
roman-explorer demo --out demo
roman-explorer validate --dataset demo
roman-explorer serve --dataset demo
```

Validation should report `3 samples; 0 errors`. Open the local address printed in the terminal, enter the pairing code, and click **Pair REST**. Select the demo from the registered dataset list and click **Open registered**.

Explore the image panels and try the annotation tools. Use **Export reviews** to save a portable review file. Press Ctrl-C in the terminal to stop the server.

The demo is generated locally and does not contain real astronomical observations.

To explore real observations, follow the [acquisition guide](docs/acquisition.md), which covers three prepared download plans and creating datasets from user-supplied coordinates. Large archive products can require substantial bandwidth and disk space.

## Documentation

- [Getting started](docs/quick-start.md) — installation and first use.
- [Acquisition](docs/acquisition.md) — downloading observations, custom fields, and resuming extraction.
- [Viewer](docs/viewer.md) — composites, filter inspection, navigation, and display controls.
- [Annotations and exports](docs/annotations-and-exports.md) — reviewing objects, saving annotations, validating datasets, and exporting training data.
- [REST API](docs/rest-api.md) — local programmatic access and authentication.
- [Scientific methods](docs/scientific-methods.md) — reprojection, combination, uncertainties, and quality masks.
- [Troubleshooting](docs/troubleshooting.md) — common installation and usage problems.

## Scientific limitations

Roman Workbench is designed for exploratory visualization and annotation. It is not a substitute for precision photometry or official mosaic processing. Display enhancements do not change the underlying science arrays. Approximate uncertainty estimates do not account for all instrumental or resampling effects, and broadband residuals are not isolated spectral-line maps. Confirm scientific interpretations independently using appropriate calibrated data and analysis methods.

## Contributing and citation

Report issues and feature requests in the [issue tracker](https://github.com/mdbecker/roman_workbench/issues). See [CONTRIBUTING.md](CONTRIBUTING.md) for development guidance and contribution terms.

Citation is optional. If you wish to cite Roman Workbench, use the software metadata in [CITATION.cff](CITATION.cff).

## License

Required Notice: Copyright (c) 2026 Michael Becker

Roman Workbench is source-available under the PolyForm Noncommercial License 1.0.0 with project-specific permissions and conditions, as set out in the [full license](LICENSE). It is not OSI-defined open source.

University research is free, including industry-funded research. Legally organized nonprofits may use the software for any purpose free of charge. Users may publish and sell outputs and create self-directed finished works for sale, subject to the rights of output authors and other rights holders. Workbench code, documentation, or bundled weights copied into outputs remain subject to their software license.

Subject to institutional and nonprofit permissions, paid client processing or custom analysis, internal commercial R&D by for-profit businesses, and commercial hosted services require a separate written license. Contact [mike@beckerfuffle.com](mailto:mike@beckerfuffle.com) for commercial licensing. The full license governs all permissions, attribution, and redistribution conditions.
