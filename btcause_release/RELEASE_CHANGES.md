# Path edits

Copied files were changed only where a root pointed outside this folder.
Behaviour of the scoring functions is unchanged: `make reproduce` reprints
the HO-120 counts. Diffs are the whole line.

## `coral_pipeline/btrace_outputs/final/diag_score.py`

```diff
-REPO = Path("/home/.../RE-BT-Espresso-main")
+REPO = Path(__file__).resolve().parents[3]
```

The same one-line replacement, same depth, in:

- `final/measure.py`
- `final/behav_eq.py`
- `final/probe_states.py`
- `btrace_outputs/completion_120/c120_lib.py`

## `btrace_outputs/closed_loop_120_run/cl120_lib.py`

```diff
-CORAL = Path("/home/.../coral_pipeline")
+CORAL = Path(__file__).resolve().parents[2]
```

The same replacement in `experiments/repair_smoke/run_r1_r3.py`.

## `final/verify_corpus_hash.py`

```diff
-ROOT = Path("/home/.../btrace_outputs/closed_loop_120")
+ROOT = Path(__file__).resolve().parents[1] / "closed_loop_120"
```

## `final/git_check.py`

```diff
-CORAL = Path("/home/.../coral_pipeline")
+CORAL = Path(__file__).resolve().parents[2]
-["/home/.../kios-main/.venv/bin/python", str(HERE / "verify_corpus_hash.py")]
+[sys.executable, str(HERE / "verify_corpus_hash.py")]
```

`import sys` was added next to the existing imports.

## `heldout_paper/scripts/frozen_run_baselines.py` and `frozen_run_m2.py`

```diff
-CORAL = Path("/home/.../coral_pipeline")
+CORAL = Path(__file__).resolve().parents[2]
```

## `heldout_paper/scripts/hp_lib.py`

```diff
-KPY = str(KIOS / ".venv" / "bin" / "python")
-CPY = str(CP / ".venv" / "bin" / "python")
+KPY = os.environ.get("BTCAUSE_PYTHON", sys.executable)
+CPY = os.environ.get("BTCAUSE_PHYSICS_PYTHON", sys.executable)
```

`import sys` was added. `ho120/holib.py` uses the same `KPY` line.
`physics_gear/tlb_loop/run_loops.py` uses the same two environment variables
instead of `kios-main/.venv` and `coral_pipeline/.venv`, and gained `import os`.

## `heldout_paper/scripts/p9_run_arms.sh`

```diff
-CP="/home/.../coral_pipeline"
-PY="$CP/../kios-main/.venv/bin/python"
+CP="$(cd "$(dirname "$0")/../.." && pwd)"
+PY="${BTCAUSE_PYTHON:-python3}"
```

## `heldout_paper/scripts/p6_run.sh`

```diff
-.venv/bin/python heldout_paper/scripts/p6_rollout.py ...
+"${BTCAUSE_PHYSICS_PYTHON:-python3}" heldout_paper/scripts/p6_rollout.py ...
```

## Not a logic edit

`experiments/reproduce_all.py`, `btcause/diagnose.py`, and `Makefile` are new
wrappers. They call the copied scripts. `diagnose.py` runs the same
`rediagnose` flag arming and `repair_loop120.diagnose` for one scenario id.

`coral_pipeline/.git` is a new repository with one commit by
`BTCause release <release@localhost>`, so `make_results.py` can read a
commit id. It is not the upstream history. The two protocol hashes printed
in `RESULTS.md` are therefore this commit, not `0388504` and `86e50ad`.
The numeric cells match.

## URDF mesh filenames

Anonymisation replaced the checkout prefix inside 108 URDF files with the
token `release-root`. PyBullet then could not open the meshes. Each
`filename` attribute is now the path of that mesh relative to the URDF
directory (6,880 attributes). The mesh bytes are unchanged. Example from
`physics_gear/meshes/gear1-e353dddb1876.urdf`:

```diff
-<mesh filename="release-root/coral_pipeline/btrace_outputs/physics/p2/worktrees/D1-place-z-fix/pkg/physics_gear/meshes/gear1-e353dddb1876.obj"/>
+<mesh filename="gear1-e353dddb1876.obj"/>
-<mesh filename="release-root/.../gear1-e353dddb1876-hulls/hull_0.obj"/>
+<mesh filename="gear1-e353dddb1876-hulls/hull_0.obj"/>
```

The original files used an absolute path into
`btrace_outputs/physics/p2/worktrees/D1-place-z-fix/pkg/physics_gear/meshes/`.
The same mesh names are already stored beside the URDFs, so the relative
name loads the same file.

## Pose files added, not edited

`kios-main/experiments/dualarm/mios_memory_backups/bu1.json` and `bu3.json`
are the files named by `physics_gear/config/geometry.yaml`. They were
missing from the first copy. They are copied unchanged.
