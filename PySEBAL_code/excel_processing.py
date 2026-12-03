"""Generate the final PySEBAL input workbook for the configured sensor."""

from pathlib import Path

import config
from sebal_excel import soil_inputs_from_directory, write_to_excel, write_to_excel_modis
from utils import GLDAS_TIMES, get_folders_in_folder


def main():
    if config.IMAGE_TYPE not in (1, 3):
        raise ValueError("Set IMAGE_TYPE to 1 for Landsat or 3 for MODIS")

    if config.LANDSAT_OVERPASS not in GLDAS_TIMES:
        raise ValueError(f"Set LANDSAT_OVERPASS to one of {', '.join(GLDAS_TIMES)}")

    sensor = "modis" if config.IMAGE_TYPE == 3 else "landsat"
    output_path = Path(config.DOCS_INDIR) / f"{config.PROVINCE}_{sensor}_input.xlsx"
    options = {
        "template_path": config.TEMPLATE_PATH,
        "dem_path": config.DEM_PATH,
        "soil_inputs": soil_inputs_from_directory(config.SOIL_RASTER_DIR),
        "meteo_overpass": config.LANDSAT_OVERPASS,
    }

    if config.IMAGE_TYPE == 3:
        dates = write_to_excel_modis(
            config.MODIS_INDIR, config.SEBAL_OUTDIR, config.METEO_INDIR, output_path,
            utm_zone=config.MODIS_UTM_ZONE, **options,
        )
        print("Dates processed:", dates)
    else:
        folder_paths, folder_names = get_folders_in_folder(config.LANDSAT_INDIR)
        write_to_excel(
            folder_paths, folder_names, config.SEBAL_OUTDIR, config.METEO_INDIR,
            output_path, **options,
        )


if __name__ == "__main__":
    main()
