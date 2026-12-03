"""Crop the configured HiHydroSoil rasters and apply the specified scale."""

from pathlib import Path
from tempfile import TemporaryDirectory

import config
from utils import crop_region_basic, soil_downscaling


def soil_processing(indir, outdir, shapefile):
    indir, outdir = Path(indir), Path(outdir)
    if indir.resolve() == outdir.resolve():
        raise ValueError("Choose separate soil input and output directories")
    files = sorted(path for path in indir.rglob("*") if path.is_file() and path.suffix.lower() == ".tif")
    if not files:
        raise FileNotFoundError(f"No soil GeoTIFFs found in {indir}")
    if len({path.name.casefold() for path in files}) != len(files):
        raise ValueError(f"Duplicate soil GeoTIFF filenames in {indir}")

    outdir.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=outdir.parent) as temporary:
        work = Path(temporary)
        cropped, prepared = work / "cropped", work / "prepared"
        cropped.mkdir()
        prepared.mkdir()
        for raster in files:
            crop_region_basic(raster, cropped, shapefile)
        soil_downscaling(cropped, prepared, factor=config.SOIL_SCALE_FACTOR)

        outdir.mkdir(exist_ok=True)
        for raster in prepared.glob("*.tif"):
            raster.replace(outdir / raster.name)
    print(f"Wrote soil rasters to {outdir}")


if __name__ == "__main__":
    soil_processing(config.SOIL_INDIR, config.SOIL_OUTDIR, config.SOIL_SHAPEFILE)
