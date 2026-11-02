#!/usr/bin/env python3
"""verification §八 5 去衰减:LiveMath 候选在 selection 集(17 题)上 k=8 重测 vs 原始 k=1 判决分,各自与 held-out Δ(125 题 k=8)的相关。
sel_k8 Δ = mean(候选 k8) − mean(parent k8);sel_k1 Δ = step_record.selection_hard − 判决时的 current_score;held-out Δ = 候选 − parent。"""
import glob, json, sys, os, collections
import numpy as np
sys.path.insert(0, "/remote-home/ziyesong/SkillTriage/scripts_ours"); import phase9_layers as P, phase11_granularity as G
ST = P.ST
def sel_k8(tag):
    per = collections.defaultdict(list)
    for f in glob.glob(f"{ST}/runs/rerun_sel/{tag}/k*/results.jsonl"):
        for l in open(f): r = json.loads(l); per[str(r["id"])].append(float(r["hard"]))
    return ({t: np.mean(v) for t, v in per.items()}, len(glob.glob(f"{ST}/runs/rerun_sel/{tag}/k*/results.jsonl")))
lm_tasks = sorted(str(json.loads(l)["id"]) for l in open(f"{ST}/runs/rerun/init/k1/results.jsonl"))
rows = []
for run in ("r1", "r2", "r3"):
    recs = {r["step"]: r for r in (json.load(open(f)) for f in sorted(glob.glob(f"{ST}/runs/evolve_{run}/steps/step_*/step_record.json")))}
    base = [json.loads(l) for l in open(f"{ST}/runs/evolve_{run}/selection_eval_baseline/results.jsonl")]; prev_cur = np.mean([float(r["hard"]) for r in base]); parent_seltag = "sel_init"
    for n in range(1, 13):
        r = recs[n]; ctag = f"cand_{n:04d}" if run == "r1" else f"{run}_{n:04d}"; ptag = P.ptag("lm", run, n)
        c8, kc = sel_k8(f"sel_{run}_cand_{n:04d}"); p8, kp = sel_k8(parent_seltag)
        vc, vp = G.pass_vec(ctag, lm_tasks), G.pass_vec(ptag, lm_tasks)
        if kc == 8 and kp == 8 and vc is not None and vp is not None:
            com = [t for t in c8 if t in p8]
            rows.append(dict(run=run, step=n, sel_k1=100 * (r["selection_hard"] - prev_cur), sel_k8=100 * np.mean([c8[t] - p8[t] for t in com]), heldout=100 * float(vc.mean() - vp.mean()), accepted=r["action"].startswith("accept")))
        if r["action"].startswith("accept"): parent_seltag = f"sel_{run}_cand_{n:04d}"
        prev_cur = r["current_score"]
print(f"可算的候选 {len(rows)} 个(需要候选与 parent 的 selection k=8 都齐)")
if len(rows) >= 5:
    k1 = np.array([r["sel_k1"] for r in rows]); k8 = np.array([r["sel_k8"] for r in rows]); ho = np.array([r["heldout"] for r in rows])
    rho1 = P.spearman(list(k1), list(ho)); rho8 = P.spearman(list(k8), list(ho)); p1 = P.perm_p(list(k1), list(ho), rho1); p8 = P.perm_p(list(k8), list(ho), rho8)
    sign1 = np.mean(np.sign(k1) == np.sign(ho)); sign8 = np.mean(np.sign(k8) == np.sign(ho))
    print(f"selection Δ@k1 vs held-out Δ:ρ={rho1:+.3f}(p={p1:.4f}),符号一致率 {sign1:.3f}\nselection Δ@k8 vs held-out Δ:ρ={rho8:+.3f}(p={p8:.4f}),符号一致率 {sign8:.3f}")
    print(f"|sel Δ| 中位:k1 {np.median(np.abs(k1)):.2f}pp,k8 {np.median(np.abs(k8)):.2f}pp;|held-out Δ| 中位 {np.median(np.abs(ho)):.2f}pp")
    # Phase 6 §3.1 的口径:parent 组内(去掉链状态本身的差异)
    groups = [f"{r['run']}:{P.ptag('lm', r['run'], r['step'])}" for r in rows]
    w1 = P.within(groups, list(k1), list(ho)); w8 = P.within(groups, list(k8), list(ho))
    print(f"parent 组内:k1 ρ={w1['rho']:+.3f}(p={w1['p']}) | k8 ρ={w8['rho']:+.3f}(p={w8['p']});组数 {len(set(groups))}")
    extra = dict(within_k1=w1, within_k8=w8)
    print("读法:ρ 升到 ~0.9 → 采样噪声 (a) 主导,加预算有用;停在 ~0.3 → 17 道题本身与 held-out 错配 (b),加预算白花")
    json.dump(dict(n=len(rows), **extra, rho_k1=round(rho1, 4), p_k1=round(p1, 4), rho_k8=round(rho8, 4), p_k8=round(p8, 4), sign_k1=round(float(sign1), 3), sign_k8=round(float(sign8), 3), rows=rows), open(f"{ST}/runs/analysis/phase14/deatten.json", "w"), ensure_ascii=False, indent=1, default=float)
    print("saved runs/analysis/phase14/deatten.json")
