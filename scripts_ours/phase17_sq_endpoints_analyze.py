#!/usr/bin/env python3
"""SearchQA 终点 held-out(test 1400 × k=8):11 条链终点 − init,按 seed 配对(段式 − 逐步、段式 − 原版、b12 − 段式、逐步 − 原版)。
数据:runs/rerun_sq/sq_<name>_full/k1-8/results.jsonl;init = sq_init_full(Phase 16 §1.4,关 caching)、SQ_A1/B1 同。注意六链与五链终点都开 caching 测;init 是关 caching 测的(单轮 SearchQA,caching 只影响速度与超时,超时 ≤3%)。"""
import json, glob, os, collections, numpy as np
ST = "/remote-home/ziyesong/SkillTriage"; rng = np.random.default_rng(1717)
def load(name):
    h = collections.Counter(); n = collections.Counter(); infra = 0; rows = 0
    for f in sorted(glob.glob(f"{ST}/runs/rerun_sq/sq_{name}_full/k*/results.jsonl")):
        for l in open(f):
            r = json.loads(l); t = str(r["id"]); rows += 1
            bad = any(m in str(r.get("fail_reason", "")) for m in ("task-timeout", "llm-call-failed", "Connection reset", "Broken pipe", "chat call failed")); infra += bad
            n[t] += 1; h[t] += (str(r.get("hard", "0")).strip() in ("1", "1.0", "True"))
    return ({t: h[t] / n[t] for t in n}, dict(k=len(glob.glob(f"{ST}/runs/rerun_sq/sq_{name}_full/k*/results.jsonl")), infra_pct=round(100 * infra / rows, 2) if rows else None)) if rows else (None, None)
def pair(a, b):
    com = [t for t in a if t in b]; d = np.array([100 * (b[t] - a[t]) for t in com]); nz = d[d != 0]
    if len(nz) < 3: return float(d.mean()), 1.0, len(com)
    null = (rng.choice([-1., 1.], size=(20000, len(nz))) * nz).mean(axis=1); return float(d.mean()), float((np.abs(null) >= abs(nz.mean())).mean()), len(com)
names = ["init", "A1_end", "B1_end", "SQ_A44", "SQ_A45", "SQb12_43", "SQb12_44", "SQb12_45", "SQbseg43", "SQbstep43", "SQbseg44", "SQbstep44", "SQbseg45", "SQbstep45"]
C = {}; M = {}
for nm in names:
    c, m = load(nm)
    if c: C[nm], M[nm] = c, m
out = {"rates": {}, "vs_init": {}, "pairs": {}}
print(f"=== 终点 EM(test 1400 × k),− init 配对 sign-flip")
for nm in names:
    if nm not in C: print(f"  {nm:10s} 无数据"); continue
    r = 100 * np.mean(list(C[nm].values())); out["rates"][nm] = dict(em=round(r, 2), **M[nm])
    if nm != "init":
        d, p, n = pair(C["init"], C[nm]); out["vs_init"][nm] = dict(delta_pp=round(d, 2), p=round(p, 4), n=n); print(f"  {nm:10s} EM {r:6.2f}  k={M[nm]['k']} infra {M[nm]['infra_pct']}%  − init {d:+6.2f}pp p={p:.4f}")
    else: print(f"  {nm:10s} EM {r:6.2f}  k={M[nm]['k']} infra {M[nm]['infra_pct']}%")
print("=== 按 seed 配对(Δ = 左 − 右)")
PAIRS = [("seed 43: bseg − bstep", "SQbseg43", "SQbstep43"), ("seed 44: bseg − bstep", "SQbseg44", "SQbstep44"), ("seed 45: bseg − bstep", "SQbseg45", "SQbstep45"),
         ("seed 43: bseg − 原版 A1", "SQbseg43", "A1_end"), ("seed 44: bseg − 原版 A44", "SQbseg44", "SQ_A44"), ("seed 45: bseg − 原版 A45", "SQbseg45", "SQ_A45"),
         ("seed 43: bstep − 原版 A1", "SQbstep43", "A1_end"), ("seed 44: bstep − 原版 A44", "SQbstep44", "SQ_A44"), ("seed 45: bstep − 原版 A45", "SQbstep45", "SQ_A45"),
         ("seed 43: b12 − bseg", "SQb12_43", "SQbseg43"), ("seed 44: b12 − bseg", "SQb12_44", "SQbseg44"), ("seed 45: b12 − bseg", "SQb12_45", "SQbseg45"),
         ("seed 43: b12 − 原版 A1", "SQb12_43", "A1_end"), ("seed 44: b12 − 原版 A44", "SQb12_44", "SQ_A44"), ("seed 45: b12 − 原版 A45", "SQb12_45", "SQ_A45")]
for lab, a, b in PAIRS:
    if a in C and b in C: d, p, n = pair(C[b], C[a]); out["pairs"][lab] = dict(delta_pp=round(d, 2), p=round(p, 4)); print(f"  {lab:24s} {d:+6.2f}pp p={p:.4f}")
    else: print(f"  {lab:24s} 缺 {a if a not in C else b}")
json.dump(out, open(f"{ST}/runs/analysis/phase17_sq_endpoints.json", "w"), indent=1, ensure_ascii=False); print("→ runs/analysis/phase17_sq_endpoints.json")
