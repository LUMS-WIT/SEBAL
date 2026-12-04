"""Write the final PySEBAL input workbook using the supplied Excel template."""

import ntpath
import os
import re
import warnings
from collections import Counter
from datetime import datetime
from pathlib import Path, PureWindowsPath
from tempfile import NamedTemporaryFile

from openpyxl import load_workbook
from openpyxl.styles import PatternFill


_GLDAS_SUFFIXES = {
    "B": ".{overpass}_Tair_crop_deg_inst.tif",
    "C": ".Tair_crop_deg_24.tif",
    "D": ".{overpass}_Rh_crop_percent_inst.tif",
    "E": ".Rh_crop_percent_24.tif",
    "G": ".{overpass}_Wind_crop_ms_inst.tif",
    "H": ".Wind_crop_ms_24.tif",
    "J": ".SWdown_crop_Wm_24.tif",
    "M": ".{overpass}_SWdown_crop_Wm_inst.tif",
}
_SOIL_RASTERS = {
    "theta_sat_top": "WCsat_M_250m_TOPSOIL_crop.tif",
    "theta_sat_sub": "WCsat_M_250m_SUBSOIL_crop.tif",
    "theta_res_top": "WCres_M_250m_TOPSOIL_crop.tif",
    "theta_res_sub": "WCres_M_250m_SUBSOIL_crop.tif",
    "field_capacity": "WCpF2_M_250m_TOPSOIL_crop.tif",
    "wilting_point": "WCpF4.2_M_250m_TOPSOIL_crop.tif",
}
_LANDSAT_NUMBERS = {"LC08": 8, "LC09": 9}
_MODIS_PRODUCTS = ("MOD09GA", "MOD11A1", "MOD13Q1")
_MODIS_FILENAME = re.compile(
    r"(MOD09GA|MOD11A1|MOD13Q1)\.A([0-9]{7})\.(h[0-9]{2}v[0-9]{2})\..+\.hdf"
)
_MISSING_METEO_FILL = PatternFill(fill_type="solid", fgColor="FFFF0000")


def _load_template(template_path):
    workbook = load_workbook(template_path)
    defaults = {}
    for sheet in workbook:
        defaults[sheet.title] = {cell.column_letter: cell.value for cell in sheet[2]}
        sheet.delete_rows(2, sheet.max_row - 1)
        for cell in sheet[1]:
            cell.comment = None
    return workbook, defaults


def soil_inputs_from_directory(soil_dir):
    """Find the six prepared soil water-content rasters in Soil_Input order."""
    soil_dir = Path(soil_dir).resolve()
    rasters = {key: soil_dir / filename for key, filename in _SOIL_RASTERS.items()}
    missing = [path.name for path in rasters.values() if not path.is_file()]
    if missing:
        raise FileNotFoundError(f"Missing soil rasters in {soil_dir}: {', '.join(missing)}")
    return rasters


def _soil_values(defaults, soil_inputs):
    depletion_and_lue = (defaults["H"], defaults["I"])
    if soil_inputs is None:
        return tuple(defaults[column] for column in "BCDEFG") + depletion_and_lue

    missing = [name for name in _SOIL_RASTERS if soil_inputs.get(name) in (None, "")]
    if missing:
        raise ValueError(f"Supply soil inputs for {', '.join(missing)}")

    values = (soil_inputs[name] for name in _SOIL_RASTERS)
    rasters_or_numbers = tuple(
        os.fspath(value) if isinstance(value, os.PathLike) else value for value in values
    )
    return rasters_or_numbers + depletion_and_lue


def _join_path(root, *parts):
    root = os.fspath(root)
    if ntpath.splitdrive(root)[0]:
        return ntpath.join(root, *parts)
    return os.path.join(root, *parts)


def _append_run(workbook, run, general, calendar_date, meteo_root, meteo_defaults, soil,
                *, meteo_overpass, flag_missing_meteo=False):
    workbook["General_Input"].append((run, *general))
    workbook["Soil_Input"].append((run, *soil))

    meteo_dir = _join_path(meteo_root, f"{calendar_date}_out")
    prefix = f"GLDAS_NOAH025_3H.A{calendar_date}"
    paths = {
        column: _join_path(meteo_dir, prefix + suffix.format(overpass=meteo_overpass))
        for column, suffix in _GLDAS_SUFFIXES.items()
    }
    constants = {column: meteo_defaults[column] for column in "FIKLNO"}
    meteo = workbook["Meteo_Input"]
    meteo.append({"A": run, **paths, **constants})
    if flag_missing_meteo:
        for column, raster in paths.items():
            if not os.path.isfile(raster):
                meteo[f"{column}{run + 1}"].fill = _MISSING_METEO_FILL


def _save_workbook(workbook, output_path, template_path):
    output_path = Path(output_path)
    if output_path.resolve() == Path(template_path).resolve():
        raise ValueError("Choose a separate path for the final workbook")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=output_path.parent, suffix=".xlsx", delete=False) as file:
        temporary_path = Path(file.name)
    try:
        workbook.save(temporary_path)
        temporary_path.replace(output_path)
    finally:
        temporary_path.unlink(missing_ok=True)
    print(f"SEBAL input workbook written to {output_path}")


def write_to_excel(folder_paths, folder_names, base_output_path, base_meteo_path, excel_file_path,
                   *, template_path, dem_path, soil_inputs, meteo_overpass="0600"):
    """Write one aligned row per LC08 or LC09 scene in the supplied folder lists.

    Pass the province's DEM file as dem_path. Set soil_inputs to a mapping with
    theta_sat_top, theta_sat_sub, theta_res_top, theta_res_sub, field_capacity,
    and wilting_point keys. Values can be raster paths or numeric inputs. Use
    soil_inputs=None to use the template's example soil values for a dry run.
    """
    workbook, defaults = _load_template(template_path)
    soil = _soil_values(defaults["Soil_Input"], soil_inputs)
    landsat = defaults["Landsat_Input"]
    landsat_constants = tuple(landsat[column] for column in "DEFGHI")
    dem = os.fspath(dem_path)

    run = 0
    seen = set()
    for folder_path, folder_name in zip(folder_paths, folder_names, strict=True):
        parts = folder_name.split("_")
        mission = _LANDSAT_NUMBERS.get(parts[0].upper())
        if len(parts) == 1 or mission is None:
            continue

        try:
            date = parts[3]
            if len(date) != 8:
                raise ValueError(date)
            datetime.strptime(date, "%Y%m%d")
        except (IndexError, ValueError) as error:
            raise ValueError(f"Invalid acquisition date in Landsat scene {folder_name!r}") from error

        if folder_name.casefold() in seen:
            raise ValueError(f"Multiple folders for Landsat scene {folder_name!r}")
        seen.add(folder_name.casefold())
        run += 1
        input_path = os.fspath(folder_path)
        if ntpath.splitdrive(input_path)[0]:
            input_path = PureWindowsPath(input_path).as_posix()
        general = (input_path, _join_path(base_output_path, folder_name), 1, dem)
        _append_run(workbook, run, general, date, base_meteo_path, defaults["Meteo_Input"], soil,
                    meteo_overpass=meteo_overpass)
        workbook["Landsat_Input"].append((run, folder_name, mission, *landsat_constants))

    if not run:
        raise ValueError("No LC08_ or LC09_ scene folders were supplied")
    _save_workbook(workbook, excel_file_path, template_path)


def find_modis_scenes(base_folder):
    """Return available MODIS product stems for each MOD11A1 date and tile."""
    products_by_scene = {}
    composites_by_start = {}
    for file in sorted(Path(base_folder).iterdir()):
        match = _MODIS_FILENAME.fullmatch(file.name)
        if match and file.is_file():
            product, day, tile = match.groups()
            # For repeated deliveries of a product, the latest filename sorts last.
            if product == "MOD13Q1":
                composites_by_start[day, tile] = file.stem
            else:
                products_by_scene.setdefault((day, tile), {})[product] = file.stem

    scenes = {scene: products for scene, products in products_by_scene.items() if "MOD11A1" in products}
    if not scenes:
        raise ValueError(f"No MOD11A1 HDF files found in {base_folder}")

    for (day, tile), products in scenes.items():
        # MOD13Q1 composite periods start every 16 days from day 001 of each year.
        start_day = 1 + 16 * ((int(day[4:]) - 1) // 16)
        composite = composites_by_start.get((f"{day[:4]}{start_day:03d}", tile))
        if composite is not None:
            products["MOD13Q1"] = composite
    return scenes


def modis_calendar_date(day):
    """Convert a MODIS YYYYDDD date to the calendar date used by GLDAS."""
    date = datetime.strptime(day, "%Y%j")
    if date.strftime("%Y%j") != day:
        raise ValueError(f"Invalid MODIS acquisition date A{day}")
    return date.strftime("%Y%m%d")


def write_to_excel_modis(base_folder, base_output_path, base_meteo_path, output_excel,
                         *, template_path, dem_path, soil_inputs, utm_zone, modis_calibration=None,
                         meteo_overpass="0600"):
    """Write one row per MOD11A1 date and tile. Return the processed YYYYDDD dates.

    Use the same DEM and soil arguments as write_to_excel. Pass the study area's
    UTM zone. Optionally supply tscold_min, tscold_max, ndvihot_low, ndvihot_high,
    and temp_lapse_rate as modis_calibration in that order. The default uses the
    corresponding Landsat template values for the MODIS reader's H:L inputs.
    MOD09GA matches by daily date and tile. MOD13Q1 matches by the 16-day
    composite period and tile. Missing matches leave blank cells and emit a warning.
    """
    if not isinstance(utm_zone, int) or not 1 <= utm_zone <= 60:
        raise ValueError("Specify a UTM zone from 1 to 60 for the MODIS study area")

    base_folder = Path(base_folder).resolve()
    products_by_scene = find_modis_scenes(base_folder)
    scenes = sorted(products_by_scene)
    tile_counts = Counter(day for day, tile in scenes)

    workbook, defaults = _load_template(template_path)
    soil = _soil_values(defaults["Soil_Input"], soil_inputs)
    dem = os.fspath(dem_path)
    modis = defaults["MODIS_Input"]
    if modis_calibration is None:
        modis_calibration = tuple(defaults["Landsat_Input"][column] for column in "EFGHI")
    elif len(modis_calibration) != 5:
        raise ValueError("Supply five MODIS calibration values for columns H:L")

    missing_products = []
    for run, (day, tile) in enumerate(scenes, start=1):
        date = modis_calendar_date(day)
        output_name = f"{day}_{tile}" if tile_counts[day] > 1 else day
        general = (base_folder.as_posix(), _join_path(base_output_path, output_name), 3, dem)
        _append_run(workbook, run, general, date, base_meteo_path,
                    defaults["Meteo_Input"], soil, meteo_overpass=meteo_overpass, flag_missing_meteo=True)

        products = products_by_scene[day, tile]
        filenames = tuple(products.get(product) for product in _MODIS_PRODUCTS)
        missing = [product for product in _MODIS_PRODUCTS if product not in products]
        if missing:
            missing_products.append(f"A{day}.{tile} ({', '.join(missing)})")

        # The model reads H:L even though the reference only labels A:G.
        workbook["MODIS_Input"].append(
            (run, *filenames, modis["E"], modis["F"], utm_zone, *modis_calibration)
        )

    _save_workbook(workbook, output_excel, template_path)
    if missing_products:
        warnings.warn(f"Missing MODIS products for {', '.join(missing_products)}", stacklevel=2)
    return sorted(tile_counts)
