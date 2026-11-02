#!/usr/bin/env python3
"""phase10 §1:行为度量的阳性对照(假阴性校准)+ §1.3 三个补报的数。零 rollout。

Phase 9 §1.5 报了"观测距离落在噪声底的 1.00-1.09 倍",但**从没验证过这把尺子
看不看得见一个已知为真的大变化**。不验证,1.00-1.09× 就无法与"度量对什么都不
敏感"区分开。本脚本拿三个已知为真、量级已知的变化去喂同一把尺子。

度量与口径直接 import phase9_layers,**不复制不改写**,保证数字与 Phase 9 可比:
观测与噪声底都用 4v4,各重复若干次取均值。

**我按 directives §五 补的一条口径**:每个对照的噪声底必须在**它自己的任务集**
上重算(①125 题、②那 44 题、③该单题)。拿 280 题的噪声底去量 44 题的效应是
不同口径。
"""
from __future__ import annotations
import argparse, collections, glob, json, os, random, re, sys

sys.path.insert(0, "/remote-home/ziyesong/SkillTriage/scripts_ours")
import phase9_layers as P

ST = P.ST
rng = random.Random(1010)
OUT = f"{ST}/runs/analysis/phase10"

# ---------------- 预计算:每个 (tag,k) 每题的层表示,只做一次 ----------------
_PRE = {}


def base_dir(tag):
    """tag 可以是 runs/rerun 下的名字,也可以是 'pcfinal/del5_full' 这样的相对路径
    (定案层不在 runs/rerun 下)"""
    d = f"{ST}/runs/rerun/{tag}"
    return d if os.path.isdir(d) else f"{ST}/runs/{tag}"


def pre(tag, bench):
    """-> {k: {task: (decision_repr, process_counter)}}  decision 对 ssb 可能是 None(语法错)"""
    if (tag, bench) in _PRE:
        return _PRE[(tag, bench)]
    per = {}
    for f in sorted(glob.glob(f"{base_dir(tag)}/k*/results.jsonl"),
                    key=lambda p: int(re.search(r"/k(\d+)/", p).group(1))):
        k = int(re.search(r"/k(\d+)/", f).group(1))
        kd = os.path.dirname(f)
        d = {}
        for line in open(f):
            r = json.loads(line)
            t = str(r["id"])
            if any(m in str(r.get("fail_reason", "")) for m in P.INFRA):
                continue
            if bench == "ssb":
                cp = f"{kd}/predictions/{t}/code.py"
                code = open(cp, errors="ignore").read() if os.path.exists(cp) else ""
                d[t] = (P.ssb_decision(code), P.ssb_process(code))
            else:
                d[t] = (P.lm_decision(r), P.lm_process(r))
        per[k] = d
    _PRE[(tag, bench)] = per
    return per


def agg(per, ks, tasks):
    """把若干个 k 的层表示按题合并 -> {task: (decision_counter_or_None, process_counter)}"""
    out = {}
    for t in tasks:
        dec = collections.Counter()
        proc = collections.Counter()
        ok = 0
        seen = False
        for k in ks:
            rec = per.get(k, {}).get(t)
            if rec is None:
                continue
            seen = True
            dv, pv = rec
            proc.update(pv)
            if dv is None:
                continue
            if isinstance(dv, str):
                dec[dv] += 1
                ok += 1
            else:
                dec.update(dv)
                ok += 1
        if seen and ok:
            out[t] = (dec, proc)
    return out


def dist_pair(A, B, bench):
    """A/B 为 agg 的输出,返回 (决策层均距, 过程层均距, 用到的题数)"""
    dds, dps = [], []
    for t in set(A) & set(B):
        da, pa = A[t]
        db, pb = B[t]
        dd = P.jaccard_multiset(da, db) if bench == "ssb" else P.tv(da, db)
        dp = P.js(pa, pb)
        if dd is not None and dp is not None:
            dds.append(dd)
            dps.append(dp)
    if not dds:
        return None, None, 0
    return sum(dds) / len(dds), sum(dps) / len(dps), len(dds)


def observed(tagA, tagB, bench, tasks, n_rep=8):
    """观测距离:两侧各随机取 4 个 k 目录,重复 n_rep 次取均值(与噪声底同口径)"""
    pa, pb = pre(tagA, bench), pre(tagB, bench)
    ka_all, kb_all = sorted(pa), sorted(pb)
    vd, vp, nt = [], [], 0
    for _ in range(n_rep):
        A = agg(pa, rng.sample(ka_all, min(4, len(ka_all))), tasks)
        B = agg(pb, rng.sample(kb_all, min(4, len(kb_all))), tasks)
        d, p, n = dist_pair(A, B, bench)
        if d is None:
            continue
        vd.append(d); vp.append(p); nt = n
    if not vd:
        return None
    return dict(decision=sum(vd) / len(vd), process=sum(vp) / len(vp), n_tasks=nt)


def floor_on(tag, bench, tasks, n_rep=12, size=4):
    """噪声底:同一份 skill 的轨迹拆成**不相交的 size v size**,重复 n_rep 次取均值。

    size 固定为 4:有些 tag(定案层 pcfinal/*)有 24 个 k 目录,若按"对半分"就会
    变成 12v12,与观测的 4v4 不同口径——样本越多距离越小,比值会被系统性压低。
    """
    per = pre(tag, bench)
    ks_all = sorted(per)
    h = min(size, len(ks_all) // 2)
    vd, vp = [], []
    for _ in range(n_rep):
        ks = list(ks_all); rng.shuffle(ks)
        A = agg(per, ks[:h], tasks); B = agg(per, ks[h:2 * h], tasks)
        d, p, _n = dist_pair(A, B, bench)
        if d is None:
            continue
        vd.append(d); vp.append(p)
    return (sum(vd) / len(vd) if vd else None, sum(vp) / len(vp) if vp else None)


def floor_null_dist(tag, bench, tasks, n_outer, n_inner=8):
    """§1.3(2b):与观测同构的 null —— 每次也是 8 段 4v4 取均值,重复 n_outer 次。
    观测值抖动已被 √8 压过,只有同构的 null 才和它可比。"""
    per = pre(tag, bench)
    ks_all = sorted(per)
    h = min(4, len(ks_all) // 2)          # 同 floor_on:固定 4v4,不随 k 目录数变
    outs_d, outs_p, singles_d, singles_p = [], [], [], []
    for _ in range(n_outer):
        vd, vp = [], []
        for _ in range(n_inner):
            ks = list(ks_all); rng.shuffle(ks)
            A = agg(per, ks[:h], tasks); B = agg(per, ks[h:2 * h], tasks)
            d, p, _n = dist_pair(A, B, bench)
            if d is None:
                continue
            vd.append(d); vp.append(p)
        if not vd:
            continue
        singles_d += vd; singles_p += vp
        outs_d.append(sum(vd) / len(vd)); outs_p.append(sum(vp) / len(vp))
    return outs_d, outs_p, singles_d, singles_p


def q(v, p):
    if not v:
        return None
    s = sorted(v)
    i = min(len(s) - 1, max(0, int(round(p * (len(s) - 1)))))
    return s[i]


def summ(v):
    if not v:
        return None
    s = sorted(v)
    return dict(min=round(s[0], 4), q1=round(q(s, .25), 4), median=round(q(s, .5), 4),
                q3=round(q(s, .75), 4), max=round(s[-1], 4), n=len(s))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--nulls", type=int, default=300)
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    res = {"note": "观测与噪声底同口径 4v4;每个对照的噪声底在它自己的任务集上重算"}

    # ======== 任务集 ========
    lm_tasks = sorted(pre("init", "lm")[1].keys())
    ssb_all = sorted(t for t in pre("ssb_init", "ssb")[1].keys() if t not in P.DIRTY)
    pc_tasks = sorted(t for t in pre("pc_del_5", "ssb")[1].keys() if t not in P.DIRTY)
    print(f"任务集:LiveMath {len(lm_tasks)} 题;SSB {len(ssb_all)} 题(已剔 DIRTY);"
          f"阳性对照 {len(pc_tasks)} 题(44 题剔 DIRTY 后)", flush=True)
    res["task_sets"] = dict(livemath=len(lm_tasks), ssb=len(ssb_all), pc=len(pc_tasks))

    # ======== 噪声底(各自任务集) ========
    nf = {}
    nf["lm"] = floor_on("init", "lm", lm_tasks)
    nf["ssb"] = floor_on("ssb_init", "ssb", ssb_all)
    nf["pc"] = floor_on("ssb_init", "ssb", pc_tasks)
    for k, (d, p) in nf.items():
        print(f"噪声底[{k}]:决策 {d:.4f} / 过程 {p:.4f}", flush=True)
    res["noise_floor"] = {k: dict(decision=round(d, 5), process=round(p, 5)) for k, (d, p) in nf.items()}
    res["ratio_ceiling"] = {k: dict(decision=round(1.0 / d, 3), process=round(1.0 / p, 3))
                            for k, (d, p) in nf.items()}

    # ======== §1.2 阳性对照 ========
    CONTROLS = [
        ("①a LiveMath r1 init→链终点", "init", "cand_0004", "lm", lm_tasks, "lm"),
        ("①b LiveMath r2 init→链终点", "init", "r2_0008", "lm", lm_tasks, "lm"),
        ("①c LiveMath r3 init→链终点", "init", "r3_0006", "lm", lm_tasks, "lm"),
        ("②a SSB del_5", "ssb_init", "pc_del_5", "ssb", pc_tasks, "pc"),
        ("②b SSB del_4", "ssb_init", "pc_del_4", "ssb", pc_tasks, "pc"),
        ("②c SSB ssb2#9(全题)", "ssb_init", "ssb2_0009", "ssb", ssb_all, "ssb"),
    ]
    rows = []
    for lab, ta, tb, bench, tasks, nfk in CONTROLS:
        o = observed(ta, tb, bench, tasks, n_rep=8)
        if o is None:
            print(f"  {lab}: 无数据", flush=True); continue
        d0, p0 = nf[nfk]
        rd, rp = o["decision"] / d0, o["process"] / p0
        # 占「噪声底→上界1.0」可用空间的比例
        fd = (o["decision"] - d0) / (1.0 - d0)
        fp = (o["process"] - p0) / (1.0 - p0)
        rows.append(dict(label=lab, before=ta, after=tb, bench=bench, n_tasks=o["n_tasks"],
                         D_decision=round(o["decision"], 5), D_process=round(o["process"], 5),
                         ratio_decision=round(rd, 3), ratio_process=round(rp, 3),
                         frac_range_decision=round(fd, 4), frac_range_process=round(fp, 4)))
        print(f"  {lab}: 决策 {rd:.2f}×(占可用空间 {fd*100:.1f}%) "
              f"过程 {rp:.2f}×(占 {fp*100:.1f}%) [{o['n_tasks']} 题]", flush=True)
    res["positive_controls"] = rows

    # ======== ③ 单题 ========
    print("\n③ 单题(ssb2#9 的两道已确认破坏题):", flush=True)
    per_i, per_c = pre("ssb_init", "ssb"), pre("ssb2_0009", "ssb")
    single = []
    for t in ("15671", "54274"):
        obs_d, obs_p = [], []
        for _ in range(200):
            A = agg(per_i, rng.sample(sorted(per_i), 4), [t])
            B = agg(per_c, rng.sample(sorted(per_c), 4), [t])
            d, p, n = dist_pair(A, B, "ssb")
            if d is not None:
                obs_d.append(d); obs_p.append(p)
        nul_d, nul_p = [], []
        for _ in range(200):
            ks = sorted(per_i); rng.shuffle(ks)
            A = agg(per_i, ks[:4], [t]); B = agg(per_i, ks[4:8], [t])
            d, p, n = dist_pair(A, B, "ssb")
            if d is not None:
                nul_d.append(d); nul_p.append(p)
        if not obs_d or not nul_d:
            print(f"  {t}: 数据不足"); continue
        md, mn = sum(obs_d) / len(obs_d), sum(nul_d) / len(nul_d)
        p95 = q(nul_d, .95)
        single.append(dict(task=t, obs_decision=summ(obs_d), null_decision=summ(nul_d),
                           ratio=round(md / mn, 3) if mn else None,
                           null_p95=round(p95, 4) if p95 is not None else None,
                           obs_above_null_p95=round(
                               sum(1 for x in obs_d if p95 is not None and x > p95) / len(obs_d), 3)))
        print(f"  {t}: 观测决策层均 {md:.4f} vs 同题 null 均 {mn:.4f}(比值 {md/mn:.2f}×);"
              f"null 95 分位 {p95:.4f},观测超过它的比例 {single[-1]['obs_above_null_p95']:.2f}", flush=True)
    res["single_task"] = single

    # ======== §1.3(1) 自然 edit 全分布(直接取 Phase 9 已算好的) ========
    L = json.load(open(f"{ST}/runs/analysis/phase9/layers.json"))
    nat = {}
    for bench, name in (("livemath", "LiveMath"), ("ssb", "SSB")):
        rws = L[bench]["rows"]
        nat[bench] = dict(decision=summ([r["ratio_decision"] for r in rws]),
                          process=summ([r["ratio_process"] for r in rws]))
        print(f"\n§1.3(1) {name} 自然 edit 比值分布:")
        print(f"  决策 {nat[bench]['decision']}")
        print(f"  过程 {nat[bench]['process']}", flush=True)
    res["natural_edit_distribution"] = nat

    # ======== §1.3(2) 噪声底自己的离散度 ========
    print(f"\n§1.3(2) 噪声底离散度(outer={a.nulls}):", flush=True)
    nulls = {}
    for key, tag, bench, tasks in (("lm", "init", "lm", lm_tasks),
                                   ("ssb", "ssb_init", "ssb", ssb_all)):
        od, op, sd, sp = floor_null_dist(tag, bench, tasks, a.nulls)
        d0, p0 = nf[key]
        nulls[key] = dict(
            averaged8_decision_ratio=summ([x / d0 for x in od]),
            averaged8_process_ratio=summ([x / p0 for x in op]),
            averaged8_decision_p95=round(q([x / d0 for x in od], .95), 4),
            averaged8_process_p95=round(q([x / p0 for x in op], .95), 4),
            single_decision_p95=round(q([x / d0 for x in sd], .95), 4),
            single_process_p95=round(q([x / p0 for x in sp], .95), 4))
        print(f"  [{key}] 与观测同构(8次均值)的 null 比值 95 分位:"
              f"决策 {nulls[key]['averaged8_decision_p95']} / 过程 {nulls[key]['averaged8_process_p95']}"
              f" ;单次 4v4 的 95 分位:决策 {nulls[key]['single_decision_p95']} /"
              f" 过程 {nulls[key]['single_process_p95']}", flush=True)
    res["noise_floor_dispersion"] = nulls

    json.dump(res, open(f"{OUT}/poscontrol.json", "w"), ensure_ascii=False, indent=1)
    print(f"\nsaved {OUT}/poscontrol.json\nPOSCONTROL_DONE", flush=True)


if __name__ == "__main__":
    main()
