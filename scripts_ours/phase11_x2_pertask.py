#!/usr/bin/env python3
"""phase11 §二 补充分析:逐题层 + 不依赖符号的跨类型口径。

**为什么要补**:主分析发现 harness 侧删除**普遍使成绩变好**(+1.9~+6.0pp),
于是"受损题集的 Jaccard"这个原定口径前提不成立——那一侧根本没有"受损集"。

改用**不依赖符号**的口径回答同一个问题("同一条规则被删,影响落在同一批题上吗"):
  逐题 Δ_skill(i) 与 逐题 Δ_harness(i) 的 Spearman 相关,
  null = 跨规则配对(i≠j),它控住了集合大小与题本身的脆弱程度,且只用真实数据。
另补 setup §三.2 要求的逐题 BH-FDR(族=题数)与同口径 null 臂。
"""
from __future__ import annotations
import glob, json, sys
import numpy as np

sys.path.insert(0, "/remote-home/ziyesong/SkillTriage/scripts_ours")
import phase9_layers as P
import phase10_poscontrol as Q
import phase10_pertask as T

ST = P.ST
OUT = f"{ST}/runs/analysis/phase11"


def rates(arm, tasks):
    h = {t: 0 for t in tasks}; n = {t: 0 for t in tasks}
    for f in glob.glob(f"{ST}/runs/rerun/{arm}/k*/results.jsonl"):
        for l in open(f):
            r = json.loads(l); t = str(r["id"])
            if t not in h or any(m in str(r.get("fail_reason", "")) for m in P.INFRA):
                continue
            n[t] += 1
            h[t] += 1 if str(r.get("hard", "0")).strip() in ("1", "1.0", "True") else 0
    return {t: h[t] / n[t] for t in tasks if n[t]}


def main():
    tasks = [str(json.loads(l)["id"]) for l in open(f"{ST}/runs/rerun/x2_init/k1/results.jsonl")]
    tasks = [t for t in tasks if t not in P.DIRTY]
    R = {a: rates(a, tasks) for a in
         ["x2_init", "x2_base"] + [f"x2_s{i}" for i in (1, 2, 3, 4, 5)] + [f"x2_h{i}" for i in (1, 2, 3, 4, 5)]}
    com = [t for t in tasks if all(t in R[a] for a in R)]
    print(f"{len(com)} 题两侧都有数据", flush=True)

    dS = {i: np.array([R[f"x2_s{i}"][t] - R["x2_init"][t] for t in com]) for i in (1, 2, 3, 4, 5)}
    dH = {i: np.array([R[f"x2_h{i}"][t] - R["x2_base"][t] for t in com]) for i in (1, 2, 3, 4, 5)}

    print("\n=== 逐题 Δ 的跨类型相关(不依赖符号)", flush=True)
    same = [P.spearman(list(dS[i]), list(dH[i])) for i in (1, 2, 3, 4, 5)]
    cross = [P.spearman(list(dS[i]), list(dH[j])) for i in (1, 2, 3, 4, 5)
             for j in (1, 2, 3, 4, 5) if i != j]
    for i in (1, 2, 3, 4, 5):
        print(f"  R{i}: ρ(逐题 Δ_skill, 逐题 Δ_harness) = {same[i-1]:+.3f}", flush=True)
    p = (sum(1 for c in cross if c >= float(np.mean(same))) + 1) / (len(cross) + 1)
    print(f"  同规则均值 {np.mean(same):+.3f} vs 跨规则 null 均值 {np.mean(cross):+.3f} "
          f"(95 分位 {np.percentile(cross,95):+.3f}),p={p:.4f}", flush=True)

    res = dict(n_tasks=len(com),
               same_rule_rho=[round(float(x), 4) for x in same],
               same_rule_mean=round(float(np.mean(same)), 4),
               cross_rule_mean=round(float(np.mean(cross)), 4),
               cross_rule_p95=round(float(np.percentile(cross, 95)), 4),
               p_vs_cross_null=round(p, 4),
               note="harness 侧删除普遍使成绩变好,故原定的『受损题集 Jaccard』口径前提不成立,改用此不依赖符号的口径")

    # ---- 逐题 BH(setup §三.2)----
    print("\n=== 逐题混池置换 + BH-FDR(族=题数)", flush=True)
    per_i, per_b = Q.pre("x2_init", "ssb"), Q.pre("x2_base", "ssb")
    res["pertask"] = {}
    for i in (1, 2, 3, 4, 5):
        res["pertask"][f"x2_s{i}"] = T.arm(per_i, Q.pre(f"x2_s{i}", "ssb"), com, "ssb",
                                           f"skill R{i}", 12, 400)
    for i in (1, 2, 3, 4, 5):
        res["pertask"][f"x2_h{i}"] = T.arm(per_b, Q.pre(f"x2_h{i}", "ssb"), com, "ssb",
                                           f"harness R{i}", 12, 400)
    ks = sorted(per_i)
    ha = {j + 1: per_i[k] for j, k in enumerate(ks[:4])}
    hb = {j + 1: per_i[k] for j, k in enumerate(ks[4:8])}
    print("  [同口径 null 臂]", flush=True)
    res["pertask"]["null_same_skill"] = T.arm(ha, hb, com, "ssb", "x2_init 自比 4v4", 1, 400)

    json.dump(res, open(f"{OUT}/section2_pertask.json", "w"), ensure_ascii=False, indent=1)
    print(f"\nsaved {OUT}/section2_pertask.json\nX2_PERTASK_DONE", flush=True)


if __name__ == "__main__":
    main()
