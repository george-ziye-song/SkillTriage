#!/usr/bin/env python3
"""phase10:在 k=64 定案层上给行为度量定检出门槛。零 rollout。

这是回答"尺子到底能看见什么"最干净的一组数据,因为两边都是 k=64、同期采集:

  runs/pc64/rerun/parent9 → cand9   2 题(15671、54274)
      **加法型** edit(ssb2#9 的 Best Practices 块),这两题是全项目仅有的
      两个 k=64 确认的单题 regression:52/64→14/64(p=7.4e-12)、38/64→22/64(p=3.8e-3)

  runs/pc64/rerun/init → del5       5 题
      **删除型**(del_5 的 top-5 候选),Phase 2 §4.1 判定 k=64 下全不显著(BH≥0.52)

于是可以直接对照:**同一把尺子,在一个已确认为真的单题破坏上看得见吗?**
并且加法型 / 删除型各给一个答案。

口径与全项目一致:4v4,噪声底 = 同一份 skill 自己 4v4。另报 k 加大后的走势
(8v8 / 16v16),用来说明"看不见"是分辨率问题还是效应本身不存在。
"""
from __future__ import annotations
import argparse, collections, glob, json, os, random, sys

sys.path.insert(0, "/remote-home/ziyesong/SkillTriage/scripts_ours")
import phase9_layers as P
import phase10_poscontrol as Q

ST = P.ST
OUT = f"{ST}/runs/analysis/phase10"
rng = random.Random(6464)


def layers(per, ks, t):
    dec, proc, ok = collections.Counter(), collections.Counter(), 0
    for k in ks:
        rec = per.get(k, {}).get(t)
        if rec is None:
            continue
        dv, pv = rec
        proc.update(pv)
        if dv is None:
            continue
        dec.update(dv); ok += 1
    return dec, proc, ok


def d_of(per_a, ks_a, per_b, ks_b, t):
    da, _pa, oa = layers(per_a, ks_a, t)
    db, _pb, ob = layers(per_b, ks_b, t)
    if not oa or not ob:
        return None
    return P.jaccard_multiset(da, db)


def pass_rate(tag, t):
    hit = tot = 0
    for f in glob.glob(f"{ST}/runs/{tag}/k*/results.jsonl"):
        for line in open(f):
            r = json.loads(line)
            if str(r["id"]) != t:
                continue
            if any(m in str(r.get("fail_reason", "")) for m in P.INFRA):
                continue
            tot += 1
            hit += 1 if str(r.get("hard", "0")).strip() in ("1", "1.0", "True") else 0
    return hit, tot


def analyse(tag_a, tag_b, label, size, R, N):
    pa, pb = Q.pre(tag_a, "ssb"), Q.pre(tag_b, "ssb")
    ka, kb = sorted(pa), sorted(pb)
    tasks = sorted(set(pa[ka[0]]) & set(pb[kb[0]]))
    out = []
    for t in tasks:
        obs = [d_of(pa, rng.sample(ka, size), pb, rng.sample(kb, size), t) for _ in range(R)]
        obs = [x for x in obs if x is not None]
        if not obs:
            continue
        mo = sum(obs) / len(obs)
        # 同 skill null:两侧都从 parent 抽,不相交
        nul = []
        for _ in range(N):
            s = list(ka); rng.shuffle(s)
            v = d_of(pa, s[:size], pa, s[size:2 * size], t)
            if v is not None:
                nul.append(v)
        if not nul:
            continue
        mn = sum(nul) / len(nul)
        p95 = sorted(nul)[int(0.95 * (len(nul) - 1))]
        pval = (sum(1 for x in nul if x >= mo) + 1) / (len(nul) + 1)
        ha, ta_ = pass_rate(tag_a.replace("pcfinal/", "pcfinal/"), t)
        hb, tb_ = pass_rate(tag_b, t)
        out.append(dict(task=t, size=size, obs=round(mo, 4), null_mean=round(mn, 4),
                        ratio=round(mo / mn, 3) if mn else None,
                        null_p95=round(p95, 4), p_vs_null=round(pval, 4),
                        pass_before=f"{ha}/{ta_}", pass_after=f"{hb}/{tb_}",
                        delta_pp=round(100 * (hb / tb_ - ha / ta_), 2) if ta_ and tb_ else None))
    print(f"  [{label} · {size}v{size}]", flush=True)
    for r in out:
        print(f"    题 {r['task']}: 通过 {r['pass_before']}→{r['pass_after']}"
              f"({r['delta_pp']:+.1f}pp) | 行为距离 {r['obs']:.4f} vs null {r['null_mean']:.4f}"
              f" = {r['ratio']}× | p={r['p_vs_null']}", flush=True)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--R", type=int, default=40)
    ap.add_argument("--N", type=int, default=400)
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    res = {"note": "k=64 定案层;口径 4v4 为主,另报 8v8/16v16 走势"}

    PAIRS = [("pc64/rerun/parent9", "pc64/rerun/cand9", "加法型 ssb2#9(两题已 k=64 确认破坏)"),
             ("pc64/rerun/init", "pc64/rerun/del5", "删除型 del_5(top-5 候选)")]
    for size in (4, 8, 16):
        print(f"\n=== 口径 {size}v{size}", flush=True)
        for ta, tb, lab in PAIRS:
            res[f"{lab}|{size}"] = analyse(ta, tb, lab, size, a.R, a.N)

    json.dump(res, open(f"{OUT}/k64.json", "w"), ensure_ascii=False, indent=1)
    print(f"\nsaved {OUT}/k64.json\nK64_DONE", flush=True)


if __name__ == "__main__":
    main()
