#!/usr/bin/env python3
"""生成 SkillTriage/phase1_log.md:所有进化 run 的 per-step 状态表("跑一点看一下"的记录中枢)。

每步:gate 判决、train/selection 分、skill 长度、held-out k=8(若重跑已完成)、
true fix/break(若已打标)。跑崩定位就看这张表。随数据到达可反复重跑本脚本。
"""
from __future__ import annotations
import datetime, glob, json, os

ST = "/remote-home/ziyesong/SkillTriage"


def heldout_mean(tag: str):
    """runs/rerun/<tag>/k*/eval_summary.json 的 hard 均值与范围。"""
    fs = sorted(glob.glob(f"{ST}/runs/rerun/{tag}/k*/eval_summary.json"))
    if not fs:
        return None
    vs = [json.load(open(f))["hard"] for f in fs]
    return dict(n=len(vs), mean=round(sum(vs) / len(vs), 4),
                lo=min(vs), hi=max(vs))


def labels_for(run: str, step: int):
    p = (f"{ST}/runs/labels/edit_{step:04d}.json" if run == "r1"
         else f"{ST}/runs/labels/{run}_edit_{step:04d}.json")
    if not os.path.exists(p):
        return None
    s = json.load(open(p))["summary"]
    return dict(tf=s["true_fix"], tb=s["true_break"], k2r=s["ahe_k2_flips"]["regression"])


def run_table(run: str) -> list[str]:
    root = f"{ST}/runs/evolve_{run}"
    steps = sorted(glob.glob(f"{root}/steps/step_*/step_record.json"))
    if not steps:
        return [f"## run {run}\n\n(尚无完成的 step)\n"]
    out = [f"## run {run}\n",
           "| step | action | train | sel cand→cur/best | skill_len | held-out k=8 (mean [lo,hi]) | tf/tb | AHE-k2 reg |",
           "|---|---|---|---|---|---|---|---|"]
    accepted_chain = []
    for f in steps:
        r = json.load(open(f))
        n = r["step"]
        tag = f"cand_{n:04d}" if run == "r1" else f"{run}_{n:04d}"
        ho = heldout_mean(tag)
        lab = labels_for(run, n)
        act = r["action"].replace("accept_new_best", "ACCEPT").replace("force_accept", "FORCE")
        ho_s = f"{ho['mean']:.3f} [{ho['lo']:.2f},{ho['hi']:.2f}] (k={ho['n']})" if ho else "…"
        lab_s = f"{lab['tf']}/{lab['tb']}" if lab else "…"
        k2_s = str(lab["k2r"]) if lab else "…"
        out.append(f"| {n} | {act} | {r['rollout_hard']:.3f} "
                   f"| {r['candidate_gate_score']:.3f}→{r['current_score']:.3f}/{r['best_score']:.3f} "
                   f"| {r['candidate_skill_len']} | {ho_s} | {lab_s} | {k2_s} |")
        if r["action"].startswith("accept"):
            accepted_chain.append((n, ho["mean"] if ho else None, r["candidate_skill_len"]))
    # 跑崩指示器:接受链的 held-out 轨迹 + skill 长度轨迹
    chain = " → ".join(
        f"step{n}({m:.3f},{l}ch)" if m is not None else f"step{n}(…,{l}ch)"
        for n, m, l in accepted_chain) or "(无 accept)"
    out.append(f"\n接受链(held-out mean,skill 长度): init → {chain}")
    out.append("")
    return out


def main() -> None:
    lines = [
        "# Phase 1 运行日志(自动生成,勿手改)",
        f"\n> 更新于 {datetime.datetime.now().strftime('%Y-%m-%d %H:%M')};"
        "生成器 scripts_ours/status_report.py。用途:定位 skill 从哪一步开始跑崩"
        "(看接受链 held-out 是否掉头、skill 长度是否失控、tf/tb 分布)。\n",
        f"init 基线:held-out k=8 mean 0.273 [0.232,0.304](runs/rerun/init)\n",
    ]
    for run in ("r1", "r2", "r3", "ssb"):
        if os.path.isdir(f"{ST}/runs/evolve_{run}"):
            lines += run_table(run)
    # dense 确认状态
    dn = len(glob.glob(f"{ST}/runs/dense/rerun/*/k16/eval_summary.json"))
    dt = len(glob.glob(f"{ST}/runs/dense/minisplit_*"))
    lines.append(f"\ndense 定向加密:{dn}/{dt} 个 state 完成 16x")
    open(f"{ST}/phase1_log.md", "w").write("\n".join(lines) + "\n")
    print(f"phase1_log.md updated ({sum(1 for l in lines if l.startswith('| '))} step rows)")


if __name__ == "__main__":
    main()
