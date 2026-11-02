#!/usr/bin/env python3
"""Phase 14 held-out 审计分析:各终点 − 同日 init,B − A 按 seed 配对,与 seed 43(旧环境 + 新环境重测)对照;停机判据。
用法:phase14_audit_analyze.py --init x14_init_d27 --pairs A2=x14_A2_end B2=x14_B2_end A3=x14_A3_end B3=x14_B3_end [--seg Bseg43=x14_Bseg43_end ...]"""
import argparse, glob, json, sys, collections
import numpy as np
sys.path.insert(0, "/remote-home/ziyesong/SkillTriage/scripts_ours"); import phase9_layers as P
ST = P.ST; rng = np.random.default_rng(1414)
def load(tag):
    h, n = collections.Counter(), collections.Counter()
    for f in glob.glob(f"{ST}/runs/rerun/{tag}/k*/results.jsonl"):
        for l in open(f):
            r = json.loads(l); t = str(r["id"])
            if any(m in str(r.get("fail_reason", "")) for m in P.INFRA): continue
            n[t] += 1; h[t] += str(r.get("hard", "0")).strip() in ("1", "1.0", "True")
    return {t: h[t] / n[t] for t in n}, len(glob.glob(f"{ST}/runs/rerun/{tag}/k*/results.jsonl"))
def pair(a, b, excl):
    com = [t for t in a if t in b and t not in excl]; d = np.array([100 * (b[t] - a[t]) for t in com]); nz = d[d != 0]
    if len(nz) < 3: return float(d.mean()), 1.0, len(com)
    null = (rng.choice([-1., 1.], size=(20000, len(nz))) * nz).mean(axis=1); return float(d.mean()), float((np.abs(null) >= abs(nz.mean())).mean()), len(com)
def rate(a, excl): v = [a[t] for t in a if t not in excl]; return 100 * np.mean(v)
ap = argparse.ArgumentParser(); ap.add_argument("--init", required=True); ap.add_argument("--pairs", nargs="+", required=True); ap.add_argument("--seg", nargs="*", default=[]); ap.add_argument("--out", default="audit_r12"); a = ap.parse_args()
excl = set(P.DIRTY); C = {}; K = {}
C[a.init], K[a.init] = load(a.init)
names = {}
for s in a.pairs + a.seg: n, t = s.split("="); names[n] = t; C[t], K[t] = load(t)
for t in ("x3_init_d24", "x3a_s4", "x3b_s5", "x13_A_end", "x13_B_end", "x4p_multi_init"): C[t], K[t] = load(t)
out = {"init": a.init, "rates": {}, "vs_init": {}, "B_minus_A": {}, "old": {}}
print(f"=== 绝对通过率(剔 DIRTY35 + infra;k 目录数)")
for t in [a.init] + list(names.values()): out["rates"][t] = round(rate(C[t], excl), 3); print(f"  {t:16s} {rate(C[t], excl):6.2f}%  (k={K[t]})")
print(f"=== 各终点 − 同日 init({a.init})")
for n, t in names.items():
    d, p, m = pair(C[a.init], C[t], excl); out["vs_init"][n] = dict(delta_pp=round(d, 3), p=round(p, 4), n=m); print(f"  {n:8s} {d:+6.2f}pp p={p:.4f} n={m}")
print("=== B − A 按 seed 配对")
for sd in ("2", "3", "1p"):
    A, B = names.get(f"A{sd}"), names.get(f"B{sd}")
    if A and B: d, p, m = pair(C[A], C[B], excl); out["B_minus_A"][f"seed_{sd}"] = dict(delta_pp=round(d, 3), p=round(p, 4), n=m); print(f"  seed {sd}: B−A {d:+6.2f}pp p={p:.4f}")
print("=== 对照:seed 43(旧环境 B1/A1 vs init_d24;新环境重测 x13_B_end/x13_A_end vs x4p_multi_init)")
for lab, i, t in [("B1 旧环境", "x3_init_d24", "x3b_s5"), ("A1 旧环境", "x3_init_d24", "x3a_s4"), ("B1 新环境重测", "x4p_multi_init", "x13_B_end"), ("A1 新环境重测", "x4p_multi_init", "x13_A_end")]:
    d, p, m = pair(C[i], C[t], excl); out["old"][lab] = dict(delta_pp=round(d, 3), p=round(p, 4)); print(f"  {lab:14s} {d:+6.2f}pp p={p:.4f}")
bs = [out["vs_init"][n]["delta_pp"] for n in names if n.startswith("B") and "seg" not in n]
print(f"\n停机判据(B2/B3 − init 与 B1 同向为正?):{bs} → " + ("**反向,停下报告**" if bs and all(b < 0 for b in bs) else ("方向一致" if bs and all(b > 0 for b in bs) else "不定(一正一负)")))
if a.seg:
    print("=== 段式 vs 逐步(按 seed 配对,Δ_s = seg_s − step_s)")
    for sd, stepn in (("43", "B1p"), ("44", "B2"), ("45", "B3")):
        sg = names.get(f"Bseg{sd}"); st = names.get(stepn)
        if sg and st: d, p, m = pair(C[st], C[sg], excl); out.setdefault("seg_vs_step", {})[f"seed_{sd}"] = dict(delta_pp=round(d, 3), p=round(p, 4)); print(f"  seed {sd}: seg − step {d:+6.2f}pp p={p:.4f}")
json.dump(out, open(f"{ST}/runs/analysis/phase14/{a.out}.json", "w"), ensure_ascii=False, indent=1); print(f"saved runs/analysis/phase14/{a.out}.json")
