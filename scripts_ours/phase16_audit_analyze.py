#!/usr/bin/env python3
"""Phase 16 held-out 审计分析(两口径):① Phase 14 口径 = 剔 DIRTY35 + 剔 infra 行;② 含超时 = infra 行计 0 分(长 skill 的超时税)。
各终点 − 同日 init(配对 sign-flip);段式 − 逐步 按 seed 配对;B12 − Bseg44v2;各单元 infra 率。
用法:phase16_audit_analyze.py [--out runs/analysis/phase16/audit.json]"""
import argparse, glob, json, sys, collections, os
import numpy as np
sys.path.insert(0, "/remote-home/ziyesong/SkillTriage/scripts_ours"); import phase9_layers as P
ST = P.ST; rng = np.random.default_rng(1616)
STATES = {"init": "x16_init_d12", "Bseg43": "x16_Bseg43_end", "Bseg44v2": "x16_Bseg44v2_end", "Bseg45v2": "x16_Bseg45v2_end", "B12": "x16_B12_end", "B2": "x16_B2_end", "B3": "x16_B3_end"}
SKILL_KB = {"init": 1.6, "Bseg43": 63.7, "Bseg44v2": 92.9, "Bseg45v2": 41.7, "B12": 106, "B2": 12.4, "B3": 11.1}
def load(tag):
    h = {m: collections.Counter() for m in ("excl", "zero")}; n = {m: collections.Counter() for m in ("excl", "zero")}; infra = 0; rows = 0; ks = []
    for f in sorted(glob.glob(f"{ST}/runs/rerun/{tag}/k*/results.jsonl")):
        ks.append(os.path.basename(os.path.dirname(f)))
        for l in open(f):
            r = json.loads(l); t = str(r["id"]); rows += 1; bad = any(m in str(r.get("fail_reason", "")) for m in P.INFRA); ok = str(r.get("hard", "0")).strip() in ("1", "1.0", "True")
            infra += bad; n["zero"][t] += 1; h["zero"][t] += (ok and not bad)
            if not bad: n["excl"][t] += 1; h["excl"][t] += ok
    return {m: {t: h[m][t] / n[m][t] for t in n[m]} for m in h}, dict(k=len(ks), ks=ks, rows=rows, infra=infra, infra_pct=round(100 * infra / rows, 1) if rows else None)
def pair(a, b, excl):
    com = [t for t in a if t in b and t not in excl]; d = np.array([100 * (b[t] - a[t]) for t in com]); nz = d[d != 0]
    if len(nz) < 3: return float(d.mean()), 1.0, len(com)
    null = (rng.choice([-1., 1.], size=(20000, len(nz))) * nz).mean(axis=1); return float(d.mean()), float((np.abs(null) >= abs(nz.mean())).mean()), len(com)
def rate(a, excl): return 100 * float(np.mean([a[t] for t in a if t not in excl]))
ap = argparse.ArgumentParser(); ap.add_argument("--out", default=f"{ST}/runs/analysis/phase16/audit.json"); a = ap.parse_args()
excl = set(P.DIRTY); C, M = {}, {}
for n, t in STATES.items(): C[n], M[n] = load(t)
out = {"meta": M, "rates": {}, "vs_init": {}, "seg_minus_step": {}, "b12": {}}
print("=== 各状态:k 目录、infra 率、通过率(剔 DIRTY35)两口径")
print(f"  {'状态':9s} {'skill':>7s} {'k':>2s} {'infra%':>6s} {'剔超时':>7s} {'含超时':>7s}")
for n in STATES:
    out["rates"][n] = {m: round(rate(C[n][m], excl), 2) for m in ("excl", "zero")}
    print(f"  {n:9s} {SKILL_KB[n]:6.1f}K {M[n]['k']:>2d} {M[n]['infra_pct']:6.1f} {out['rates'][n]['excl']:7.2f} {out['rates'][n]['zero']:7.2f}" + ("" if M[n]["k"] == M["init"]["k"] else f"   ← k 目录 {M[n]['ks']}"))
print("=== 各终点 − 同日 init(配对 sign-flip N=20000)")
print(f"  {'状态':9s} {'剔超时 Δ':>10s} {'p':>7s} {'含超时 Δ':>10s} {'p':>7s}")
for n in STATES:
    if n == "init": continue
    r = {}
    for m in ("excl", "zero"): d, p, k = pair(C["init"][m], C[n][m], excl); r[m] = dict(delta_pp=round(d, 2), p=round(p, 4), n=k)
    out["vs_init"][n] = r; print(f"  {n:9s} {r['excl']['delta_pp']:+9.2f}pp {r['excl']['p']:7.4f} {r['zero']['delta_pp']:+9.2f}pp {r['zero']['p']:7.4f}")
print("=== 段式 − 逐步,按 seed 配对(seed 43 的逐步臂 B1 只有别日重测,给 Δ-vs-init 之差)")
for sd, sg, st in (("44", "Bseg44v2", "B2"), ("45", "Bseg45v2", "B3")):
    r = {}
    for m in ("excl", "zero"): d, p, k = pair(C[st][m], C[sg][m], excl); r[m] = dict(delta_pp=round(d, 2), p=round(p, 4))
    out["seg_minus_step"][f"seed_{sd}"] = r; print(f"  seed {sd}: {sg} − {st}  剔超时 {r['excl']['delta_pp']:+6.2f}pp p={r['excl']['p']:.4f} | 含超时 {r['zero']['delta_pp']:+6.2f}pp p={r['zero']['p']:.4f}")
b1 = 3.98; d43 = out["vs_init"]["Bseg43"]; out["seg_minus_step"]["seed_43_vs_init_diff"] = dict(bseg43_vs_init_excl=d43["excl"]["delta_pp"], b1_newenv_vs_init=b1, diff=round(d43["excl"]["delta_pp"] - b1, 2))
print(f"  seed 43: Bseg43 − init(剔超时){d43['excl']['delta_pp']:+.2f}pp,B1 新环境重测 − init(Phase 13,别日)+{b1:.2f}pp → 差 {d43['excl']['delta_pp'] - b1:+.2f}pp(非同日配对,只作参考)")
r = {}
for m in ("excl", "zero"): d, p, k = pair(C["Bseg44v2"][m], C["B12"][m], excl); r[m] = dict(delta_pp=round(d, 2), p=round(p, 4))
out["b12"] = r; print(f"=== B12 − Bseg44v2(同 seed 44):剔超时 {r['excl']['delta_pp']:+6.2f}pp p={r['excl']['p']:.4f} | 含超时 {r['zero']['delta_pp']:+6.2f}pp p={r['zero']['p']:.4f}")
os.makedirs(os.path.dirname(a.out), exist_ok=True); json.dump(out, open(a.out, "w"), indent=1, ensure_ascii=False); print(f"→ {a.out}")
