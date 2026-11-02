#!/usr/bin/env python3
"""phase11 §1.5 的**补救版**:不做任何逐题合成,只用真实的累积链状态配对。

**为什么要补救**:第一版(phase11_budget.py)用"逐题 Δ 相加再截断到 [0,1]"合成打包候选。
实测证明这个假设**自己制造收益**:停滞期候选池均值 −0.276pp,理论 12 步应是 −3.31pp,
不截断实测 −3.20pp(吻合),**一截断就变成 +16.22pp**——凭空多出 19.5pp。
原因:LiveMath 有 36% 的题 init 就是 0/8,负 Δ 被 0 截住不亏、正 Δ 照拿。
→ 第一版的绝对数字不可用,已作废,只保留"发现这个缺陷"本身。

**补救思路**:打包候选不再合成,直接取**真实存在的链状态对**(相隔 m 个已接受改动)。
每个对的逐题通过率都是实测的,不需要任何合成模型。
  每 m 步判一次 → 12/m 次判决,预算守恒给出每次 17 题 × k=m
  每次判决的期望收益 = P(接受) × 真实 Δ
  全程期望 = (12/m) × 该期望

**仍然带的一条偏倚(必须写明,不能消除)**:真实累积对全部来自**已经被接受下来的链**,
是幸存者。新鲜打包的 Δ 分布一定比它差。所以本节给的是**上界**。
"""
from __future__ import annotations
import glob, json, os, sys
import numpy as np

sys.path.insert(0, "/remote-home/ziyesong/SkillTriage/scripts_ours")
import phase9_layers as P
import phase11_granularity as G

ST = P.ST
OUT = f"{ST}/runs/analysis/phase11"
GATE_N, N_STEPS = 17, 12
BUDGET = N_STEPS * GATE_N


def p_accept(vA, vB, k, rng, n_mc=20000):
    m = len(vA)
    perm = np.argsort(rng.random((n_mc, m)), axis=1)[:, :GATE_N]
    a = np.take_along_axis(vA[None, :].repeat(n_mc, 0), perm, axis=1)
    b = np.take_along_axis(vB[None, :].repeat(n_mc, 0), perm, axis=1)
    sa = (rng.random((n_mc, GATE_N, k)) < a[:, :, None]).mean(axis=(1, 2))
    sb = (rng.random((n_mc, GATE_N, k)) < b[:, :, None]).mean(axis=(1, 2))
    return float((sb > sa).mean())


def main():
    os.makedirs(OUT, exist_ok=True)
    rng = np.random.default_rng(3333)
    tasks = sorted(str(json.loads(l)["id"]) for l in open(f"{ST}/runs/rerun/init/k1/results.jsonl"))
    accepts = {r: [json.load(open(f))["step"]
                   for f in sorted(glob.glob(f"{ST}/runs/evolve_{r}/steps/step_*/step_record.json"))
                   if json.load(open(f))["action"].startswith("accept")] for r in ("r1", "r2", "r3")}
    vec = {}
    def V(t):
        if t not in vec: vec[t] = G.pass_vec(t, tasks)
        return vec[t]

    pairs = []
    for run in ("r1", "r2", "r3"):
        tg = lambda n: f"cand_{n:04d}" if run == "r1" else f"{run}_{n:04d}"
        states = [("init", 0)] + [(tg(n), j) for j, n in enumerate(accepts[run], 1)]
        for i in range(len(states)):
            for j in range(i + 1, len(states)):
                (ta, ja), (tb, jb) = states[i], states[j]
                a, b = V(ta), V(tb)
                if a is None or b is None: continue
                pairs.append(dict(run=run, gap=jb - ja, a=ta, b=tb,
                                  delta_pp=100.0 * float(b.mean() - a.mean()), vA=a, vB=b))
    print(f"真实累积配对 {len(pairs)} 个", flush=True)

    res = {"note": "只用真实链状态对,无逐题合成;幸存者偏倚 → 上界",
           "superseded": "phase11_budget.py 的绝对数字因截断伪影作废", "rows": []}
    print(f"\n{'每m步':>6s} {'判决次数':>8s} {'k':>3s} {'n对':>4s} {'中位Δ':>8s} "
          f"{'P(接受)':>9s} {'每次期望收益':>12s} {'全程期望':>10s}", flush=True)
    for m in (1, 2, 3, 4):
        n_dec = N_STEPS // m
        k = BUDGET // (n_dec * GATE_N)
        grp = [p for p in pairs if p["gap"] == m]
        if not grp: continue
        pa = [p_accept(p["vA"], p["vB"], k, rng) for p in grp]
        per = float(np.mean([q * p["delta_pp"] for q, p in zip(pa, grp)]))
        row = dict(every_m=m, n_decisions=n_dec, k=k, n_pairs=len(grp),
                   median_delta=round(float(np.median([p["delta_pp"] for p in grp])), 3),
                   mean_p_accept=round(float(np.mean(pa)), 4),
                   gain_per_decision=round(per, 3), total_expected=round(n_dec * per, 3))
        res["rows"].append(row)
        print(f"{m:6d} {n_dec:8d} {k:3d} {len(grp):4d} {row['median_delta']:8.2f} "
              f"{row['mean_p_accept']:9.3f} {per:12.3f} {row['total_expected']:10.2f}", flush=True)

    json.dump(res, open(f"{OUT}/budget_realpairs.json", "w"), ensure_ascii=False, indent=1)
    print(f"\nsaved {OUT}/budget_realpairs.json\nBUDGET2_DONE", flush=True)


if __name__ == "__main__":
    main()
