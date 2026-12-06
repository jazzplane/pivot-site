# Olympus Mons: the escarpment from the plain

What would the basal cliffs of Olympus Mons look like to someone standing on the plain below
them on a clear day? This page answers that with measured topography and physics only. Nothing
is drawn, painted or generated: every pixel is a ray traced against real elevation data.

Open `index.html` from any static web server (it needs WebGL 2).

## What the data says

Along the approach used here (heading 110°, across the lava plain at 22°N, 222°E):

| | |
|---|---|
| Foot of the wall | −1,350 m |
| Rim | +6,610 m |
| Relief | 7.96 km, about 5 miles |
| Horizontal run, foot to rim | 17.2 km |
| Mean slope | 25° |
| Steepest slopes at 40 m baseline | 43° at the 99th percentile, 52° at the 99.9th |

Measured all the way round the volcano on the 200 m grid, the north-west sector is the tallest
(up to 8.4 km), and nowhere is the scarp close to vertical at the scale the data resolves.
It is a mountain front the height of the Himalaya, not a sheer face. Real cliff bands may exist
at scales below 40 m; they are not in this data, so they are not in this picture.

Because the planet curves (radius 3,394 km here), the rim only clears the horizon about 200 km
out, and the 21 km summit, 300 km behind the rim, never comes into view from this plain.

## Data

| Layer | Source | Use |
|---|---|---|
| 400 m and 200 m tiles | HRSC + MOLA blended global DEM v2, 200 m/px (USGS Astrogeology; Fergason, Hare & Laura 2018) | whole volcano and the region |
| 40 m tile, 164 km square | 302 MRO CTX stereo terrain models, 20 m/px, tied to MOLA (USGS Astrogeology Analysis Ready Data) | the scarp itself |
| Surface colour | Mars Express HRSC orbit 0143 blue/green/nadir/red reflectance of this same plain (ESA/DLR/FU Berlin, via PDS Geosciences) | one measured dust albedo |

The CTX models were stacked per pixel (median, then quality-weighted mean of the values within
3 MAD), with each model's bias against the 200 m DEM removed first. Typical agreement between
overlapping models is 14–20 m. 50 of 352 models were rejected as broken. Where no good CTX
stereo exists (about a fifth of the tile, including one patch at the wall's foot north of the
approach line) the 200 m DEM is used, offset to meet the CTX data smoothly at the edges.

Heights are metres above the MOLA areoid. Tiles are stored as 16-bit PNGs (red = high byte,
green = low byte) on a local azimuthal-equidistant grid centred on 22.10°N, 222.40°E.

## Rendering

* **Geometry.** A fragment shader ray-marches the heightfield on a sphere, so the horizon,
  the hidden base of distant terrain and the view from altitude are all exact. No vertical
  exaggeration. Bilinear interpolation between grid posts; normals by central differences.
* **Sun.** Position from areocentric longitude Ls and local true solar time (Allison & McEwen
  2000; checked against the Mars24 reference values).
* **Atmosphere.** Dust and CO2 in an exponential atmosphere (scale height 11 km). Single
  scattering is integrated along each curved ray with a two-lobe Henyey-Greenstein phase
  function; higher orders and ground-reflected light come from a successive-orders
  radiative-transfer solve (`atmo.js`) rerun whenever the Sun or dust loading changes. Dust
  single-scattering albedo 0.955 / 0.865 / 0.745 and asymmetry 0.64 / 0.70 / 0.74 in
  red / green / blue, after Tomasko et al. 1999 and Wolff et al. 2009. The "dust" slider is
  the column optical depth above the −2.4 km plain; 0.25 is a very clear day, 0.5 typical,
  above 1 a dusty season.
* **Surface.** Lambertian, lit by the attenuated Sun (with terrain shadows), the computed sky
  irradiance (reduced by the local horizon) and light bounced from nearby ground.
* **Exposure.** Sunlit ground is held at a fixed mid-tone, as an adapted eye would.

## What is not data

* The fine surface texture ("sub-grid surface texture" toggle). It perturbs shading only,
  below the grid spacing, and never moves the terrain. Turn it off to see data alone.
  This region has very low thermal inertia, meaning a thick dust mantle with few rocks, so a
  smooth foreground is the realistic expectation.
* Surface colour is one measured value applied everywhere.
* No clouds. Olympus Mons often carries water-ice cloud in northern summer.
* The optional ruler is 8 km tall with 1 km bands and stands at the wall's foot.

## Rebuilding the tiles

`pipeline/` holds the scripts as run: `fetch_blend.py` (range-reads the Olympus window from
the 11 GB global DEM), `ctx_index.py` and `ctx_mosaic.py` (find, download and stack the CTX
models), `build_terrain.py` and `build_l2.py` (clean, fill, reproject, encode), and
`render_still.js` (headless stills through `window.OM.still`).
