#!/usr/bin/env python3
"""三场地 gate 准确率 × k 图(含 gate 噪声理论、gate+真值双噪声理论、参照缓存分、成本)。用 oprd_repro 的 matplotlib。"""
import json, matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
ST = "/remote-home/ziyesong/SkillTriage"; KS = [1, 2, 4, 8, 16, 32]
panels = [("ssb", "SSB (40 sel. tasks, 20 cands, effects 1–5pp)"), ("sq", "SearchQA (200 sel. tasks, cands from 9B+35B chains, effects <1pp median)"), ("lm", "LiveMath (17 sel. tasks, 36 cands, meta-dominated)")]
fig, axes = plt.subplots(1, 3, figsize=(17, 4.8))
for ax, (b, title) in zip(axes, panels):
    d = json.load(open(f"{ST}/runs/analysis/phase15_{b}_ksweep.json")); C = d["curve"]; cost = d["cost"]
    acc = [C[str(k)]["strict"]["balanced"] for k in KS]; cached = [C[str(k)]["cached"]["balanced"] for k in KS]; th = [C[str(k)]["theory_mean"] for k in KS]; th2 = [C[str(k)].get("theory2_mean") for k in KS]
    ax.plot(KS, acc, "o-", color="#1f77b4", lw=2.2, label="observed (strict >, fresh reference)")
    ax.plot(KS, cached, "x-", color="#d62728", lw=1.4, label="candidate at k, reference = cached k=1 score")
    ax.plot(KS, th, ":", color="gray", lw=2, label="theory: gate sampling noise only")
    if all(t is not None for t in th2): ax.plot(KS, th2, "--", color="black", lw=1.4, label="theory: gate + held-out-truth noise")
    ax.scatter([32], [d["point32"]["sign_agree"]], marker="*", s=170, color="#1f77b4", zorder=5, label="k=32 point estimate")
    ax.set_xscale("log", base=2); ax.set_xticks(KS); ax.set_xticklabels(KS); ax.set_ylim(0.45, 1.0); ax.set_xlabel("k (samples per task per side)"); ax.grid(alpha=0.3); ax.axhline(0.9, color="k", lw=0.5, ls="--")
    ax2 = ax.twinx(); share = [cost[str(k)]["share_of_step"] for k in KS]; ax2.bar(KS, share, width=[0.5 * k for k in KS], alpha=0.15, color="green"); ax2.set_yscale("log"); ax2.axhline(1.0, color="green", lw=0.6, ls="--")
    for k, s in zip(KS, share): ax2.text(k, s * 1.12, f"{s:.2g}×", ha="center", fontsize=7, color="green")
    ax.set_title(f"{title}\n n_cands={d['n_cands']}", fontsize=9)
    if b == "ssb": ax.set_ylabel("balanced decision accuracy")
    if b == "lm": ax2.set_ylabel("gate cost (× one step's tokens)", color="green")
    if b == "sq": ax.legend(fontsize=7, loc="lower right")
fig.suptitle("Phase 15: gate decision accuracy vs k on three benchmarks (bars: gate tokens relative to one full optimization step)", fontsize=11)
fig.tight_layout(); fig.savefig(f"{ST}/runs/analysis/phase15_ksweep_curve3.png", dpi=150); print("saved runs/analysis/phase15_ksweep_curve3.png")
