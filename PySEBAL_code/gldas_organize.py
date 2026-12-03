"""Move separately downloaded GLDAS NetCDF granules into date folders."""

from datetime import datetime
from filecmp import cmp
from pathlib import Path
import re
import shutil

import config
from utils import validate_gldas


_FILENAME = re.compile(r"GLDAS_NOAH025_3H\.A([0-9]{8})\.[0-9]{4}\.021\.nc4")


def organize_files_by_date(source_folder, destination_base_folder):
    source_folder = Path(source_folder)
    destination_base_folder = Path(destination_base_folder)
    if not source_folder.is_dir():
        print(f"No GLDAS staging folder at {source_folder}")
        return

    for source in sorted(source_folder.iterdir()):
        match = _FILENAME.fullmatch(source.name)
        if not source.is_file() or match is None:
            continue

        date = match[1]
        datetime.strptime(date, "%Y%m%d")
        destination_dir = destination_base_folder / date
        destination_dir.mkdir(parents=True, exist_ok=True)
        destination = destination_dir / source.name
        if source.resolve() == destination.resolve():
            continue
        if destination.exists():
            if not cmp(source, destination, shallow=False):
                raise FileExistsError(f"Different GLDAS file already exists at {destination}")
            continue

        shutil.move(source, destination)
        print(f"Moved {source.name} to {destination_dir}")


def validate(indir, count=8, size=145):
    return validate_gldas(indir, count=count, size=size)


def main():
    organize_files_by_date(config.METEO_INDIR_TEMP, config.METEO_INDIR)
    if validate(config.METEO_INDIR, size=config.GLDAS_MIN_SIZE_MB) != "sat":
        raise SystemExit("GLDAS validation found incomplete or missing date folders")


if __name__ == "__main__":
    main()
