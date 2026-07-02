#!/usr/bin/env python
"""Generate PI-required meta/custom_metadata.csv for a converted v3 dataset.

Columns (exactly, per PI validator schema):
    episode_index, operator_id, is_eval_episode, episode_id,
    start_timestamp, checkpoint_path, success, station_id, robot_id

Decisions (confirmed with user):
  - data type = teleop  -> is_eval_episode=False, checkpoint_path empty
  - start_timestamp     -> mtime of the SOURCE v2.1 episode parquet (Unix epoch)
  - success=True; operator/station/robot = placeholders
"""

import argparse
import csv
import json
import os
from pathlib import Path


def total_episodes(dst: Path) -> int:
    info = json.loads((dst / "meta" / "info.json").read_text())
    return int(info["total_episodes"])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True, help="source v2.1 dataset dir (for mtimes)")
    ap.add_argument("--dst", required=True, help="converted v3 dataset dir (output)")
    ap.add_argument("--dataset-name", required=True, help="used to build unique episode_id")
    ap.add_argument("--operator-id", default="chef_teleop")
    ap.add_argument("--station-id", default="trossen_ai_stationary")
    ap.add_argument("--robot-id", default="trossen_ai_stationary")
    args = ap.parse_args()

    src = Path(args.src)
    dst = Path(args.dst)
    n = total_episodes(dst)

    src_data = src / "data" / "chunk-000"
    out_path = dst / "meta" / "custom_metadata.csv"

    cols = [
        "episode_index", "operator_id", "is_eval_episode", "episode_id",
        "start_timestamp", "checkpoint_path", "success", "station_id", "robot_id",
    ]

    missing = []
    rows = []
    for idx in range(n):
        ep_file = src_data / f"episode_{idx:06d}.parquet"
        if not ep_file.exists():
            missing.append(idx)
            ts = ""
        else:
            ts = int(os.path.getmtime(ep_file))  # Unix epoch seconds
        rows.append({
            "episode_index": idx,
            "operator_id": args.operator_id,
            "is_eval_episode": False,
            "episode_id": f"{args.dataset_name}_ep_{idx:06d}",
            "start_timestamp": ts,
            "checkpoint_path": "",
            "success": True,
            "station_id": args.station_id,
            "robot_id": args.robot_id,
        })

    if missing:
        raise SystemExit(f"source episode parquet missing for indices: {missing[:20]} (count={len(missing)})")

    with out_path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)

    tss = [r["start_timestamp"] for r in rows]
    print(f"wrote {out_path} :: {len(rows)} rows; start_timestamp range [{min(tss)}, {max(tss)}]")


if __name__ == "__main__":
    main()
