# radar-meteo-archive

Saves public weather radar frames for Spain every 10 minutes, because the sources only keep the
latest images (AEMET) or an archive of unknown lifetime (ACA). Nothing else lives here.

## What is saved

| Source | Frames | Where it comes from |
| --- | --- | --- |
| Meteocat radar, 6-min rain intensity (mm/h), Catalonia | every 6 min | vector tiles of ACA's real-time map, `aetr.aca.gencat.cat/vecttiles/smc_radar/rain_intensity_6min/` |
| Meteocat radar + gauges, 1-hour accumulation (mm), Catalonia | every 30 min | `.../smc_radar_combined/rain_accumulation_01h/` |
| AEMET national radar composite (image) | every 30 min | AEMET OpenData `/api/red/radar/nacional` (needs `AEMET_API_KEY` secret) |
| AEMET regional radars, 15 (image) | every 10 min | AEMET OpenData `/api/red/radar/regional/{radar}` |

Tiles are Mapbox vector tiles (zoom 5, x 15-16, y 11-12) holding rain-band polygons
(`ELEV_MIN`/`ELEV_MAX`). The ACA hourly tile stamped T was found to match rain gauges for the
hour T-90 to T-30 min. AEMET images are reflectivity colour images as AEMET publishes them.

## Layout

One release per month (`frames-YYYY-MM`), one tar per UTC day (`YYYY-MM-DD.tar`):

    aca/<product>/<YYYYMMDDTHHMMSS>/<z>_<x>_<y>.pbf
    aemet/<radar>/<YYYYMMDDTHHMM>.<ext>

## Credits and terms

- Radar data: Servei Meteorològic de Catalunya (Meteocat), distributed through the Agència
  Catalana de l'Aigua (ACA) real-time map. ACA publishes no reuse terms for these tiles.
- "Fuente: AEMET" (Agencia Estatal de Meteorología), AEMET OpenData reuse conditions.

## AEMET key

AEMET keys last about 3 months. The workflow assumes the key was created on 2026-12-15; when you
renew it, set the repository variable `AEMET_KEY_CREATED` (YYYY-MM-DD) to the new date. The job opens an issue (GitHub emails the owner) about two weeks before 3 months, and
at once if AEMET rejects the key.

Scheduled GitHub runs can start late or be skipped under load; gaps show as missing frames.
