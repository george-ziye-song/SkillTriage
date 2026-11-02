#!/usr/bin/env python3
"""phase10 §2.2 + §1 的追问:逐题行为层指认。零 rollout。

**为什么必须做**:§1 跑出来,LiveMath 的链终点看得见(决策层 1.27-1.41×),
但 SSB 的两个阳性对照 del_5 / del_4(已知为真,聚合 −4.02 / −5.52 分)
**在题间平均后只有 1.01×,完全看不见**。

有两种完全不同的解释,必须分开:
  (a) 这把尺子在 SSB 上是瞎的  → §1.5 的 SSB 读数作废
  (b) 尺子不瞎,是**"对 42 道题取平均"把集中在两三道题上的效应稀释了**
      → 那么该看的是逐题分布的尾巴,不是均值

本脚本用逐题检验把 (a)(b) 分开,同时这就是 directives §2.2 要的东西。

协议(directives §2.2,未改):逐题距离 + 置换检验 + BH-FDR(族=题数)
+ 同口径 4v4 null 的假阳数。

置换构造:某题有 8 条 before 轨迹、8 条 after 轨迹。
  观测 = R 次「随机 4 条 before vs 随机 4 条 after」的距离均值
  null  = 把 16 条**混池**,R 次「随机 4 条 vs 另外 4 条」的距离均值,重复 N 次
          (混池 = H0「before/after 可交换」的直接实现)
  两边都是 R 次均值,口径相同才可比。
"""
from __future__ import annotations
import argparse, collections, json, os, random, sys

sys.path.insert(0, "/remote-home/ziyesong/SkillTriage/scripts_ours")
import phase9_layers as P
import phase10_poscontrol as Q

ST = P.ST
OUT = f"{ST}/runs/analysis/phase10"
rng = random.Random(2020)


def task_layers(per, ks, t):
    """把某题在若干 k 上的层表示合并"""
    dec, proc, ok = collections.Counter(), collections.Counter(), 0
    for k in ks:
        rec = per.get(k, {}).get(t)
        if rec is None:
            continue
        dv, pv = rec
        proc.update(pv)
        if dv is None:
            continue
        if isinstance(dv, str):
            dec[dv] += 1
        else:
            dec.update(dv)
        ok += 1
    return (dec, proc, ok)


def dist(a, b, bench):
    da, pa, oa = a
    db, pb, ob = b
    if not oa or not ob:
        return None
    return P.jaccard_multiset(da, db) if bench == "ssb" else P.tv(da, db)


def obs_mean(perA, perB, t, bench, R):
    ka, kb = sorted(perA), sorted(perB)
    v = []
    for _ in range(R):
        d = dist(task_layers(perA, rng.sample(ka, 4), t),
                 task_layers(perB, rng.sample(kb, 4), t), bench)
        if d is not None:
            v.append(d)
    return sum(v) / len(v) if v else None


def perm_p(perA, perB, t, bench, R, N):
    """混池置换:16 条轨迹不分来源,随机切 4v4"""
    pool = [("A", k) for k in sorted(perA) if perA[k].get(t) is not None] + \
           [("B", k) for k in sorted(perB) if perB[k].get(t) is not None]
    if len(pool) < 8:
        return None, None
    def side(sel):
        dec, proc, ok = collections.Counter(), collections.Counter(), 0
        for src, k in sel:
            rec = (perA if src == "A" else perB)[k][t]
            dv, pv = rec
            proc.update(pv)
            if dv is None:
                continue
            if isinstance(dv, str): dec[dv] += 1
            else: dec.update(dv)
            ok += 1
        return (dec, proc, ok)
    obs = obs_mean(perA, perB, t, bench, R)
    if obs is None:
        return None, None
    hits = 0
    for _ in range(N):
        v = []
        for _ in range(R):
            s = list(pool); rng.shuffle(s)
            d = dist(side(s[:4]), side(s[4:8]), bench)
            if d is not None:
                v.append(d)
        if v and sum(v) / len(v) >= obs:
            hits += 1
    return obs, (hits + 1) / (N + 1)


def bh(pvals, alpha=0.05):
    idx = sorted(range(len(pvals)), key=lambda i: pvals[i])
    m = len(pvals); keep = set(); thr = 0
    for r, i in enumerate(idx, 1):
        if pvals[i] <= alpha * r / m:
            thr = r
    for r, i in enumerate(idx, 1):
        if r <= thr:
            keep.add(i)
    return keep


def arm(perA, perB, tasks, bench, label, R, N):
    rows, ps, ts = [], [], []
    for t in tasks:
        o, p = perm_p(perA, perB, t, bench, R, N)
        if o is None or p is None:
            continue
        rows.append(dict(task=t, obs=round(o, 5), p=round(p, 5)))
        ps.append(p); ts.append(t)
    keep = bh(ps) if ps else set()
    for i, r in enumerate(rows):
        r["bh_sig"] = i in keep
    sig = [r["task"] for r in rows if r["bh_sig"]]
    print(f"  [{label}] {len(rows)} 题受检,BH-FDR 幸存 {len(sig)} 题 {sig[:8]}", flush=True)
    return dict(n_tasks=len(rows), n_bh_sig=len(sig), sig_tasks=sig, rows=rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--R", type=int, default=12)
    ap.add_argument("--N", type=int, default=400)
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    res = {"protocol": f"逐题混池置换 N={a.N},每次内部 R={a.R} 段 4v4 取均值;BH-FDR 族=题数"}

    per_init = Q.pre("ssb_init", "ssb")
    pc_tasks = sorted(t for t in per_init.get(1, {}) if t not in P.DIRTY)
    pc_tasks = [t for t in pc_tasks if t in Q.pre("pc_del_5", "ssb").get(1, {})]
    print(f"阳性对照任务集 {len(pc_tasks)} 题", flush=True)

    print("\n=== 真实臂(阳性对照:已知为真的破坏)")
    for tag, lab in (("pc_del_5", "del_5(聚合 −4.02 分)"), ("pc_del_4", "del_4(聚合 −5.52 分)")):
        res[tag] = arm(per_init, Q.pre(tag, "ssb"), pc_tasks, "ssb", lab, a.R, a.N)

    print("\n=== 同口径 null 臂(同一份 skill 自己跟自己比,应当 0 幸存)")
    # 把 ssb_init 的 8 个 k 切成两半,当成两个"不同"的 tag
    ks = sorted(per_init); rng.shuffle(ks)
    halfA = {i + 1: per_init[k] for i, k in enumerate(ks[:4])}
    halfB = {i + 1: per_init[k] for i, k in enumerate(ks[4:8])}
    # 每侧只有 4 条,4v4 即全取 -> R 次都一样,故 R=1
    res["null_same_skill"] = arm(halfA, halfB, pc_tasks, "ssb", "同 skill 4v4 null", 1, a.N)

    print("\n=== 已确认破坏的那条 edit(ssb2#9)")
    ssb_tasks = sorted(t for t in per_init.get(1, {}) if t not in P.DIRTY)
    res["ssb2_0009"] = arm(per_init, Q.pre("ssb2_0009", "ssb"), ssb_tasks, "ssb",
                           "ssb2#9(15671/54274 已 k=64 确认)", a.R, a.N)
    for t in ("15671", "54274"):
        r = [x for x in res["ssb2_0009"]["rows"] if x["task"] == t]
        if r:
            print(f"    已确认破坏题 {t}: p={r[0]['p']} BH={r[0]['bh_sig']}", flush=True)

    json.dump(res, open(f"{OUT}/pertask.json", "w"), ensure_ascii=False, indent=1)
    print(f"\nsaved {OUT}/pertask.json\nPERTASK_DONE", flush=True)


if __name__ == "__main__":
    main()
