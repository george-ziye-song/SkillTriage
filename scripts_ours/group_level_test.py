#!/usr/bin/env python3
"""集体层面的 editor 预测检验(comment.md 提出的 group-level ladder)在既有数据上的回测。

对每个 edit:被 editor 点名"会坏"的任务组 P vs 未点名组 C,比较两组的平均 Δpass rate。
editor 有预测能力 ⟺ contrast = meanΔ(P) − meanΔ(C) 显著为负。
统计:逐 edit permutation test(组标签在该 edit 的任务内随机重排,10000 次);
pooled:各 edit contrast 的均值,permutation 在 edit 内独立重排后重算 pooled 统计量。
两个口径:full = 全部 125 题;candrop = 仅 parent 侧 rate ≥ 2/8 的题(排除"不可能掉"的稀释,
5.0.3 实测 24.7% 点名落在 rate=0 上)。fix 侧对称(expected_fixes,限 parent rate ≤ 6/8,方向为正)。
"""
from __future__ import annotations
import glob, json, os, random

ST = "/remote-home/ziyesong/SkillTriage"
random.seed(42)
N_PERM = 10000


def frac(s):  # "3/8" -> 3/8
    a, b = s.split("/"); return int(a) / int(b)


def load_edit(run, n):
    s = f"{n:04d}"
    lab_p = f"{ST}/runs/labels/edit_{s}.json" if run == "r1" else f"{ST}/runs/labels/{run}_edit_{s}.json"
    man_p = (f"{ST}/runs/manifests/step_{s}_L0.json" if run == "r1"
             else f"{ST}/runs/manifests/{run}_step_{s}_L0.json")
    if not (os.path.exists(lab_p) and os.path.exists(man_p)):
        return None
    lab = json.load(open(lab_p))["tasks"]
    man = json.load(open(man_p))["predicted_impact"]
    tasks = [dict(id=t["id"], base=frac(t["pass_before"]), delta=t["delta"]) for t in lab]
    return tasks, set(man["at_risk_regressions"]), set(man["expected_fixes"])


def contrast(tasks, group):
    P = [t["delta"] for t in tasks if t["id"] in group]
    C = [t["delta"] for t in tasks if t["id"] not in group]
    if not P or not C:
        return None, 0, 0
    return sum(P) / len(P) - sum(C) / len(C), len(P), len(C)


def perm_p(tasks, group, obs, direction):
    """direction=-1: 备择为 contrast<obs 更极端(破坏);+1: 修复。单侧。"""
    deltas = [t["delta"] for t in tasks]
    nP = sum(1 for t in tasks if t["id"] in group)
    hits = 0
    for _ in range(N_PERM):
        random.shuffle(deltas)
        cp = sum(deltas[:nP]) / nP - sum(deltas[nP:]) / (len(deltas) - nP)
        if direction < 0 and cp <= obs: hits += 1
        if direction > 0 and cp >= obs: hits += 1
    return (hits + 1) / (N_PERM + 1)


def analyze(side, restrict):
    """side: 'break'|'fix'; restrict: None|('ge',2/8)|('le',6/8)"""
    rows, per_edit_contrasts = [], []
    for run in ("r1", "r2", "r3"):
        for f in sorted(glob.glob(f"{ST}/runs/evolve_{run}/steps/step_*/step_record.json")):
            n = json.load(open(f))["step"]
            le = load_edit(run, n)
            if le is None: continue
            tasks, pb, pf = le
            group = pb if side == "break" else pf
            if restrict:
                op, thr = restrict
                tasks = [t for t in tasks if (t["base"] >= thr if op == "ge" else t["base"] <= thr)]
            c, nP, nC = contrast(tasks, group)
            if c is None: continue
            direction = -1 if side == "break" else 1
            p = perm_p(tasks, group, c, direction)
            rows.append(dict(run=run, step=n, contrast=round(c, 4), nP=nP, nC=nC, p_perm=round(p, 4)))
            per_edit_contrasts.append(c)
    mean_c = sum(per_edit_contrasts) / len(per_edit_contrasts)
    n_sig = sum(1 for r in rows if r["p_perm"] < 0.05)
    # pooled permutation:每 edit 内重排,重算均值 contrast
    pooled_hits = 0
    edit_data = []
    for run in ("r1", "r2", "r3"):
        for f in sorted(glob.glob(f"{ST}/runs/evolve_{run}/steps/step_*/step_record.json")):
            n = json.load(open(f))["step"]
            le = load_edit(run, n)
            if le is None: continue
            tasks, pb, pf = le
            group = pb if side == "break" else pf
            if restrict:
                op, thr = restrict
                tasks = [t for t in tasks if (t["base"] >= thr if op == "ge" else t["base"] <= thr)]
            deltas = [t["delta"] for t in tasks]
            nP = sum(1 for t in tasks if t["id"] in group)
            if 0 < nP < len(tasks):
                edit_data.append((deltas, nP))
    for _ in range(N_PERM):
        cs = []
        for deltas, nP in edit_data:
            random.shuffle(deltas)
            cs.append(sum(deltas[:nP]) / nP - sum(deltas[nP:]) / (len(deltas) - nP))
        mc = sum(cs) / len(cs)
        if side == "break" and mc <= mean_c: pooled_hits += 1
        if side == "fix" and mc >= mean_c: pooled_hits += 1
    pooled_p = (pooled_hits + 1) / (N_PERM + 1)
    return dict(side=side, restrict=str(restrict), n_edits=len(rows),
                mean_contrast=round(mean_c, 4), pooled_p_perm=round(pooled_p, 5),
                n_edits_sig=n_sig, edits=rows)


out = {
    "break_full": analyze("break", None),
    "break_candrop": analyze("break", ("ge", 2 / 8)),
    "fix_full": analyze("fix", None),
    "fix_canrise": analyze("fix", ("le", 6 / 8)),
}
os.makedirs(f"{ST}/runs/analysis/addendum", exist_ok=True)
json.dump(out, open(f"{ST}/runs/analysis/addendum/group_level_ladder_retro.json", "w"), indent=1)
for k, v in out.items():
    print(f"{k}: n_edits={v['n_edits']} mean_contrast={v['mean_contrast']:+.4f} "
          f"pooled_p={v['pooled_p_perm']} sig_edits={v['n_edits_sig']}/{v['n_edits']}")
