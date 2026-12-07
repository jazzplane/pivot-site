# Olympus Mons: the escarpment from the plain

What would the basal cliffs of Olympus Mons look like to someone standing on the plain below
them on a clear day? This project answers that with measured topography, orbital photographs
and physics. Nothing is painted or AI-generated: every pixel is a ray traced against real
elevation data, coloured by real spacecraft imagery and lit by a computed dusty sky.

* `index.html` is the interactive viewer. Open it from any static web server (needs WebGL 2).
* `pipeline/film.js` renders the film: a view from orbit that diagrams the mountain and the
  approach, a descent to the plain, the 150 km approach to the wall with height markers, a pan
  to a real cliff band at its foot, and a closing comparison with Echus Chasma.
* `index.html?site=echus` shows the south wall of Echus Chasma from its floor (terrain in
  `data-echus/`, same layout as `data/`).

## What the data says

Along the approach used here (heading 190°, across the plain north of the volcano to the foot of
the northern escarpment at 23.2°N, 223.7°E):

| | |
|---|---|
| Foot of the wall | −1,170 m |
| Rim | +7,220 m |
| Relief | 8.39 km, about 5.2 miles |
| Horizontal run, foot to rim | 20.4 km |
| Mean slope | 22° |
| Tallest sheer faces at the foot (HiRISE stereo, 1 m) | 230 m, 210 m and 165 m, at 66 to 68° |

Measured all the way round the volcano on the 200 m grid, the north-west sector is the tallest
(up to 8.4 km), and nowhere is the scarp close to vertical at the scale the data resolves.
It is a mountain front nearly the height of Everest above the sea, not a sheer face.

Finer data says the same. Three HiRISE stereo terrain models with 1 m posts exist on the volcano.
On the foot of the northern scarp (DTEEC_003542_2035_005599_2035, used here) continuous faces
steeper than 50° reach 230 m; on the upper north-west scarp (DTEEC_001432_2015_001630_2015) and
near the summit caldera (DTEEC_005533_1975_005388_1975) about 90 m. In all three less than
0.25 % of the surface is steeper than 60° at 1 m. HiRISE
images show why: most of the wall is dust-mantled slope near the angle of repose, fluted by
gullies, with dark rock outcropping in bands rather than standing as cliffs. For comparison, the tallest mountain face on Earth (the Rupal Face of Nanga Parbat) is
about 4.6 km, and the tallest sheer drop (Mount Thor) about 1.25 km.

Because the planet curves (radius 3,394 km here), the rim only clears the horizon about 200 km
out, and the 21.2 km summit, about 370 km behind the rim, never comes into view from this
plain. On a clear Martian day (dust optical depth 0.25) the wall is still lost in haze at
150 km and surfaces at roughly 100 km.

## Echus Chasma, for comparison

Echus Chasma is often credited with the tallest cliffs on Mars, about 4 km. Measured the same way
(`pipeline/echus_measure.py`), its walls are tall and steep but not sheer:

| | Tallest wall, 0.3°S 280.8°E | South wall shown here, 0.9°S 280.8°E |
|---|---|---|
| Relief, floor to rim | 5.07 km | 4.53 km |
| Horizontal run | 9.5 km | 9.0 km |
| Mean slope | 28° | 27° |
| Finest terrain | 200 m | CTX stereo 20 m; HiRISE stereo 1 m on the upper wall |
| Tallest continuous face steeper than 50° | not resolvable | 125 m (CTX), 52 m (HiRISE strip) |

The wall is steeper than the Olympus scarp at every scale (median slope 29 to 30°, against 19°)
and about half as high. Nothing on the 200 m grid exceeds 47°; a vertical face taller than about
400 m would show there. Stereo models smooth true verticals, and the HiRISE strip covers only
5 km of the upper wall, so short cliffs of 100 to 200 m are plausible where fine data is missing.

## Data

| Layer | Source | Use |
|---|---|---|
| Wide terrain, 1.8 km | MOLA MEGDR gridded topography, 128 and 16 px/deg (NASA/GSFC; Smith et al. 2001) | the hemisphere seen from orbit |
| 400 m and 200 m terrain | HRSC + MOLA blended global DEM v2, 200 m/px (USGS Astrogeology; Fergason, Hare & Laura 2018) | the whole volcano and its surroundings |
| 40 m terrain, 164 km square | 302 MRO CTX stereo terrain models, 20 m/px, tied to MOLA (USGS Astrogeology Analysis Ready Data) | the scarp itself |
| Wide colour, 1.35 km | Viking Orbiter global colour mosaic, 925 m/px (USGS Astrogeology) | colour and brightness of the region from orbit |
| Regional tone, 200 m | Viking Orbiter MDIM 2.1 image mosaic, 232 m/px (USGS Astrogeology) | flow textures, aureole and flank detail |
| Scarp detail, 20 m | the CTX orthoimages that accompany the stereo models (NASA/JPL/MSSS, USGS Astrogeology ARD) | real surface detail on the wall |
| Foot of the wall, 2 m and 4 m terrain, 1 m photo layer | HiRISE stereo terrain model DTEEC_003542_2035_005599_2035 (1 m posts) and its orthoimage PSP_003542_2035 (NASA/JPL/University of Arizona, via USGS Astrogeology ARD) | an 8 × 16 km strip across the foot of the wall, with the cliff bands |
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
which removes exposure differences between orbits. Outside the two fine
tiles the photographs still carry the lighting of the moment they were taken (mid-afternoon for
CTX, mostly from the west for Viking).

Fine relief from shading. Stereo terrain with 40 m posts resolves little below about 150 m, but
the photographs show far smaller forms through their shading. Where an image is brighter than
its surroundings the ground tilts toward the Sun; integrating that tilt along the Sun's direction
gives height (photoclinometry). `pipeline/hi_build.py` builds two fine tiles this way: a 16 km
square of the wall at 4 m and an 8 km square at its foot at 2 m. Inside the HiRISE stereo model
(26 % and 65 % of the tiles) the terrain is that measured model, tied to the wider terrain at
wavelengths above 400 m; outside it, the CTX stereo terrain is sharpened with CTX shading. (The
same script can also derive relief from single HiRISE images, the `wall` and `plain` settings,
which were used for an earlier approach on the north-west scarp.) The Sun's azimuth for each image is fitted against the stereo terrain
itself (correlation 0.45 to 0.85); its zenith angle is fixed at 55°, the value the smooth plain
supports, because fitting it would exaggerate relief. Long wavelengths, and relief that runs along
the Sun's direction (which shading cannot see), stay with the stereo terrain. The shading step
adds about 2 m rms of relief: gullies, flow fronts and small craters. It is derived data, not
measurement: albedo markings can masquerade as small slopes. In these tiles the photographs are
divided by the shading the terrain predicts, so what remains is albedo, and the Sun slider
relights the relief properly. The HiRISE orthoimage was registered to the CTX mosaic by
cross-correlation (it sat about 840 m off), and the stereo model's shading agrees with the
orthoimage at r = 0.75.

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

* **Fine relief of the plain outside the fine tiles** ("modelled detail" toggle). Within 6 km
  of the camera the low plain carries a 2 km sample of the real HiRISE stereo relief, repeated.
  The texture of the ground is therefore real in character but not in position.
* **Soil grain and stones** (same toggle). Nothing has landed here, and orbital
  data stops at 20 m, so the ground within a few hundred metres of the camera is a statistical
  model: fine soil roughness, and stones whose sizes and numbers follow the rock
  size-frequency model of Golombek & Rapp (1997) at 4 % rock cover. That is a low value,
  chosen because this region's very low thermal inertia indicates a thick dust mantle. Turn
  the toggle off to see data alone.
* **No clouds.** Olympus Mons often carries water-ice cloud, especially in northern summer.
* **The clear day.** The film uses optical depth 0.25 on a morning in northern summer (Ls 90°),
  when the Sun rakes across this north-facing wall. That is the clear season, though 0.25 is
  still a very clear day, and it is also the season of water-ice cloud around the volcano.
* **Photo lighting.** Outside the fine tiles, shading baked into the orbital photographs does
  not move with the Sun slider. "Orbital photos" off shows the terrain with uniform measured dust colour.
* The film's ruler, comparison bars and labels are drawn over the render from the same camera
  and map coordinates, at true scale.

## Rebuilding

`pipeline/` holds the scripts as run:

* terrain: `fetch_blend.py` (range-reads the Olympus window from the 11 GB global DEM),
  `ctx_index.py`, `ctx_mosaic.py`, `build_terrain.py`, `build_l2.py`, `build_global.py`;
* photographs: `fetch_viking.py`, `build_color.py`, `ctx_image.py`;
* fine tiles: `hi_register.py` (registers HiRISE to CTX), `hi_build.py north` and `hi_build.py foot`
  (HiRISE stereo terrain, relief from shading, photo layers), `build_fine_meta.py`;
* Echus Chasma: the `echus_*.py` scripts, in the order listed in `echus_common.py`'s header or the
  commit that added them (fetch, CTX index and mosaic, terrain, global level, Viking, CTX
  photographs, meta, measurement);
* output: `render_still.js` (headless stills through `window.OM.still`), `film.js` and
  `film_page.js` (the film, frame by frame; encode the frames with ffmpeg).
