# Sharing Chef LeRobot datasets with Physical Intelligence (PI)

Operational runbook for taking a Chef LeRobot dataset, getting it into the format
PI's validator (this repo's `validate.py`) requires, and uploading it to PI's GCS
bucket. This is the Chef-side companion to PI's own `resources/How to share data with Pi.md`.

```
v2.1 source  ──convert──▶  v3.0  ──+custom_metadata.csv──▶  validate  ──rsync──▶  gs://chef-robotics-raw-data/<date>_<name>/
```

Helper scripts referenced below live in [`chef/scripts/`](scripts/).

Concrete example (the two datasets shared on 2026-06-18):

| Local source (SSD, read-only)                                   | Output (workspace)                                            | Episodes | Frames    |
|-----------------------------------------------------------------|----------------------------------------------------------------|---------:|----------:|
| `…/sandi/sandwich-making-day1-11-trimmed-v2`                    | `~/workspace/dataset/sandi/sandwich-making-day1-11-trimmed-v2`  |     1249 | 2,849,602 |
| `…/sandi/chipotle-scoop-day1-9-new-handle-day1-4-new-utensil`   | `~/workspace/dataset/sandi/chipotle-scoop-day1-9-new-handle-day1-4-new-utensil` | 510 | 2,390,737 |

---

## 0. What PI's validator requires

PI's `validate.py` only accepts **LeRobot v3.0** datasets **plus** a `meta/custom_metadata.csv`:

- `meta/info.json` `codebase_version` starts with `v3.`; `data_path`/`video_path` use
  `{chunk_index}`/`{file_index}` (+ `{video_key}` for video); `fps` present.
- `meta/tasks.parquet` (a **file**, not a dir).
- `meta/episodes/…parquet` with columns `data/chunk_index`, `data/file_index`, `tasks`,
  and per video key `videos/{key}/chunk_index` + `videos/{key}/from_timestamp`.
- Data parquet uses **relative** timestamps and contains **no** video columns.
- `meta/custom_metadata.csv` with **exactly** these 9 columns:
  `episode_index, operator_id, is_eval_episode, episode_id, start_timestamp,
  checkpoint_path, success, station_id, robot_id`. `start_timestamp` must be a real
  Unix epoch (year 2000–2100); `episode_id` unique; for **teleop** data
  `is_eval_episode=False` and `checkpoint_path` empty.

Run `validate.py` with a Python that has `tyro`, `cloudpathlib`, `jsonschema`,
`pandas`, `pyarrow` (here: the conda `python3` / 3.11 — **not** the chef venv, which
lacks `tyro`/`cloudpathlib`).

---

## 1. Convert v2.1 → v3.0 (non-destructive)

Converter: chef-lerobot's `lerobot.datasets.v30.convert_dataset_v21_to_v30`
(lerobot 0.4.1). Run it with the chef venv interpreter:
`~/workspace/ChefResearch/sandi/.venv/bin/python`.

> ⚠️ **Do not** use the converter's top-level `convert_dataset()` / CLI on a local
> dataset you want to keep. It works **in place**: it renames the source to
> `<name>_old` and builds `<name>_v30`, needing ~2× the dataset size at the source.

Instead use [`chef/scripts/convert_v21_to_v30.py`](scripts/convert_v21_to_v30.py), which
drives the converter's sub-functions (`convert_info/tasks/data/videos/episodes_metadata`)
with an explicit **source → dest** pair. The source is read **read-only**; v3.0 is written
straight to the destination (no in-place swap, no `_old`, no 2× squeeze). Video
concatenation is stream-copy (`-c copy`), so output size ≈ source size; the job is
I/O-bound (~1 h for ~1200 episodes × 3 cameras).

```bash
PY=~/workspace/ChefResearch/sandi/.venv/bin/python
$PY chef/scripts/convert_v21_to_v30.py \
  /media/inkyu/SSD_2TB_Black/ChefRobotics/sandi/<name> \
  ~/workspace/dataset/sandi/<name>
```

---

## 2. Generate `meta/custom_metadata.csv`

[`chef/scripts/generate_metadata.py`](scripts/generate_metadata.py) writes the 9-column CSV.
Defaults used for the 2026-06-18 share (teleop demonstrations):

- `is_eval_episode=False`, `checkpoint_path` empty (teleop).
- `start_timestamp` = mtime of the **source** v2.1 episode parquet (a real epoch; note it
  is the trim/export time, not original capture time — capture time isn't retained).
- `success=True`; `operator_id=chef_teleop`; `station_id=robot_id=trossen_ai_stationary`
  (placeholders — override with real values if you have them).

```bash
python3 chef/scripts/generate_metadata.py \
  --src /media/inkyu/SSD_2TB_Black/ChefRobotics/sandi/<name> \
  --dst ~/workspace/dataset/sandi/<name> \
  --dataset-name <name>
```

---

## 3. Validate + integrity-check

```bash
# PI validator (must print "Validation passed")
python3 validate.py validate --dataset-path ~/workspace/dataset/sandi/<name> --data-type teleop

# Independent check: episode/frame counts vs source, full video-file sweep
python3 chef/scripts/verify_v3.py \
  /media/inkyu/SSD_2TB_Black/ChefRobotics/sandi/<name> \
  ~/workspace/dataset/sandi/<name>
```

---

## 4. Upload to GCS

**Bucket:** `gs://chef-robotics-raw-data` — it lives in **PI's** project
`pi-external-partners`. Access is via the **service-account key PI provides**:

```bash
gcloud auth activate-service-account --key-file=<pi-provided-key.json>
gcloud config set project pi-external-partners
```

**Folder convention** (flat, under the bucket root): `<YYYY-MM-DD>_<dataset-identifier>/`
— e.g. `2026-06-18_sandwich-making-day1-11-trimmed-v2/`. This is **not** the
`dataset/version/data_type/` layout that `validate.py compute-path` prints; follow the
bucket's actual convention above.

Use **rsync** (resumable + idempotent — safe to re-run if a transfer drops):

```bash
gcloud storage rsync -r \
  ~/workspace/dataset/sandi/<name> \
  gs://chef-robotics-raw-data/$(date +%F)_<name>
# gsutil equivalent: gsutil -m rsync -r <local> <remote>
# For ~100 GB uploads, run detached: nohup … > ~/upload_<name>.log 2>&1 &
```

> ⚠️ **Gotcha:** `gcloud storage cp -r <dir> gs://chef-robotics-raw-data/` creates
> `gs://chef-robotics-raw-data/<dir-basename>/` — **no date prefix**, wrong location.
> Always `rsync` to an explicit date-prefixed destination as above.

---

## 5. Two accounts: Chef's bucket vs PI's bucket

Chef and PI buckets live in **different GCP projects and need different credentials**.
Using the wrong one fails with a 403 (`storage.objects.get`/`.list` denied) — e.g. trying
to push to `chef-sandi-data` while the PI service account is active.

| Bucket | Project | Account to use |
|---|---|---|
| `gs://chef-sandi-data/…` (Chef's own) | Chef | `inkyu@chefrobotics.ai` |
| `gs://chef-robotics-raw-data/…` (PI partner drop-box) | `pi-external-partners` | `chef-robotics-external-sa@pi-external-partners.iam.gserviceaccount.com` |

Both credentials are authenticated (`gcloud auth list`). Two ways to select:

**A) Named configurations (set up on this machine).** Two configs bind an account (+project);
switch with one command. `chef`'s project is intentionally unset (not needed for storage —
set it with `gcloud config set project <id> --configuration=chef` if you run other commands).

| Config | Account | Project |
|---|---|---|
| `chef` | `inkyu@chefrobotics.ai` | _(unset)_ |
| `pi`   | `chef-robotics-external-sa@pi-external-partners…` | `pi-external-partners` |

```bash
gcloud config configurations activate chef    # then target gs://chef-sandi-data/…
gcloud config configurations activate pi      # then target gs://chef-robotics-raw-data/…
gcloud config configurations list             # see which is active
# or, without switching the active one:  gcloud storage … --configuration=chef
```

To recreate them from scratch:
```bash
gcloud config configurations create chef
gcloud config set account inkyu@chefrobotics.ai
gcloud config configurations create pi
gcloud config set account chef-robotics-external-sa@pi-external-partners.iam.gserviceaccount.com
gcloud config set project pi-external-partners
```

**B) Per-command `--account` (stateless, overrides the active config):**
```bash
gcloud storage cp -r ./<dataset> gs://chef-sandi-data/raw-datasets/v2/ \
  --account=inkyu@chefrobotics.ai
gcloud storage rsync -r ~/workspace/dataset/sandi/<name> \
  gs://chef-robotics-raw-data/$(date +%F)_<name> \
  --account=chef-robotics-external-sa@pi-external-partners.iam.gserviceaccount.com
```

> Note: `cp -r <dir> gs://chef-sandi-data/raw-datasets/v2/` (nested `…/v2/<dataset>/`) is the
> correct layout for **Chef's** bucket. Only **PI's** bucket uses the flat
> `<date>_<name>/` convention (§4) — don't mix the two up.

---

## 6. Access & permissions (important)

The external-partner service account `chef-robotics-external-sa@pi-external-partners`
is intentionally narrow — an **append/list-only drop-box**:

| Action                              | Allowed? |
|-------------------------------------|:--------:|
| create objects (upload)             | ✅ |
| list objects (`gcloud storage ls`)  | ✅ |
| **delete** objects                  | ❌ (`storage.objects.delete` denied) |
| read bucket metadata (`buckets describe`) | ❌ |

Your **human** account (`inkyu@chefrobotics.ai`) has **no** access to this bucket/project,
so the bucket is **not visible in the Cloud Console**. Browse it from the CLI instead:

```bash
gcloud storage ls gs://chef-robotics-raw-data/
gcloud storage ls -r gs://chef-robotics-raw-data/<date>_<name>/
```

Consequences:
- **To delete a mis-uploaded object** you must ask PI (they own the bucket), or have them
  grant `storage.objects.delete` / `roles/storage.objectAdmin` to the SA. Then:
  `gcloud storage rm -r gs://chef-robotics-raw-data/<bad-folder>/`
- **To view the bucket in the web Console**, PI must grant your human account
  `roles/storage.objectViewer` on the bucket; then
  `https://console.cloud.google.com/storage/browser/chef-robotics-raw-data` opens it.

---

## Datasets shared (2026-06-18)

- ✅ `gs://chef-robotics-raw-data/2026-06-18_sandwich-making-day1-11-trimmed-v2/`
- ✅ `gs://chef-robotics-raw-data/2026-06-18_chipotle-scoop-day1-9-new-handle-day1-4-new-utensil/`
- ⚠️ Known leftover from a mistaken `cp -r`:
  `gs://chef-robotics-raw-data/sandwich-making-day1-11-trimmed-v2/` (4 partial `meta/`
  files, no data/videos). Cannot be deleted with the partner SA — **pending PI deletion**.
