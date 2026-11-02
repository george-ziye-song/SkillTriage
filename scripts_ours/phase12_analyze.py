#!/usr/bin/env python3
"""phase12 分析:SSB 的 no-skill 2×2。

四格:{single, multi} × {noskill, init},280 题 × k=8,T=0.7,同场交错采集。
判读表照抄 directives §1.4,不改。
"""
from __future__ import annotations
import glob, json, math, os, sys
import numpy as np

ST = "/remote-home/ziyesong/SkillTriage"
OUT = f"{ST}/runs/analysis/phase12"
INFRA = ("task-timeout", "llm-call-failed", "Connection reset", "Broken pipe", "chat call failed")
CELLS = ["x4_single_noskill", "x4_single_init", "x4_multi_noskill", "x4_multi_init"]


def load(tag):
    """-> {task: (hits, n)},并统计 infra"""
    h, n, tot, bad = {}, {}, 0, 0
    for f in sorted(glob.glob(f"{ST}/runs/rerun/{tag}/k*/results.jsonl")):
        for l in open(f):
            r = json.loads(l); t = str(r["id"]); tot += 1
            if any(m in str(r.get("fail_reason", "")) for m in INFRA):
                bad += 1; continue
            n[t] = n.get(t, 0) + 1
            h[t] = h.get(t, 0) + (1 if str(r.get("hard", "0")).strip() in ("1", "1.0", "True") else 0)
    return {t: (h[t], n[t]) for t in n if n[t]}, tot, bad


def rate(d, tasks):
    v = [d[t][0] / d[t][1] for t in tasks if t in d]
    m = float(np.mean(v)); se = float(np.std(v, ddof=1) / math.sqrt(len(v)))
    return 100 * m, 100 * se, len(v)


def paired(a, b, tasks, n_perm=20000):
    """配对符号翻转置换:b - a"""
    d = np.array([100 * (b[t][0] / b[t][1] - a[t][0] / a[t][1]) for t in tasks if t in a and t in b])
    nz = d[d != 0]
    obs = float(d.mean())
    if len(nz) < 3:
        return obs, None, len(d)
    rng = np.random.default_rng(12)
    null = (rng.choice([-1.0, 1.0], size=(n_perm, len(nz))) * nz).mean(axis=1)
    return obs, float((np.abs(null) >= abs(nz.mean())).mean()), len(d)


def main():
    os.makedirs(OUT, exist_ok=True)
    D, meta = {}, {}
    for c in CELLS:
        if not os.path.isdir(f"{ST}/runs/rerun/{c}"):
            print(f"  {c}: 尚无数据"); continue
        D[c], tot, bad = load(c)
        meta[c] = dict(rollouts=tot, infra=bad,
                       infra_rate=round(100 * bad / tot, 2) if tot else None,
                       n_tasks=len(D[c]),
                       k_done=len(glob.glob(f"{ST}/runs/rerun/{c}/k*/eval_summary.json")))
    if len(D) < 2:
        print("数据不足,先采集"); return
    common = sorted(set.intersection(*[set(d) for d in D.values()]))
    print(f"四格共有题数 {len(common)}\n")

    res = {"n_common_tasks": len(common), "meta": meta, "cells": {}, "contrasts": {}}
    print("=== 验收:infra 失败率(线 <5%)")
    for c in D:
        m = meta[c]
        print(f"  {c:20s} k{m['k_done']}/8  infra {m['infra_rate']}% ({m['infra']}/{m['rollouts']})  "
              f"{'通过' if (m['infra_rate'] or 0) < 5 else '**不通过**'}")

    print("\n=== 2×2 通过率(280 题 held-out,k=8,T=0.7)")
    print(f"  {'':22s} {'no skill':>18s} {'initial skill':>18s}")
    for mode in ("single", "multi"):
        row = []
        for lab in ("noskill", "init"):
            c = f"x4_{mode}_{lab}"
            if c in D:
                r, se, n = rate(D[c], common)
                res["cells"][c] = dict(pass_rate=round(r, 3), se=round(se, 3), n=n)
                row.append(f"{r:8.2f}% ±{se:.2f}")
            else:
                row.append("        —")
        lab = "direct chat(single)" if mode == "single" else "multi-turn 30"
        print(f"  {lab:22s} {row[0]:>18s} {row[1]:>18s}")

    print("\n=== 关键对比(配对符号翻转置换)")
    for lab, a, b in (("multi:  initial − noskill", "x4_multi_noskill", "x4_multi_init"),
                      ("single: initial − noskill", "x4_single_noskill", "x4_single_init"),
                      ("initial: multi − single(harness 效应)", "x4_single_init", "x4_multi_init"),
                      ("noskill: multi − single(harness 效应)", "x4_single_noskill", "x4_multi_noskill")):
        if a in D and b in D:
            o, p, n = paired(D[a], D[b], common)
            res["contrasts"][lab] = dict(delta_pp=round(o, 3), p=p, n=n)
            print(f"  {lab:38s} Δ={o:+7.2f}pp  p={p}  (n={n})")

    # 参照数字
    res["reference"] = {"paper_ssb_no_skill": 9.3, "paper_ssb_skillopt": 23.9,
                        "ours_ssb_init_T07_known": 20.04,
                        "livemath_our_empty": 21.3, "livemath_our_init": 27.3,
                        "livemath_our_final": 44.7, "livemath_paper_empty": 22.4,
                        "livemath_paper_final": 52.0}
    print(f"\n=== 参照:论文 SSB no-skill 9.3 → SkillOpt 23.9;我们已知 initial(T=0.7)=20.04")
    print(f"     LiveMath 口径对照(唯一对得上的):我们 21.3→27.3→44.7 vs 论文 22.4→…→52.0")

    json.dump(res, open(f"{OUT}/noskill_2x2.json", "w"), ensure_ascii=False, indent=1)
    print(f"\nsaved {OUT}/noskill_2x2.json\nX4_ANALYZE_DONE")


if __name__ == "__main__":
    main()
