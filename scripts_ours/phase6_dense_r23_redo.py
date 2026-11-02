#!/usr/bin/env python3
"""phase6:重算 r2/r3 的 dense 16v16 独立确认(修正 edit 号跨链碰撞)。

问题(phase6 §一 的 C12 → 主会话核验):`runs/analysis/dense_confirm_r23.json` 的行只有
`edit` 号而**没有 `run` 字段**,而 `runs/dense/plan_r23.json` 里 r2 与 r3 共用 1-12 的
编号(10 个编号各出现 2 次)→ r3 的 candidate 计数被错配到 r2 的 parent 上。
实测 19/77 行与磁盘不符,其中"确认的 true_break"全部来自这种错配。

本脚本不修改 `dense_confirm.py`(它产出的 r1 版本经复核 28/28 完全正确),
而是新写一份带 run 字段的正确重算,输出 runs/analysis/phase6/dense_confirm_r23_fixed.json。
判据与原版一致:16v16 Fisher 双侧 p<0.05 且 |Δ|≥0.2 且方向与 screening 标签一致;
另同时报告"不看方向一致性"的口径与 BH-FDR / Bonferroni 多重比较校正。
"""
from __future__ import annotations
import glob, json, os
from scipy.stats import fisher_exact

ST = "/remote-home/ziyesong/SkillTriage"


def fresh_counts(state):
    acc = {}
    for f in sorted(glob.glob(f"{ST}/runs/dense/rerun/{state}/k*/results.jsonl")):
        for line in open(f):
            r = json.loads(line)
            acc.setdefault(str(r["id"]), []).append(int(float(r["hard"])))
    return {t: (sum(v), len(v)) for t, v in acc.items()}


def run_of(state):
    """state 名 → 链名(r2_0008 → r2;cand_0008 → r1;init_r23 → r23-init)"""
    if state.startswith("r2_"): return "r2"
    if state.startswith("r3_"): return "r3"
    if state.startswith("cand_"): return "r1"
    return state


def main():
    os.makedirs(f"{ST}/runs/analysis/phase6", exist_ok=True)
    plan = json.load(open(f"{ST}/runs/dense/plan_r23.json"))
    cache, rows = {}, []
    for pv in plan["provenance"]:
        n, par, cand = pv["edit"], pv["parent"], pv["cand"]
        run = run_of(cand)
        labp = f"{ST}/runs/labels/{run}_edit_{n:04d}.json"
        if not os.path.exists(labp):
            print(f"  [skip] 无标签 {labp}"); continue
        lab = {str(t["id"]): t for t in json.load(open(labp))["tasks"]}
        for st in (par, cand):
            if st not in cache: cache[st] = fresh_counts(st)
        for tid in map(str, pv["tasks"]):
            if tid not in cache[par] or tid not in cache[cand] or tid not in lab: continue
            pb, kb = cache[par][tid]; pa, ka = cache[cand][tid]
            _, p = fisher_exact([[pb, kb - pb], [pa, ka - pa]])
            delta = pa / ka - pb / kb
            orig = lab[tid]["label"]
            dir_ok = (delta < 0) == (orig == "true_break")
            rows.append(dict(run=run, edit=n, parent_state=par, cand_state=cand, task=tid,
                             orig_label=orig,
                             screen=f"{lab[tid]['pass_before']}→{lab[tid]['pass_after']}",
                             fresh=f"{pb}/{kb}→{pa}/{ka}", fresh_delta=round(float(delta), 3),
                             fresh_p=round(float(p), 6),
                             confirmed_strict=bool(p < 0.05 and dir_ok and abs(delta) >= 0.2),
                             sig_any_direction=bool(p < 0.05 and abs(delta) >= 0.2)))
    m = len(rows)
    ps = sorted(r["fresh_p"] for r in rows)
    kmax = 0
    for i, p in enumerate(ps, 1):
        if p <= 0.05 * i / m: kmax = i
    bh_cut = ps[kmax - 1] if kmax else 0.0
    for r in rows:
        r["bh_survivor"] = bool(kmax and r["fresh_p"] <= bh_cut)
        r["bonferroni_survivor"] = bool(r["fresh_p"] <= 0.05 / m)
    cs = sum(r["confirmed_strict"] for r in rows)
    sa = sum(r["sig_any_direction"] for r in rows)
    brk = [r for r in rows if r["sig_any_direction"] and r["fresh_delta"] < 0]
    bh_brk = [r for r in rows if r["bh_survivor"] and r["fresh_delta"] < 0]
    out = dict(
        note="修正版:按 (run, edit) 唯一定位,消除 r2/r3 edit 号碰撞。判据同原版。",
        n_flagged=m, confirmed_strict=cs, sig_any_direction=sa,
        n_negative_significant=len(brk), n_bh_survivors=kmax,
        n_bh_negative=len(bh_brk),
        bonferroni_alpha=round(0.05 / m, 6),
        expected_false_positives_at_005=round(0.05 * m, 2),
        rows=rows)
    json.dump(out, open(f"{ST}/runs/analysis/phase6/dense_confirm_r23_fixed.json", "w"),
              ensure_ascii=False, indent=1)
    print(f"r2/r3 修正重算:n_flagged={m}")
    print(f"  严格确认(方向一致+p<0.05+|Δ|>=0.2): {cs}")
    print(f"  任意方向显著: {sa};其中**方向为负(真 regression)**: {len(brk)}")
    print(f"  BH-FDR 幸存 {kmax} 条,其中方向为负 {len(bh_brk)} 条;期望假阳 {0.05*m:.1f}")
    for r in rows:
        if r["sig_any_direction"]:
            print(f"    {r['run']}#{r['edit']} {r['task']:<11} {r['orig_label']:<10} "
                  f"screen {r['screen']:<12} fresh {r['fresh']:<13} Δ={r['fresh_delta']:+.3f} "
                  f"p={r['fresh_p']:.5f} {'BH✓' if r['bh_survivor'] else ''}")
    print("saved runs/analysis/phase6/dense_confirm_r23_fixed.json")


if __name__ == "__main__":
    main()
