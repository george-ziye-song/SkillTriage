#!/usr/bin/env python3
"""phase11 §三 搭车项:用**两侧都新鲜、同时段**的数据重做 ssb2#9 的逐题指认。

Phase 10 §7.1 在 k=8 筛查层上得到 ssb2#9 有 **52/253 道题过 BH**,但当时
before(`ssb_init`,09-14)与 after(`ssb2_0009`,09-17)隔了 3 天,而同一层上
del_5 的 6 道假阳正是这么来的 —— 所以那 52 只能当**上界**。

本轮臂C(`x3_init`)与臂D(`x3_cand9`)在同一时段、用各自独占的 server 采集,
before/after 时间匹配。于是可以判定那 52 是真是假。

同时给三个对照:
  ① 新 before × 新 after   (时间匹配,主判据)
  ② 旧 before × 旧 after   (Phase 10 的口径,复现 52)
  ③ 新 before × 旧 after   (只换 before,看 before 侧贡献多少)
  null:新 before 自比 4v4(按采集时间早/晚对分)
"""
from __future__ import annotations
import glob, json, os, sys
import numpy as np

sys.path.insert(0, "/remote-home/ziyesong/SkillTriage/scripts_ours")
import phase9_layers as P
import phase10_poscontrol as Q
import phase10_pertask as T

ST = P.ST
OUT = f"{ST}/runs/analysis/phase11"


def passrate(tag, tasks):
    h = {t: 0 for t in tasks}; n = {t: 0 for t in tasks}
    for f in glob.glob(f"{ST}/runs/rerun/{tag}/k*/results.jsonl"):
        for l in open(f):
            r = json.loads(l); t = str(r["id"])
            if t not in h or any(m in str(r.get("fail_reason", "")) for m in P.INFRA):
                continue
            n[t] += 1
            h[t] += 1 if str(r.get("hard", "0")).strip() in ("1", "1.0", "True") else 0
    return {t: (h[t], n[t]) for t in tasks if n[t]}


def main():
    os.makedirs(OUT, exist_ok=True)
    tasks = sorted(str(json.loads(l)["id"])
                   for l in open(f"{ST}/runs/rerun/x3_init/k1/results.jsonl"))
    tasks = [t for t in tasks if t not in P.DIRTY]
    print(f"{len(tasks)} 题(280 剔 DIRTY 后)", flush=True)

    res = {"n_tasks": len(tasks), "arms": {}}
    # ---- 聚合层:四种配对 ----
    print("\n=== 聚合 Δ", flush=True)
    for lab, b, a in (("①新before × 新after(时间匹配)", "x3_init", "x3_cand9"),
                      ("②旧before × 旧after(Phase10 口径)", "ssb_init", "ssb2_0009"),
                      ("③新before × 旧after", "x3_init", "ssb2_0009"),
                      ("④旧before × 新after", "ssb_init", "x3_cand9")):
        if not os.path.isdir(f"{ST}/runs/rerun/{a}") or not os.path.isdir(f"{ST}/runs/rerun/{b}"):
            print(f"  {lab}: 数据未齐"); continue
        B, A = passrate(b, tasks), passrate(a, tasks)
        com = [t for t in tasks if t in B and t in A]
        d = [100 * (A[t][0] / A[t][1] - B[t][0] / B[t][1]) for t in com]
        res["arms"][lab] = dict(before=b, after=a, n=len(com),
                                mean_delta_pp=round(float(np.mean(d)), 3))
        print(f"  {lab}: Δ={np.mean(d):+6.2f}pp (n={len(com)})", flush=True)

    # ---- 逐题层 ----
    print("\n=== 逐题混池置换 + BH-FDR", flush=True)
    res["pertask"] = {}
    pairs = [("①时间匹配", "x3_init", "x3_cand9"),
             ("②Phase10 口径", "ssb_init", "ssb2_0009"),
             ("③只换 before", "x3_init", "ssb2_0009")]
    for lab, b, a in pairs:
        if not os.path.isdir(f"{ST}/runs/rerun/{a}"): continue
        res["pertask"][lab] = T.arm(Q.pre(b, "ssb"), Q.pre(a, "ssb"), tasks, "ssb", lab, 12, 400)
    # null:新 before 自比(按采集时间早/晚对分)
    per = Q.pre("x3_init", "ssb")
    order = sorted(per, key=lambda k: os.path.getmtime(f"{ST}/runs/rerun/x3_init/k{k}/results.jsonl"))
    h = len(order) // 2
    early = {i + 1: per[k] for i, k in enumerate(order[:h])}
    late = {i + 1: per[k] for i, k in enumerate(order[h:])}
    print("  [同口径 null:新 before 早/晚对分]", flush=True)
    res["pertask"]["null_time_split"] = T.arm(early, late, tasks, "ssb", "x3_init 早vs晚", 1, 400)

    # ---- 两个已 k=64 确认的题单独看 ----
    res["confirmed_tasks"] = {}
    for lab in ("①时间匹配", "②Phase10 口径"):
        if lab not in res["pertask"]: continue
        rows = {r["task"]: r for r in res["pertask"][lab]["rows"]}
        res["confirmed_tasks"][lab] = {t: rows.get(t) for t in ("15671", "54274")}
        for t in ("15671", "54274"):
            r = rows.get(t)
            if r: print(f"    {lab} 已确认题 {t}: p={r['p']} BH={r['bh_sig']}", flush=True)

    json.dump(res, open(f"{OUT}/section3_ssb29.json", "w"), ensure_ascii=False, indent=1)
    print(f"\nsaved {OUT}/section3_ssb29.json\nX3_SSB29_DONE", flush=True)


if __name__ == "__main__":
    main()
