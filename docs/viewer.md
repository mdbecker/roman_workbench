# Using the viewer

The viewer displays co-registered Roman images and quality layers from a local dataset. All panels share the same sky grid, pan, zoom and spatial annotations. Image processing takes place in the browser and does not modify the stored science arrays.

## Open a dataset

Follow the [quick start](quick-start.md) to install and generate the demo, or [acquire a dataset](acquisition.md). Start the viewer with an existing dataset directory:

```sh
roman-explorer serve --dataset runs/my-dataset
```

Follow [Open a dataset](quick-start.md#open-a-dataset) to pair and open the registered dataset for disk autosave. Supply `--dataset` more than once to register multiple datasets, or use `--dataset-root runs` to discover datasets in immediate subdirectories. **Refresh datasets** updates the selector.

Alternatively, use **Open dataset folder** to select a directory containing `dataset.json` and its `samples/` files. This mode saves reviews to browser storage only; see [saving reviews](annotations-and-exports.md#saving-reviews).

The **Object queue** lists the dataset's samples. Search IDs, historical class or region, or restrict the list with **Review filter**. Select an entry or use the arrow buttons or left/right arrow keys. The review sidebar shows the sample's sky position, available filters and observation provenance, including a SIMBAD position search.

## Compare color composites

A newly opened dataset shows four linked views:

| Panel | Default |
|---|---|
| Upper left | LMC |
| Upper right | Orion |
| Lower left | Wavelength order |
| Lower right | Comparison A grayscale (F213, or the longest available filter) |

Use **Composite recipe** to change the main panel, **Second panel** to change the upper-right view, and **Derived panel** to choose the lower-right view. **Panels** switches between four, two or one linked view.

| Composite recipe | Display mapping |
|---|---|
| LMC | A trained false-color model uses calibrated bands and interpolates missing wavelengths for display. An analytical rendering is shown while the model is loading or when inference is unavailable. |
| Orion | A calibrated false-color recipe based on the Orion release. F213, F106 and F062 map to red, green and blue; F146 supplies luminance. Missing filters use the nearest available calibrated wavelength. Other bands remain available for individual inspection. |
| NASA Orion | The published filter assignments, without the calibrated release tone curve. |
| NASA Carina | F062 and F087 contribute blue, F106 and F129 green, and F158, F184 and F213 red. |
| Wavelength order | Shorter wavelengths contribute blue and longer wavelengths red, using equal normalized band weights for luminance when at least three filters are available. |
| Other presets | Two- or three-band combinations, F213 grayscale, and a wavelength composite using the shortest, middle and longest available filters (PN wavelength composite). |
| Custom fixed mapping | Edit relative R, G, B and luminance (L) weights in the filter-to-channel table. |

The calibrated recipes require surface brightness in MJy/sr and validity data. With no suitable bands, they fall back to wavelength-order rendering; calibrated single-band Orion data is displayed in grayscale. Missing-band substitutions are visual approximations, not additional measurements.

### Contrast and exposure

For normalized composites and individual-band grayscale displays, adjust **Black percentile**, **White percentile**, **Stretch**, **Stretch strength** and **Saturation** as appropriate. **Faint preset** and **Conservative** provide convenient contrast settings.

**Contrast scope** controls how science-band percentile bounds are computed:

- **Parent image** uses the entire cutout (default).
- **Current viewport** uses finite pixels within the visible crop, or the parent image if none are available.
- **Locked bounds** retains the numerical bounds from the preceding scope for the current sample. Unlock before changing percentile bounds. Locks reset on sample changes.

**Balance** normally normalizes each band separately for visual contrast. **Shared (matched units)** uses common bounds when all bands have identical known units.

LMC and Orion have their own color and exposure calibration rather than the ordinary percentile/stretch controls. Dataset auto exposure is enabled by default; fixed exposure is supported through the [REST API](rest-api.md). While calibration is pending or insufficient, a baseline rendering is used. Exposure calibration is display-only; see [scientific methods](scientific-methods.md#display-processing). When a calibrated recipe is selected as the main panel, change **Exposure compensation (stops)** (−4 to +4) to adjust brightness and **Reset exposure** to return to 0 EV.

**Press release enhancements (all science panels)** is enabled by default. It interpolates enclosed invalid display pixels in composites and individual-band grayscale views. Orion also uses display-only corrections for coherent seams and multiscale contrast. Disable this option when checking unenhanced morphology; interpolated display pixels are not valid science measurements. Quality maps and residuals do not receive these enhancements.

## Inspect a field

- Use **Fit**, the zoom buttons or mouse wheel to change magnification. Select the **Pan / zoom** tool and drag to move all views together.
- **View size** selects a crop width in source pixels; it does not download or resample new science data.
- **Start tiled review** and **Next tile** step through overlapping viewports across the parent image. The indicator counts opened tiles, not verified review coverage. Starting a tiled review hides the catalog marker; toggle **Catalog marker** to restore it.
- Select an annotation and use **Focus shape** to center a view on its bounds.
- Enable **Loupe** to magnify the surrounding display pixels while moving the pointer. Hover over a panel to inspect pixel and sky coordinates and original band intensities.
- Choose **Comparison A** and **Comparison B**, then click **Blink A/B** to alternate grayscale bands in the second panel. Stop blinking to restore the selected composite or comparison view. **PN inspection** selects the shortest and longest available bands for comparison, the PN wavelength composite, and a validity panel.

## Inspect image quality

The **Derived panel** offers comparison-band grayscale, relative weight, visit coverage, approximate uncertainty and binary validity maps. The quality layers and the **Mask invalid A** and **Low-weight A** overlays refer to Comparison A; change that filter to inspect the corresponding quality of another band. Low-weight shading takes precedence when both overlays are enabled.

**Band statistics & quality** and **Object & observation provenance** provide per-filter statistics, metadata and product information. Inspect these alongside the individual bands before interpreting apparent structures.

The broadband difference (A − αB) and positive ratio (A/B) require matching known science units. These are diagnostic views, not isolated emission-line maps. See [residuals and band ratios](scientific-methods.md#residuals-and-band-ratios) for assumptions, limitations and the optional PSF-matched residual command.

**Save PNG** downloads the current main display as an image, without the separate annotation overlay. Wait for LMC rendering to finish before saving it. For captures of the linked workspace, or automated inspection and control, see the [REST API](rest-api.md).

Continue to [annotations and exports](annotations-and-exports.md) to record and save a review.
