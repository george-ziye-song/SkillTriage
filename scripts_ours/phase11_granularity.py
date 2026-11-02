#!/usr/bin/env python3
"""phase11 §一:判决准确率 vs 判决粒度。零 rollout,只在既有 k=8 重跑上做蒙特卡洛。

要回答的那一个问题:**在现行预算(17 题 × k=1)下,每一步判一次,判对的概率是多少?
隔几步判一次才值得判?**

协议(directives §1.1,未改):
  1. 留出:从 125 题随机抽 17 题当"模拟 gate 集",剩下 108 题当真值集(每次重抽)
  2. 判决:对那 17 题,各按 A/B 的真实通过率**各抽 1 次伯努利**,按 `cand > best`(严格大于)判
  3. 真值:A、B 在剩下 108 题上的**真实** Δ 的符号
  4. 蒙特卡洛 N 次

**必须注明的一条(directives 没写,我按 §五 补)**:真实 gate 的 17 道 selection 题
与 125 道 held-out **完全不相交**(Phase 7 §1 实测 0/17)。本模拟把 gate 集抽自
held-out 自身,等于假设"gate 看的题与真值同分布"——**这对 gate 是偏乐观的**,
所以得到的准确率是**上界**。
"""
from __future__ import annotations
import argparse, glob, json, os, re, sys
import numpy as np

sys.path.insert(0, "/remote-home/ziyesong/SkillTriage/scripts_ours")
import phase9_layers as P

ST = P.ST
OUT = f"{ST}/runs/analysis/phase11"
GATE_N = 17                      # 真实 selection split 大小(step_record 的 selection_hard 分母)


def pass_vec(tag, tasks, kdirs=None):
    """-> np.array,每题的通过率(k=8 估计);剔 infra"""
    hit = {t: 0 for t in tasks}; tot = {t: 0 for t in tasks}
    for f in sorted(glob.glob(f"{ST}/runs/rerun/{tag}/k*/results.jsonl")):
        k = int(re.search(r"/k(\d+)/", f).group(1))
        if kdirs is not None and k not in kdirs:
            continue
        for line in open(f):
            r = json.loads(line); t = str(r["id"])
            if t not in hit or any(m in str(r.get("fail_reason", "")) for m in P.INFRA):
                continue
            tot[t] += 1
            hit[t] += 1 if str(r.get("hard", "0")).strip() in ("1", "1.0", "True") else 0
    if any(tot[t] == 0 for t in tasks):
        return None
    return np.array([hit[t] / tot[t] for t in tasks], dtype=float)


def simulate(pA, pB, n_mc, rng, gate_n=GATE_N, pA_truth=None, pB_truth=None):
    """返回 (判对率, 平衡准确率用的四个计数, 接受率, 真值为正的比例)"""
    m = len(pA)
    tA = pA if pA_truth is None else pA_truth
    tB = pB if pB_truth is None else pB_truth
    perm = np.argsort(rng.random((n_mc, m)), axis=1)
    gi, ti = perm[:, :gate_n], perm[:, gate_n:]
    # gate:每题各抽 1 次伯努利
    oA = (rng.random((n_mc, m)) < pA[None, :])
    oB = (rng.random((n_mc, m)) < pB[None, :])
    sA = np.take_along_axis(oA, gi, axis=1).mean(axis=1)
    sB = np.take_along_axis(oB, gi, axis=1).mean(axis=1)
    accept = sB > sA                                     # 严格大于:平局 = 拒
    # 真值:留出的 108 题上的真实 Δ
    dt = np.take_along_axis(tB[None, :].repeat(n_mc, 0), ti, axis=1).mean(axis=1) - \
         np.take_along_axis(tA[None, :].repeat(n_mc, 0), ti, axis=1).mean(axis=1)
    pos, neg = dt > 0, dt < 0
    correct = (accept & pos) | (~accept & neg)
    usable = pos | neg
    return dict(
        acc=float(correct[usable].mean()) if usable.any() else float("nan"),
        n_pos=int(pos.sum()), n_neg=int(neg.sum()),
        tp=int((accept & pos).sum()), tn=int((~accept & neg).sum()),
        accept_rate=float(accept.mean()), frac_pos=float(pos.mean()))


def balanced(cells):
    """cells: 累加的 dict 列表 -> 原始准确率 / 平衡准确率 / 退化基线"""
    tp = sum(c["tp"] for c in cells); tn = sum(c["tn"] for c in cells)
    np_ = sum(c["n_pos"] for c in cells); nn = sum(c["n_neg"] for c in cells)
    if np_ == 0 or nn == 0:
        return None
    sens, spec = tp / np_, tn / nn
    return dict(raw=round((tp + tn) / (np_ + nn), 4), balanced=round((sens + spec) / 2, 4),
                sensitivity=round(sens, 4), specificity=round(spec, 4),
                always_reject_raw=round(nn / (np_ + nn), 4),
                always_accept_raw=round(np_ / (np_ + nn), 4), n_pos=np_, n_neg=nn)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mc", type=int, default=20000)
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    rng = np.random.default_rng(1111)

    tasks = sorted(str(json.loads(l)["id"]) for l in open(f"{ST}/runs/rerun/init/k1/results.jsonl"))
    print(f"LiveMath {len(tasks)} 题;gate 集 {GATE_N} 题 × k=1,最小刻度 {100/GATE_N:.2f} 分", flush=True)

    # ---- 状态清单 ----
    accepts = {}
    for run in ("r1", "r2", "r3"):
        accepts[run] = [json.load(open(f))["step"]
                        for f in sorted(glob.glob(f"{ST}/runs/evolve_{run}/steps/step_*/step_record.json"))
                        if json.load(open(f))["action"].startswith("accept")]
    def tag_of(run, n):
        return f"cand_{n:04d}" if run == "r1" else f"{run}_{n:04d}"

    cache, cache48 = {}, {}
    def vec(tag, half=None):
        c = cache if half is None else cache48
        key = (tag, half)
        if key not in c:
            kd = None if half is None else ({1, 2, 3, 4} if half == "lo" else {5, 6, 7, 8})
            c[key] = pass_vec(tag, tasks, kd)
        return c[key]

    pairs = []
    # (1) 单步:36 个候选 vs 它自己的 parent
    for run in ("r1", "r2", "r3"):
        for n in range(1, 13):
            pt = P.ptag("lm", run, n)
            pairs.append(dict(kind="single", run=run, a=pt, b=tag_of(run, n),
                              gap_edits=1, gap_steps=1, label=f"{run}#{n}"))
    # (2) 累积:链状态两两
    for run in ("r1", "r2", "r3"):
        states = [("init", 0, 0)] + [(tag_of(run, n), j, n) for j, n in enumerate(accepts[run], 1)]
        for i in range(len(states)):
            for j in range(i + 1, len(states)):
                ta, ja, na = states[i]; tb, jb, nb = states[j]
                pairs.append(dict(kind="cumulative", run=run, a=ta, b=tb,
                                  gap_edits=jb - ja, gap_steps=nb - na,
                                  label=f"{run}:{ja}->{jb}"))
    print(f"配对:单步 {sum(1 for p in pairs if p['kind']=='single')} 个,"
          f"累积 {sum(1 for p in pairs if p['kind']=='cumulative')} 个", flush=True)

    rows = []
    for p in pairs:
        vA, vB = vec(p["a"]), vec(p["b"])
        if vA is None or vB is None:
            print(f"  跳过 {p['label']}(缺数据)", flush=True); continue
        d_all = 100.0 * (vB.mean() - vA.mean())
        r = simulate(vA, vB, a.mc, rng)
        # 敏感性:gate 用 k1-4 估计,真值用 k5-8 估计(两侧噪声解耦)
        lA, lB, hA, hB = vec(p["a"], "lo"), vec(p["b"], "lo"), vec(p["a"], "hi"), vec(p["b"], "hi")
        ok48 = all(x is not None for x in (lA, lB, hA, hB))
        r48 = simulate(lA, lB, a.mc, rng, pA_truth=hA, pB_truth=hB) if ok48 else None
        r48s = simulate(lB, lA, a.mc, rng, pA_truth=hB, pB_truth=hA) if ok48 else None
        # 反向配对 (B,A):真实的负 Δ,用的是同一批真实逐题通过率。
        # gate 判据对调换是对称的,所以这问的还是同一个问题——"给定真实效应量 |Δ|,
        # gate 判对符号的概率是多少"——只是补上了我们数据里缺的那一半类别。
        rs = simulate(vB, vA, a.mc, rng)
        rows.append(dict(**p, delta_pp=round(d_all, 3), abs_delta=round(abs(d_all), 3),
                         **{f"mc_{k}": v for k, v in r.items()},
                         acc_split48=(round(r48["acc"], 4) if r48 else None),
                         cells=r, cells48=r48, cells_swapped=rs, cells48_swapped=r48s))
    print(f"完成 {len(rows)} 对的蒙特卡洛(每对 N={a.mc})", flush=True)

    res = dict(gate_n=GATE_N, quantum_pp=round(100 / GATE_N, 3), n_mc=a.mc,
               n_tasks=len(tasks), rows=[{k: v for k, v in r.items()
                                          if k not in ("cells", "cells48")} for r in rows],
               note="gate 集抽自 held-out 自身 → 对 gate 偏乐观,结果是上界")

    # ---- 按 |Δ| 分箱 ----
    EDGES = [0, 1.47, 2.94, 4.41, 5.88, 8.82, 11.76, 17.64, 100]
    res["by_abs_delta"] = []
    print("\n=== 按 |真实Δ| 分箱(对称集:每对连同其反向;竖线 = 最小刻度 5.88 分)", flush=True)
    for lo, hi in zip(EDGES[:-1], EDGES[1:]):
        grp = [r for r in rows if lo <= r["abs_delta"] < hi]
        if not grp: continue
        b = balanced([r["cells"] for r in grp] + [r["cells_swapped"] for r in grp])
        if not b: continue
        g48 = [r for r in grp if r["cells48"] is not None]
        b48 = balanced([r["cells48"] for r in g48] + [r["cells48_swapped"] for r in g48]) if g48 else None
        b.update(bin=f"[{lo},{hi})", n_pairs=len(grp),
                 balanced_split48=(b48["balanced"] if b48 else None))
        res["by_abs_delta"].append(b)
        print(f"  |Δ| {lo:5.2f}-{hi:<6.2f} n={len(grp):3d}  原始 {b['raw']:.3f}  "
              f"**平衡 {b['balanced']:.3f}**  (灵敏 {b['sensitivity']:.3f}/特异 {b['specificity']:.3f}) "
              f"| 4v4解耦后的平衡 {b['balanced_split48']}", flush=True)

    # ---- 按累积步数分箱 ----
    res["by_gap"] = []
    print("\n=== 按相隔的『已接受改动数』分箱(累积组,对称集)", flush=True)
    for g in range(1, 6):
        grp = [r for r in rows if r["kind"] == "cumulative" and r["gap_edits"] == g]
        if not grp: continue
        b = balanced([r["cells"] for r in grp] + [r["cells_swapped"] for r in grp])
        if not b: continue
        b.update(gap_edits=g, n_pairs=len(grp),
                 median_abs_delta=round(float(np.median([r["abs_delta"] for r in grp])), 3))
        res["by_gap"].append(b)
        print(f"  隔 {g} 个改动  n={len(grp):2d}  中位|Δ|={b['median_abs_delta']:5.2f}  "
              f"原始 {b['raw']:.3f}  **平衡 {b['balanced']:.3f}**  | 永远拒 {b['always_reject_raw']:.3f}",
              flush=True)

    # ---- 两个实测 Δ 分布上的期望准确率(§1.3 要的那句话)----
    res["by_kind"] = {}
    print("\n=== §1.3 在我们自己的 Δ 分布上", flush=True)
    for kind, lab in (("single", "单步(36)"), ("cumulative", "累积(27)")):
        grp = [r for r in rows if r["kind"] == kind]
        b = balanced([r["cells"] for r in grp])
        bs = balanced([r["cells"] for r in grp] + [r["cells_swapped"] for r in grp])
        b["balanced_symmetrized"] = bs["balanced"] if bs else None
        b.update(n_pairs=len(grp),
                 median_abs_delta=round(float(np.median([r["abs_delta"] for r in grp])), 3),
                 frac_below_quantum=round(float(np.mean([r["abs_delta"] < 100 / GATE_N
                                                         for r in grp])), 4))
        res["by_kind"][kind] = b
        print(f"  {lab}: 中位|Δ|={b['median_abs_delta']:.2f}  "
              f"**|Δ|<刻度的占比 {b['frac_below_quantum']*100:.0f}%**  "
              f"原始 {b['raw']:.3f}  平衡(自然类别) {b['balanced']:.3f}  "
              f"**平衡(对称集) {b['balanced_symmetrized']:.3f}**  | 永远拒 {b['always_reject_raw']:.3f}",
              flush=True)

    json.dump(res, open(f"{OUT}/granularity.json", "w"), ensure_ascii=False, indent=1)
    print(f"\nsaved {OUT}/granularity.json\nGRAN_DONE", flush=True)


if __name__ == "__main__":
    main()
