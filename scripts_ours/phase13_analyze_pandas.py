#!/usr/bin/env python3
"""phase13 §2.1 + decision §一:装了 pandas 之后的 2×2 / x5 / 静态消融 分析。新旧并排;配对符号翻转置换 N=20000。"""
import glob, json, sys, collections
import numpy as np
sys.path.insert(0, "/remote-home/ziyesong/SkillTriage/scripts_ours"); import phase9_layers as P
ST = P.ST; rng = np.random.default_rng(2026)
def load(tag):
    h, n = collections.Counter(), collections.Counter()
    for f in glob.glob(f"{ST}/runs/rerun/{tag}/k*/results.jsonl"):
        for l in open(f):
            r = json.loads(l); t = str(r["id"])
            if any(m in str(r.get("fail_reason", "")) for m in P.INFRA): continue
            n[t] += 1; h[t] += str(r.get("hard", "0")).strip() in ("1", "1.0", "True")
    return {t: h[t] / n[t] for t in n}
C = {t: load(t) for t in ["x4_single_noskill", "x4_single_init", "x4_multi_noskill", "x4_multi_init", "x5_single_noskill_9b", "x5_single_init_9b",
                         "x4p_single_noskill", "x4p_single_init", "x4p_multi_noskill", "x4p_multi_init", "x5p_single_noskill_9b", "x5p_single_init_9b",
                         "x13_A_end", "x13_B_end", "x13_A_plus_fences", "x13_B_minus_fences", "x3_init_d24", "x3a_s4", "x3b_s5", "x3b_s1", "x3a_s1"]}
def rate(a, excl): v = [a[t] for t in a if t not in excl]; return 100 * np.mean(v), 100 * np.std(v, ddof=1) / np.sqrt(len(v)), len(v)
def pair(a, b, excl):
    com = [t for t in a if t in b and t not in excl]; d = np.array([100 * (b[t] - a[t]) for t in com]); nz = d[d != 0]
    if len(nz) < 3: return float(d.mean()), 1.0, len(com)
    null = (rng.choice([-1., 1.], size=(20000, len(nz))) * nz).mean(axis=1)
    return float(d.mean()), float((np.abs(null) >= abs(nz.mean())).mean()), len(com)
OUT = {}
for lab, excl in (("n=280(不剔)", set()), ("DIRTY35", set(P.DIRTY))):
    print(f"\n################ 口径:{lab} ################")
    print("=== 四格 + x5 绝对通过率(旧环境 → 装 pandas)")
    R = {}
    for c in ["single_noskill", "single_init", "multi_noskill", "multi_init"]:
        o, oe, n0 = rate(C[f"x4_{c}"], excl); m, me, n1 = rate(C[f"x4p_{c}"], excl); R[c] = dict(old=round(o, 3), new=round(m, 3), se_new=round(me, 3), n=n1)
        print(f"  x4 {c:14s} {o:6.2f} ± {oe:4.2f}  →  {m:6.2f} ± {me:4.2f}   ({m-o:+.2f}pp)")
    for c in ["single_noskill_9b", "single_init_9b"]:
        o, oe, n0 = rate(C[f"x5_{c}"], excl); m, me, n1 = rate(C[f"x5p_{c}"], excl); R[c] = dict(old=round(o, 3), new=round(m, 3), se_new=round(me, 3), n=n1)
        print(f"  x5 {c:14s} {o:6.2f} ± {oe:4.2f}  →  {m:6.2f} ± {me:4.2f}   ({m-o:+.2f}pp)")
    print("=== 对比(配对 Δ,符号翻转置换)")
    K = {}
    for name, a, b in [("multi: initial − noskill(skill 效应)", "multi_noskill", "multi_init"), ("single: initial − noskill", "single_noskill", "single_init"),
                       ("initial: multi − single(harness 效应)", "single_init", "multi_init"), ("noskill: multi − single", "single_noskill", "multi_noskill"),
                       ("x5 9B single: initial − noskill", "single_noskill_9b", "single_init_9b")]:
        pre = "x5" if "9b" in a else "x4"
        d0, p0, n0 = pair(C[f"{pre}_{a}"], C[f"{pre}_{b}"], excl); d1, p1, n1 = pair(C[f"{pre}p_{a}"], C[f"{pre}p_{b}"], excl)
        flag = "  ← 方向变了!" if (d0 > 0) != (d1 > 0) and max(abs(d0), abs(d1)) > 1 else ""
        K[name] = dict(old=dict(delta_pp=round(d0, 3), p=round(p0, 4)), new=dict(delta_pp=round(d1, 3), p=round(p1, 4)), n=n1)
        print(f"  {name:38s} 旧 {d0:+6.2f}pp p={p0:.4f}  →  新 {d1:+6.2f}pp p={p1:.4f}{flag}")
    d0, p0, _ = pair(C["x4_single_noskill"], C["x5_single_noskill_9b"], excl); d1, p1, n1 = pair(C["x4p_single_noskill"], C["x5p_single_noskill_9b"], excl)
    K["模型效应 noskill single 9B − 4B"] = dict(old=dict(delta_pp=round(d0, 3), p=round(p0, 4)), new=dict(delta_pp=round(d1, 3), p=round(p1, 4)), n=n1)
    print(f"  {'模型效应 noskill single 9B − 4B':38s} 旧 {d0:+6.2f}pp p={p0:.4f}  →  新 {d1:+6.2f}pp p={p1:.4f}")
    print("=== 静态消融(新环境;同日 init = x4p_multi_init)")
    A = {}
    for name, a, b in [("A 终点 − init", "x4p_multi_init", "x13_A_end"), ("B 终点 − init", "x4p_multi_init", "x13_B_end"), ("B 终点 − A 终点", "x13_A_end", "x13_B_end"),
                       ("A+B围栏 − A 终点", "x13_A_end", "x13_A_plus_fences"), ("B−围栏 − B 终点", "x13_B_end", "x13_B_minus_fences"),
                       ("A+B围栏 − init", "x4p_multi_init", "x13_A_plus_fences"), ("B−围栏 − init", "x4p_multi_init", "x13_B_minus_fences"), ("A+B围栏 − B 终点", "x13_B_end", "x13_A_plus_fences")]:
        d, p, n = pair(C[a], C[b], excl); r = rate(C[b], excl)[0]; A[name] = dict(delta_pp=round(d, 3), p=round(p, 4), n=n, rate_b=round(r, 3))
        print(f"  {name:20s} {d:+6.2f}pp p={p:.4f} n={n}   ({b} 通过率 {r:.2f}%)")
    print("  对照(旧环境):", end="")
    for name, a, b in [("B s5 − init_d24", "x3_init_d24", "x3b_s5"), ("A s4 − init_d24", "x3_init_d24", "x3a_s4"), ("B s5 − A s4", "x3a_s4", "x3b_s5")]:
        d, p, n = pair(C[a], C[b], excl); A["旧环境 " + name] = dict(delta_pp=round(d, 3), p=round(p, 4), n=n); print(f" {name} {d:+.2f}(p={p:.3f});", end="")
    print()
    OUT[lab] = dict(rates=R, contrasts=K, ablation=A)
json.dump(OUT, open(f"{ST}/runs/analysis/phase13/pandas_rerun.json", "w"), ensure_ascii=False, indent=1)
print("\nsaved runs/analysis/phase13/pandas_rerun.json")
