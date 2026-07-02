#!/usr/bin/env python
"""Independent integrity check of a converted v3 dataset against its v2.1 source.

Confirms the conversion preserved all data (no silent loss):
  - episode count matches source total_episodes
  - total data-parquet frames match source total_frames
  - data episode_index is contiguous 0..N-1
  - episodes parquet has required + per-video columns
  - EVERY referenced video file exists (full sweep, not truncated)
  - info.json: codebase_version v3.x, fps, path templates
  - tasks.parquet task count matches source tasks.jsonl
  - custom_metadata.csv: N rows, unique episode_id, plausible epoch timestamps
"""

import json
import sys
from pathlib import Path

import pandas as pd

UNIX_MIN, UNIX_MAX = 946_684_800, 4_102_444_800


def fail(msgs, m):
    msgs.append(("FAIL", m))


def ok(msgs, m):
    msgs.append(("ok", m))


def check(src: Path, dst: Path):
    msgs = []
    src_info = json.loads((src / "meta" / "info.json").read_text())
    dst_info = json.loads((dst / "meta" / "info.json").read_text())
    n_src = int(src_info["total_episodes"])
    frames_src = int(src_info["total_frames"])

    # info.json
    cv = str(dst_info.get("codebase_version", ""))
    (ok if cv.startswith("v3.") else fail)(msgs, f"codebase_version={cv}")
    (ok if "fps" in dst_info else fail)(msgs, f"fps={dst_info.get('fps')}")
    dp = dst_info.get("data_path", "")
    vp = dst_info.get("video_path", "")
    (ok if "{chunk_index" in dp and "{file_index" in dp else fail)(msgs, f"data_path={dp}")
    (ok if all(p in vp for p in ("{chunk_index", "{file_index", "{video_key")) else fail)(msgs, f"video_path={vp}")

    # episodes parquet
    epdf = pd.read_parquet(str(dst / "meta" / "episodes"))
    (ok if len(epdf) == n_src else fail)(msgs, f"episode count: dst={len(epdf)} src={n_src}")
    for col in ("data/chunk_index", "data/file_index", "tasks"):
        (ok if col in epdf.columns else fail)(msgs, f"episodes col '{col}'")

    video_keys = [k for k, v in dst_info["features"].items() if v.get("dtype") in ("video", "image")]
    for vk in video_keys:
        for suf in ("chunk_index", "from_timestamp"):
            col = f"videos/{vk}/{suf}"
            (ok if col in epdf.columns else fail)(msgs, f"episodes col '{col}'")

    # data parquet: total frames + contiguity
    data_files = sorted((dst / "data").glob("**/*.parquet"))
    total = 0
    contig = True
    seen = set()
    prev = None
    for pf in data_files:
        d = pd.read_parquet(str(pf), columns=["episode_index"])
        total += len(d)
        for e in d["episode_index"]:
            e = int(e)
            if e != prev:
                if e in seen:
                    contig = False
                seen.add(e)
                prev = e
    (ok if total == frames_src else fail)(msgs, f"total frames: dst={total} src={frames_src}")
    (ok if contig else fail)(msgs, "data episode_index contiguous")
    (ok if seen == set(range(n_src)) else fail)(msgs, f"data covers 0..{n_src-1} (got {len(seen)} distinct)")

    # all video files exist (full sweep)
    vp_tpl = dst_info["video_path"]
    missing = 0
    for _, row in epdf.iterrows():
        for vk in video_keys:
            ci = f"videos/{vk}/chunk_index"
            fi = f"videos/{vk}/file_index"
            if ci in epdf.columns and fi in epdf.columns:
                rel = vp_tpl.format(chunk_index=int(row[ci]), file_index=int(row[fi]), video_key=vk)
                if not (dst / rel).exists():
                    missing += 1
    (ok if missing == 0 else fail)(msgs, f"missing video files: {missing}")

    # tasks
    tdf = pd.read_parquet(str(dst / "meta" / "tasks.parquet"))
    n_tasks_src = sum(1 for _ in (src / "meta" / "tasks.jsonl").read_text().splitlines() if _.strip())
    (ok if len(tdf) == n_tasks_src else fail)(msgs, f"tasks: dst={len(tdf)} src={n_tasks_src}")

    # custom_metadata.csv
    csv_path = dst / "meta" / "custom_metadata.csv"
    if csv_path.exists():
        cdf = pd.read_csv(str(csv_path))
        (ok if len(cdf) == n_src else fail)(msgs, f"custom_metadata rows: {len(cdf)} (expect {n_src})")
        (ok if cdf["episode_id"].is_unique else fail)(msgs, "episode_id unique")
        ts = pd.to_numeric(cdf["start_timestamp"], errors="coerce")
        bad = int(((ts < UNIX_MIN) | (ts > UNIX_MAX) | ts.isna()).sum())
        (ok if bad == 0 else fail)(msgs, f"start_timestamp out-of-range/null: {bad}")
    else:
        msgs.append(("warn", "custom_metadata.csv not present yet"))

    return msgs


def main():
    src, dst = Path(sys.argv[1]), Path(sys.argv[2])
    print(f"### integrity check: {dst.name}")
    msgs = check(src, dst)
    nfail = 0
    for level, m in msgs:
        mark = {"ok": "  ✓", "FAIL": "  ✗ FAIL", "warn": "  ⚠"}[level]
        print(f"{mark}  {m}")
        if level == "FAIL":
            nfail += 1
    print(f"--- {nfail} failure(s) ---")
    sys.exit(1 if nfail else 0)


if __name__ == "__main__":
    main()
