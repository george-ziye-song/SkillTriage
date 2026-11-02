#!/usr/bin/env python3
"""phase17 §二 V1/V3/V5 线上核对(SearchQA 三条段式链;真值 = test 400 × k=8,runs/ksweep/sqho/<p17s tag>)。
V1:每次段末判决(keep/rollback)对 sign(C3 − S0 真值)的平衡准确率 / TPR / TNR,并报双噪声理论上限(gate 侧 val 200×k3 的 SE 与真值 SE 都算进去)。
V3:|C3 − S0| 中位 ÷ |C1 − S0| 中位(真值)。V5:回滚段里归因选中的目标是不是 {S0,C1,C2} 里真值最好的。"""
import json, glob, os, collections, numpy as np
from math import erf, sqrt
ST = "/remote-home/ziyesong/SkillTriage"
L = json.load(open(f"{ST}/runs/analysis/phase17_truth_states.json"))
role_tag = {}   # (chain, step, role_prefix) → tag
for s in L:
    for ch, st, role in s["roles"]: role_tag[(ch, st, role.split("(")[0])] = s["tag"]
def truth(tag):
    per = collections.defaultdict(list)
    for f in glob.glob(f"{ST}/runs/ksweep/sqho/{tag}/k*/results.jsonl"):
        for l in open(f): r = json.loads(l); per[str(r["id"])].append(1.0 if str(r.get("hard", "0")).strip() in ("1", "1.0", "True") else 0.0)
    return {t: np.mean(v) for t, v in per.items()} if len(per) >= 380 and all(len(v) >= 8 for v in per.values()) else None
def paired(a, b):
    com = [t for t in a if t in b]; d = np.array([b[t] - a[t] for t in com]); return 100 * d.mean(), 100 * d.std(ddof=1) / sqrt(len(d)), len(com)
Phi = lambda z: 0.5 * (1 + erf(z / sqrt(2)))
rows = []
for ch in ("SQbseg43", "SQbseg44", "SQbseg45"):
    for f in sorted(glob.glob(f"{ST}/runs/x14/evolve_{ch}/steps/step_*/segment_eval/decision.json")):
        st = int(f.split("step_")[1].split("/")[0]); d = json.load(open(f)); rec = json.load(open(f"{ST}/runs/x14/evolve_{ch}/steps/step_{st:04d}/step_record.json"))
        s0 = role_tag.get((ch, st - 2, "S0")); c3 = role_tag.get((ch, st, "C3")); c1 = role_tag.get((ch, st - 2, "C1")); c2 = role_tag.get((ch, st - 1, "C2"))
        T0, T3 = (truth(s0) if s0 else None), (truth(c3) if c3 else None)
        if T0 is None or T3 is None: rows.append(dict(chain=ch, step=st, missing=True)); continue
        dt, se_t, n = paired(T0, T3)
        # gate 侧:段末 cand k3 vs 起点新鲜 k3(各 200 题 × 3),逐题配对 SE
        ck, sk = d.get("cand_k3"), d.get("start_k3_fresh"); se_g = None
        if isinstance(ck, dict) and isinstance(sk, dict):
            com = [t for t in ck if t in sk]; g = np.array([ck[t] - sk[t] for t in com]); se_g = 100 * g.std(ddof=1) / sqrt(len(g))
        r = dict(chain=ch, step=st, decision=d["decision"], d_fresh=round(100 * d["d_fresh"], 2), truth=round(dt, 2), truth_se=round(se_t, 2), gate_se=(round(se_g, 2) if se_g else None), n=n, rollback_to=d.get("rollback_to"))
        if c1: T1 = truth(c1); r["truth_c1"] = round(paired(T0, T1)[0], 2) if T1 else None
        if d["decision"] == "seg_rollback" and d.get("attribution"):
            cand = {"S0": 0.0}
            if c1 and truth(c1): cand["C1"] = paired(T0, truth(c1))[0]
            if c2 and truth(c2): cand["C2"] = paired(T0, truth(c2))[0]
            r["attr_truth"] = {k: round(v, 2) for k, v in cand.items()}; r["attr_best_truth"] = max(cand, key=cand.get) if len(cand) == 3 else None
        rows.append(r)
ok = [r for r in rows if not r.get("missing")]
print(f"=== V1:{len(ok)} 次段末判决有真值(缺 {len(rows)-len(ok)})")
print(f"{'chain':9s} {'step':>4s} {'decision':12s} {'d_fresh':>7s} {'truth':>6s} {'±SE':>5s} {'gateSE':>6s} 对?")
agree = []; for_ceiling = []
for r in ok:
    pred = r["decision"] == "seg_keep"; pos = r["truth"] > 0; agree.append((pred == pos, pos, r))
    if r["gate_se"]: for_ceiling.append((r["truth"], r["truth_se"], r["gate_se"]))
    print(f"{r['chain']:9s} {r['step']:4d} {r['decision']:12s} {r['d_fresh']:+7.2f} {r['truth']:+6.2f} {r['truth_se']:5.2f} {str(r['gate_se']):>6s} {'✓' if pred == pos else '✗'}")
P = [a for a, pos, _ in agree if pos]; N = [a for a, pos, _ in agree if not pos]
tpr = np.mean(P) if P else float("nan"); tnr = np.mean(N) if N else float("nan"); bal = np.nanmean([tpr, tnr])
print(f"  n={len(agree)}(正 {len(P)} / 负 {len(N)});TPR {tpr:.2f},TNR {tnr:.2f},**平衡准确率 {bal:.2f}**,raw {np.mean([a for a,_,_ in agree]):.2f}")
# 双噪声上限:真 Δ 未知,用真值点估计当真 Δ 的代理:gate 判对概率 Φ(|Δ|/SE_g),真值符号也对的概率 Φ(|Δ|/SE_t) → 期望一致率 = p_g p_t + (1−p_g)(1−p_t)
exp_agree = [Phi(abs(t) / sg) * Phi(abs(t) / st_) + (1 - Phi(abs(t) / sg)) * (1 - Phi(abs(t) / st_)) for t, st_, sg in for_ceiling]
print(f"  双噪声理论一致率(以真值点估计为真 Δ):{np.mean(exp_agree):.2f}(n={len(exp_agree)});只算 gate 噪声的上限 {np.mean([Phi(abs(t)/sg) for t,_,sg in for_ceiling]):.2f}")
rel = [(a, pos) for a, pos, r in agree if abs(r["truth"]) > 2 * r["truth_se"]]
if rel: print(f"  可靠真值子集(|Δ|>2·SE_t):n={len(rel)},判对 {np.mean([a for a,_ in rel]):.2f}")
# V3
c3 = [abs(r["truth"]) for r in ok]; c1 = [abs(r["truth_c1"]) for r in ok if r.get("truth_c1") is not None]
print(f"=== V3:|C3−S0| 中位 {np.median(c3):.2f}pp(n={len(c3)});|C1−S0| 中位 {np.median(c1) if c1 else float('nan'):.2f}pp(n={len(c1)});比 {np.median(c3)/np.median(c1) if c1 else float('nan'):.2f}")
# V5
att = [r for r in ok if r.get("attr_best_truth")]
print(f"=== V5:有 {len(att)} 次回滚的归因三方真值齐;选对 {sum(r['rollback_to']==r['attr_best_truth'] for r in att)}/{len(att)}")
for r in att: print(f"   {r['chain']} step{r['step']}: 归因选 {r['rollback_to']},真值 {r['attr_truth']} → 真最好 {r['attr_best_truth']}")
json.dump(dict(rows=rows, tpr=float(tpr), tnr=float(tnr), balanced=float(bal), n=len(agree), n_pos=len(P), ceiling_double_noise=float(np.mean(exp_agree)) if exp_agree else None, v3=dict(c3_med=float(np.median(c3)), c1_med=(float(np.median(c1)) if c1 else None), n_c1=len(c1)), v5=[(r['chain'], r['step'], r['rollback_to'], r['attr_best_truth']) for r in att]), open(f"{ST}/runs/analysis/phase17_v1_online.json", "w"), indent=1, ensure_ascii=False)
print("→ runs/analysis/phase17_v1_online.json")
