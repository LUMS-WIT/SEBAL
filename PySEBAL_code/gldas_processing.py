"""Crop GLDAS and compute instantaneous and daily GeoTIFFs for PySEBAL."""

from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

import config
from utils import (
    GLDAS_TIMES, crop_region, crop_region_subpixel, get_gldas_dates, get_meteo,
    netCDF_to_tif,
)


def meteo_processing(indir, outdir, shapefile, ncdate="A20210609"):
    outdir = Path(outdir)
    if config.LANDSAT_OVERPASS not in GLDAS_TIMES:
        raise ValueError(f"Set LANDSAT_OVERPASS to one of {', '.join(GLDAS_TIMES)}")

    outdir.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=outdir.parent) as temporary:
        work = Path(temporary)
        converted = work / "converted"
        cropped = work / "cropped"
        products = work / "products"
        for folder in (converted, cropped, products):
            folder.mkdir()

        netCDF_to_tif(indir, converted, ncdate)
        try:
            crop_region(converted, cropped, shapefile)
        except RuntimeError:
            print("Trying a pixel-aligned crop for the GLDAS study area")
            cropped = work / "pixel_crop"
            cropped.mkdir()
            crop_region_subpixel(converted, cropped, shapefile)

        # Relative humidity uses air temperature and pressure from the preceding steps.
        for parameter in ("Tair", "Psurf", "Wind", "SWdown", "Rh"):
            print(f"Generating GLDAS maps for {parameter}")
            get_meteo(cropped, products, config.LANDSAT_OVERPASS, param=parameter)

        outdir.mkdir(exist_ok=True)
        for raster in products.glob("*.tif"):
            raster.replace(outdir / raster.name)
    print(f"Wrote GLDAS rasters to {outdir}")


def main():
    meteo_dir = Path(config.METEO_INDIR)
    dates = get_gldas_dates(meteo_dir) if config.BULK_PROCESSING else config.MISSING_DATES
    if not dates:
        raise ValueError("No GLDAS dates selected. Check METEO_INDIR or MISSING_DATES.")
    for date in dates:
        datetime.strptime(date, "%Y%m%d")
        print(f"Processing GLDAS for {date}")
        meteo_processing(
            meteo_dir / date, meteo_dir / f"{date}_out", config.SHAPEFILE,
            ncdate=f"A{date}",
        )


if __name__ == "__main__":
    main()
