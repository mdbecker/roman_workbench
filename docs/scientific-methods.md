# Scientific methods

Roman Workbench produces registered, multiband cutouts for exploratory visualization and annotation. It is not a replacement for the official Roman calibration and mosaicking pipeline. This guide describes how science and quality arrays are produced, what their values mean, and which assumptions limit their quantitative use.

## Product selection and coverage

Acquisition considers Roman prompt Level 3 (L3) visit-coadd skycell products from MAST, not raw detector exposures. A metadata scan matches candidate product footprints conservatively against the requested field: it uses circumscribed footprints where available, or an approximate visit-center search when only visit metadata are present. A metadata match is neither proof of pixel coverage nor evidence that an object is visible. Actual support is determined during extraction using each product's native generalized world coordinate system (GWCS), data and quality arrays.

A [download plan](acquisition.md) records the coordinate centers, pixel scale, fields, requested bands, required bands and candidate products. Extraction accepts a band if the central pixel is valid and at least the chosen fraction of pixels have valid support (`--min-valid`, default 0.95). Samples missing a required band are rejected; missing optional bands are recorded in the manifest.

## Reprojection

Each product is projected onto a common square, north-up and east-left tangent plane (ICRS TAN) centered at the requested coordinate, with an explicitly supplied pixel scale. Science and relative weights are sampled by bilinear interpolation. Input samples require finite science values and positive finite weights where supplied. When a context array matching the science grid is present, at least one context plane must be nonzero at a supported native pixel. Interpolation requires essentially complete valid support (interpolated binary support > 0.9999); unsupported output science pixels remain NaN.

The manifest stores the sky grid, center, scale, zero-based reference pixel and FITS WCS header. Pixel coordinates start at (0, 0) at the upper-left pixel center and increase to the right and downward. Review sky coordinates use the same TAN transformation. For calibrated surface-brightness products this is resampling of those values, not an independently validated flux-conserving reprojection or astrometric solution.

## Combining visits

There are two extraction modes.

**Weighted (default).** Products must supply relative weights and have known, matching science-unit strings. When the unit is absent, the extractor infers MJy/sr only for a Roman MosaicModel prompt visit coadd with a completed flux-calibration step; this inference is noted in provenance. Incompatible units and missing source weights are rejected rather than silently converted or replaced.

Adjacent skycells from the same prompt visit may share exposures. At each output pixel the extractor selects the valid contribution with the greatest source weight within a visit. It then combines distinct visits by their relative weights. Let `Iᵢ` and `wᵢ` be the selected science value and positive weight for each contributing visit, respectively. The combined science and weight are:

- Science: Σ(wᵢ Iᵢ) / Σwᵢ
- Relative weight: Σwᵢ
- Visit coverage: number of distinct contributing visits

The source weights are not guaranteed to be inverse variances. This process reduces duplicate contributions from overlapping skycells of the same visit, but does not perform exact exposure-level deduplication across visits.

**Single.** The extractor chooses a single projected product with the greatest valid pixel count, breaking ties by median supplied weight. Missing weights are represented by binary support only. Unknown science units are allowed for inspection; a single-mode image with unknown units is not a calibrated basis for photometry.

Neither mode performs background matching, cross-visit outlier rejection, data-quality bit projection or instrumental systematic-error correction. Review source metadata from the original products before drawing quantitative conclusions.

## Quality and uncertainty

Every accepted band contains five separate, row-major arrays. All arrays share the sample dimensions and sky grid.

| Layer | Stored dtype | Meaning |
| --- | --- | --- |
| `science` | Little-endian float32 | Reprojected, combined science values in the recorded unit. NaN where invalid. |
| `weight` | Little-endian float32 | Sum of contributing relative weights in weighted mode; source relative weight or binary support in single mode. Zero where invalid. |
| `uncertainty` | Little-endian float32 | Approximate standard deviation in the recorded science unit, or NaN when unavailable. |
| `coverage` | Little-endian uint16 | Number of contributing prompt visits, not number of detector exposures. In single mode, 0 or 1. |
| `valid` | uint8 | Binary support (1 = valid, 0 = invalid). |

The uncertainty estimate interpolates each product's supplied error array as sigma, requiring valid nonnegative errors across the interpolation support. Weighted mode combines the selected visit uncertainties σᵢ as √Σ(wᵢ² σᵢ²) / Σwᵢ. It reports NaN when any contributing visit lacks a finite sigma at that pixel. This is an approximation under an independence assumption; it does not propagate resampling covariance, inter-visit correlations, sky offsets or instrumental systematics. A valid science pixel is not necessarily a pixel with known uncertainty or high signal-to-noise ratio.

Inspect the weight, coverage, uncertainty and validity layers together. In the [viewer](viewer.md), quality maps and validity/low-weight overlays refer to Comparison A; another band may have different support. The per-band manifest records valid fraction, center validity, units, weight type, provenance, skipped products and source metadata.

## Display processing

False-color recipes, stretch, percentile bounds, exposure calibration and display enhancements are visualization operations, not a recalibration of science arrays. Grayscale views and composites may interpolate enclosed missing display pixels; enhanced Orion rendering also applies coherent row/column offset and multiscale contrast adjustments. These operations affect the display only. They do not fill missing values in on-disk science arrays, modify quality support, or create valid training pixels. Disable **Press release enhancements (all science panels)** and inspect validity and individual bands when checking faint features.

The LMC color model interpolates wavelength channels from calibrated bands and uses dataset statistics to produce a false-color rendering. The Orion recipe uses a calibrated color mapping, with available-band substitutions when required. Orion dataset auto exposure samples valid luminance pixels from up to 16 fields and uses the median field 10th, 50th and 99th percentiles to adapt shadows, midtones and highlights to a reference. The midpoint adjustment is bounded to ±4 stops; a fixed baseline is used when calibration is pending or insufficient. Wavelength order distributes color by a blend of filter rank and logarithmic wavelength position and gives each normalized filter equal weight in luminance for three or more bands. These mappings and adaptations are for presentation and are not validated photometric or spectroscopic transformations. Rendered colors are not measurements of source color, emission-line strength or temperature. See the [viewer guide](viewer.md#compare-color-composites) for recipe names and fallback behavior.

## Residuals and band ratios

The viewer provides diagnostic difference (A − αB) and ratio (A/B) panels for bands with matching, known science units. The ratio requires positive input values and applies a 5th-percentile floor to the denominator; this is not a measured signal-to-noise threshold. Registration onto the same grid does not homogenize the point-spread function (PSF) or match backgrounds. Differences can reveal residuals from differing PSFs, calibration offsets, continuum color, extinction or other effects as well as astronomical structure. Broad Roman filters contain flux across their passbands; a residual is not an isolated emission-line map.

The optional `residual` CLI command provides Gaussian PSF matching as a separate diagnostic:

```sh
roman-explorer residual --help
```

Supply the dataset, sample ID or name, two available filters (`--a`, `--b`), estimated or measured positive FWHMs in output pixels (`--fwhm-a`, `--fwhm-b`) and an output NPZ path (`--out`). The command matches both bands to the larger supplied FWHM using a Gaussian approximation; insufficient convolution support remains invalid. It calculates the difference A − αB − offset and positive-only ratio, with optional `--alpha` and `--offset`. The output includes matched arrays, difference and ratio, scale and offset, the target FWHM and a limitation warning. The CLI ratio does not apply an S/N threshold, and uncertainties are not propagated.

Use empirical or physically modeled PSFs and a validated matching kernel, sky/background estimation, and propagated uncertainty for final quantitative analysis. The optional `science` dependency group includes romancal, STPSF, Jdaviz, reproject and Photutils for independent analysis; these are not required by the extractor or integrated as additional processing modes. Install them in the active environment only if needed:

```sh
uv pip install --prerelease allow -e '.[science]'
```

## Scientific use and reproducibility

Keep the acquisition plan and sample manifest with any derived results so that product IDs, visit selection, sample geometry and band quality are reproducible. Use the original products and official Roman pipeline mosaics with appropriate input exposure associations, sky matching, outlier rejection and uncertainty analysis for scientific confirmation. Neither a visually compelling display nor manual annotation constitutes independently confirmed evidence. Synthetic demo data are for software testing only.

For reproducible comparisons of review conditions, the offline `experiment-plan` and `experiment-score` commands record dataset manifest checksums, case order, user-defined settings and observations. They provide basic case-level summary statistics; repeated or overlapping fields do not represent independent sky area. Use `--help` on either command for its arguments. These commands do not establish scientific truth or train models.

See [Annotations and exports](annotations-and-exports.md) for the distinction between reviewed objects, eligible training geometry and valid or excluded training pixels.
