"""Download GLDAS granules for the selected sensor or configured dates."""

from datetime import datetime
from pathlib import Path

import config
from sebal_excel import find_modis_scenes, modis_calendar_date
from utils import download_gldas, get_landsat_dates, validate_gldas


def _requested_dates():
    if not config.BULK_DOWNLOAD:
        dates = config.MISSING_DATES
    elif config.IMAGE_TYPE == 1:
        dates = get_landsat_dates(config.LANDSAT_INDIR)
    elif config.IMAGE_TYPE == 3:
        dates = [modis_calendar_date(day) for day, _ in find_modis_scenes(config.MODIS_INDIR)]
    else:
        raise ValueError("Set IMAGE_TYPE to 1 for Landsat or 3 for MODIS")

    if not dates:
        raise ValueError("No GLDAS dates selected. Check the satellite inputs or MISSING_DATES.")
    return sorted(set(dates))


def GLDAS(dates=None):
    dates = _requested_dates() if dates is None else dates
    acquisition_days = [datetime.strptime(date, "%Y%m%d").date() for date in dates]
    for index, day in enumerate(acquisition_days, 1):
        date = day.strftime("%Y%m%d")
        print(f"Downloading GLDAS for {date} ({index}/{len(acquisition_days)})")
        download_gldas(day, Path(config.METEO_INDIR) / date)


def validate(dates=None):
    dates = _requested_dates() if dates is None else dates
    return validate_gldas(config.METEO_INDIR, size=config.GLDAS_MIN_SIZE_MB, dates=dates)


def main():
    dates = _requested_dates()
    GLDAS(dates)
    if validate(dates) != "sat":
        raise SystemExit("GLDAS validation found incomplete or missing dates")


if __name__ == "__main__":
    main()
