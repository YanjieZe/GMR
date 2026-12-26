#!/usr/bin/env bash
# Download LAFAN1 from Ubisoft's repository (CC BY-NC-ND 4.0: local use, do not
# redistribute) and, for comparison, Unitree's public G1 retarget of it.
#   bash docker/fetch_lafan1.sh <data dir>
set -euo pipefail
dst="${1:?usage: fetch_lafan1.sh <data dir>}"
mkdir -p "$dst/lafan" "$dst/unitree"
url=https://github.com/ubisoft/ubisoft-laforge-animation-dataset/raw/master/lafan1/lafan1.zip
sum="ea918082b500a5d158e9d3aa39039df04cd42e25f5c02fe8f7e88e8e9365a977  $dst/lafan1.zip"
if ! echo "$sum" | sha256sum -c --status 2>/dev/null; then
  curl -fL --retry 5 -C - -m 1800 -o "$dst/lafan1.zip" "$url"
  echo "$sum" | sha256sum -c
fi
python3 -I -m zipfile -e "$dst/lafan1.zip" "$dst/lafan"
hf=https://huggingface.co/datasets/lvhaidong/LAFAN1_Retargeting_Dataset/resolve/main/g1
for bvh in "$dst"/lafan/{walk,run,sprint,jumps,dance,fight}*.bvh; do
  name="$(basename "$bvh" .bvh)"
  [ -s "$dst/unitree/$name.csv" ] || curl -fsSL --retry 5 -m 300 -o "$dst/unitree/$name.csv" "$hf/$name.csv"
done
echo "done: $(find "$dst/lafan" -name '*.bvh' | wc -l) BVH, $(find "$dst/unitree" -name '*.csv' | wc -l) CSV"
