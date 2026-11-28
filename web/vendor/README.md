# Map assets

- `leaflet/leaflet.js`, `leaflet/leaflet.css`: Leaflet 1.9.4, downloaded from the pinned npm package at https://unpkg.com/leaflet@1.9.4/dist/. BSD-2-Clause licence included in `leaflet/LICENSE`.
- `../data/land-110m.geojson`: unmodified Natural Earth 1:110m land geometry, v5.1.2, from https://raw.githubusercontent.com/nvkelso/natural-earth-vector/v5.1.2/geojson/ne_110m_land.geojson. Public domain: https://www.naturalearthdata.com/about/terms-of-use/.

- `maplibre/`: MapLibre GL JS 6.20.0, pinned package browser module, worker module and CSS from https://unpkg.com/maplibre-gl@6.20.0/dist/. BSD-3-Clause licence included in `maplibre/LICENSE.txt`. Loaded lazily when the visitor selects 3D mode.
- `../data/india-states.geojson`: 36 state/UT polygons from geoBoundaries gbOpen / DataMeet, CC BY 2.5 IN. ISO names normalised, unused properties removed, coordinates rounded to four decimals. Source hash, reference year, build date and transformation details are in `../data/india-states-provenance.json`. Regenerate using `scripts/prepare_state_map.py` with the original source geometry.

Default 2D/3D maps render bundled land and state geometry with visible attribution. There are no external tiles, third-party geocoding, location permission or StartupArena data by default. Coordinates are city centres, not employer offices. Columns encode job counts, not buildings/elevation. Default Leaflet image markers and layer controls are unused.

The explicit **Load live roads, neighbourhoods and buildings** opt-in uses the official OpenFreeMap Liberty vector style, retaining provider attribution. Requests expose IP/viewed area, not profile, resume or application answers. Available OpenStreetMap building heights render at close zoom and do not verify employer offices. Disabling live detail or returning to 2D restores local-only sources. See https://openfreemap.org/quick_start/.
