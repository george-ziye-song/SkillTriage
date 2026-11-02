#!/usr/bin/env python3
"""§1.2 G(k):每次判决的期望真实增益。a_c(k) = P(cand 的 k 次采样均分 > parent 的 k 次采样均分)(参照重测口径,严格 >;2000 次重抽);
G(k)=mean a_c(k)·Δ_c;G_all=mean Δ_c;G_oracle=mean max(Δ_c,0);G_skillopt=参照缓存 k=1(P(cand k1 > cached_ref));速度=G/(1+C(k)),C 来自 Phase 15 cost.share_of_step。
段式 m=3:Phase 16 相隔 3 步配对,a(k=3)·Δ_3 ÷ 3;每步成本 SSB 1+240/(3·step) → 用 Phase 15 的 k=1 share(=两侧 40 次)×... 这里直接按 rollout 数折算:段末 2 侧 × k=3 × n_sel,均摊到 3 步。"""
import json, glob, os, sys, collections, numpy as np
ST = "/remote-home/ziyesong/SkillTriage"; rng = np.random.default_rng(17); R = 2000; KS = (1, 4, 8, 32)
def draws(bench, tag):
    per = collections.defaultdict(list)
    for f in sorted(glob.glob(f"{ST}/runs/ksweep/{bench}/{tag}/k*/results.jsonl")):
        for l in open(f): r = json.loads(l); per[str(r["id"])].append(1 if str(r.get("hard", "0")).strip() in ("1", "1.0", "True") else 0)
    return np.array([v for v in per.values()], dtype=np.int8) if per else None
def scores(D, k): idx = rng.integers(0, D.shape[1], size=(R, D.shape[0], k)); return D[np.arange(D.shape[0])[None, :, None], idx].mean(axis=2).mean(axis=1)
out = {}
for bench in ("ssb", "lm", "sq"):
    j = json.load(open(f"{ST}/runs/analysis/phase15_{bench}_ksweep.json")); cost = {int(k): v["share_of_step"] for k, v in j["cost"].items()}
    cache = {}
    def D(tag):
        if tag not in cache: cache[tag] = draws(bench, tag)
        return cache[tag]
    rows = []
    for c in j["cands"]:
        Dc, Dp = D(c["tag"]), D(c["parent"])
        if Dc is None or Dp is None: continue
        a = {k: float(np.mean(scores(Dc, k) > scores(Dp, k))) for k in KS}
        a_cached = float(np.mean(scores(Dc, 1) > c["cached_ref"])) if c.get("cached_ref") is not None else None
        rows.append(dict(tag=c["tag"], delta=c["heldout"], a=a, a_cached=a_cached))
    d = np.array([r["delta"] for r in rows]); G = {k: float(np.mean([r["a"][k] * r["delta"] for r in rows])) for k in KS}
    G_all = float(d.mean()); G_or = float(np.maximum(d, 0).mean()); G_sk = float(np.mean([r["a_cached"] * r["delta"] for r in rows if r["a_cached"] is not None]))
    out[bench] = dict(n=len(rows), G=G, G_all=G_all, G_oracle=G_or, G_skillopt=G_sk, cost=cost, speed={k: G[k] / (1 + cost.get(k, float("nan"))) for k in KS}, frac_oracle={k: G[k] / G_or if G_or else None for k in KS})
    print(f"=== {bench}(n={len(rows)} 候选;Δ 单位 pp)")
    print(f"  G_all(全收)={G_all:+.3f}  G_oracle={G_or:+.3f}  G_skillopt(参照缓存 k=1)={G_sk:+.3f}({G_sk/G_or:.0%} of oracle)")
    for k in KS: print(f"  k={k:2d}: G={G[k]:+.3f}({G[k]/G_or:.0%} of oracle)  C(k)={cost.get(k, float('nan')):.2f}×一步  速度 G/(1+C)={G[k]/(1+cost.get(k, float('nan'))):+.4f}")
# 段式 m=3:Phase 16 §1.3 相隔 3 步配对(SearchQA),a(k=3) 来自 accum_tpr_tnr.json(严格 >,参照新鲜)
acc = json.load(open(f"{ST}/runs/analysis/phase16/accum_tpr_tnr.json"))
p3 = [p for p in acc["pairs"] if p["gap"] == 3]; p1 = [p for p in acc["pairs"] if p["gap"] == 1]
g3 = float(np.mean([p["acc"]["3"] * p["heldout"] if p["pos"] else (1 - p["acc"]["3"]) * p["heldout"] for p in p3]))   # 收的概率 × Δ(负对:收的概率 = 1 − 判对率)
g1 = float(np.mean([p["acc"]["1"] * p["heldout"] if p["pos"] else (1 - p["acc"]["1"]) * p["heldout"] for p in p1]))
sq = out["sq"]; c1 = sq["cost"][1]; c_seg = c1 * 3 / 3   # 段末两侧各 k=3 = 3 × (k=1 两侧),均摊 3 步 = k=1 的每步成本
out["seg_m3_sq"] = dict(n_pairs=len(p3), G_per_decision=g3, G_per_step=g3 / 3, cost_per_step=c_seg, speed=g3 / 3 / (1 + c_seg), stepwise_k1_pairs=dict(n=len(p1), G=g1, speed=g1 / (1 + c1)))
print(f"=== 段式 m=3(SearchQA,相隔 3 步 {len(p3)} 对,全正):每判决 G={g3:+.3f},÷3 每步 {g3/3:+.3f};每步成本 = k=1 逐步({c_seg:.2f}×)→ 速度 {g3/3/(1+c_seg):+.4f}")
print(f"    对照 相隔 1 步 {len(p1)} 对 k=1:G={g1:+.3f},速度 {g1/(1+c1):+.4f}(同一批链状态,与上面 78 候选的 k=1 不是一批)")
json.dump(out, open(f"{ST}/runs/analysis/phase17_gk.json", "w"), indent=1); print("→ runs/analysis/phase17_gk.json")
