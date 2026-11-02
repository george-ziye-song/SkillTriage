#!/usr/bin/env python3
"""phase11 §1.5:固定预算下的判决粒度重分配。**本项引入建模假设,与 §1.2/§1.3 分开报。**

固定总预算 204 个 rollout(= 现行 12 步 × 17 题 × k=1)。
每 m 步判一次 → 判决 12/m 次,每次可用 17 题 × k,预算守恒给出 k = m。

**明确写出的三条假设**(directives §1.5 要求):
  A1 分数可加:把 m 个候选打包后的总 Δ = 各自 Δ 之和。
     —— 这一条在我们的链上是**精确成立**的(每步 Δ 都是对自己 parent 测的,累积即望远镜求和,
        实测 11 个链状态差全为 0.00),但那是构造使然;用在**反事实**的打包上仍是假设。
  A2 逐题可加:打包后每题通过率 = 基线 + 各 edit 的逐题 Δ 之和,再截断到 [0,1]。
     —— 这条**没有**数据支持,是纯建模。§做了敏感性:换成"按总 Δ 缩放最大那个 edit 的逐题形状"重跑。
  A3 候选独立同分布:每步的候选从 36 个实测单步 edit 里有放回抽取,与历史无关。
     —— 真实 optimizer 会依赖历史,这条必然偏乐观/偏简化。

三条退化基线必带(Phase 3/4 的教训):always-accept / always-reject / 随机判决。
"""
from __future__ import annotations
import argparse, glob, json, os, sys
import numpy as np

sys.path.insert(0, "/remote-home/ziyesong/SkillTriage/scripts_ours")
import phase9_layers as P
import phase11_granularity as G

ST = P.ST
OUT = f"{ST}/runs/analysis/phase11"
GATE_N = 17
N_STEPS = 12
BUDGET = N_STEPS * GATE_N        # 204 个 rollout


def gate_decide(best, cand, k, rng, n_runs):
    """17 题 × k 次采样,严格大于才收。best/cand 为逐题通过率 (n_runs, m)"""
    n_runs_, m = best.shape
    perm = np.argsort(rng.random((n_runs_, m)), axis=1)[:, :GATE_N]
    bs = np.take_along_axis(best, perm, axis=1)
    cs = np.take_along_axis(cand, perm, axis=1)
    sb = (rng.random((n_runs_, GATE_N, k)) < bs[:, :, None]).mean(axis=(1, 2))
    sc = (rng.random((n_runs_, GATE_N, k)) < cs[:, :, None]).mean(axis=(1, 2))
    return sc > sb


def run_policy(init, deltas, m, policy, rng, n_runs, shape_mode="additive"):
    n_dec = N_STEPS // m
    k = BUDGET // (n_dec * GATE_N)
    best = np.repeat(init[None, :], n_runs, axis=0)
    npool, ntask = deltas.shape
    for _ in range(n_dec):
        idx = rng.integers(0, npool, size=(n_runs, m))
        bundle = deltas[idx].sum(axis=1)                       # A2:逐题可加
        if shape_mode == "scaled_max":
            # 敏感性:形状只取该包里 |总Δ| 最大的那个 edit,再整体缩放到包的总 Δ
            tot = bundle.mean(axis=1, keepdims=True)
            big = deltas[idx[np.arange(n_runs),
                             np.abs(deltas[idx].mean(axis=2)).argmax(axis=1)]]
            sc = np.divide(tot, big.mean(axis=1, keepdims=True),
                           out=np.zeros_like(tot), where=np.abs(big.mean(axis=1, keepdims=True)) > 1e-9)
            bundle = big * sc
        cand = np.clip(best + bundle, 0.0, 1.0)
        if policy == "gate":
            acc = gate_decide(best, cand, k, rng, n_runs)
        elif policy == "accept":
            acc = np.ones(n_runs, bool)
        elif policy == "reject":
            acc = np.zeros(n_runs, bool)
        else:                                                   # random
            acc = rng.random(n_runs) < 0.5
        best = np.where(acc[:, None], cand, best)
    return 100.0 * (best.mean(axis=1) - init.mean())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=4000)
    ap.add_argument("--phase", choices=("all", "growth", "stall"), default="all",
                    help="候选池限定在生长期/停滞期(phase4 判据:首个连续两步 reject 之后为停滞期)")
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    rng = np.random.default_rng(2222)

    tasks = sorted(str(json.loads(l)["id"]) for l in open(f"{ST}/runs/rerun/init/k1/results.jsonl"))
    init = G.pass_vec("init", tasks)

    # 36 个实测单步 edit 的逐题 Δ 向量(真实数据)
    # phase4 阶段判据:首个「连续两步 reject」起为停滞期 → r1 生长 1-4 / r2 1-5 / r3 1-2
    GROWTH_MAX = {"r1": 4, "r2": 5, "r3": 2}
    D = []
    for run in ("r1", "r2", "r3"):
        for n in range(1, 13):
            if a.phase == "growth" and n > GROWTH_MAX[run]:
                continue
            if a.phase == "stall" and n <= GROWTH_MAX[run]:
                continue
            pt = P.ptag("lm", run, n)
            ct = f"cand_{n:04d}" if run == "r1" else f"{run}_{n:04d}"
            vA, vB = G.pass_vec(pt, tasks), G.pass_vec(ct, tasks)
            if vA is not None and vB is not None:
                D.append(vB - vA)
    deltas = np.array(D)
    print(f"[阶段={a.phase}] 候选池 {len(deltas)} 个实测单步 edit;逐题 Δ 的总体均值 "
          f"{100*deltas.mean():+.3f}pp,正向占 {100*np.mean(deltas.mean(axis=1)>0):.0f}%", flush=True)
    print(f"预算 {BUDGET} rollout;init 通过率 {100*init.mean():.2f}%\n", flush=True)

    res = dict(budget=BUDGET, n_steps=N_STEPS, gate_n=GATE_N, n_runs=a.runs,
               assumptions=["A1 分数可加(链上精确,反事实打包上是假设)",
                            "A2 逐题可加 + 截断[0,1](无数据支持,已做敏感性)",
                            "A3 候选 i.i.d. 抽自 36 个实测单步 edit"],
               pool=dict(n=len(deltas), mean_pp=round(100 * float(deltas.mean()), 3),
                         frac_positive=round(float(np.mean(deltas.mean(axis=1) > 0)), 3)),
               policies=[])
    for mode in ("additive", "scaled_max"):
        print(f"=== 逐题合成方式 = {mode}" + ("(主)" if mode == "additive" else "(敏感性)"), flush=True)
        for m in (1, 2, 3, 4, 6, 12):
            n_dec = N_STEPS // m
            k = BUDGET // (n_dec * GATE_N)
            row = dict(mode=mode, every_m_steps=m, n_decisions=n_dec, k_per_task=k)
            for pol in ("gate", "accept", "reject", "random"):
                g = run_policy(init, deltas, m, pol, rng, a.runs, mode)
                row[pol] = dict(mean=round(float(g.mean()), 3), sd=round(float(g.std()), 3),
                                p25=round(float(np.percentile(g, 25)), 3),
                                p75=round(float(np.percentile(g, 75)), 3))
            res["policies"].append(row)
            print(f"  每 {m:2d} 步判一次({n_dec:2d} 次判决 × 17 题 × k={k:2d}): "
                  f"**gate {row['gate']['mean']:+6.2f}pp** | 全收 {row['accept']['mean']:+6.2f} "
                  f"| 全拒 {row['reject']['mean']:+5.2f} | 随机 {row['random']['mean']:+6.2f}", flush=True)
        print(flush=True)

    res["phase"] = a.phase
    fn = f"{OUT}/budget_{a.phase}.json"
    json.dump(res, open(fn, "w"), ensure_ascii=False, indent=1)
    print(f"saved {fn}\nBUDGET_DONE", flush=True)


if __name__ == "__main__":
    main()
