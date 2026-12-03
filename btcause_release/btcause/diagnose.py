#!/usr/bin/env python3
"""Diagnose one HO-120 scenario with the 18-flag stack.

    python -m btcause.diagnose HO-DP10
    python -m btcause.diagnose HO-DP10 --out out/diagnosis

This calls the same functions as ``btrace_outputs/final/rediagnose.py`` for a
single scenario id. It does not call a model. ``--live`` is accepted and
ignored: diagnosis does not use an API key.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CP = ROOT / "coral_pipeline"


def main(argv: list[str] | None = None) -> int:
    args = [a for a in (sys.argv[1:] if argv is None else argv) if a != "--live"]
    if not args:
        raise SystemExit("usage: python -m btcause.diagnose <scenario_id> [--out DIR]")
    sid = args[0]
    out_root = Path(args[args.index("--out") + 1]) if "--out" in args else ROOT / "out" / "diagnosis"
    if not out_root.is_absolute():
        out_root = (Path.cwd() / out_root).resolve()

    os.environ.pop("OPENAI_API_KEY", None)
    for key in list(os.environ):
        if key.startswith("BTRACE_"):
            os.environ.pop(key, None)
    os.environ["PYTHONHASHSEED"] = "0"
    sys.path.insert(0, str(CP / "heldout_paper" / "scripts"))
    sys.path.insert(0, str(CP))
    import hp_lib as H  # noqa: E402
    import p3_rediag as P  # noqa: E402

    corpus = H.HO_SCEN.parent  # btrace_outputs/heldout120
    if not (corpus / "scenarios" / sid).is_dir():
        raise SystemExit(f"no scenario {sid} under {corpus / 'scenarios'}")
    L = P.point_cl120_at(corpus)
    sys.path.insert(0, str(H.BO / "deterministic_only_120"))
    import dlib as D  # noqa: E402
    D.EXPECT_CORPUS = L.EXPECT_CORPUS
    D.bootstrap()
    sys.path.insert(0, str(H.BO / "final"))
    import rediagnose as RD  # noqa: E402
    from dlib import L as LL  # noqa: E402
    sys.path.insert(0, str(D.LOOP_RUN))
    import repair_loop120 as RL  # noqa: E402

    # Same flag arming as rediagnose.main, then one scenario.
    for k in RD.TASK2_FLAGS:
        os.environ.pop(k, None)
    for k in list(RD.BASE_STACK):
        os.environ.pop(k, None)
    os.environ.update(RD.BASE_STACK)
    os.environ.setdefault("PYTHONHASHSEED", "0")

    dest = out_root
    dest.mkdir(parents=True, exist_ok=True)
    D.OUT = dest
    payload = LL.scenario_payload(sid)
    tree, world = LL.faulted_tree(sid), payload["initial_world_state"]
    trace = LL.simulate(sid, tree, world)
    one = dest / "scen" / sid
    one.mkdir(parents=True, exist_ok=True)
    d = RL.diagnose(sid, tree, world, trace, one, canonical=False)
    print(f"{sid} {d.get('diagnosis_id')} -> {one}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
