"""Crop the configured HiHydroSoil rasters and apply the specified scale."""

from pathlib import Path
from tempfile import TemporaryDirectory

from utils import crop_region_basic, soil_downscaling


def soil_processing(indir, outdir, shapefile, *, scale_factor=None):
    if scale_factor is None:
        import config

        scale_factor = config.SOIL_SCALE_FACTOR

    indir, outdir = Path(indir), Path(outdir)
    if indir.resolve() == outdir.resolve():
        raise ValueError("Choose separate soil input and output directories")
    files = sorted(path for path in indir.rglob("*") if path.is_file() and path.suffix.lower() == ".tif")
    if not files:
        raise FileNotFoundError(f"No soil GeoTIFFs found in {indir}")
    output_stems = {path.stem.removesuffix("_crop").casefold() for path in files}
    if len(output_stems) != len(files):
        raise ValueError(f"Multiple soil GeoTIFFs would produce the same cropped filename in {indir}")

    outdir.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=outdir.parent) as temporary:
        work = Path(temporary)
        cropped, prepared = work / "cropped", work / "prepared"
        cropped.mkdir()
        prepared.mkdir()
        for raster in files:
            crop_region_basic(raster, cropped, shapefile)
        soil_downscaling(cropped, prepared, factor=scale_factor)

        outdir.mkdir(exist_ok=True)
        for raster in prepared.glob("*.tif"):
            raster.replace(outdir / raster.name)
    print(f"Wrote soil rasters to {outdir}")


if __name__ == "__main__":
    import config

    soil_processing(
        config.SOIL_INDIR, config.SOIL_OUTDIR, config.SOIL_SHAPEFILE,
        scale_factor=config.SOIL_SCALE_FACTOR,
    )
