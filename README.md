# SEBAL Implementation and Guide for WIT

## Project Overview

This repository contains the guide and code for (py)SEBAL implementation, validation and results display.

> [!NOTE]
> Please refer to PySEBAL documentation before proceeding further. The documentation is available at this [link](https://pysebal-doc.readthedocs.io/en/version3.7.3/index.html).

## Installation and Setup
To run the models and scripts in this repository, ensure your system meets the following requirements:

### Prerequisites
- Use the Python 3.11.5 environment specified in [requirements.yml](requirements.yml).

1. **Clone the repository**
   ```bash
   git clone https://github.com/LUMS-WIT/SEBAL.git
   cd SEBAL
   ```

2. **Install dependencies using Conda**

   The repository environment file includes Windows-specific dependencies. On Windows, create and activate the environment from the repository root.

   ```bash
   conda env create -f requirements.yml
   conda activate sebal
   ```
   Keep the data folder beside the repository. The processing scripts resolve it from the location of `SEBAL/`.

   ```text
   FAO/
   ├── SEBAL/
   └── dataset/
   ```

3. **Test Run PySEBAL**

   To try the bundled [test data](PySEBAL_dev/test_data), open its sample workbook and update `InputMap`, `OutputMap`, and `NameDEM` in row 2 of `General_Input`. Set them to the local scene folder `PySEBAL_dev/test_data/input/insat`, a dedicated output folder, and `PySEBAL_dev/test_data/input/dem_dal.tif`, respectively.

   Set the workbook and row range in [Run_py3.py](PySEBAL_dev/SEBAL/Run_py3.py). Run the command from the repository root.

   ```python
   inputExcel = "PySEBAL_dev/test_data/InputEXCEL_v3_3_7_WIN.xlsx"
   st = 2
   en = 2
   ```

   ```bash
   python PySEBAL_dev/SEBAL/Run_py3.py
   ```

4. **Download Satellite Data**

   **Landsat Data**

   - The Landsat 8/9 data can be downloaded freely from [EarthExplorer](https://earthexplorer.usgs.gov/) for which you need to register.
   - Download **Landsat Collection 2 Level-1** data for the given dates and region of interest (ROI).
   - Place Landsat archives or extracted scenes in `dataset/landsat/<province>/`.

   **MODIS data**

   - The MODIS data can be downloaded from [Earthdata](https://search.earthdata.nasa.gov/search).
   - Download **MOD09GA**, **MOD11A1** and **MOD13Q1**. Put the HDF files in `dataset/modis/` and match the products by acquisition date and tile.

   > [!NOTE]
   > Please ensure (visually) that the ROI is not completely covered by clouds. You can set Cloud Cover option to 80% in the search criteria.
   > For downloading mulitple images, It is recommended to use Bulk Download option in EarthExplorer and *Earthdata Download* downloader [application](https://nasa.github.io/earthdata-download/) [doc](https://github.com/nasa/earthdata-download).

5. **Download DEM**
   - A DEM of ROI is required. There are multiple option to download DEM including
      - SRTM [link](https://earthexplorer.usgs.gov/)
      - Copernicus GLO-30 
      - JAXA-ALOS AW3D30 [link](https://www.eorc.jaxa.jp/ALOS/en/dataset/aw3d30/aw3d30_e.htm)
   - Place the prepared DEM GeoTIFF in `dataset/dem/<province>/`.

6. **Download Soil Dataset**
   - The global maps for soil hydrolic properties at 250 m resolution can be downloaded freely from [HiHydrosoil](https://www.futurewater.eu/projects/hihydrosoil//).
   - The following rasters cover the workbook inputs and optional subsoil products.
      - WCpF2_M_250m_SUBSOIL 
      - WCpF2_M_250m_TOPSOIL
      - WCpF4.2_M_250m_SUBSOIL 
      - WCpF4.2_M_250m_TOPSOIL
      - WCres_M_250m_SUBSOIL
      - WCres_M_250m_TOPSOIL
      - WCsat_M_250m_SUBSOIL
      - WCsat_M_250m_TOPSOIL

7. **Shapefile for ROI**
   - Shapefile for ROI needs to be developed in QGIS covering the desired extents.
   - The shapefile should cover the same study area as the DEM and imagery. Store it under `dataset/shapefiles/`.

8. **Downloading Meteorological Data**

   PySEBAL uses instantaneous and daily averages of temperature, relative humidity, wind speed, and incoming shortwave radiation. Start with eight three-hour `GLDAS_NOAH025_3H` Version 2.1 NC4 files per satellite acquisition date.

   **Method 1 (Preferred)**

   Download the files for your scene dates from [Earthdata](https://search.earthdata.nasa.gov/search). Set `PROVINCE` in [config.py](PySEBAL_code/config.py), place the NC4 files in `METEO_INDIR_TEMP` (by default `dataset/meteo/<province>/incoming/`), and run the organizer.

   ```bash
   python PySEBAL_code/gldas_organize.py
   ```

   **Method 2**

   The [GLDAS downloader](PySEBAL_code/gldas_download.py) downloads directly from [NASA GES DISC](https://hydro1.gesdisc.eosdis.nasa.gov/data/GLDAS/GLDAS_NOAH025_3H.2.1/). Set up [Earthdata Login and GES DISC access](https://disc.gsfc.nasa.gov/earthdata-login), then configure your credentials using the [GES DISC data access instructions](https://disc.gsfc.nasa.gov/information/documents?title=Data%20Access).

   Set `PROVINCE`, `IMAGE_TYPE`, and `BULK_DOWNLOAD = True` in [config.py](PySEBAL_code/config.py). The downloader uses dates from Landsat archives or scene folders, or dates from the MOD11A1 files for MODIS.

   ```bash
   python PySEBAL_code/gldas_download.py
   ```

   To download specific days, set `BULK_DOWNLOAD = False` and supply `MISSING_DATES` as a list of `YYYYMMDD` strings, for example `["20240920"]`.

   Both methods stage raw files in `dataset/meteo/<province>/YYYYMMDD/`.

## Usage

Run these commands from the repository root with the SEBAL environment active. Choose either the standalone route or `main.py` after staging the inputs described above. Both routes use the same workbook writer and model runner.

### Run the standalone scripts

Set the study area and sensor in [config.py](PySEBAL_code/config.py). Check `SHAPEFILE`, `DEM_PATH`, and the sensor input directory when using a different study area.

```python
PROVINCE = "sindh"  # "sindh" or "punjab"
IMAGE_TYPE = 1      # 1 for Landsat, 3 for MODIS
```

1. **Processing Landsat Data**

   Put Landsat archives or extracted scenes in `LANDSAT_INDIR` (by default `dataset/landsat/<province>/`). The script extracts archives and validates the scene folders. For MODIS, place the HDF files in `MODIS_INDIR` and continue to the DEM and meteorology steps.

   ```bash
   python PySEBAL_code/landsat_processing.py
   ```

2. **Processing of DEM**

   Prepare a DEM covering the study area in QGIS. Point `DEM_PATH` at the resulting GeoTIFF and `SHAPEFILE` at the matching boundary. For scripted DEM cropping, use `crop_region_basic` in [utils.py](PySEBAL_code/utils.py).

3. **Processing GLDAS Meteorological Data**

   Set the instantaneous GLDAS slot and the processing mode in [config.py](PySEBAL_code/config.py).

   ```python
   LANDSAT_OVERPASS = "0600"  # UTC GLDAS slot for Landsat or MODIS
   BULK_PROCESSING = True    # Process all YYYYMMDD input folders
   ```

   To process specific dates, set `BULK_PROCESSING = False` and list those dates in `MISSING_DATES`. Run [gldas_processing.py](PySEBAL_code/gldas_processing.py) once the raw files are staged.

   ```bash
   python PySEBAL_code/gldas_processing.py
   ```

   This writes instantaneous and daily GeoTIFFs to `dataset/meteo/<province>/YYYYMMDD_out/`. It retains whole native GLDAS cells that overlap the study-area polygon. The standalone workbook writer uses the same configured UTC slot to build the weather paths.

4. **Processing of HiHydroSoil Data**

   The workbook uses the six prepared rasters in `SOIL_RASTER_DIR`, which defaults to `dataset/soil/pakistan/`. If they are already available, run the soil script when you need separate provincial crops. Its default factor of `1.0` preserves the prepared fractions.

   To prepare the Pakistan rasters from raw integer inputs, set the source, Pakistan boundary, output directory, and scale in [config.py](PySEBAL_code/config.py).

   ```python
   SOIL_INDIR = DATA_DIR / "soil" / "HiHydroSoil_250m" / "Top_Subsoil"
   SOIL_OUTDIR = SOIL_RASTER_DIR
   SOIL_SHAPEFILE = DATA_DIR / "shapefiles" / "Pakistan" / "gadm41_PAK_shp" / "gadm41_PAK_0.shp"
   SOIL_SCALE_FACTOR = 0.0001
   ```

   ```bash
   python PySEBAL_code/soil_processing.py
   ```

   The workbook uses the resulting `*_crop.tif` rasters for saturated and residual moisture in topsoil and subsoil, plus topsoil field capacity and wilting point. Subsoil field-capacity and wilting-point rasters are optional for the workbook.

5. **Generating the final Excel workbook**

   Once the scene files, DEM, prepared soil rasters, and dated weather GeoTIFFs are available, run [excel_processing.py](PySEBAL_code/excel_processing.py).

   ```bash
   python PySEBAL_code/excel_processing.py
   ```

   The script uses `TEMPLATE_PATH` and writes `PySEBAL_dev/docs/<province>_<sensor>_input.xlsx`. Check that its imagery, DEM, meteorology, and soil paths exist and match the intended scene and study area. The model writes results under the row's `OutputMap`, which the generator places under `dataset/SEBAL_out/<province>/` by default.

### Run the pipeline with main.py

[main.py](PySEBAL_code/main.py) runs GLDAS processing, the provincial soil crop, and final workbook generation in that order. Stage the Landsat scenes or MODIS HDFs, dated GLDAS files, prepared Pakistan soil rasters, DEM, and shapefile before running it. Use the preparation scripts described above for extraction and download.

1. Set `PROVINCE` in `main.py`. Check its `shapefile` and `dem_dir` paths. The current selections use `CCA_extent.shp` and `CCA_extent.tif`. If you use the standalone scripts for preparation, match their province and sensor settings to the run in `main.py`.
2. Set `modis = False` for Landsat or `modis = True` for MODIS. For MODIS, set `modis_folder_path = DATA_DIR / "modis"` or point it at your HDF directory and set `modis_utm_zone` for the study area. Use zone 42 for the current Sindh study area or zone 43 for the current Punjab study area.
3. Keep `meteo_bulk_processing = True` to process the dated folders using the repository-relative paths. The embedded meteorology step uses the 06:00 UTC slot. For a single date, set it to `False` and update the manual input directory, output directory, and `ncdate` together.
4. The current `main.py` still uses legacy temporary paths, a soil file pattern that misses the default folder, and a scale for raw integer soils. To run it with prepared soil, use the following temporary path in both preprocessing routines.

   ```python
   tempdir = os.path.join(outdir, "temp")
   ```

   In the soil routine, search the prepared input folder and keep the existing fractions with these settings.

   ```python
   path = os.path.join(indir, "**", "*.tif")
   soil_downscaling(tempdir, outdir, factor=1.0)
   ```

Run from the repository root.

```bash
python PySEBAL_code/main.py
```

It writes the same final workbook filename as the standalone route. Check the workbook's input paths before launching PySEBAL.

### Run PySEBAL

Open [Run_py3.py](PySEBAL_dev/SEBAL/Run_py3.py) and set `inputExcel` to the workbook from your chosen route. Set `st` to the first Excel data row and `en` to the last row to process, inclusive. For a workbook with one run, both are `2`.

```python
inputExcel = "PySEBAL_dev/docs/sindh_landsat_input.xlsx"
st = 2
en = 2
```

```bash
python PySEBAL_dev/SEBAL/Run_py3.py
```

Use a dedicated `OutputMap` folder for each run. PySEBAL clears an existing folder at that path before processing.

## Contributing

todo: Guidelines for how others can contribute to the project

## Citation 

todo: guide to how to cite this work
