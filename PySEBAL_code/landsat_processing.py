"""Extract and validate the configured Landsat 8/9 scenes."""

import config
from utils import remove_tar, untar_bulk, validate_landsat


def unzip_landsat():
    print("Extracting Landsat archives")
    untar_bulk(config.LANDSAT_INDIR)


def validate():
    return validate_landsat(
        config.LANDSAT_INDIR,
        count=config.LANDSAT_MIN_FILES,
        size=config.LANDSAT_MIN_SIZE_MB,
    )


def removing():
    remove_tar(config.LANDSAT_INDIR)


def main():
    unzip_landsat()
    if validate() != "sat":
        raise SystemExit("Landsat validation found incomplete or missing scenes")
    if config.REMOVE_LANDSAT_ARCHIVES:
        removing()


if __name__ == "__main__":
    main()
