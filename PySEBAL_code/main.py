from osgeo import gdal
import numpy as np
import os, glob, shutil, sys, requests, datetime
from openpyxl import Workbook
from osgeo_utils.gdal_calc import Calc
from pathlib import Path
from utils import *
from sebal_excel import soil_inputs_from_directory, write_to_excel, write_to_excel_modis

SEBAL_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = SEBAL_DIR.parent / "dataset"
DOCS_DIR = SEBAL_DIR / "PySEBAL_dev" / "docs"
SHAPEFILES_DIR = os.path.join(DATA_DIR, "shapefiles")
LANDSAT_DIR = os.path.join(DATA_DIR, "landsat")
METEO_DIR = os.path.join(DATA_DIR, "meteo")
SOIL_DIR = os.path.join(DATA_DIR, "soil")
OUTPUT_DIR = os.path.join(DATA_DIR, "SEBAL_out")
DEM_DIR = os.path.join(DATA_DIR, "dem")

PROVINCE = "punjab"  # Options: "sindh" or "punjab"

# shapefile_PAK = os.path.join(SHAPEFILES_DIR, "Pakistan", "gadm41_PAK_shp", "gadm41_PAK_0.shp")
# shapefile_khanewal = os.path.join(SHAPEFILES_DIR, "Khanewal", "khanewal.shp")
# shapefile_sangher = os.path.join(SHAPEFILES_DIR, "Sangher", "sangher.shp")
# shapefile_2L10R = os.path.join(SHAPEFILES_DIR, "Khanewal", "2L10R.shp")
# shapefile_gharo = os.path.join(SHAPEFILES_DIR, "Sangher", "gharo.shp")

if PROVINCE == "sindh":
    shapefile = os.path.join(SHAPEFILES_DIR, "Sangher", "CCA_extent.shp")
    landsat_dir = os.path.join(LANDSAT_DIR, "sindh")
    meteo_dir = os.path.join(METEO_DIR, "sindh")
    soil_dir = os.path.join(SOIL_DIR, "sindh")
    output_dir = os.path.join(OUTPUT_DIR, "sindh")
    dem_dir = os.path.join(DEM_DIR, "sindh", "CCA_extent.tif")
elif PROVINCE == "punjab":
    shapefile = os.path.join(SHAPEFILES_DIR, "Khanewal", "CCA_extent.shp")
    landsat_dir = os.path.join(LANDSAT_DIR, "punjab")
    meteo_dir = os.path.join(METEO_DIR, "punjab")
    soil_dir = os.path.join(SOIL_DIR, "punjab")
    output_dir = os.path.join(OUTPUT_DIR, "punjab")
    dem_dir = os.path.join(DEM_DIR, "punjab", "CCA_extent.tif")


""" print('-----------------------------------------')
print('------- Unziping Landsat8/9 Data --------')
print('-----------------------------------------')

indir_tar = landsat_dir
untar_bulk(indir_tar)"""

""" print('-----------------------------------------')
print('------ Validating Landsat8/9 Data -------')
print('-----------------------------------------')

# indir_landsat = "D:\\SEBAL\\datasets\\landsat\\swf"

validate_landsat(landsat_dir, count=24, size= 1010)

exit() """


""" #===============================================================================
print('----------------------------------------')
print('------- Downloading GLDAS Meteo --------')
print('----------------------------------------')

# Please Follow the guide before downloading data from NASA Server
# https://disc.gsfc.nasa.gov/information/documents?title=Data%20Access
# step 1 : create an account
# step 2 : authorize  NASA GESDISC DATA ARCHIVE via you raccount
# step 3 : verify  NASA GESDISC DATA ARCHIVE is in Accepted EULA
# step 4: create the pre=requiste file for authentications using following
# https://disc.gsfc.nasa.gov/information/howto?title=How%20to%20Generate%20Earthdata%20Prerequisite%20Files
# Note .netrc , .urs_cookies file in home dir and .dodrc in project dir


meteo_bulk_download = True
outdir_gldas = meteo_dir


if meteo_bulk_download:
    
    print("\nBulk Downloading GLDAS NOAH Meterological data")
    indir = landsat_dir

    # path = indir + "*.tar*"
    # files = glob.glob(path)
    files = os.listdir(indir)

    print('Total Meterological Dates to download :', len(files))

    i = 1
    for tarf in files:

        # Specify the path to the tar archive file you want to untar
        tar_filename_path = tarf
        tar_filename = tar_filename_path.split('\\')[-1]
        date = tar_filename.split("_")[3]

        year = int(date[:4])
        month = int(date[4:6])
        day = int(date[-2:])

        input_date = datetime.date(year, month, day)

        outdir = os.path.join(outdir_gldas, date) + os.sep
        os.makedirs(outdir, exist_ok=True)

        print( f"\n\t\t\t\t------- Downloading GLDAS for date : {date}, Progress : {i} / {len(files)} ------- \n", )
        print(outdir)
        try :
            download_gldas(input_date, outdir)
        except:
            print(f"\nFailed to download {date}")
        i = i + 1

else:

    print("\nDownloading GLDAS NOAH Meterological data for specific date")
    # enter the date for downloading data
    missing_dates = ['20230508', '20230516', '20230524' ]
    
    for date in missing_dates:

        year = int(date[:4])
        month = int(date[4:6])
        day = int(date[-2:])

        input_date = datetime.date(year, month, day)

    
        outdir = os.path.join(outdir_gldas, date) + os.sep

        print(outdir)
        try :
            download_gldas(input_date, outdir)
        except:
            print(f"Failed to download {date}")

    print('\nDownload Completed .........') 

print('----------------------------------------')
print('------- Validating GLDAS Meteo ---------')
print('----------------------------------------')

validate_gldas(meteo_dir, landsat_dir, count=8, size= 145)"""


#===============================================================================

def meteo_processing (indir, outdir, shapefile, ncdate = "A20210609"):

    # Landsat 8 / 9 overpass ~ 5:45
    # Modis "Terra" overapss ~ 6:15 / 05:43 (Needs validation)
    # Modis "Aqua" overpass ~ 8:15 and 21:35 (alternating days)

    # overpass date estimation (landsat)
    # https://landsat.usgs.gov/landsat_acq
    # orbital overpass time :
    # https://www.ssec.wisc.edu/datacenter/polar_orbit_tracks/ 
    satoverpass = "0600"
    params = ['Tair', 'Psurf', 'Wind', 'SWdown', 'Rh']
    
    # Create or empty output folder	
    tempdir = outdir + "temp\\"	
    if os.path.isdir(tempdir):
        shutil.rmtree(tempdir)
    os.makedirs(tempdir)     
    
    print('----------------------------------------')
    print('------ Converting NetCDF to Tif --------')
    print('----------------------------------------')
    
    # step 1 : convert Netcdf to tiff
    # todo : make date automatic
    netCDF_to_tif(indir, tempdir, ncdate)

    print('----------------------------------------')
    print('-------- Extracting the Region ---------')
    print('----------------------------------------')

    # step 2 : crop the region
    crop_region(tempdir, tempdir, shapefile)

    print('--------------------------------------------------')
    print('--- Generating Instantanous and Daily Averages ---')
    print('--------------------------------------------------')
    
    # step 3 : get instantenous and daily averages  
    for param in params:
        print('------------------------------------------')
        print('------- Generating Maps for %s -------' %(param))
        print('------------------------------------------')
        get_meteo(tempdir, outdir, satoverpass, param= param)
        
    # step 4 : clear temp files
    print('----------------------------------------')
    print('-------- Removing Temp Files -----------')
    print('----------------------------------------')
    if os.path.isdir(tempdir):
        shutil.rmtree(tempdir)        
    print('-------- Done : Good Job -----------')

    return

meteo_bulk_processing = True

startTime_meteo = datetime.datetime.now()
if meteo_bulk_processing:
    print("Bulk Processing Meterological data based on input dir")
    indir_meteo = meteo_dir

    folders = [
        entry.path
        for entry in os.scandir(indir_meteo)
        if entry.is_dir() and len(entry.name) == 8 and entry.name.isdigit()
    ]
    total_folders = len(folders)
    i = 1
    for indir in folders:

        name = os.path.basename(os.path.normpath(indir))
        ncdate = "A" +  name

        print( f"\n\t\t\t\t------- Processing GLDAS for date : {name}, Total Processed : {i} / {total_folders} ------- \n", )

        indir = os.path.join(indir, "")
        outdir = os.path.join(indir_meteo, name + "_out") + os.sep
        meteo_processing (indir, outdir, shapefile, ncdate=ncdate)
        i = i + 1

# for manual processing of a specific date, 
# set meteo_bulk_processing = False and specify the indir_meteo and outdir_meteo
else:
    indir_meteo = 'D:\\FAO\\dataset\\meteo\\punjab\\20240927\\'
    outdir_meteo = 'D:\\FAO\\dataset\\meteo\\punjab\\20240927_out\\'
    meteo_processing (indir_meteo, outdir_meteo, shapefile, ncdate="A20240927")

print('\n Meteorological Processing Execution time :', datetime.datetime.now() - startTime_meteo)

#===============================================================================
print('---------------------------------------------')
print('------- HiHydro Soil Data Processing --------')
print('---------------------------------------------')
# soil processing (HiHydro)

def soil_processing (indir, outdir, shapefile):


    # Create or empty output folder	
    tempdir = outdir + "temp\\"	
    if os.path.isdir(tempdir):
        shutil.rmtree(tempdir)
    os.makedirs(tempdir)

    print('----------------------------------------')
    print('-------- Extracting the Region ---------')
    print('----------------------------------------')

    # step 1 : Perform Region Cropping
    # read from indir and save in tempdir
    path = indir + './**/*.tif'
    files = glob.glob(path, recursive=True)
    for filename in files:
          crop_region_basic(filename, tempdir, shapefile)

    print('----------------------------------------')
    print('-------- Downscaling Soil Data ---------')
    print('----------------------------------------')

    # step 2 : Perform Downscaling
    # read from tempdir and save in indir
    soil_downscaling(tempdir, outdir, factor = 0.0001)

    
    print('----------------------------------------')
    print('-------- Removing Temp Files -----------')
    print('----------------------------------------')
    
    # step 3 : Delete tempdir
    if os.path.isdir(tempdir):
        shutil.rmtree(tempdir)
    
    print('-------- Done : Good Job -----------')

    return

indir_soil = os.path.join(SOIL_DIR, "pakistan")
outdir_soil = soil_dir + os.sep
soil_processing(indir_soil, outdir_soil, shapefile)


#=============================================================================================================================
#------------------------------------------
#------- Filling the excel sheet ----------
#------------------------------------------

landsat_folder_path = landsat_dir
modis_folder_path = landsat_dir
base_meteo_path = meteo_dir
base_output_path = output_dir

modis = False  # Set to True if processing MODIS data, False for Landsat

sensor = "modis" if modis else "landsat"
final_path = os.path.join(DOCS_DIR, f"{PROVINCE}_{sensor}_input.xlsx")
options = {
    "template_path": os.path.join(DOCS_DIR, "InputEXCEL_v3_3_7_WIN.xlsx"),
    "dem_path": dem_dir,
    # PySEBAL aligns the prepared Pakistan rasters to the province DEM.
    "soil_inputs": soil_inputs_from_directory(os.path.join(SOIL_DIR, "pakistan")),
}
if modis:
    modis_utm_zone = 42  # Set the appropriate UTM zone for MODIS data
    dates = write_to_excel_modis(
        modis_folder_path, output_dir, meteo_dir, final_path,
        utm_zone=modis_utm_zone, **options,
    )
    print("Dates processed:", dates)
else:
    folder_paths, folder_names = get_folders_in_folder(landsat_dir)
    write_to_excel(
        folder_paths, folder_names, output_dir, meteo_dir, final_path, **options,
    )

# excel_file_path = os.path.join(DOCS_DIR, f"{PROVINCE}_helper.xlsx")
# os.makedirs(DOCS_DIR, exist_ok=True)
# if not os.path.exists(excel_file_path):
#     Workbook().save(excel_file_path)


# if modis:
#         dates = write_to_excel_modis(modis_folder_path, base_output_path, meteo_dir, excel_file_path)
#         print("Dates processed:", dates)
# else:

#     folder_paths, folder_names = get_folders_in_folder(landsat_folder_path)
#     write_to_excel(folder_paths, folder_names, base_output_path, base_meteo_path, excel_file_path)

#=============================================================================================================================

'''
# convert crs
print('\n------- Converting CRS to WGS84 EPSG 4326 --------')
input_path = r'F:/SEBAL/datasets/SEBAL_out/LBDC/150039/'
output_path = r'F:/SEBAL/datasets/validation/LBDC_validations/150039/'

path = input_path + "**/*.tif"
#Use glob to find all TIFF files in subdirectories
files = glob.glob(path, recursive=True)

if not os.path.isdir(output_path):
    os.makedirs(output_path)

# Filter the list to include only files with "Top_soil_moisture" in their name
for filename in files:
    if filename.endswith(".tif") and pattern in filename:        
        convert_crs(filename, output_path, crs = 4326)

'''

'''
# validations

print('----------------------------------------------')
print('------- Initiating Validation (QA4SM) --------')
print('----------------------------------------------')

# convert crs
print('\n------- Converting CRS to WGS84 EPSG 4326 --------')

indir = "D:\\Hamza\\SEBAL\\datasets\\SEBAL_out\\LBDC_exp\\150039\\"
outdir = "D:\\Hamza\\SEBAL\\datasets\\validations\\150039\\"

path = indir + "**/*.tif"
# Use glob to find all TIFF files in subdirectories
files = glob.glob(path, recursive=True)

tempdir = outdir + 'temp\\'
if not os.path.isdir(tempdir):
    os.makedirs(tempdir)	
# Filter the list to include only files with "Top_soil_moisture" in their name
filtered_files = [file for file in files if "Top_soil_moisture" in file]
for file in filtered_files:
    convert_crs(file, tempdir, crs = 4326)

print('\n------- Writing time series pySebal soil moisture outputs to netCDF format --------')

write_netCDF(tempdir, outdir, version = 1)

print('\n------- Removing temporary files --------')
if os.path.exists(tempdir) and os.path.isdir(tempdir):
    # Remove the directory and all its contents
    shutil.rmtree(tempdir)

print('\n------- Operation complete --------')
'''


#===============================================================================
'''
print('-------------------------------')
print('------- DEM Processing --------')
print('-------------------------------')

infile = 'F:\SEBAL\datasets\dem\ALPSMLC30_PAK.tif'
outdir = 'F:\SEBAL\datasets\dem\\'
shapefile_LBDC = 'F:\SEBAL\shapefiles\LBDC\LBDC_dissolved.shp'


crop_region_basic(infile, outdir, shapefile_LBDC)
# crop_region_basic(infile, outdir, shapefile)
'''