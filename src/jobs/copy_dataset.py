"""Copy the CSV files from the bundle's dataset/ folder into the landing volume.

The bundle uploads dataset/ with the rest of the repo to the workspace; this task copies the CSVs
to /Volumes/<catalog>/<schema>/landing/facilities/, where the Lakeflow pipeline's Auto Loader reads them.
Files that already exist with the same size are skipped, so re-runs don't re-ingest them.
"""

import argparse
import shutil
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("--source_dir", required=True, help="Workspace path of the bundle's dataset/ folder")
parser.add_argument("--target_dir", required=True, help="Volume folder, e.g. /Volumes/healthcare/hco/landing/facilities")
args = parser.parse_args()

source, target = Path(args.source_dir), Path(args.target_dir)
target.mkdir(parents=True, exist_ok=True)

files = sorted(source.glob("*.csv"))
if not files:
    raise FileNotFoundError(f"No CSV files found in {source}")

for f in files:
    dest = target / f.name
    if dest.exists() and dest.stat().st_size == f.stat().st_size:
        print(f"skip  {f.name} (already in {target})")
        continue
    shutil.copyfile(f, dest)
    print(f"copy  {f.name} -> {dest}")
