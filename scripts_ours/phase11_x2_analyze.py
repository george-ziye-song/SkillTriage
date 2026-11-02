#!/usr/bin/env python3
"""phase11 §二 分析:跨修改类型。开跑前定死(见 phase11_section2_setup.md §三)。

四层:
  1 聚合层:每臂对它自己的 before 的 Δ(42 题,剔 DIRTY),符号检验 + 置换
  2 逐题层:混池置换 + BH-FDR(族=题数),带同口径 null 臂(x2_init 自己 k=8 按采集时间早/晚对分)
  3 **跨类型重合(主问题)**:规则 i 的 skill 侧受损题集 vs harness 侧受损题集的 Jaccard
      null = 跨规则配对 Jaccard(i≠j)。它控住了集合大小与"题本身脆不脆",且只用真实数据
  4 行为层:harness 侧删除的行为足迹(AST 调用签名 Jaccard,4v4 同口径)
      —— Phase 10 发现这把尺子对**从 skill 删**是盲的(0.999×/1.003×);
         若换个位置删仍然盲,"对删除型盲"就从观察升级为性质
"""
from __future__ import annotations
import glob, itertools, json, math, os, random, sys
import numpy as np

sys.path.insert(0, "/remote-home/ziyesong/SkillTriage/scripts_ours")
import phase9_layers as P
import phase10_poscontrol as Q
import phase10_pertask as T

ST = P.ST
OUT = f"{ST}/runs/analysis/phase11"
M_TOP = 10                      # 受损题集大小(功效表按 m=10 算过)
rng = random.Random(1212)


def rates(tag, tasks):
    hit = {t: 0 for t in tasks}; tot = {t: 0 for t in tasks}
    for f in sorted(glob.glob(f"{ST}/runs/rerun/{tag}/k*/results.jsonl")):
        for line in open(f):
            r = json.loads(line); t = str(r["id"])
            if t not in hit or any(m in str(r.get("fail_reason", "")) for m in P.INFRA):
                continue
            tot[t] += 1
            hit[t] += 1 if str(r.get("hard", "0")).strip() in ("1", "1.0", "True") else 0
    return {t: (hit[t], tot[t]) for t in tasks if tot[t] > 0}


def sign_perm(deltas, n=20000):
    """符号翻转置换:H0 = 每题 Δ 的符号随机"""
    d = np.array([x for x in deltas if x != 0.0])
    if len(d) < 3: return None, None
    obs = d.mean()
    flips = np.random.default_rng(7).choice([-1.0, 1.0], size=(n, len(d)))
    null = (flips * d).mean(axis=1)
    return float(obs), float((np.abs(null) >= abs(obs)).mean())


def damaged(before, after, tasks, m=M_TOP):
    d = []
    for t in tasks:
        if t in before and t in after:
            d.append((after[t][0] / after[t][1] - before[t][0] / before[t][1], t))
    d.sort()
    return [t for _, t in d[:m]], {t: v for v, t in d}


def jac(a, b):
    a, b = set(a), set(b)
    return len(a & b) / len(a | b) if (a | b) else None


def main():
    man = json.load(open(f"{ST}/runs/x2/manifest.json"))
    tasks_all = sorted(str(json.loads(l)["id"])
                       for l in open(f"{ST}/runs/rerun/x2_init/k1/results.jsonl"))
    tasks = [t for t in tasks_all if t not in P.DIRTY]
    print(f"任务集 {len(tasks)} 题(44 剔 DIRTY 后)", flush=True)

    R = {a: rates(a, tasks) for a in man["arms"]}
    res = {"n_tasks": len(tasks), "m_top": M_TOP, "aggregate": {}, "damaged_sets": {}}

    # ---- 1 聚合层 ----
    print("\n=== 1 聚合层(每臂对它自己的 before)", flush=True)
    for arm, info in man["arms"].items():
        if info["side"] == "baseline": continue
        base = "x2_init" if info["side"] == "skill" else "x2_base"
        b, a = R[base], R[arm]
        com = [t for t in tasks if t in b and t in a]
        dd = [100 * (a[t][0] / a[t][1] - b[t][0] / b[t][1]) for t in com]
        obs, p = sign_perm(dd)
        res["aggregate"][arm] = dict(side=info["side"], rule=info["deleted_rule"], base=base,
                                     n=len(com), mean_delta_pp=round(float(np.mean(dd)), 3),
                                     sign_perm_p=round(p, 4) if p is not None else None)
        print(f"  {arm:8s}({info['side']:7s} R{info['deleted_rule']}) vs {base:8s}: "
              f"Δ={np.mean(dd):+6.2f}pp  置换 p={p}", flush=True)
    # 搬家本身中不中性
    b, a = R["x2_init"], R["x2_base"]
    com = [t for t in tasks if t in b and t in a]
    dd = [100 * (a[t][0] / a[t][1] - b[t][0] / b[t][1]) for t in com]
    obs, p = sign_perm(dd)
    res["relocation_neutrality"] = dict(mean_delta_pp=round(float(np.mean(dd)), 3),
                                        sign_perm_p=round(p, 4) if p is not None else None, n=len(com))
    print(f"  **搬家中性检验** x2_base vs x2_init: Δ={np.mean(dd):+6.2f}pp 置换 p={p}", flush=True)

    # ---- 3 跨类型重合 ----
    print(f"\n=== 3 跨类型重合(受损题集 top-{M_TOP} 的 Jaccard)", flush=True)
    S, H = {}, {}
    for i in (1, 2, 3, 4, 5):
        S[i], _ = damaged(R["x2_init"], R[f"x2_s{i}"], tasks)
        H[i], _ = damaged(R["x2_base"], R[f"x2_h{i}"], tasks)
        res["damaged_sets"][f"R{i}"] = dict(skill=S[i], harness=H[i])
    same = [jac(S[i], H[i]) for i in (1, 2, 3, 4, 5)]
    cross = [jac(S[i], H[j]) for i in (1, 2, 3, 4, 5) for j in (1, 2, 3, 4, 5) if i != j]
    print(f"  {'规则':6s} {'同规则 Jaccard':>14s}", flush=True)
    for i in (1, 2, 3, 4, 5):
        print(f"  R{i:<5d} {same[i-1]:14.3f}", flush=True)
    p_cross = (sum(1 for c in cross if c >= float(np.mean(same))) + 1) / (len(cross) + 1)
    res["cross_type"] = dict(
        same_rule_jaccard=[round(x, 4) for x in same],
        same_rule_mean=round(float(np.mean(same)), 4),
        cross_rule_mean=round(float(np.mean(cross)), 4),
        cross_rule_p95=round(float(np.percentile(cross, 95)), 4),
        p_vs_cross_rule_null=round(p_cross, 4), n_cross=len(cross),
        detect_note="功效:m=10 时 ≥30pp 有 64%、≥50pp 有 100%、≤20pp 测不出")
    print(f"  同规则均值 {np.mean(same):.3f} vs 跨规则 null 均值 {np.mean(cross):.3f} "
          f"(95 分位 {np.percentile(cross,95):.3f}),p={p_cross:.4f}", flush=True)

    # ---- 4 行为层 ----
    print("\n=== 4 行为层足迹(AST 调用签名 Jaccard,4v4 同口径)", flush=True)
    nf = Q.floor_on("x2_init", "ssb", tasks, n_rep=24)
    nfb = Q.floor_on("x2_base", "ssb", tasks, n_rep=24)
    res["behaviour"] = dict(noise_floor_init=round(nf[0], 5), noise_floor_base=round(nfb[0], 5), arms={})
    print(f"  噪声底:x2_init {nf[0]:.4f} / x2_base {nfb[0]:.4f}", flush=True)
    for i in (1, 2, 3, 4, 5):
        for side, base, f0 in (("skill", "x2_init", nf), ("harness", "x2_base", nfb)):
            arm = f"x2_{'s' if side=='skill' else 'h'}{i}"
            o = Q.observed(base, arm, "ssb", tasks, n_rep=8)
            if o is None: continue
            r = o["decision"] / f0[0]
            res["behaviour"]["arms"][arm] = dict(side=side, rule=i, ratio_decision=round(r, 3),
                                                 frac_range=round((o["decision"] - f0[0]) / (1 - f0[0]), 4))
            print(f"    R{i} {side:7s}: {r:.3f}×", flush=True)

    json.dump(res, open(f"{OUT}/section2.json", "w"), ensure_ascii=False, indent=1)
    print(f"\nsaved {OUT}/section2.json\nX2_ANALYZE_DONE", flush=True)


if __name__ == "__main__":
    main()
