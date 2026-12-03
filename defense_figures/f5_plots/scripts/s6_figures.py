#!/usr/bin/env python3
"""HO-120 S6 figures (PNG + PDF) from MASTER_RESULTS.csv and the development references.

Colours: the dataviz reference palette, categorical slots in fixed order (blue,
orange, aqua, yellow), validated adjacent-pair CVD-safe on the light surface; every
figure's numbers are also in HO120_ALL_TABLES.md (the table view).
  F1 diagnosis accuracy by family, held-out vs development (Wilson 95%)
  F2 confusion: injected family x strict bucket, held-out and development
  F3 closed-loop success by mode x policy (Wilson 95%)
  F4 rounds to success, per mode, policies A and B
  F5 diagnosis correct x repair success (round 1), per mode x policy
  F6 generalisation forest plot: held-out minus development per family (Newcombe 95%)
  F7 precedence-rule firing, held-out vs development
"""
from __future__ import annotations

import csv
import os
import sys
from collections import Counter
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ho120 import holib as H  # noqa: E402
from ho120 import s6_data as D  # noqa: E402
from ho120 import stats as S  # noqa: E402
from ho120.rules import ALL_RULES  # noqa: E402

AN = H.OUT / ("_s6_scratch" if os.environ.get("HO120_S6_SCRATCH") else "analysis")
FIG = AN / "figures"
SLOT = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100"]
SURF, INK, INK2, MUTED, GRID, AXIS = "#fcfcfb", "#0b0b0b", "#52514e", "#898781", "#e1e0d9", "#c3c2b7"
SEQ = ["#fcfcfb", "#cde2fb", "#9ec5f4", "#6da7ec", "#3987e5", "#256abf", "#184f95", "#0d366b"]
FAM_SHORT = {"STRUCTURAL": "STRUCT", "DEPENDENCY": "DEPEND", "SEMANTIC": "SEMANT", "RUNTIME": "RUNTIME",
             "INITIAL_STATE": "INIT_STATE", "DECORATOR_MEMORY": "DECO_MEM", "pooled": "pooled"}

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": AXIS,
                     "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
                     "axes.facecolor": SURF, "figure.facecolor": SURF, "axes.titlesize": 10,
                     "axes.titlecolor": INK, "legend.frameon": False})


def style(ax, grid_axis="y"):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_linewidth(0.8)
    ax.grid(axis=grid_axis, color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)


def save(fig, name):
    FIG.mkdir(parents=True, exist_ok=True)
    for ext in ("png", "pdf"):
        fig.savefig(H.guard(FIG / f"{name}.{ext}"), dpi=200, bbox_inches="tight")
    plt.close(fig)


def bars_ci(ax, groups, series, colors, labels):
    """series: list of [(k, n)] per group; vertical grouped bars with Wilson whiskers."""
    w = 0.8 / len(series)
    for j, (ser, col, lab) in enumerate(zip(series, colors, labels)):
        xs = [i - 0.4 + w * (j + 0.5) for i in range(len(groups))]
        ys = [k / n if n else 0 for k, n in ser]
        ci = [S.wilson(k, n) for k, n in ser]
        lo = [y - (c[0] or 0) for y, c in zip(ys, ci)]
        hi = [(c[1] or 0) - y for y, c in zip(ys, ci)]
        ax.bar(xs, ys, w * 0.86, color=col, label=lab, zorder=2, linewidth=0)
        ax.errorbar(xs, ys, yerr=[lo, hi], fmt="none", ecolor=INK2, elinewidth=0.8, capsize=2, zorder=3)
    ax.set_xticks(range(len(groups)))
    ax.set_ylim(0, 1.05)
    ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))


def main() -> int:
    H.freeze_check()
    with open(AN / "MASTER_RESULTS.csv", encoding="utf-8") as fh:
        M = list(csv.DictReader(fh))
    dev = D.load_dev()
    dm = dev["meta"]
    fams = H.FAMILIES
    T = lambda v: v == "True"  # noqa: E731
    O = [r for r in M if r["part"] == "open"]
    Lp = [r for r in M if r["part"] == "loop"]
    det1 = {r["scenario_id"]: r for r in O if r["arm_mode"] == "det"}

    # F1
    groups = fams + ["pooled"]
    ho = [(sum(T(r["diag_correct"]) for r in det1.values() if g == "pooled" or r["family"] == g),
           sum(1 for r in det1.values() if g == "pooled" or r["family"] == g)) for g in groups]
    dv = [(sum(dev["diag"][s]["correct"] for s in dev["sids"] if g == "pooled" or dm[s]["family"] == g),
           sum(1 for s in dev["sids"] if g == "pooled" or dm[s]["family"] == g)) for g in groups]
    fig, ax = plt.subplots(figsize=(7.2, 3.0))
    bars_ci(ax, groups, [ho, dv], SLOT[:2], ["held-out (HO-120)", "development (closed_loop_120)"])
    ax.set_xticklabels([FAM_SHORT[g] for g in groups])
    ax.set_ylabel("strict CORRECT")
    ax.set_title("Diagnosis accuracy by family")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=2)
    style(ax)
    save(fig, "F1_diagnosis_accuracy_by_family")

    # F2
    bk = ["CORRECT", "WRONG", "UNKNOWN", "MULTIPLE"]
    fig, axes = plt.subplots(1, 2, figsize=(7.6, 3.0), sharey=True)
    for ax, (title, cnt) in zip(axes, (
            ("held-out", lambda f, b: sum(1 for r in det1.values() if r["family"] == f and r["diag_strict"] == b)),
            ("development", lambda f, b: sum(1 for s in dev["sids"] if dm[s]["family"] == f
                                             and dev["diag"][s]["strict"] == b)))):
        mat = [[cnt(f, b) for b in bk] for f in fams]
        cmap = matplotlib.colors.ListedColormap(SEQ)
        ax.imshow(mat, cmap=cmap, vmin=0, vmax=20, aspect="auto")
        for i in range(len(fams)):
            for j in range(len(bk)):
                v = mat[i][j]
                ax.text(j, i, str(v), ha="center", va="center", fontsize=8,
                        color="#ffffff" if v >= 10 else INK)
        ax.set_xticks(range(len(bk)))
        ax.set_xticklabels(bk, fontsize=8)
        ax.set_yticks(range(len(fams)))
        ax.set_yticklabels([FAM_SHORT[f] for f in fams])
        ax.set_title(f"{title} (n per row = 20)")
        for s in ax.spines.values():
            s.set_visible(False)
    fig.suptitle("Injected family × strict diagnosis bucket", color=INK, fontsize=10)
    save(fig, "F2_confusion_family_x_bucket")

    # F3
    modes = ["det", "llm", "hybrid"]
    ser = [[(sum(T(r["sim_success"]) for r in Lp if r["arm_mode"] == m and r["policy"] == p),
             sum(1 for r in Lp if r["arm_mode"] == m and r["policy"] == p)) for m in modes] for p in "AB"]
    fig, ax = plt.subplots(figsize=(5.2, 3.0))
    bars_ci(ax, modes, ser, SLOT[:2], ["policy A (same tree)", "policy B (updated tree)"])
    ax.set_xticklabels(["deterministic\n(1 run)", "LLM\n(3 repeats)", "hybrid\n(3 repeats)"])
    ax.set_ylabel("loops ending in success")
    ax.set_title("Closed-loop success by mode and policy (≤ 5 rounds)")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=2)
    style(ax)
    save(fig, "F3_closed_loop_success")

    # F4
    fig, axes = plt.subplots(1, 3, figsize=(7.6, 2.6), sharey=True)
    for ax, m in zip(axes, modes):
        for j, p in enumerate("AB"):
            c = Counter(int(r["first_success_round"]) for r in Lp if r["arm_mode"] == m and r["policy"] == p
                        and T(r["sim_success"]))
            xs = [k - 0.2 + 0.4 * j for k in range(1, 6)]
            ax.bar(xs, [c.get(k, 0) for k in range(1, 6)], 0.36, color=SLOT[j], label=f"policy {p}",
                   linewidth=0, zorder=2)
        ax.set_xticks(range(1, 6))
        ax.set_title({"det": "deterministic", "llm": "LLM", "hybrid": "hybrid"}[m])
        ax.set_xlabel("round of first success")
        style(ax)
    axes[0].set_ylabel("successful loops")
    axes[0].legend(loc="upper right")
    fig.suptitle("Rounds to success", color=INK, fontsize=10)
    save(fig, "F4_rounds_to_success")

    # F5
    cats = [("correct, success", True, True), ("correct, failure", True, False),
            ("incorrect, success", False, True), ("incorrect, failure", False, False)]
    keys = [(m, p) for m in modes for p in "AB"]
    fig, ax = plt.subplots(figsize=(6.8, 3.0))
    left = [0.0] * len(keys)
    for (lab, dc, ok), col in zip(cats, SLOT):
        vals = []
        for m, p in keys:
            rr = [r for r in Lp if r["arm_mode"] == m and r["policy"] == p]
            vals.append(sum(1 for r in rr if T(r["round1_diag_correct"]) == dc and T(r["sim_success"]) == ok)
                        / max(1, len(rr)))
        ax.barh(range(len(keys)), vals, left=left, color=col, label=lab, height=0.62,
                edgecolor=SURF, linewidth=1.5, zorder=2)
        left = [a + b for a, b in zip(left, vals)]
    ax.set_yticks(range(len(keys)))
    ax.set_yticklabels([f"{m} {p}" for m, p in keys])
    ax.invert_yaxis()
    ax.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    ax.set_xlim(0, 1)
    ax.set_title("Round-1 diagnosis correct × loop success (share of loops)")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=4, fontsize=8)
    style(ax, "x")
    save(fig, "F5_rootcause_vs_repair")

    # F6
    def diff_rows(kfun_ho, kfun_dev):
        out = []
        for g in fams + ["pooled"]:
            (a, b), (c, d) = kfun_ho(g), kfun_dev(g)
            out.append((g, *S.newcombe(a, b, c, d)))
        return out
    def fsel(g, fam):
        return g == "pooled" or fam == g
    metrics = [("diagnosis accuracy",
                lambda g: (sum(T(r["diag_correct"]) for r in det1.values() if fsel(g, r["family"])),
                           sum(1 for r in det1.values() if fsel(g, r["family"]))),
                lambda g: (sum(dev["diag"][s]["correct"] for s in dev["sids"] if fsel(g, dm[s]["family"])),
                           sum(1 for s in dev["sids"] if fsel(g, dm[s]["family"]))))]
    for arm in D.ARMS:
        metrics.append((f"open loop deployed, {arm}",
                        lambda g, arm=arm: (sum(T(r["deployed"]) for r in O if r["arm_mode"] == arm
                                                and fsel(g, r["family"])),
                                            sum(1 for r in O if r["arm_mode"] == arm and fsel(g, r["family"]))),
                        lambda g, arm=arm: (sum(D.dev_open(dev, arm, s)["deployed"] for s in dev["sids"]
                                                if fsel(g, dm[s]["family"])),
                                            sum(1 for s in dev["sids"] if fsel(g, dm[s]["family"])))))
    for p, dk in (("A", "LA"), ("B", "LB")):
        metrics.append((f"hybrid {p} VALIDATED vs {dk}",
                        lambda g, p=p: (sum(r["study_outcome"] == "VALIDATED" for r in Lp if r["arm_mode"] == "hybrid"
                                            and r["policy"] == p and fsel(g, r["family"])),
                                        sum(1 for r in Lp if r["arm_mode"] == "hybrid" and r["policy"] == p
                                            and fsel(g, r["family"]))),
                        lambda g, dk=dk: (sum(dev[dk][s]["succeeded"] for s in dev["sids"] if fsel(g, dm[s]["family"])),
                                          sum(1 for s in dev["sids"] if fsel(g, dm[s]["family"])))))
    fig, axes = plt.subplots(2, 3, figsize=(8.4, 5.0), sharex=True, sharey=True)
    for ax, (name, kh, kd) in zip(axes.flat, metrics):
        rows = diff_rows(kh, kd)
        for i, (g, d, lo, hi) in enumerate(rows):
            if d is None:
                continue
            ax.plot([lo, hi], [i, i], color=SLOT[0], linewidth=1.6, zorder=2)
            ax.plot([d], [i], marker="o" if g != "pooled" else "D", markersize=6 if g != "pooled" else 7,
                    color=SLOT[0] if g != "pooled" else INK, markeredgecolor=SURF, markeredgewidth=1.5, zorder=3)
        ax.axvline(0, color=AXIS, linewidth=0.9, zorder=1)
        ax.set_yticks(range(len(rows)))
        ax.set_yticklabels([FAM_SHORT[r[0]] for r in rows], fontsize=8)
        ax.set_title(name, fontsize=9)
        ax.set_xlim(-0.65, 0.65)
        ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{100 * v:+.0f}"))
        style(ax, "x")
    axes[0][0].invert_yaxis()
    for ax in axes[1]:
        ax.set_xlabel("held-out − development (pp)")
    fig.suptitle("Generalisation: difference per family with Newcombe 95% interval (◆ pooled)", color=INK,
                 fontsize=10)
    save(fig, "F6_generalisation_forest")

    # F7
    ho_diag = {s: D.rj(H.OUT / "open_loop" / s / "diagnosis.json") for s in det1}
    hf = Counter(x for d in ho_diag.values() for x in set(d["rule_trace"]["fired_rules"]))
    df = Counter(x for s in dev["sids"] for x in set(dev["diag"][s]["rule_trace"]["fired_rules"]))
    rules = [r for r in ALL_RULES if hf.get(r) or df.get(r)]
    fig, ax = plt.subplots(figsize=(6.6, 0.32 * len(rules) + 1.2))
    ys = range(len(rules))
    ax.barh([y - 0.19 for y in ys], [hf.get(r, 0) for r in rules], 0.36, color=SLOT[0], label="held-out", zorder=2)
    ax.barh([y + 0.19 for y in ys], [df.get(r, 0) for r in rules], 0.36, color=SLOT[1], label="development", zorder=2)
    ax.set_yticks(list(ys))
    ax.set_yticklabels(rules, fontsize=8)
    ax.invert_yaxis()
    ax.set_xlabel("scenarios in which the rule fires (of 120)")
    ax.set_title("Precedence-rule firing")
    ax.legend(loc="lower right")
    style(ax, "x")
    save(fig, "F7_rule_firing")
    print("figures", len(list(FIG.glob("*.png"))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
