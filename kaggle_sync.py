"""Mirror one year of the archive to a public Kaggle dataset.

Usage: python kaggle_sync.py <year> <folder with that year's finished YYYY-MM-DD.tar files>

Kaggle has no way to add files to a dataset: every version holds all of its files, so each run
uploads the whole year again. That is why there is one dataset per year.
Needs a Kaggle API token in KAGGLE_API_TOKEN (or the older KAGGLE_USERNAME + KAGGLE_KEY pair).
"""
import json
import pathlib
import sys

DESCRIPTION = """\
Weather radar frames for Spain saved every 10 minutes, because the sources keep only the latest
images (AEMET) or an archive of unknown lifetime (ACA). Captured by the public GitHub repository
[damanad/radar-meteo-archive](https://github.com/damanad/radar-meteo-archive), which has the
code, the newest days and the full layout notes. This dataset is updated once a week with the
finished UTC days of {year}.

## Files

One tar per UTC day (`YYYY-MM-DD.tar`):

    aca/<product>/<YYYYMMDDTHHMMSS>/<z>_<x>_<y>.pbf
    aemet/<radar>/<YYYYMMDDTHHMM>.<ext>

| Source | Frames | Content |
| --- | --- | --- |
| Meteocat radar, 6-min rain intensity (mm/h), Catalonia | every 6 min | Mapbox vector tiles (zoom 5, x 15-16, y 11-12), rain-band polygons with `ELEV_MIN`/`ELEV_MAX` |
| Meteocat radar + gauges, 1-hour accumulation (mm), Catalonia | every 30 min | same tiles; the tile stamped T matches rain gauges for the hour T-90 to T-30 min |
| AEMET national radar composite | every 10 min | GeoTIFF (EPSG:4326, ~2.6 km), uint8 reflectivity classes, gzipped, `aemet/compo/` |
| AEMET regional radars (15) | every 10 min | GIF reflectivity images as AEMET publishes them |

Regional AEMET image names carry the capture time (UTC); national composite names carry the frame time (UTC). Gaps happen when a
scheduled run starts late or a source has no image.

## Credits and terms

- **AEMET images:** Información elaborada por la Agencia Estatal de Meteorología (© AEMET).
  Reused unchanged under AEMET's general reuse conditions (https://www.aemet.es/es/nota_legal),
  which allow commercial and non-commercial reuse provided AEMET is cited as the source, the
  meaning of the information is not distorted and the AEMET logo is kept on products that carry it.
  Anyone reusing these files must keep this credit.
- **Meteocat radar tiles:** data of the Servei Meteorològic de Catalunya (Meteocat), taken from the
  public real-time map of the Agència Catalana de l'Aigua (ACA). Neither publishes reuse terms for
  these tiles; Meteocat's legal notice keeps its intellectual property. They are shared here for
  research, with credit to Meteocat and ACA, and will be removed if either asks.

No warranty: these are operational products captured as published, not quality-controlled data.
"""


def main(year: str, folder: str) -> None:
    root = pathlib.Path(folder)
    tars = sorted(root.glob(f"{year}-*.tar"))
    if not tars:
        sys.exit(f"no {year} day files in {folder}")
    from kaggle.api.kaggle_api_extended import KaggleApi   # importing kaggle signs in
    api = KaggleApi()
    api.authenticate()
    user = api.get_config_value("username")
    slug = f"spain-weather-radar-{year}"
    (root / "dataset-metadata.json").write_text(json.dumps({
        "id": f"{user}/{slug}",
        "title": f"Spain weather radar archive {year}",
        "subtitle": "AEMET and Meteocat radar frames saved every 10 minutes",
        "description": DESCRIPTION.format(year=year),
        "licenses": [{"name": "other"}],
        "keywords": ["weather", "earth and nature", "spain"],
    }, ensure_ascii=False, indent=1))

    exists = any(d.ref == f"{user}/{slug}" for d in api.dataset_list(user=user, search=slug))
    days = f"{tars[0].stem} to {tars[-1].stem}"
    print(f"{'new version of' if exists else 'creating'} {user}/{slug}: {len(tars)} days, {days}")
    if exists:
        api.dataset_create_version(str(root), f"Days {days}", quiet=True)
    else:
        api.dataset_create_new(str(root), public=True, quiet=True)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
