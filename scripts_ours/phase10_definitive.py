#!/usr/bin/env python3
"""phase10:把 SSB 的阳性对照与逐题指认改到**定案层**重做。零 rollout。

**为什么要重做(我自己 setup 里的口径错误,照实记)**:
phase10_setup.md §二 把 ②a/②b 写成 `ssb_init`(k=8 筛查层,T=0.7,09-14 采)
→ `pc_del_5/4`(09-17 采),并标"已知真值 −4.02 / −5.52 分"。
实际复算该配对得到 **−10.71 / −11.61pp**,而 −11.61pp 正是 Phase 2 记录的
**k=8 筛查层**数字;−4.02 / −5.52 来自**定案层**(k=32,独立 before)。
也就是说我把两层的真值贴错了,而且筛查层的 before 与 after 隔了 3 天、
温度也不同(T=0.7 vs 定案层 T=0.5)。

**定案层才是该拿来做阳性对照的那一层**:
  - before/after 都是 T=0.5,相邻两晚采集,配置匹配
  - before 是独立重采(不与自然 edit 共用),没有 Phase 5 §1 那个共享-before 伪影
  - 它就是 −4.02 / −5.52 这两个已确认效应所在的层
复算验证:init_full vs del5_full = −3.77pp、vs del4_full = **−5.68pp**
(后者与 Phase 2 记录的 24v24 数字 −5.68pp 逐位相同)。

本脚本另加一个 Phase 9/10 一直没做过的 null:**同一份 skill、同配置、
时间分离**的对照(init_full 的 24 个 k 目录按采集时间分成早/晚两批)。
它回答"跨 run 漂移会不会自己造出信号",这是"同 run 内 4v4"测不到的。
"""
from __future__ import annotations
import argparse, collections, glob, json, os, random, re, sys

sys.path.insert(0, "/remote-home/ziyesong/SkillTriage/scripts_ours")
import phase9_layers as P
import phase10_poscontrol as Q
import phase10_pertask as T

ST = P.ST
OUT = f"{ST}/runs/analysis/phase10"
rng = random.Random(3030)

INIT = "pcfinal/init_full"
DEL5 = "pcfinal/del5_full"
DEL4 = "pcfinal/del4_full"


def ktimes(tag):
    out = {}
    for f in glob.glob(f"{Q.base_dir(tag)}/k*/results.jsonl"):
        k = int(re.search(r"/k(\d+)/", f).group(1))
        out[k] = os.path.getmtime(f)
    return out


def split_by_time(tag, bench):
    """把同一 tag 的 k 目录按采集时间分早/晚两批,做成两个"伪 tag"(时间分离 null)"""
    per = Q.pre(tag, bench)
    ks = sorted(ktimes(tag).items(), key=lambda kv: kv[1])
    ks = [k for k, _ in ks if k in per]
    h = len(ks) // 2
    early = {i + 1: per[k] for i, k in enumerate(ks[:h])}
    late = {i + 1: per[k] for i, k in enumerate(ks[h:])}
    return early, late, ks[:h], ks[h:]


def aggd(per, ks, tasks):
    return Q.agg(per, ks, tasks)


def obs_ratio(perA, perB, tasks, bench, nf, n_rep=8):
    ka, kb = sorted(perA), sorted(perB)
    vd, vp = [], []
    for _ in range(n_rep):
        A = aggd(perA, rng.sample(ka, min(4, len(ka))), tasks)
        B = aggd(perB, rng.sample(kb, min(4, len(kb))), tasks)
        d, p, n = Q.dist_pair(A, B, bench)
        if d is not None:
            vd.append(d); vp.append(p)
    if not vd:
        return None
    md, mp = sum(vd) / len(vd), sum(vp) / len(vp)
    return dict(D_decision=round(md, 5), D_process=round(mp, 5),
                ratio_decision=round(md / nf[0], 3), ratio_process=round(mp / nf[1], 3),
                frac_range_decision=round((md - nf[0]) / (1 - nf[0]), 4),
                frac_range_process=round((mp - nf[1]) / (1 - nf[1]), 4))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--R", type=int, default=12)
    ap.add_argument("--N", type=int, default=400)
    ap.add_argument("--nulls", type=int, default=300)
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)

    per_i = Q.pre(INIT, "ssb")
    tasks = sorted(t for t in per_i[1] if t not in P.DIRTY)
    print(f"定案层任务集:{len(tasks)} 题(44 剔 DIRTY);init_full {len(per_i)} 个 k 目录", flush=True)

    nf = Q.floor_on(INIT, "ssb", tasks, n_rep=24)
    print(f"噪声底(init_full 同 run 4v4):决策 {nf[0]:.4f} / 过程 {nf[1]:.4f};"
          f"比值天花板 决策 {1/nf[0]:.2f}× / 过程 {1/nf[1]:.2f}×", flush=True)

    res = {"layer": "定案层 pcfinal/*(T=0.5,独立 before,24×44)",
           "n_tasks": len(tasks),
           "noise_floor": dict(decision=round(nf[0], 5), process=round(nf[1], 5)),
           "ratio_ceiling": dict(decision=round(1 / nf[0], 3), process=round(1 / nf[1], 3))}

    # ---- 时间分离 null:同 skill 同配置,早批 vs 晚批 ----
    early, late, ke, kl = split_by_time(INIT, "ssb")
    res["time_split_null"] = obs_ratio(early, late, tasks, "ssb", nf)
    res["time_split_null"]["k_early"] = ke
    res["time_split_null"]["k_late"] = kl
    print(f"\n[时间分离 null] init_full 早 {len(ke)} 批 vs 晚 {len(kl)} 批(同 skill 同配置):"
          f"决策 {res['time_split_null']['ratio_decision']}× 过程 "
          f"{res['time_split_null']['ratio_process']}×", flush=True)

    # ---- 阳性对照 ----
    print("\n[阳性对照 · 定案层]", flush=True)
    for tag, lab, known in ((DEL5, "del_5", "−3.77pp(本脚本复算;台账 −4.02)"),
                            (DEL4, "del_4", "−5.68pp(与 Phase 2 的 24v24 逐位相同)")):
        r = obs_ratio(per_i, Q.pre(tag, "ssb"), tasks, "ssb", nf)
        r["known_aggregate"] = known
        res[lab] = r
        print(f"  {lab}({known}): 决策 {r['ratio_decision']}×"
              f"(占可用空间 {r['frac_range_decision']*100:.1f}%) 过程 {r['ratio_process']}×", flush=True)

    # ---- 逐题指认 ----
    print("\n[逐题指认 · 定案层]", flush=True)
    res["pertask"] = {}
    for tag, lab in ((DEL5, "del_5"), (DEL4, "del_4")):
        res["pertask"][lab] = T.arm(per_i, Q.pre(tag, "ssb"), tasks, "ssb", lab, a.R, a.N)
    print("  [同口径 null 臂:同 skill 时间分离]", flush=True)
    res["pertask"]["null_time_split"] = T.arm(early, late, tasks, "ssb",
                                              "同 skill 早批 vs 晚批", a.R, a.N)

    json.dump(res, open(f"{OUT}/definitive.json", "w"), ensure_ascii=False, indent=1)
    print(f"\nsaved {OUT}/definitive.json\nDEFINITIVE_DONE", flush=True)


if __name__ == "__main__":
    main()
