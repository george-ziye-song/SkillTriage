#!/usr/bin/env python3
"""开 caching 协议下的 SSB held-out(x17pc_ 标签,test 280 × k=8,剔 DIRTY35;同日 init = x17pc_init_d12):各终点 − init,按 seed 配对;两口径(剔超时 / 含超时)。"""
import json, glob, sys, collections, os, numpy as np
sys.path.insert(0, "/remote-home/ziyesong/SkillTriage/scripts_ours"); import phase9_layers as P
ST = P.ST; rng = np.random.default_rng(1717)
def load(tag):
    h = {m: collections.Counter() for m in ("excl", "zero")}; n = {m: collections.Counter() for m in ("excl", "zero")}; infra = 0; rows = 0; ks = sorted(glob.glob(f"{ST}/runs/rerun/{tag}/k*/results.jsonl"))
    for f in ks:
        for l in open(f):
            r = json.loads(l); t = str(r["id"]); rows += 1; bad = any(m in str(r.get("fail_reason", "")) for m in P.INFRA); ok = str(r.get("hard", "0")).strip() in ("1", "1.0", "True"); infra += bad
            n["zero"][t] += 1; h["zero"][t] += (ok and not bad)
            if not bad: n["excl"][t] += 1; h["excl"][t] += ok
    return ({m: {t: h[m][t] / n[m][t] for t in n[m]} for m in h}, dict(k=len(ks), infra_pct=round(100 * infra / rows, 1) if rows else None)) if rows else (None, None)
def pair(a, b, excl):
    com = [t for t in a if t in b and t not in excl]; d = np.array([100 * (b[t] - a[t]) for t in com]); nz = d[d != 0]
    if len(nz) < 3: return float(d.mean()), 1.0, len(com)
    null = (rng.choice([-1., 1.], size=(20000, len(nz))) * nz).mean(axis=1); return float(d.mean()), float((np.abs(null) >= abs(nz.mean())).mean()), len(com)
def rate(a, excl): return 100 * float(np.mean([a[t] for t in a if t not in excl]))
tags = ["init_d12", "B1_end", "B2_end", "B3_end", "Bns44_end", "Bns45_end", "Bns43_end", "B12_end", "B12c_end", "Bseg43_end", "Bseg44v2_end", "Bseg45v2_end",
        "E3_bseg344_end", "E3_bseg345_end", "E3_bseg343_end", "E3_bstep_k244_end", "E3_bstep_k245_end", "E3_bstep_k243_end", "E3_bstep_k444_end", "E3_bstep_k445_end", "E3_bstep_k443_end",
        "E3_bstep_k3244_end", "F32_44_end", "F32_45_end", "F32_43_end", "F1_44_end", "F1_45_end", "F1_43_end", "E3_bstep_k3245_end", "E3_bstep_k3243_end", "E3_bseg344_e1", "E3_bseg345_e1", "E3_bseg343_e1", "E3_bstep_k244_e1", "E3_bstep_k245_e1", "E3_bstep_k243_e1", "E3_bstep_k444_e1", "E3_bstep_k445_e1", "E3_bstep_k443_e1"]
excl = set(P.DIRTY); C = {}; M = {}
for t in tags:
    c, m = load(f"x17pc_{t}")
    if c: C[t], M[t] = c, m
out = {"rates": {}, "vs_init": {}, "pairs": {}}
print("=== 开 caching 协议:通过率(剔 DIRTY35)与 − 同日 init(x17pc_init_d12)")
print(f"  {'状态':20s} {'k':>2s} {'infra%':>6s} {'剔超时':>7s} {'含超时':>7s} {'Δ剔(p)':>16s} {'Δ含(p)':>16s}")
for t in tags:
    if t not in C: continue
    out["rates"][t] = {m: round(rate(C[t][m], excl), 2) for m in ("excl", "zero")} | M[t]; line = f"  {t:20s} {M[t]['k']:>2d} {M[t]['infra_pct']:6.1f} {out['rates'][t]['excl']:7.2f} {out['rates'][t]['zero']:7.2f}"
    if t != "init_d12":
        r = {}
        for m in ("excl", "zero"): d, p, k = pair(C["init_d12"][m], C[t][m], excl); r[m] = dict(delta_pp=round(d, 2), p=round(p, 4), n=k)
        out["vs_init"][t] = r; line += f" {r['excl']['delta_pp']:+7.2f}({r['excl']['p']:.4f}) {r['zero']['delta_pp']:+7.2f}({r['zero']['p']:.4f})"
    print(line)
PAIRS = [("seed43: bseg3 − 原版 B1", "E3_bseg343_end", "B1_end"), ("seed43: bstep_k2 − 原版 B1", "E3_bstep_k243_end", "B1_end"), ("seed43: bstep_k4 − 原版 B1", "E3_bstep_k443_end", "B1_end"), ("seed43 P16: Bseg43 − B1", "Bseg43_end", "B1_end"),
         ("seed44: bseg3 − Bns44(原版无slow)", "E3_bseg344_end", "Bns44_end"), ("seed45: bseg3 − Bns45", "E3_bseg345_end", "Bns45_end"), ("seed44: bstep_k2 − Bns44", "E3_bstep_k244_end", "Bns44_end"), ("seed45: bstep_k2 − Bns45", "E3_bstep_k245_end", "Bns45_end"),
         ("seed44: bstep_k4 − Bns44", "E3_bstep_k444_end", "Bns44_end"), ("seed45: bstep_k4 − Bns45", "E3_bstep_k445_end", "Bns45_end"), ("seed44: Bns44 − B2(slow update 的值)", "Bns44_end", "B2_end"), ("seed45: Bns45 − B3", "Bns45_end", "B3_end"),
         ("seed44: bstep_k4 − 原版 B2", "E3_bstep_k444_end", "B2_end"), ("seed45: bstep_k4 − 原版 B3", "E3_bstep_k445_end", "B3_end"),
         ("seed44 E3: bseg3 − bstep_k2", "E3_bseg344_end", "E3_bstep_k244_end"), ("seed45 E3: bseg3 − bstep_k2", "E3_bseg345_end", "E3_bstep_k245_end"), ("seed43 E3: bseg3 − bstep_k2", "E3_bseg343_end", "E3_bstep_k243_end"),
         ("seed44: bseg3 − 原版 B2", "E3_bseg344_end", "B2_end"), ("seed45: bseg3 − 原版 B3", "E3_bseg345_end", "B3_end"), ("seed44: bstep_k2 − 原版 B2", "E3_bstep_k244_end", "B2_end"), ("seed45: bstep_k2 − 原版 B3", "E3_bstep_k245_end", "B3_end"),
         ("seed44: bstep_k4 − bseg3", "E3_bstep_k444_end", "E3_bseg344_end"), ("seed45: bstep_k4 − bseg3", "E3_bstep_k445_end", "E3_bseg345_end"), ("seed43: bstep_k4 − bseg3", "E3_bstep_k443_end", "E3_bseg343_end"),
         ("seed44 P16: Bseg44v2 − B2", "Bseg44v2_end", "B2_end"), ("seed45 P16: Bseg45v2 − B3", "Bseg45v2_end", "B3_end"), ("seed44: B12c − B2", "B12c_end", "B2_end"), ("seed44: B12c − Bseg44v2", "B12c_end", "Bseg44v2_end"),
         # 10-24:k=32(seed 44)与 E1 终点重判
         ("seed44: bstep_k32 − 原版 B2", "E3_bstep_k3244_end", "B2_end"), ("seed44: bstep_k32 − Bns44", "E3_bstep_k3244_end", "Bns44_end"), ("seed44: bstep_k32 − bseg3", "E3_bstep_k3244_end", "E3_bseg344_end"), ("seed44: bstep_k32 − bstep_k2", "E3_bstep_k3244_end", "E3_bstep_k244_end"), ("seed44: bstep_k32 − bstep_k4", "E3_bstep_k3244_end", "E3_bstep_k444_end"),
         ("seed44 E1: bseg3_e1 − bseg3 终点", "E3_bseg344_e1", "E3_bseg344_end"), ("seed45 E1: bseg3_e1 − bseg3 终点", "E3_bseg345_e1", "E3_bseg345_end"), ("seed43 E1: bseg3_e1 − bseg3 终点", "E3_bseg343_e1", "E3_bseg343_end"),
         ("seed44 E1: k4_e1 − k4 终点", "E3_bstep_k444_e1", "E3_bstep_k444_end"), ("seed45 E1: k4_e1 − k4 终点", "E3_bstep_k445_e1", "E3_bstep_k445_end"), ("seed43 E1: k4_e1 − k4 终点", "E3_bstep_k443_e1", "E3_bstep_k443_end"),
         ("seed44 E1: bseg3_e1 − 原版 B2", "E3_bseg344_e1", "B2_end"), ("seed45 E1: bseg3_e1 − 原版 B3", "E3_bseg345_e1", "B3_end"), ("seed43 E1: bseg3_e1 − 原版 B1", "E3_bseg343_e1", "B1_end"),
         ("seed44 E1: k4_e1 − 原版 B2", "E3_bstep_k444_e1", "B2_end"), ("seed45 E1: k4_e1 − 原版 B3", "E3_bstep_k445_e1", "B3_end"), ("seed43 E1: k4_e1 − 原版 B1", "E3_bstep_k443_e1", "B1_end"),
         ("seed44 E1: bseg3_e1 − Bns44", "E3_bseg344_e1", "Bns44_end"), ("seed45 E1: bseg3_e1 − Bns45", "E3_bseg345_e1", "Bns45_end"), ("seed44 E1: k4_e1 − Bns44", "E3_bstep_k444_e1", "Bns44_end"), ("seed45 E1: k4_e1 − Bns45", "E3_bstep_k445_e1", "Bns45_end"),
         # 10-26:k=32 seed 45 / 43,Bns43
         ("seed45: bstep_k32 − 原版 B3", "E3_bstep_k3245_end", "B3_end"), ("seed45: bstep_k32 − Bns45", "E3_bstep_k3245_end", "Bns45_end"), ("seed45: bstep_k32 − bseg3", "E3_bstep_k3245_end", "E3_bseg345_end"), ("seed45: bstep_k32 − bstep_k2", "E3_bstep_k3245_end", "E3_bstep_k245_end"), ("seed45: bstep_k32 − bstep_k4", "E3_bstep_k3245_end", "E3_bstep_k445_end"),
         ("seed43: bstep_k32 − 原版 B1", "E3_bstep_k3243_end", "B1_end"), ("seed43: bstep_k32 − Bns43", "E3_bstep_k3243_end", "Bns43_end"), ("seed43: bstep_k32 − bseg3", "E3_bstep_k3243_end", "E3_bseg343_end"), ("seed43: bstep_k32 − bstep_k2", "E3_bstep_k3243_end", "E3_bstep_k243_end"), ("seed43: bstep_k32 − bstep_k4", "E3_bstep_k3243_end", "E3_bstep_k443_end"),
         ("seed43: Bns43 − B1(slow update 的值)", "Bns43_end", "B1_end"), ("seed43: bseg3 − Bns43", "E3_bseg343_end", "Bns43_end"), ("seed43: bstep_k2 − Bns43", "E3_bstep_k243_end", "Bns43_end"), ("seed43: bstep_k4 − Bns43", "E3_bstep_k443_end", "Bns43_end"), ("seed43 E1: bseg3_e1 − Bns43", "E3_bseg343_e1", "Bns43_end"), ("seed43 E1: k4_e1 − Bns43", "E3_bstep_k443_e1", "Bns43_end"),
         # 10-26 用户要的纯净对:原版 harness + 参照重测 + slow update,只有 k 不同(k=32 vs k=1);再各自对原版 B(参照缓存 k=1)
         ("seed44: F32 − F1(只差 #8 k)", "F32_44_end", "F1_44_end"), ("seed45: F32 − F1(只差 #8 k)", "F32_45_end", "F1_45_end"), ("seed43: F32 − F1(只差 #8 k)", "F32_43_end", "F1_43_end"),
         ("seed44: F1 − 原版 B2(只差 #9 参照)", "F1_44_end", "B2_end"), ("seed45: F1 − 原版 B3", "F1_45_end", "B3_end"), ("seed43: F1 − 原版 B1", "F1_43_end", "B1_end"),
         ("seed44: F32 − 原版 B2", "F32_44_end", "B2_end"), ("seed45: F32 − 原版 B3", "F32_45_end", "B3_end"), ("seed43: F32 − 原版 B1", "F32_43_end", "B1_end"),
         ("seed44: F32 − E3 k32(无slow,v3)", "F32_44_end", "E3_bstep_k3244_end"), ("seed45: F32 − E3 k32(无slow,v3)", "F32_45_end", "E3_bstep_k3245_end"), ("seed43: F32 − E3 k32(无slow,v3)", "F32_43_end", "E3_bstep_k3243_end")]
print("=== 按 seed 配对(Δ = 左 − 右;剔超时 | 含超时)")
for lab, a, b in PAIRS:
    if a in C and b in C:
        r = {}
        for m in ("excl", "zero"): d, p, k = pair(C[b][m], C[a][m], excl); r[m] = dict(delta_pp=round(d, 2), p=round(p, 4))
        out["pairs"][lab] = r; print(f"  {lab:28s} {r['excl']['delta_pp']:+6.2f}(p={r['excl']['p']:.4f}) | {r['zero']['delta_pp']:+6.2f}(p={r['zero']['p']:.4f})")
    else: print(f"  {lab:28s} 缺 {a if a not in C else b}")
json.dump(out, open(f"{ST}/runs/analysis/phase17_pc_audit.json", "w"), indent=1, ensure_ascii=False); print("→ runs/analysis/phase17_pc_audit.json")
