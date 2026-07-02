#!/usr/bin/env python
"""Non-destructive LeRobot v2.1 -> v3.0 conversion.

Drives the chef-lerobot converter sub-functions with an explicit
(source -> dest) pair so the source dataset is read-only and the v3.0
output is written straight to the destination. This avoids the in-place
rename/swap that `convert_dataset()` performs (which would mutate the
source location and require ~2x disk at the source).

Usage:
    python convert_v21_to_v30.py <src_v21_dir> <dst_v30_dir>
"""

import sys
from pathlib import Path

from lerobot.datasets.utils import (
    DEFAULT_DATA_FILE_SIZE_IN_MB,
    DEFAULT_VIDEO_FILE_SIZE_IN_MB,
    load_info,
)
from lerobot.datasets.v30.convert_dataset_v21_to_v30 import (
    V21,
    convert_data,
    convert_episodes_metadata,
    convert_info,
    convert_tasks,
    convert_videos,
)
from lerobot.utils.utils import init_logging


def convert(src: Path, dst: Path) -> None:
    src = Path(src)
    dst = Path(dst)

    info = load_info(src)
    version = info.get("codebase_version")
    if version != V21:
        raise SystemExit(f"[{src.name}] expected codebase_version={V21!r}, got {version!r}")

    if dst.exists():
        raise SystemExit(f"[{dst}] destination already exists; refusing to overwrite")

    dst.mkdir(parents=True)

    data_mb = DEFAULT_DATA_FILE_SIZE_IN_MB
    video_mb = DEFAULT_VIDEO_FILE_SIZE_IN_MB

    print(f"=== converting {src} -> {dst} ===", flush=True)
    convert_info(src, dst, data_mb, video_mb)
    convert_tasks(src, dst)
    episodes_metadata = convert_data(src, dst, data_mb)
    episodes_videos_metadata = convert_videos(src, dst, video_mb)
    convert_episodes_metadata(
        src, dst, episodes_metadata, episodes_videos_metadata, skip_image_stats=True
    )
    print(f"=== DONE {dst} ===", flush=True)


if __name__ == "__main__":
    init_logging()
    if len(sys.argv) != 3:
        raise SystemExit("usage: convert_v21_to_v30.py <src_v21_dir> <dst_v30_dir>")
    convert(sys.argv[1], sys.argv[2])
