# radar-meteo-archive

Saves public weather radar frames for Spain every 10 minutes, because the sources only keep the
latest images (AEMET) or an archive of unknown lifetime (ACA). The hourly rain at AEMET's stations is kept with them, to check the radar.

## What is saved

| Source | Frames | Where it comes from |
| --- | --- | --- |
| Meteocat radar, 6-min rain intensity (mm/h), Catalonia | every 6 min | vector tiles of ACA's real-time map, `aetr.aca.gencat.cat/vecttiles/smc_radar/rain_intensity_6min/` |
| Meteocat radar + gauges, 1-hour accumulation (mm), Catalonia | every 30 min | `.../smc_radar_combined/rain_accumulation_01h/` |
| AEMET national radar composite (gzipped GeoTIFF, EPSG:4326, ~2.6 km, uint8 reflectivity classes) | every 10 min | AEMET radar web page download `www.aemet.es/es/api-eltiempo/radar/download/compo` (last ~4 h per download, no key). The OpenData `/api/red/radar/nacional` image answers 404. |
| AEMET regional radars, 15 (GIF image) | every 10 min | AEMET OpenData `/api/red/radar/regional/{radar}`: Almería, Asturias, Illes Balears, Barcelona, Cáceres, A Coruña, Madrid, Málaga, Murcia, Palencia, Las Palmas, Sevilla, Valencia, Vizcaya, Zaragoza |
| AEMET rain gauges, about 850 automatic stations, hourly rain (mm), not validated | every hour, 5 h late so that slow stations are in | AEMET OpenData `/api/observacion/convencional/todas` |

Tiles are Mapbox vector tiles (zoom 5, x 15-16, y 11-12) holding rain-band polygons
(`ELEV_MIN`/`ELEV_MAX`). The ACA hourly tile stamped T was found to match rain gauges for the
hour T-90 to T-30 min. AEMET images are reflectivity colour images as AEMET publishes them.

## Layout

One release per month (`frames-YYYY-MM`), one tar per UTC day (`YYYY-MM-DD.tar`):

    aca/<product>/<YYYYMMDDTHHMMSS>/<z>_<x>_<y>.pbf
    aemet/<radar>/<YYYYMMDDTHHMM>.<ext>     (regional: capture time)
    aemet/compo/<YYYYMMDDTHHMM>.tif.gz     (national: frame time, UTC)
    aemet/rain_gauges/<YYYYMMDDTHHMM>.json (end of the hour, UTC; {station: [lat, lon, mm]})

The release `live` holds `aemet_rain.json`, replaced every 10 minutes: the last 12 hours or so at every station,
`{"hours": [end of each hour, UTC], "stations": {id: [lat, lon, [mm or null, ...]]}}`. The Refugio app (damanad/refugio-data)
reads it from its public address, so the AEMET key stays here; it stops working if this repository is made private.

## Credits and terms

- Radar data: Servei Meteorològic de Catalunya (Meteocat), distributed through the Agència
  Catalana de l'Aigua (ACA) real-time map. ACA publishes no reuse terms for these tiles.
- AEMET images and rain: "Información elaborada por la Agencia Estatal de Meteorología" (© AEMET), reused
  unchanged under AEMET's general reuse conditions (https://www.aemet.es/es/nota_legal): commercial
  and non-commercial reuse allowed if AEMET is cited, the meaning is not distorted and the AEMET logo
  is kept on products that carry it.

## Kaggle mirror

`kaggle.yml` uploads the finished days of each year to the public Kaggle dataset
`<user>/spain-weather-radar-<year>` every Monday (or on demand). It needs the repository secret
`KAGGLE_API_TOKEN` (Kaggle > Settings > API > Generate New Token) and does nothing without it.
Kaggle versions always hold every file, so each run uploads the whole year again; that is why
there is one dataset per year.

## AEMET key

AEMET keys last about 3 months. The workflow assumes the key was created on 2026-12-15; when you
renew it, set the repository variable `AEMET_KEY_CREATED` (YYYY-MM-DD) to the new date. The job opens an issue (GitHub emails the owner) about two weeks before 3 months, and
at once if AEMET rejects the key.

Scheduled GitHub runs can start late or be skipped under load; gaps show as missing frames.

Note: `2026-12-20.tar` and `2026-12-21.tar` also hold about 24 uncompressed `aemet/compo/*.tif`
frames from a test run; they duplicate the `.tif.gz` frames of the same times.
