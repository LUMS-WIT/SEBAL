"""Settings for the standalone PySEBAL processing scripts."""

from pathlib import Path


SEBAL_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = SEBAL_DIR.parent / "dataset"
DOCS_INDIR = SEBAL_DIR / "PySEBAL_dev" / "docs"

PROVINCE = "sindh"
IMAGE_TYPE = 1  # 1 = Landsat, 3 = MODIS

_STUDY_AREAS = {
    "sindh": ("Sangher/gharo.shp", "gharo.tif", 42),
    "punjab": ("Khanewal/2L10R.shp", "2L10R.tif", 43),
}
_shape, _dem, MODIS_UTM_ZONE = _STUDY_AREAS[PROVINCE]
SHAPEFILE = DATA_DIR / "shapefiles" / _shape
DEM_PATH = DATA_DIR / "dem" / PROVINCE / _dem

LANDSAT_INDIR = DATA_DIR / "landsat" / PROVINCE
LANDSAT_MIN_FILES = 24
LANDSAT_MIN_SIZE_MB = 1010
REMOVE_LANDSAT_ARCHIVES = False

MODIS_INDIR = DATA_DIR / "modis"

METEO_INDIR = DATA_DIR / "meteo" / PROVINCE
METEO_INDIR_TEMP = METEO_INDIR / "incoming"  # Staging folder for separately downloaded NC4 files.
BULK_DOWNLOAD = True  # Use dates from the configured Landsat or MODIS inputs.
BULK_PROCESSING = True  # Process YYYYMMDD folders in METEO_INDIR.
MISSING_DATES = []  # YYYYMMDD strings used when either bulk option is False.
LANDSAT_OVERPASS = "0600"  # UTC GLDAS slot used for instantaneous rasters for both sensors.
GLDAS_MIN_SIZE_MB = 145

SOIL_PAKISTAN_DIR = DATA_DIR / "soil" / "pakistan"  # Source of prepared soil fractions.
SOIL_RASTER_DIR = DATA_DIR / "soil" / PROVINCE  # Provincial maps read by the Excel writer.
SOIL_INDIR = SOIL_PAKISTAN_DIR
SOIL_OUTDIR = SOIL_RASTER_DIR
SOIL_SHAPEFILE = SHAPEFILE
SOIL_SCALE_FACTOR = 1.0  # Use 0.0001 when SOIL_INDIR contains raw, integer HiHydroSoil data.

SEBAL_OUTDIR = DATA_DIR / "SEBAL_out" / PROVINCE
TEMPLATE_PATH = DOCS_INDIR / "InputEXCEL_v3_3_7_WIN.xlsx"
