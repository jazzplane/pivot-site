# Olympus Mons: the escarpment from the plain

What would the basal cliffs of Olympus Mons look like to someone standing on the plain below
them on a clear day? This project answers that with measured topography, orbital photographs
and physics. Nothing is painted or AI-generated: every pixel is a ray traced against real
elevation data, coloured by real spacecraft imagery and lit by a computed dusty sky.

* `index.html` is the interactive viewer. Open it from any static web server (needs WebGL 2).
* `pipeline/film.js` renders the film: a view from orbit that diagrams the mountain and the
  approach, a descent to the plain, and the 150 km approach to the wall with height markers.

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
It is a mountain front nearly the height of Everest above the sea, not a sheer face. Real
cliff bands may exist at scales below 40 m; they are not in this data, so they are not in this
picture. For comparison, the tallest mountain face on Earth (the Rupal Face of Nanga Parbat) is
about 4.6 km, and the tallest sheer drop (Mount Thor) about 1.25 km.

Because the planet curves (radius 3,394 km here), the rim only clears the horizon about 200 km
out, and the 21.2 km summit, about 345 km behind the rim, never comes into view from this
plain. On a clear Martian day (dust optical depth 0.25) the wall is still lost in haze at
150 km and surfaces at roughly 100 km.

## Data

| Layer | Source | Use |
|---|---|---|
| Wide terrain, 1.8 km | MOLA MEGDR gridded topography, 128 and 16 px/deg (NASA/GSFC; Smith et al. 2001) | the hemisphere seen from orbit |
| 400 m and 200 m terrain | HRSC + MOLA blended global DEM v2, 200 m/px (USGS Astrogeology; Fergason, Hare & Laura 2018) | the whole volcano and its surroundings |
| 40 m terrain, 164 km square | 302 MRO CTX stereo terrain models, 20 m/px, tied to MOLA (USGS Astrogeology Analysis Ready Data) | the scarp itself |
| Wide colour, 1.35 km | Viking Orbiter global colour mosaic, 925 m/px (USGS Astrogeology) | colour and brightness of the region from orbit |
| Regional tone, 200 m | Viking Orbiter MDIM 2.1 image mosaic, 232 m/px (USGS Astrogeology) | flow textures, aureole and flank detail |
| Scarp detail, 20 m | the CTX orthoimages that accompany the stereo models (NASA/JPL/MSSS, USGS Astrogeology ARD) | real surface detail on the wall |
| Absolute reflectance | Mars Express HRSC orbit 0143 blue/green/nadir/red reflectance of this plain (ESA/DLR/FU Berlin, via PDS Geosciences) | the dust's measured colour |

Terrain. The CTX models were stacked per pixel (median, then quality-weighted mean of the
values within 3 MAD), with each model's bias against the 200 m DEM removed first. Typical
agreement between overlapping models is 14–20 m. 50 of 352 models were rejected as broken.
Where no good CTX stereo exists (about a fifth of the tile) the 200 m DEM is used, offset to
meet the CTX data smoothly at the edges. Heights are metres above the MOLA areoid, stored as
16-bit PNGs (red = high byte, green = low byte) on a local azimuthal-equidistant grid centred
on 22.10°N, 222.40°E.

Photographs. The imagery is used as a ratio, not as a picture pasted on: each photo layer
multiplies the measured dust reflectance by (image / its own regional mean), so absolute
brightness and colour stay tied to the HRSC measurement while real spatial detail comes from
the photographs. The CTX images are reduced to local contrast (image / its own 600 m blur),
which removes exposure differences between orbits. The photographs carry the lighting of the
moment they were taken (mid-afternoon for CTX, mostly from the west for Viking), which is why
the film is lit at a similar local time.

## Rendering

* **Geometry.** A fragment shader ray-marches the heightfield on a sphere, so the horizon,
  the hidden base of distant terrain and the view from orbit are all exact. No vertical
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
* **Exposure.** Sunlit ground is held at a fixed mid-tone, as a camera's metering would.

## What is not data

* **Soil grain and stones** ("soil and stones" toggle). Nothing has landed here, and orbital
  data stops at 20 m, so the ground within a few hundred metres of the camera is a statistical
  model: fine soil roughness, and stones whose sizes and numbers follow the rock
  size-frequency model of Golombek & Rapp (1997) at 4 % rock cover. That is a low value,
  chosen because this region's very low thermal inertia indicates a thick dust mantle. Turn
  the toggle off to see data alone.
* **No clouds.** Olympus Mons often carries water-ice cloud, especially in northern summer.
* **The clear day.** The film uses optical depth 0.25 in northern winter (Ls 270°), chosen for
  the Sun's direction on this west-facing wall. That season is usually dustier; such a day
  would be exceptionally clear.
* **Photo lighting.** Shadows baked into the orbital photographs do not move with the Sun
  slider. "Orbital photos" off shows the terrain with uniform measured dust colour.
* The film's ruler, comparison bars and labels are drawn over the render from the same camera
  and map coordinates, at true scale.

## Rebuilding

`pipeline/` holds the scripts as run:

* terrain: `fetch_blend.py` (range-reads the Olympus window from the 11 GB global DEM),
  `ctx_index.py`, `ctx_mosaic.py`, `build_terrain.py`, `build_l2.py`, `build_global.py`;
* photographs: `fetch_viking.py`, `build_color.py`, `ctx_image.py`;
* output: `render_still.js` (headless stills through `window.OM.still`), `film.js` and
  `film_page.js` (the film, frame by frame; encode the frames with ffmpeg).
