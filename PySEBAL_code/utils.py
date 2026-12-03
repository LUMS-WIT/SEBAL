from osgeo import gdal, ogr, osr
import numpy as np
import os, glob, shutil, sys, requests, tarfile, datetime
from math import ceil, floor
from pathlib import Path
from tempfile import TemporaryDirectory
from osgeo_utils.gdal_calc import Calc
import netCDF4
import openpyxl
import re
from openpyxl.styles import PatternFill
'''
----------------------------------------------------------------
---------- Downloading NASA Lansat 8/9 Data --------------------
----------------------------------------------------------------
'''
# ---------- Unzip NASA Lansat 8/9 Data --------------------

_LANDSAT_ARCHIVE_SUFFIXES = (".tar.gz", ".tar.bz2", ".tar.xz", ".tgz", ".tar")


def _landsat_archives(indir):
    for path in sorted(Path(indir).iterdir()):
        if path.is_file() and path.name.upper().startswith(("LC08_", "LC09_")):
            suffix = next((ext for ext in _LANDSAT_ARCHIVE_SUFFIXES if path.name.lower().endswith(ext)), None)
            if suffix:
                yield path, path.name[:-len(suffix)]


def untar_bulk(indir):
    """Extract Landsat archives into scene directories beside the archives."""
    for archive, scene in _landsat_archives(indir):
        destination = archive.parent / scene
        if destination.is_dir():
            print(f"Landsat scene already extracted at {destination}")
            continue

        with TemporaryDirectory(dir=archive.parent) as temporary:
            extracted = Path(temporary) / scene
            extracted.mkdir()
            with tarfile.open(archive) as bundle:
                bundle.extractall(extracted, filter="data")
            nested = extracted / scene
            if nested.is_dir() and list(extracted.iterdir()) == [nested]:
                extracted = nested
            extracted.rename(destination)
        print(f"Extracted {archive.name} to {destination}")


def validate_landsat(indir, count=24, size=1010):
    """Check the file count and size of every extracted Landsat scene."""
    folders, names = get_folders_in_folder(indir)
    scenes = [(Path(folder), name) for folder, name in zip(folders, names)
              if name.upper().startswith(("LC08_", "LC09_"))]
    if not scenes:
        print(f"No Landsat scene folders found in {indir}")
        return "unsat"

    complete = True
    for folder, name in scenes:
        files = [path for path in folder.iterdir() if path.is_file() and not path.name.startswith(".")]
        size_mb = sum(path.stat().st_size for path in files) / (1024 * 1024)
        if len(files) < count or size_mb < size:
            print(f"{name}: {len(files)} files, {size_mb:.2f} MB")
            complete = False
        else:
            print(f"{name}: SAT")
    return "sat" if complete else "unsat"


def remove_tar(indir):
    """Remove Landsat archives with corresponding extracted scene folders."""
    for archive, scene in _landsat_archives(indir):
        if (archive.parent / scene).is_dir():
            archive.unlink()
            print(f"Deleted {archive}")


def get_landsat_dates(indir):
    """Return unique YYYYMMDD acquisition dates for extracted or archived scenes."""
    _, folders = get_folders_in_folder(indir)
    names = [*folders, *(scene for _, scene in _landsat_archives(indir))]
    dates = set()
    for name in names:
        if name.upper().startswith(("LC08_", "LC09_")):
            date = extract_date_from_folder_name(name)
            if date and re.fullmatch(r"[0-9]{8}", date):
                datetime.datetime.strptime(date, "%Y%m%d")
                dates.add(date)
    return sorted(dates)

'''
------------------------------------------------------------------
-------- Downloading GLDAS NOAH 2.5 Meteo Data -------------------
------------------------------------------------------------------
'''

GLDAS_TIMES = ("0000", "0300", "0600", "0900", "1200", "1500", "1800", "2100")
_GLDAS_VARIABLES = ("Qair_f_inst", "Psurf_f_inst", "Tair_f_inst", "Wind_f_inst", "SWdown_f_tavg")


def _gldas_day_files(indir, ncdate):
    return [Path(indir) / f"GLDAS_NOAH025_3H.{ncdate}.{time}.021.nc4" for time in GLDAS_TIMES]


def _is_gldas_granule(path):
    if not path.is_file():
        return False
    try:
        with netCDF4.Dataset(str(path)) as data:
            return all(key in data.variables for key in _GLDAS_VARIABLES)
    except (OSError, RuntimeError):
        return False


def download_gldas(date, outdir):
    """Download the eight daily GLDAS 2.1 granules using Earthdata credentials."""
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    ncdate = date.strftime("A%Y%m%d")
    doy = date.timetuple().tm_yday
    base_url = f"https://hydro1.gesdisc.eosdis.nasa.gov/data/GLDAS/GLDAS_NOAH025_3H.2.1/{date.year}/{doy:03d}"

    with requests.Session() as session:
        for path in _gldas_day_files(outdir, ncdate):
            if _is_gldas_granule(path):
                continue

            print(f"Downloading {path.name}")
            url = f"{base_url}/{path.name}"
            with TemporaryDirectory(dir=outdir) as temporary:
                downloaded = Path(temporary) / path.name
                with session.get(url, stream=True, timeout=(10, 120)) as response:
                    response.raise_for_status()
                    with downloaded.open("wb") as file:
                        for chunk in response.iter_content(chunk_size=1024 * 1024):
                            file.write(chunk)
                if not _is_gldas_granule(downloaded):
                    raise ValueError(f"Expected a GLDAS NetCDF file from {url}. Check Earthdata access.")
                downloaded.replace(path)


def get_gldas_dates(indir):
    """List date folders. Staging folders and generated YYYYMMDD_out folders are skipped."""
    return sorted(
        path.name for path in Path(indir).iterdir()
        if path.is_dir() and re.fullmatch(r"[0-9]{8}", path.name)
    )


def validate_gldas(indir, landsat_indir=None, count=8, size=145, *, dates=None):
    """Check that each requested date contains its GLDAS granules."""
    indir = Path(indir)
    if dates is None:
        dates = get_gldas_dates(indir) if landsat_indir is None else get_landsat_dates(landsat_indir)
    if not dates:
        print(f"No GLDAS dates to validate under {indir}")
        return "unsat"

    complete = True
    for date in dates:
        files = _gldas_day_files(indir / date, f"A{date}")
        valid = [path for path in files if _is_gldas_granule(path)]
        size_mb = sum(path.stat().st_size for path in valid) / (1024 * 1024)
        if len(valid) < count or size_mb < size:
            print(f"{date}: {len(valid)} GLDAS granules, {size_mb:.2f} MB")
            complete = False
        else:
            print(f"{date}: SAT")
    return "sat" if complete else "unsat"

'''
------------------------------------------------------------------
---------------------- Soil Data Processing ----------------------
------------------------------------------------------------------
'''
def crop_region_basic(filename, outdir, shapefile):
    """Crop a soil GeoTIFF to the supplied shapefile."""
    filename = Path(filename)
    stem = filename.stem.removesuffix("_crop")
    output = Path(outdir) / f"{stem}_crop.tif"
    source = gdal.Open(str(filename))
    cropped = gdal.Warp(
        str(output), source, cutlineDSName=os.fspath(shapefile),
        cropToCutline=True, dstNodata=np.nan, resampleAlg="cubicspline",
        dstSRS="EPSG:4326", outputType=gdal.GDT_Float32,
    )
    if cropped is None:
        raise RuntimeError(f"Could not crop {filename}")
    cropped = None


def soil_downscaling(indir, outdir, factor=0.0001):
    """Apply the configured scale to cropped soil fractions and copy STC as supplied."""
    for filename in sorted(Path(indir).glob("*.tif")):
        output = Path(outdir) / filename.name
        if factor == 1.0 or "STC" in filename.name:
            shutil.copy2(filename, output)
            continue

        print(f"Scaling soil raster {filename.name}")
        source = gdal.Open(str(filename))
        band = source.GetRasterBand(1)
        values = band.ReadAsArray().astype(np.float32)
        nodata = band.GetNoDataValue()
        if nodata is not None:
            values[values == nodata] = np.nan
        raster = gdal.GetDriverByName("GTiff").Create(
            str(output), source.RasterXSize, source.RasterYSize, 1, gdal.GDT_Float32,
        )
        raster.SetGeoTransform(source.GetGeoTransform())
        raster.SetProjection(source.GetProjection())
        raster.GetRasterBand(1).SetNoDataValue(np.nan)
        raster.GetRasterBand(1).WriteArray(values * factor)
        raster = None

'''
------------------------------------------------------------------
----------------- Meteorolgical Data Processing ------------------
------------------------------------------------------------------
'''

def netCDF_to_tif(indir, outdir, ncdate):
    """Convert the GLDAS latitude/longitude grid to north-up WGS 84 GeoTIFFs."""
    files = _gldas_day_files(indir, ncdate)
    missing = [file.name for file in files if not file.is_file()]
    if missing:
        raise FileNotFoundError(f"Missing GLDAS granules in {indir}: {', '.join(missing)}")

    crs = osr.SpatialReference()
    crs.ImportFromEPSG(4326)
    wkt = crs.ExportToWkt()
    driver = gdal.GetDriverByName("GTiff")
    for time, file in zip(GLDAS_TIMES, files, strict=True):
        with netCDF4.Dataset(str(file)) as data:
            lat, lon = data["lat"][:], data["lon"][:]
            dx, dy = abs(float(lon[1] - lon[0])), abs(float(lat[1] - lat[0]))
            geo = (float(lon.min()) - dx / 2, dx, 0, float(lat.max()) + dy / 2, 0, -dy)
            rows = slice(None, None, -1 if lat[0] < lat[-1] else 1)
            cols = slice(None, None, -1 if lon[0] > lon[-1] else 1)
            for param in _GLDAS_VARIABLES:
                variable = data[param]
                values = np.ma.asarray(variable[0, rows, cols], dtype=np.float32).filled(np.nan)
                output = Path(outdir) / f"GLDAS_NOAH025_3H.{ncdate}.{time}_{param.split('_')[0]}.tif"
                raster = driver.Create(str(output), len(lon), len(lat), 1, gdal.GDT_Float32)
                raster.SetGeoTransform(geo)
                raster.SetProjection(wkt)
                band = raster.GetRasterBand(1)
                band.SetNoDataValue(np.nan)
                band.WriteArray(values)
                metadata = {key: str(variable.getncattr(key)) for key in ("units", "vmin", "vmax")
                            if key in variable.ncattrs()}
                band.SetMetadata({"NETCDF_VARNAME": param, **metadata})
                band = None
                raster = None


def _project_study_area(shapefile, target_crs):
    shape = gdal.OpenEx(os.fspath(shapefile), gdal.OF_VECTOR)
    if shape is None:
        raise FileNotFoundError(f"Could not open shapefile {shapefile}")

    layer = shape.GetLayer()
    shape_crs = layer.GetSpatialRef()
    if shape_crs is None or target_crs is None:
        raise ValueError(f"Shapefile {shapefile} and the GLDAS raster must both have a CRS")
    shape_crs = shape_crs.Clone()
    shape_crs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    target_crs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    transform = osr.CoordinateTransformation(shape_crs, target_crs)

    polygons = []
    for feature in layer:
        geometry = feature.GetGeometryRef()
        if geometry is None or geometry.IsEmpty() or geometry.GetDimension() != 2:
            continue
        polygon = geometry.Clone()
        if polygon.Transform(transform) != ogr.OGRERR_NONE:
            raise ValueError(f"Could not transform the study area from {shapefile}")
        if not polygon.IsValid():
            polygon = polygon.MakeValid()
        if polygon is not None and not polygon.IsEmpty() and polygon.GetDimension() == 2:
            polygons.append(polygon)
    return polygons


def _cell_polygon(transform, col, row):
    ring = ogr.Geometry(ogr.wkbLinearRing)
    for x, y in ((col, row), (col + 1, row), (col + 1, row + 1), (col, row + 1)):
        ring.AddPoint_2D(*gdal.ApplyGeoTransform(transform, x, y))
    ring.CloseRings()
    cell = ogr.Geometry(ogr.wkbPolygon)
    cell.AddGeometry(ring)
    return cell


def _overlapping_cells(source, shapefile):
    transform = source.GetGeoTransform()
    inverse = gdal.InvGeoTransform(transform)
    if inverse is None:
        raise ValueError("Invalid GLDAS grid geotransform")

    candidates = []
    for polygon in _project_study_area(shapefile, source.GetSpatialRef()):
        west, east, south, north = polygon.GetEnvelope()
        pixels = [gdal.ApplyGeoTransform(inverse, x, y) for x in (west, east) for y in (south, north)]
        cols, rows = zip(*pixels)
        left = max(0, floor(min(cols)))
        right = min(source.RasterXSize, ceil(max(cols)))
        top = max(0, floor(min(rows)))
        bottom = min(source.RasterYSize, ceil(max(rows)))
        if right > left and bottom > top:
            candidates.append((polygon, left, top, right, bottom))

    if not candidates:
        raise ValueError(f"No GLDAS cell overlaps the study area in {shapefile}")

    left = min(window[1] for window in candidates)
    top = min(window[2] for window in candidates)
    right = max(window[3] for window in candidates)
    bottom = max(window[4] for window in candidates)
    mask = np.zeros((bottom - top, right - left), dtype=bool)

    for polygon, start_col, start_row, end_col, end_row in candidates:
        prepared = polygon.CreatePreparedGeometry()
        test = prepared if prepared is not None else polygon
        for row in range(start_row, end_row):
            for col in range(start_col, end_col):
                mask_row, mask_col = row - top, col - left
                if mask[mask_row, mask_col]:
                    continue
                cell = _cell_polygon(transform, col, row)
                if test.Contains(cell):
                    mask[mask_row, mask_col] = True
                elif test.Intersects(cell):
                    overlap = polygon.Intersection(cell)
                    if overlap is None:
                        raise RuntimeError(f"Could not intersect a GLDAS cell with {shapefile}")
                    mask[mask_row, mask_col] = overlap.GetDimension() == 2 and overlap.GetArea() > 0

    if not mask.any():
        raise ValueError(f"No GLDAS cell overlaps the study area in {shapefile}")
    return [left, top, right - left, bottom - top], mask


def _mask_unselected_cells(dataset, selected):
    outside = ~selected
    if not outside.any():
        return

    for number in range(1, dataset.RasterCount + 1):
        band = dataset.GetRasterBand(number)
        values = band.ReadAsArray()
        nodata = band.GetNoDataValue()
        if nodata is None and not np.issubdtype(values.dtype, np.floating):
            # Keep integer values and mark invalid cells through the raster mask.
            if band.GetMaskFlags() & gdal.GMF_ALL_VALID:
                band.CreateMaskBand(0)
                valid = selected.astype(np.uint8) * 255
            else:
                valid = band.GetMaskBand().ReadAsArray()
                valid[outside] = 0
            band.GetMaskBand().WriteArray(valid)
            continue

        if nodata is None:
            nodata = np.nan
            band.SetNoDataValue(nodata)
        values[outside] = nodata
        band.WriteArray(values)


def crop_region(indir, outdir, shapefile):
    """Keep full native GLDAS cells with positive-area overlap with the study area."""
    indir, outdir = Path(indir), Path(outdir)
    in_place = indir.resolve() == outdir.resolve()
    files = sorted(path for path in indir.glob("*.tif")
                   if not (in_place and path.stem.endswith("_crop")))
    if not files:
        raise FileNotFoundError(f"No GLDAS GeoTIFFs found in {indir}")

    outdir.mkdir(parents=True, exist_ok=True)
    grids = {}
    with TemporaryDirectory(dir=outdir) as temporary:
        stage = Path(temporary)
        for filename in files:
            source = gdal.Open(str(filename))
            if source is None:
                raise RuntimeError(f"Could not open GLDAS raster {filename}")
            key = (source.GetGeoTransform(), source.GetProjection(), source.RasterXSize, source.RasterYSize)
            if key not in grids:
                grids[key] = _overlapping_cells(source, shapefile)
            window, mask = grids[key]
            output = stage / f"{filename.stem}_crop.tif"
            cropped = gdal.Translate(str(output), source, srcWin=window)
            if cropped is None:
                raise RuntimeError(f"Could not crop GLDAS raster {filename}")
            try:
                _mask_unselected_cells(cropped, mask)
            finally:
                cropped = None
                source = None
        for product in stage.iterdir():
            product.replace(outdir / product.name)


def crop_region_subpixel(indir, outdir, shapefile):
    """Keep compatibility with callers of the original small-area crop."""
    crop_region(indir, outdir, shapefile)


def get_gldas_struct(filename):
    """
    Generates file structure for GLDAS NOAH2.5 Product (tif)
    reference : https://hydro1.gesdisc.eosdis.nasa.gov/data/GLDAS/GLDAS_NOAH025_3H.2.0/doc/README_GLDAS2.pdf
    
    Usage
    -----
    dict =  get_gldas_struct(GLDAS_NOAH025_3H.A20210524.0000_Qair_crop.tif)

    Parameters
    ----------
    filename : str

    Returns
    -------
    Dict
        _description_
    """
   
    structure_dict = {}

    filename = filename.split("_")

    product = filename[0]
    model_spt_res = filename[1]
    temporal_content = filename[2]
    param = filename[3]

    temp = temporal_content.split('.')
    temporal_res = temp[0]
    date = temp[1]
    time = temp[2]


    structure_dict['product name'] = product
    structure_dict['spatial resolution'] = model_spt_res
    structure_dict['temporal content'] = temporal_content
    structure_dict['parameter'] = param

    structure_dict['temporal resolution'] = temporal_res
    structure_dict['date'] = date
    structure_dict['time'] = time


    return structure_dict

def get_tif_params(ds):
    """
    Extracts the metadata from GLDAS NOAH2.5 Layer

    Usage
    -----
    ds = gdal.Open(file)
    tifmeta = get_tif_params(ds)
         
    Parameters
    ----------
    ds : _type_
        _description_

    Returns
    -------
    _type_
        _description_
    """

    
    metadata_dict = {}

    # ToDo need this meta data as global
    # Get file properties
    geo = ds.GetGeoTransform()
    proj = ds.GetProjection()
    metadata = ds.GetMetadata_Dict()
    band = ds.GetRasterBand(1)

    vmax = float(band.GetMetadataItem('vmax'))
    vmin = float(band.GetMetadataItem('vmin'))

    varname = band.GetMetadataItem('NETCDF_VARNAME')
    units = band.GetMetadataItem('units')

    metadata_dict['geotransform'] = geo
    metadata_dict['projection'] = proj
    metadata_dict['vmax'] = vmax
    metadata_dict['vmin'] = vmin

    return metadata_dict

def save_geotiff(inraster, outname, geotaransform, projection, description=None, units = None):
    """
    Saves Geotiff files from rasters generated by gdal_cal function

    Parameters
    ----------
    inraster : _type_
        _description_
    outname : _type_
        _description_
    geotaransform : _type_
        _description_
    projection : _type_
        _description_
    description : _type_, optional
        _description_, by default None
    units : _type_, optional
        _description_, by default None
    """

    array = inraster.GetRasterBand(1).ReadAsArray()

    # call driver
    driver = gdal.GetDriverByName("GTiff")
    driver.Register()

    temp = driver.Create(outname, xsize = array.shape[1], 
                        ysize = array.shape[0], bands = 1,
                        eType = gdal.GDT_Float32)

    
    band = temp.GetRasterBand(1)
    
    # set geotranform and projection
    temp.SetGeoTransform(geotaransform)
    temp.SetProjection(projection)

    if description:
        band.SetDescription(description)
    if units:
        band.SetMetadata({'units': units})

    band.SetNoDataValue(np.nan)
    band.WriteArray(array)

    # flush cache
    band.FlushCache()

    # Close data set and Band
    inraster = None
    band = None
    temp = None

    return

def daily_averages(indir, outdir, description, units):
    """Write a daily mean from the matching three-hour GeoTIFFs."""
    files = sorted(glob.glob(indir))
    if not files:
        raise FileNotFoundError(f"No three-hour rasters found for {indir}")

    source = gdal.Open(files[0])
    product, date, field, _ = Path(files[0]).name.split(".")
    field = field.split("_", 1)[1].removesuffix("_inst")
    output = Path(outdir) / f"{product}.{date}.{field}_24.tif"
    mean = Calc(A=files, format="MEM", calc="numpy.average(A, axis=0)", quiet=True)
    save_geotiff(mean, str(output), source.GetGeoTransform(), source.GetProjection(),
                 description=description, units=units)


def meteo_Rh_input(indir, time):
    """Find the air temperature and pressure rasters for the given slot."""
    folder = Path(indir)
    temperature = next(folder.glob(f"*.{time}_Tair*.tif"))
    pressure = next(folder.glob(f"*.{time}_Psurf*.tif"))
    return str(temperature), str(pressure)


def get_meteo(indir, outdir, satoverpass, param, quiet=True):
    """Convert a meteorology variable and write its instantaneous and daily rasters."""
    fields = {
        "Tair": ("Tair", "deg"),
        "Psurf": ("Psurf", "mb"),
        "Wind": ("Wind", "ms"),
        "SWdown": ("SWdown", "Wm"),
        "Rh": ("Qair", "percent"),
    }
    source_field, units = fields[param]
    work = Path(indir) / "temp"
    work.mkdir(exist_ok=True)
    files = sorted(Path(indir).glob(f"*_{source_field}_crop.tif"))
    if not files:
        raise FileNotFoundError(f"No cropped {source_field} GeoTIFFs found in {indir}")

    for file in files:
        source = gdal.Open(str(file))
        meta = get_tif_params(source)
        geo, proj, vmin = meta["geotransform"], meta["projection"], meta["vmin"]
        name = get_gldas_struct(file.name)
        time = name["time"]

        values = Calc(A=source, format="MEM", calc=f"numpy.where(A<{int(vmin)}, numpy.nan, A)", quiet=quiet)
        if param == "Psurf":
            values = Calc(A=values, format="MEM", calc="A / 100", quiet=quiet)
        elif param == "Tair":
            values = Calc(A=values, format="MEM", calc="A - 273.15", quiet=quiet)
        elif param == "Rh":
            temperature, pressure = meteo_Rh_input(work, time)
            saturation = Calc(A=temperature, format="MEM",
                              calc="6.112 * numpy.exp(17.67 * A / (A + 243.5))", quiet=quiet)
            vapour = Calc(A=values, B=pressure, format="MEM",
                          calc="(A * B) / (0.378 * A + 0.622)", quiet=quiet)
            values = Calc(A=vapour, B=saturation, format="MEM",
                          calc="numpy.clip(A / B * 100, 0, 100)", quiet=quiet)

        product = name["product name"]
        resolution = name["spatial resolution"]
        temporal = name["temporal content"]
        stem = f"{product}_{resolution}_{temporal}_{param}_crop_{units}"
        save_geotiff(values, str(work / f"{stem}.tif"), geo, proj, description=param, units=units)

        if time == satoverpass:
            instant = Path(outdir) / f"{stem}_inst.tif"
            shutil.copyfile(work / f"{stem}.tif", instant)

    pattern = str(work / f"*_{param}_crop_{units}.tif")
    daily_averages(pattern, outdir, description=f"{param}_24", units=units)

'''
---------------------------------------------------
---------- Filling of Excel File ------------------
---------------------------------------------------
'''
# Function to get the absolute paths and names of all (sub)folders in a folder
def get_folders_in_folder(folder_path):
    folder_paths = []
    folder_names = []
    for root, dirs, files in os.walk(folder_path):
        for dir in dirs:
            folder_path = os.path.join(root, dir)
            folder_paths.append(os.path.abspath(folder_path))
            folder_names.append(dir)
    return folder_paths, folder_names

# Function to extract date from folder name
def extract_date_from_folder_name(folder_name):
    parts = folder_name.split('_')
    if len(parts) >= 4:
        return parts[3]
    return None

# # Function to write folder paths and names to an Excel sheet
# def write_to_excel(folder_paths, folder_names, base_output_path, base_meteo_path, excel_file_path):
#     workbook = openpyxl.Workbook()
    
#     # Creating General_Input sheet
#     general_input_sheet = workbook.active
#     general_input_sheet.title = 'General_Input'

#     # Writing headers for General_Input sheet
#     general_input_sheet.cell(row=1, column=1, value='InputMap')
#     general_input_sheet.cell(row=1, column=2, value='OutputMap')

#     # Creating Landsat_Input sheet
#     landsat_input_sheet = workbook.create_sheet(title='Landsat_Input')

#     # Writing headers for Landsat_Input sheet
#     landsat_input_sheet.cell(row=1, column=1, value='Name Landsat Image')

#     # Creating Meteo_Input sheet
#     meteo_input_sheet = workbook.create_sheet(title='Meteo_Input')

#     # Writing headers for Meteo_Input sheet
#     headers = ['Temp_inst', 'Temp_24', 'RH_inst', 'RH_24', 'Wind_inst', 'Wind_24', 'Rs_24', 'Rs_in_inst_cloud_free']
#     for col, header in enumerate(headers, start=1):
#         meteo_input_sheet.cell(row=1, column=col, value=header)

#     # Writing folder paths and names
#     for index, (folder_path, folder_name) in enumerate(zip(folder_paths, folder_names), start=2):
#         output_path = os.path.join(base_output_path, folder_name)
        
#         # Writing to General_Input sheet
#         general_input_sheet.cell(row=index, column=1, value=folder_path)
#         general_input_sheet.cell(row=index, column=2, value=output_path)
        
#         # Writing to Landsat_Input sheet
#         landsat_input_sheet.cell(row=index, column=1, value=folder_name)
        
#         # Writing to Meteo_Input sheet
#         date = extract_date_from_folder_name(folder_name)
#         if date:
#             temp_inst_value = f'{date}_out\GLDAS_NOAH025_3H.A{date}.0600_Tair_crop_deg_inst.tif'
#             temp_24_value = f'{date}_out\GLDAS_NOAH025_3H.A{date}.Tair_crop_deg_24.tif'
#             rh_inst_value = f'{date}_out\GLDAS_NOAH025_3H.A{date}.0600_Rh_crop_percent_inst.tif'
#             rh_24_value = f'{date}_out\GLDAS_NOAH025_3H.A{date}.Rh_crop_percent_24.tif'
#             wind_inst_value = f'{date}_out\GLDAS_NOAH025_3H.A{date}.0600_Wind_crop_ms_inst.tif'
#             wind_24_value = f'{date}_out\GLDAS_NOAH025_3H.A{date}.Wind_crop_ms_24.tif'
#             rs_in_inst_value = f'{date}_out\GLDAS_NOAH025_3H.A{date}.0600_SWdown_crop_Wm_inst.tif'
#             rs_24_value = f'{date}_out\GLDAS_NOAH025_3H.A{date}.SWdown_crop_Wm_24.tif'
            
#             temp_inst_path = os.path.join(base_meteo_path, temp_inst_value)
#             temp_24_path = os.path.join(base_meteo_path, temp_24_value)
#             rh_inst_path = os.path.join(base_meteo_path, rh_inst_value)
#             rh_24_path = os.path.join(base_meteo_path, rh_24_value)
#             wind_inst_path = os.path.join(base_meteo_path, wind_inst_value)
#             wind_24_path = os.path.join(base_meteo_path, wind_24_value)
#             rs_in_inst_path = os.path.join(base_meteo_path, rs_in_inst_value)
#             rs_24_path = os.path.join(base_meteo_path, rs_24_value)

#             meteo_input_sheet.cell(row=index, column=1, value=temp_inst_path)
#             meteo_input_sheet.cell(row=index, column=2, value=temp_24_path)
#             meteo_input_sheet.cell(row=index, column=3, value=rh_inst_path)
#             meteo_input_sheet.cell(row=index, column=4, value=rh_24_path)
#             meteo_input_sheet.cell(row=index, column=5, value=wind_inst_path)
#             meteo_input_sheet.cell(row=index, column=6, value=wind_24_path)
#             meteo_input_sheet.cell(row=index, column=7, value=rs_24_path)
#             meteo_input_sheet.cell(row=index, column=8, value=rs_in_inst_path)
            

#     workbook.save(excel_file_path)
#     print(f"Data has been written to {excel_file_path}")

# def write_to_excel_modis(base_folder, base_output_path, base_meteo_path, output_excel):
#     # Create a workbook
#     wb = openpyxl.Workbook()
    
#     # Create the General_Input sheet first
#     ws_general = wb.active
#     ws_general.title = "General_Input"

#     # Add header to the General_Input worksheet
#     ws_general.append(['OutputMap'])

#     # Create a new sheet named Meteo_Input
#     ws_meteo = wb.create_sheet(title="Meteo_Input")

#     # Writing headers for Meteo_Input sheet
#     headers_meteo = ['Temp_inst', 'Temp_24', 'RH_inst', 'RH_24', 'Wind_inst', 'Wind_24', 'Rs_24', 'Rs_in_inst_cloud_free']
#     ws_meteo.append(headers_meteo)

#     # Initialize dictionaries to store files by type and date
#     mod11a1_files = {}
#     mod09ga_files = {}
#     mod13q1_files = {}

#     # Regular expression to match file names and extract date
#     file_pattern = re.compile(r'^(MOD[0-9A-Za-z]+)\.A(\d{7})\..*\.hdf$')

#     # Step 1: List all the files in the base folder
#     for file_name in os.listdir(base_folder):
#         if file_name.endswith('.hdf'):
#             match = file_pattern.match(file_name)
#             if match:
#                 file_type = match.group(1).lower()
#                 file_date = match.group(2)
#                 file_name_without_ext = os.path.splitext(file_name)[0]
                
#                 # Step 2: Segregate files based on their type
#                 if file_type == 'mod11a1':
#                     mod11a1_files[file_date] = file_name_without_ext
#                 elif file_type == 'mod09ga':
#                     mod09ga_files[file_date] = file_name_without_ext
#                 elif file_type == 'mod13q1':
#                     mod13q1_files[file_date] = file_name_without_ext

#     # Step 3 and 4: Use MOD11A1 as reference, find corresponding files, and fill in the Excel
#     dates = []
#     dates_meteo = []
#     for date in mod11a1_files:
#         mod11a1_file = mod11a1_files.get(date, '')
#         mod09ga_file = mod09ga_files.get(date, '')
#         mod13q1_file = mod13q1_files.get(date, '')
        
#         # Step 5: Record the date
#         dates.append(date)
#         # Step 6: Convert the date for meteo path i.e. 'year' + 'DOY' to 'year' + 'month' + 'day'
#         date_obj = datetime.datetime.strptime(date, '%Y%j')  # '%Y%j' for 'year' and 'DOY'
#         date_meteo = date_obj.strftime('%Y%m%d')  # Convert to 'yearmonthday' format
#         dates_meteo.append(date_meteo)

#         # Write the paths to the Meteo_Input sheet
#         temp_inst_value = f'{date_meteo}_out\GLDAS_NOAH025_3H.A{date_meteo}.0600_Tair_crop_deg_inst.tif'
#         temp_24_value = f'{date_meteo}_out\GLDAS_NOAH025_3H.A{date_meteo}.Tair_crop_deg_24.tif'
#         rh_inst_value = f'{date_meteo}_out\GLDAS_NOAH025_3H.A{date_meteo}.0600_Rh_crop_percent_inst.tif'
#         rh_24_value = f'{date_meteo}_out\GLDAS_NOAH025_3H.A{date_meteo}.Rh_crop_percent_24.tif'
#         wind_inst_value = f'{date_meteo}_out\GLDAS_NOAH025_3H.A{date_meteo}.0600_Wind_crop_ms_inst.tif'
#         wind_24_value = f'{date_meteo}_out\GLDAS_NOAH025_3H.A{date_meteo}.Wind_crop_ms_24.tif'
#         rs_in_inst_value = f'{date_meteo}_out\GLDAS_NOAH025_3H.A{date_meteo}.0600_SWdown_crop_Wm_inst.tif'
#         rs_24_value = f'{date_meteo}_out\GLDAS_NOAH025_3H.A{date_meteo}.SWdown_crop_Wm_24.tif'

#         # Construct full paths
#         temp_inst_path = os.path.join(base_meteo_path, temp_inst_value)
#         temp_24_path = os.path.join(base_meteo_path, temp_24_value)
#         rh_inst_path = os.path.join(base_meteo_path, rh_inst_value)
#         rh_24_path = os.path.join(base_meteo_path, rh_24_value)
#         wind_inst_path = os.path.join(base_meteo_path, wind_inst_value)
#         wind_24_path = os.path.join(base_meteo_path, wind_24_value)
#         rs_in_inst_path = os.path.join(base_meteo_path, rs_in_inst_value)
#         rs_24_path = os.path.join(base_meteo_path, rs_24_value)

#         # Write the paths to the Meteo_Input sheet
#         # Check if each file exists and highlight if missing
#         paths = [
#             temp_inst_path, temp_24_path, rh_inst_path, rh_24_path,
#             wind_inst_path, wind_24_path, rs_24_path, rs_in_inst_path
#         ]
        
#         for col, path in enumerate(paths, start=1):
#             if not os.path.exists(path):
#                 ws_meteo.cell(row=len(dates_meteo) + 1, column=col, value=path).fill = PatternFill(start_color="FF0000", end_color="FF0000", fill_type="solid")
#             else:
#                 ws_meteo.cell(row=len(dates_meteo) + 1, column=col, value=path)

#         # Write to General_Input sheet
#         output_path = os.path.join(base_output_path, date)
#         ws_general.append([output_path])

#     # Now, create the MODIS_Input sheet and move it to the end
#     ws_modis = wb.create_sheet(title="MODIS_Input", index=len(wb.sheetnames))

#     # Add headers to the MODIS_Input worksheet
#     headers_modis = ['MODIS 9 (Name without hdf extension)', 'MODIS 11 (Name without hdf extension)', 'MODIS 13 (Name without hdf extension)']
#     ws_modis.append(headers_modis)

#     # Write MODIS file paths to the MODIS_Input sheet
#     for date in dates:
#         mod11a1_file = mod11a1_files.get(date, '')
#         mod09ga_file = mod09ga_files.get(date, '')
#         mod13q1_file = mod13q1_files.get(date, '')
#         ws_modis.append([mod09ga_file, mod11a1_file, mod13q1_file])

#     # Save the workbook
#     wb.save(output_excel)
#     print(f"Data has been written to {output_excel}")

#     # Return the list of dates
#     return dates

'''
----------------------------------------------------------------
---------- Validation against QA4SM standards ------------------
----------------------------------------------------------------
'''

def read_crs(in_path):
    """
    Reads input tiff file and prints its crs and geotransform

    Parameters
    ----------
    in_path : str
        input tiff file path
    """
    # Open the source dataset
    src_ds = gdal.Open(in_path)

    if src_ds is None:
        print(f"Failed to open {in_path}")
    else:
        # Get the source CRS
        src_crs = src_ds.GetProjectionRef()
        src_srs = osr.SpatialReference()
        src_srs.ImportFromWkt(src_crs)

        print("Source CRS:")
        print(src_srs.ExportToPrettyWkt())

        # Get the source geotransform
        geotransform = src_ds.GetGeoTransform()

        print("Source Geotransform:")
        print(geotransform)

    # Close the source dataset
    src_ds = None

    return


def convert_crs(infile, outdir, crs = 4326, filename = None):
    """
    Converts datasource crs to desired crs

    Parameters
    ----------
    infile : str
        path to input tiff files
    outdir : str
        path to output dir
    crs : int, optional
        4326 (crs in degrees) / 32643 (crs in decimal/meters) 
    """
    # Define the target CRS (WGS84)
    target_crs = osr.SpatialReference()
    target_crs.ImportFromEPSG(crs)  # EPSG 4326 is WGS84

    # Open the source dataset
    src_ds = gdal.Open(infile)

    if src_ds is None:
        print(f"Failed to open {infile}")
        

    # Create a new dataset in WGS84 with the same dimensions
    if filename:
        file_name = filename
    else:
        file_name = infile.split('\\')[-1]
    
    print(file_name)
    target_ds = gdal.Warp(
        f"{outdir}\{file_name}",
        src_ds,
        dstSRS=target_crs.ExportToWkt(),
        format="GTiff",
    )

    # Close the datasets
    src_ds = None
    target_ds = None
    
    return

def write_netCDF(indir, outdir, version = 1):
    """
    Converts the time series rasters output from Pysebal (crs : WGS84 EPSG 4326)
    into netCDF4 format in compliance with CF-1.6 for QA4SM api validations
    https://qa4sm.eu/ui/user-data-guidelines
    
    Parameters
    ----------
    indir : str
        path to input dir where all tiff are present
    outdir : str
        path to output dir to save .nc file
    version : int, optional
        version number, by default 1
    """

    path = indir + "*.tif*"
    files = glob.glob(path)

    def extract_date_sebalOut(file_path):
        # L8_Top_soil_moisture_30m_2022_11_26_330.tif
        # Split the file name by underscores and extract the date part
        parts = file_path.split('_')
        doy = parts[-1].split(".")[0]
        day = parts[-2]
        month = parts[-3]
        year = parts[-4]
        #date_str = parts[-1].split('.')[0]  # Remove the ".tif" extension
        date = datetime.datetime(int(year), int(month), int(day))
        
        return date

    # Sort the file paths by date
    sorted_file_paths = sorted(files, key=extract_date_sebalOut)

    # Define dimensions and coordinates
    # ds = gdal.Open('sebal_sm\L8_Top_soil_moisture_30m_2022_11_26_330.tif')
    ds = gdal.Open(sorted_file_paths[0])
    a = ds.ReadAsArray()
    ny, nx = np.shape(a)
    b = ds.GetGeoTransform() #bbox, interval
    # GeoTransform : (70.99986111111112, 0.0003031501201746644, 0.0, 31.01068962796874, 0.0, -0.0003031501201746644)
    print('GeoTransform :', b)  
    x = np.arange(nx) * b[1] + b[0]
    y = np.arange(ny) * b[5] + b[3]


    # Create NetCDF file
    outfile = outdir + 'soil_moisture_v' + str(version) + '.nc'
    nco = netCDF4.Dataset(outfile, 'w')

    # Create dimensions, variables and attributes
    nco.createDimension('lon', nx)
    nco.createDimension('lat', ny)
    nco.createDimension('time', None)
    xo = nco.createVariable('lon', np.float64, ('lon',))
    xo.units = 'degrees_east'
    xo.standard_name = 'longitude'
    yo = nco.createVariable('lat', np.float64, ('lat',))
    yo.units = 'degrees_north'
    yo.standard_name = 'latitude'
    timeo = nco.createVariable('time', np.int64, ('time'))
    timeo.units = 'Days since 2000-01-01T00:00:00'
    timeo.calendar = 'standard'
    timeo.standard_name = 'time'
    smo = nco.createVariable('sm', np.float64, ('time','lat', 'lon'), zlib=True, 
                            fill_value=-9999)
    smo.units = 'cm^3/cm^3'
    smo.long_name = 'soil_moisture'
    smo.valid_range = [0, 0.99]
    smo.standard_name = 'sm'

    nco.Conventions='CF-1.6'

    # Write x, y and time values
    xo[:] = x
    yo[:] = y

    i = 0
    for file_path in sorted_file_paths:
        print(file_path)
        date = extract_date_sebalOut(file_path)
        print(date)
        dtime = netCDF4.date2num(date, timeo.units, timeo.calendar)
        timeo[i] = dtime

        sm_tif = gdal.Open(file_path)
        sm_data = sm_tif.ReadAsArray()
        # assign data to variable
        smo[i,:, :] = sm_data
        i += 1

    nco.close()

    return

def read_netCDF(infile):
    """
    A reference module to read netCDF file made using write_netCDF function

    Parameters
    ----------
    infile : str
        path to netCDF file
    """

    f = netCDF4.Dataset(infile)
    print('NetCDF file details =\n', f)
    print('----------------------------------------------------------')

    print('Avaible variables  = ', f.variables.keys())


    lat = f.variables['lat']
    lon = f.variables['lon']
    time1 = f.variables['time']
    sm = f.variables['sm']


    print('Latitude values = \n',lat[:10])
    print('Longitude values = \n', lon[:10])


    timedim = sm.dimensions[0]
    print('name of time dimesion = %s' %timedim)
    times = f.variables[timedim]
    print( 'units = %s, values = %s' % (times.units, times[:]))

    dates = netCDF4.num2date(times[:], times.units)
    print('Available dates = ', [date.strftime('%Y-%m-%d %H:%M:%S') for date in dates[:10]]) 

    print('----------------------------------------------------------')
    print('SM Details = \n')
    print(sm)

    #print(sm[5][685][1916])
    f.close()
    
    return