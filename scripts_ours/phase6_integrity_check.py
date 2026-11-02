#!/usr/bin/env python3
"""Phase 6 §2.3:输入完整性断言检查器(独立入口,零算力,只读)。

不修改任何既有脚本、不写任何既有产物。只做四件事:
  A. 样本数断言        —— n 是否等于预期(36 / 16 / 125 / 280 / 258 / 44 / 104 / 312 / 156 …)
  B. id 集合完全匹配    —— 来源 vs 使用方必须**相等**,不是子集;两向差集都报
  C. 静默丢弃审计      —— 读入条数 vs 参与统计条数,按既有脚本的真实过滤条件复算
  D. JSON 列表全量扫描  —— 长度合理性 + 以 '...' / '…' 结尾的截断(已知 5_0_4 事故)

用法:
    python3 scripts_ours/phase6_integrity_check.py            # 打印 + 写 JSON
    python3 scripts_ours/phase6_integrity_check.py --quiet    # 只写 JSON
输出:runs/analysis/phase6/integrity_check.json
退出码:0 = 全部 PASS 或只有 WARN;1 = 有 FAIL。
"""
from __future__ import annotations
import argparse
import collections
import glob
import json
import os
import sys

ST = "/remote-home/ziyesong/SkillTriage"
OUT_DIR = f"{ST}/runs/analysis/phase6"
OUT_JSON = f"{OUT_DIR}/integrity_check.json"

# ── 预注册常量(与既有脚本逐字一致,来源标注在 audit_four_classes.md)──
LM_EDITS = [(r, n) for r in ("r1", "r2", "r3") for n in range(1, 13)]           # 36
SSB_EDITS = [("ssb", n) for n in (1, 3, 4, 5, 6)] + [("ssb2", n) for n in range(1, 12)]  # 16
DIRTY = {'1563', '191-40', '24-23', '269-44', '280-17', '302-1', '34210', '37229',
         '38703', '38823', '42216', '42515', '47842', '50521', '50952', '52575',
         '53449', '567-21', '57590', '59794', '7665', '82-38'}                  # 22
EXPECT = dict(lm_edits=36, ssb_edits=16, lm_tasks=125, ssb_tasks=280,
              ssb_tasks_clean=258, dirty=22, pc44=44,
              lmust_units=104, lmust_inferences=312, lask_samples=156, k=8)

RESULTS = []          # (level, check_id, message, detail)
LEVELS = ("PASS", "WARN", "FAIL")


def rec(level, cid, msg, detail=None):
    RESULTS.append(dict(level=level, check=cid, msg=msg, detail=detail))
    return level


def eq(cid, got, want, msg, level_if_bad="FAIL"):
    if got == want:
        return rec("PASS", cid, f"{msg}: {got} == {want}")
    return rec(level_if_bad, cid, f"{msg}: got {got}, expected {want}",
               dict(got=got, expected=want))


def setcmp(cid, a, b, name_a, name_b, level_if_bad="FAIL"):
    """集合必须**相等**;子集也算失败(§2.3 明确要求)。"""
    a, b = set(a), set(b)
    only_a, only_b = a - b, b - a
    if not only_a and not only_b:
        return rec("PASS", cid, f"id 集合相等 {name_a} == {name_b} (n={len(a)})")
    return rec(level_if_bad, cid,
               f"id 集合不等 {name_a}({len(a)}) vs {name_b}({len(b)}): "
               f"只在{name_a} {len(only_a)} 个, 只在{name_b} {len(only_b)} 个",
               dict(only_in_a=sorted(map(str, only_a))[:30],
                    only_in_b=sorted(map(str, only_b))[:30],
                    n_only_a=len(only_a), n_only_b=len(only_b)))


# ─────────────────────────── 数据读取(复刻既有脚本口径)───────────────────────────
def label_path(run, n):
    s = f"{n:04d}"
    return f"{ST}/runs/labels/edit_{s}.json" if run == "r1" else f"{ST}/runs/labels/{run}_edit_{s}.json"


def labels(run, n):
    return json.load(open(label_path(run, n)))["tasks"]


def rate_counts(tag):
    """复刻 phase3_A/phase3_B/withinlist 的 rate_counts:tid -> (n_pass, n_total)"""
    c = {}
    for f in sorted(glob.glob(f"{ST}/runs/rerun/{tag}/k*/results.jsonl")):
        for l in open(f):
            r = json.loads(l)
            tid = str(r["id"])
            a, b = c.get(tid, (0, 0))
            c[tid] = (a + (1 if str(r.get("hard")) in ("1", "1.0") else 0), b + 1)
    return c


# ─────────────────────────── A. 样本数 ───────────────────────────
def check_A():
    eq("A1", len(LM_EDITS), EXPECT["lm_edits"], "LiveMath edit 数")
    eq("A2", len(SSB_EDITS), EXPECT["ssb_edits"], "SSB edit 数")
    eq("A3", len(DIRTY), EXPECT["dirty"], "SSB 污染题数(DIRTY 常量)")

    missing = [e for e in LM_EDITS + SSB_EDITS if not os.path.exists(label_path(*e))]
    eq("A4", len(missing), 0, "缺失的 label 文件数",)
    if missing:
        RESULTS[-1]["detail"] = dict(missing=[f"{r}#{n}" for r, n in missing])

    for name, E, want in (("LiveMath", LM_EDITS, EXPECT["lm_tasks"]),
                          ("SSB", SSB_EDITS, EXPECT["ssb_tasks"])):
        sizes = {}
        for e in E:
            if os.path.exists(label_path(*e)):
                sizes[f"{e[0]}#{e[1]}"] = len(labels(*e))
        bad = {k: v for k, v in sizes.items() if v != want}
        if bad:
            rec("FAIL", f"A5_{name}", f"{name}: 有 edit 的题数 != {want}", dict(offenders=bad))
        else:
            rec("PASS", f"A5_{name}", f"{name}: 全部 {len(sizes)} 个 edit 题数 == {want}")

    # k=8 覆盖:每个 rerun tag 下每题应恰好 8 次
    BY_DESIGN_K4 = {"init_A": 4, "init_B": 4}   # init k=8 的 4v4 拆分臂,设计如此
    kbad, kok = {}, {}
    for tag in sorted(os.listdir(f"{ST}/runs/rerun")):
        if not os.path.isdir(f"{ST}/runs/rerun/{tag}"):
            continue
        c = rate_counts(tag)
        if not c:
            continue
        dist = collections.Counter(v[1] for v in c.values())
        want = BY_DESIGN_K4.get(tag, EXPECT["k"])
        row = dict(n_tasks=len(c), k_distribution=dict(sorted(dist.items())), expected_k=want)
        if set(dist) != {want}:
            kbad[tag] = row
        elif tag in BY_DESIGN_K4:
            kok[tag] = row
    if kbad:
        rec("FAIL", "A6", f"{len(kbad)} 个 rerun tag 的每题 rollout 次数不符合预期",
            dict(offenders=kbad, by_design_k4=kok))
    else:
        rec("PASS", "A6", f"所有 rerun tag 每题 rollout 次数符合预期"
                          f"(init_A/init_B 按设计为 k=4,其余 k=8)", dict(by_design_k4=kok))

    # PC 44 题
    p44 = f"{ST}/runs/pc/minisplit/test/items.json"
    if os.path.exists(p44):
        it = json.load(open(p44))
        eq("A7", len(it), EXPECT["pc44"], "PC minisplit/test 题数")
        eq("A8", len({str(x["id"]) for x in it}), EXPECT["pc44"], "PC 44 题 str(id) 去重后个数")
    else:
        rec("FAIL", "A7", "runs/pc/minisplit/test/items.json 不存在")

    # Lmust / Lask
    lp = f"{ST}/runs/analysis/phase5/lmust_probe.json"
    if os.path.exists(lp):
        d = json.load(open(lp))
        units = sum(d["benches"][b][c]["files"] for b in ("lm", "ssb") for c in ("A", "B"))
        infer = sum(d["benches"][b][c]["samples"] for b in ("lm", "ssb") for c in ("A", "B"))
        eq("A9", units, EXPECT["lmust_units"], "Lmust 单元数(lm/ssb × A/B 的 files 之和)")
        eq("A10", infer, EXPECT["lmust_inferences"], "Lmust 推理次数(samples 之和)")
        for b in ("lm", "ssb"):
            for c in ("A", "B"):
                v = d["benches"][b][c]
                eq(f"A11_{b}{c}", v["samples"], v["files"] * 3,
                   f"Lmust {b}-{c}: samples == files×3")
                eq(f"A12_{b}{c}", len(v["per_sample"]), v["samples"],
                   f"Lmust {b}-{c}: len(per_sample) == samples")
        lb = d["lask_baseline"]
        eq("A13", lb["total"]["samples"], EXPECT["lask_samples"], "Lask 采样数")
        eq("A14", lb["total"]["requested_log"], 0, "Lask 索取依赖记录次数(0/156 结论)")
        eq("A15", lb["lm"]["samples"] + lb["ssb"]["samples"], lb["total"]["samples"],
           "Lask lm+ssb == total")
        # 落盘 prompt 份数
        n_pr = len(glob.glob(f"{ST}/runs/ladder/prompts_lmust/*")) + \
            len(glob.glob(f"{ST}/runs/ladder_ssb/prompts_lmust/*"))
        if n_pr:
            eq("A16", n_pr, EXPECT["lmust_inferences"], "落盘的 Lmust prompt 份数", "WARN")
        else:
            rec("WARN", "A16", "未找到 runs/ladder*/prompts_lmust/ 下的 prompt 文件")
    else:
        rec("FAIL", "A9", "runs/analysis/phase5/lmust_probe.json 不存在")


# ─────────────────────────── B. id 集合完全匹配 ───────────────────────────
def check_B():
    # B1/B2:同一 bench 下所有 edit 的 label id 集合必须两两相等
    for name, E in (("LiveMath", LM_EDITS), ("SSB", SSB_EDITS)):
        sets = {f"{r}#{n}": {str(t["id"]) for t in labels(r, n)}
                for r, n in E if os.path.exists(label_path(r, n))}
        ref_k, ref = next(iter(sets.items()))
        bad = {k: dict(only_here=sorted(v - ref)[:10], missing_here=sorted(ref - v)[:10])
               for k, v in sets.items() if v != ref}
        if bad:
            rec("FAIL", f"B1_{name}", f"{name}: 各 edit 的 label id 集合不一致(基准 {ref_k})",
                dict(offenders=bad))
        else:
            rec("PASS", f"B1_{name}",
                f"{name}: 全部 {len(sets)} 个 edit 的 label id 集合完全相等 (n={len(ref)})")

    # B3:label id 集合 vs 官方 split items.json —— 必须相等
    for name, E, sp in (("LiveMath", LM_EDITS, f"{ST}/runs/livemath_split_official/test/items.json"),
                        ("SSB", SSB_EDITS, f"{ST}/runs/ssb_split_official/test/items.json")):
        if not os.path.exists(sp):
            rec("WARN", f"B3_{name}", f"官方 split 不存在: {sp}")
            continue
        src = {str(x["id"]) for x in json.load(open(sp))}
        lab = {str(t["id"]) for t in labels(*E[0])}
        setcmp(f"B3_{name}", lab, src, f"{name}-labels", f"{name}-split_official")

    # B4:label id vs rerun 结果 id(每个 edit 的 after 测量)—— 必须相等
    bad = {}
    for r, n in LM_EDITS + SSB_EDITS:
        tag = "cand_%04d" % n if r == "r1" else f"{r}_{n:04d}"
        c = rate_counts(tag)
        if not c:
            bad[f"{r}#{n}"] = "rerun tag 无数据: " + tag
            continue
        lab = {str(t["id"]) for t in labels(r, n)}
        if set(c) != lab:
            bad[f"{r}#{n}"] = dict(tag=tag, only_rerun=sorted(set(c) - lab)[:10],
                                   only_label=sorted(lab - set(c))[:10])
    if bad:
        rec("WARN", "B4", f"{len(bad)} 个 edit 的 rerun id 集合与 label 不完全相等", dict(offenders=bad))
    else:
        rec("PASS", "B4", "全部 52 个 edit 的 rerun id 集合与 label 完全相等")

    # B5:phase3_B / phase5_shared_before 的 tasks 取的是**交集**;交集必须 == 全集,
    #     否则就有题被静默剔除而没人报
    for name, E, excl, want in (("LiveMath", LM_EDITS, set(), EXPECT["lm_tasks"]),
                                ("SSB", SSB_EDITS, DIRTY, EXPECT["ssb_tasks_clean"])):
        sets = [{str(t["id"]) for t in labels(r, n)} - excl for r, n in E]
        inter = set.intersection(*sets)
        union = set.union(*sets)
        eq(f"B5_{name}", len(inter), want, f"{name}: 交集口径 tasks 数(排除 {len(excl)} 脏题后)")
        if inter != union:
            rec("FAIL", f"B5b_{name}",
                f"{name}: 交集 != 并集,{len(union - inter)} 题被 build_grid 的 & 静默剔除",
                dict(dropped=sorted(union - inter)[:30]))
        else:
            rec("PASS", f"B5b_{name}", f"{name}: 交集 == 并集,无题被交集口径静默剔除")

    # B6:DIRTY 常量里的 id 必须全都真实存在于 SSB 题集里(否则是笔误 / 口径漂移)
    ssb_ids = {str(t["id"]) for t in labels(*SSB_EDITS[0])}
    ghost = DIRTY - ssb_ids
    if ghost:
        rec("FAIL", "B6", f"DIRTY 里有 {len(ghost)} 个 id 不在 SSB 题集中", dict(ghost=sorted(ghost)))
    else:
        rec("PASS", "B6", f"DIRTY 的 {len(DIRTY)} 个 id 全部存在于 SSB 题集")

    # B7:跨系统 id 类型一致性
    ty = {}
    for p in sorted(glob.glob(f"{ST}/runs/**/items.json", recursive=True)):
        try:
            j = json.load(open(p))
        except Exception:
            continue
        if isinstance(j, list) and j:
            ty[os.path.relpath(p, ST)] = sorted({type(x.get("id")).__name__ for x in j})
    mixed = {k: v for k, v in ty.items() if len(v) > 1}
    if mixed:
        rec("WARN", "B7", f"{len(mixed)}/{len(ty)} 个 items.json 的 id 类型混合 int+str "
                          f"(历史 bug 源;所有比较方必须 str() 归一)",
            dict(mixed=mixed))
    else:
        rec("PASS", "B7", "所有 items.json 的 id 类型单一")

    # B8:manifest 预测 id 类型 + 与 label id 的可比性(未 str() 归一是否真丢东西)
    lost = {}
    tycnt = collections.Counter()
    for sub, E in (("ladder", LM_EDITS), ("ladder_ssb", SSB_EDITS)):
        for r, n in E:
            for cond in ("L0", "L05", "L1h", "L1", "L2", "L3"):
                p = f"{ST}/runs/manifests/{sub}/{r}_{n:04d}_{cond}.json"
                if not os.path.exists(p):
                    continue
                m = json.load(open(p))
                for key in ("at_risk_regressions", "expected_fixes"):
                    raw = m["predicted_impact"].get(key, [])
                    tycnt[tuple(sorted({type(x).__name__ for x in raw}))] += 1
                    lab = {str(t["id"]) for t in labels(r, n)}
                    d = len(set(map(str, raw)) & lab) - len(set(raw) & lab)
                    if d:
                        lost[f"{sub}/{r}#{n}/{cond}/{key}"] = d
    rec("PASS" if not lost else "FAIL", "B8",
        ("manifest 未 str() 归一时 0 条预测丢失(当前 id 全是 str;仍为潜在隐患)"
         if not lost else f"未 str() 归一导致 {sum(lost.values())} 条预测被静默丢弃"),
        dict(manifest_id_types={str(k): v for k, v in tycnt.items()}, lost=lost or None))


# ─────────────────────────── C. 静默丢弃 ───────────────────────────
def check_C():
    """读入条数 vs 参与统计条数。按既有脚本的真实过滤条件复算,不改它们。"""
    drop = {}

    # C1:ladder_score.build_strata:`if not grp or len(grp)==len(ids): continue`
    #     —— 点名集为空 / 点满全集的 edit 被静默丢掉,且这是**选择性**丢弃
    for sub, E, bench in (("ladder", LM_EDITS, "lm"), ("ladder_ssb", SSB_EDITS, "ssb")):
        for cond in ("L0", "L05", "L1h", "L1", "L2", "L3"):
            n_have = n_used = 0
            dropped = []
            for r, n in E:
                p = f"{ST}/runs/manifests/{sub}/{r}_{n:04d}_{cond}.json"
                if not os.path.exists(p):
                    continue
                n_have += 1
                m = json.load(open(p))
                lab = {str(t["id"]) for t in labels(r, n)}
                if cond == "L3":
                    rev = set(map(str, m.get("revealed", [])))
                    lab = lab - rev
                grp = set(map(str, m["predicted_impact"]["at_risk_regressions"])) & lab
                if not grp or len(grp) == len(lab):
                    dropped.append(f"{r}#{n}")
                else:
                    n_used += 1
            if n_have:
                drop[f"{bench}_{cond}_break_union"] = dict(
                    manifests_present=n_have, entered_statistic=n_used,
                    silently_dropped=n_have - n_used, dropped_edits=dropped,
                    total_edits=len(E), no_manifest=len(E) - n_have)
    rec("WARN" if any(v["silently_dropped"] for v in drop.values()) else "PASS", "C1",
        "ladder_score.build_strata 的 `if not grp ... continue` 静默丢弃统计"
        f"(最严重:{max(drop.items(), key=lambda kv: kv[1]['silently_dropped'])[0]} "
        f"丢 {max(v['silently_dropped'] for v in drop.values())} 个 edit)" if drop else "无 manifest",
        drop)

    # C2:phase3_A.py:110 `common = set(fc) & set(ic)` —— 实得增益只在交集上算
    pairs = [("r1", "cand_0004", "init"), ("r2", "r2_0008", "init"), ("r3", "r3_0006", "init")]
    c2 = {}
    for chain, ftag, itag in pairs:
        fc, ic = rate_counts(ftag), rate_counts(itag)
        common = set(fc) & set(ic)
        c2[chain] = dict(final_n=len(fc), init_n=len(ic), common_n=len(common),
                         dropped=len(set(fc) ^ set(ic)))
    bad = {k: v for k, v in c2.items() if v["dropped"]}
    rec("FAIL" if bad else "PASS", "C2",
        "phase3_A.realized_gain 的 set&set 交集口径是否丢题" + (f":{len(bad)} 条链有丢" if bad else ":无丢弃"),
        c2)

    # C3:phase3_A.null_split_fp:`if len(v)==8` —— 不足 8 次的题被静默丢
    c3 = {}
    for tag in ("init", "ssb_init"):
        out = {}
        for f in sorted(glob.glob(f"{ST}/runs/rerun/{tag}/k*/results.jsonl")):
            for l in open(f):
                r = json.loads(l)
                out.setdefault(str(r["id"]), []).append(1)
        keep = {t: v for t, v in out.items() if len(v) == 8}
        c3[tag] = dict(read_in=len(out), kept_len8=len(keep), dropped=len(out) - len(keep))
    bad = {k: v for k, v in c3.items() if v["dropped"]}
    rec("FAIL" if bad else "PASS", "C3",
        "phase3_A.null_split_fp / phase5.split_half 的 len(v)==8 过滤是否丢题"
        + (f":{bad}" if bad else ":无丢弃"), c3)

    # C4:phase5_crossarm_fragility part_A 的多重交集
    tags = ("ssb_init", "ssb_init_t05", "ssb_init_t03")
    cs = {t: set(rate_counts(t)) for t in tags}
    after = {}
    for r, n in SSB_EDITS:
        after[(r, n)] = set(rate_counts(f"{r}_{n:04d}"))
    inter = set.intersection(*cs.values(), *after.values()) - DIRTY
    c4 = dict({f"n_{t}": len(v) for t, v in cs.items()},
              n_after_min=min(len(v) for v in after.values()),
              intersection_minus_dirty=len(inter),
              expected_if_no_loss=EXPECT["ssb_tasks_clean"])
    eq("C4", len(inter), EXPECT["ssb_tasks_clean"],
       "crossarm part_A 三臂×16after 交集后剩余题数", "WARN")
    RESULTS[-1]["detail"] = c4

    # C5:withinlist / nullcheck 的 `if tid in t07 and tid in t05` 过滤
    t07, t05 = rate_counts("ssb_init"), rate_counts("ssb_init_t05")
    lab = {str(t["id"]) for t in labels(*SSB_EDITS[0])}
    c5 = dict(label_n=len(lab), in_t07=len(lab & set(t07)), in_t05=len(lab & set(t05)),
              in_both=len(lab & set(t07) & set(t05)),
              dropped=len(lab) - len(lab & set(t07) & set(t05)))
    rec("FAIL" if c5["dropped"] else "PASS", "C5",
        f"跨温 null 行的 `tid in t07 and tid in t05` 过滤丢 {c5['dropped']} 题", c5)

    # C6:phase3_B 的 editor AUC:`if not os.path.exists(mp): continue`
    c6 = {}
    for bench, sub, E in (("lm", "ladder", LM_EDITS), ("ssb", "ladder_ssb", SSB_EDITS)):
        have = sum(1 for r, n in E
                   if os.path.exists(f"{ST}/runs/manifests/{sub}/{r}_{n:04d}_L0.json"))
        c6[bench] = dict(total_edits=len(E), L0_manifest_present=have, missing=len(E) - have)
    bad = {k: v for k, v in c6.items() if v["missing"]}
    rec("WARN" if bad else "PASS", "C6",
        "phase3_B editor-AUC 的 L0 manifest 缺失静默 continue" + (f":{bad}" if bad else ":无缺失"), c6)


# ─────────────────────────── D. JSON 列表全量扫描 ───────────────────────────
ELLIPSIS = {"...", "…", "..", "....", "'...'"}


def check_D():
    # 排除本检查器自己的产物,否则它会把自己记录的 tail 当成新事故(自指)
    files = [f for f in sorted(glob.glob(f"{ST}/runs/analysis/**/*.json", recursive=True))
             if os.path.abspath(f) != os.path.abspath(OUT_JSON)]
    trunc, parse_fail, big = [], [], []

    def walk(o, path, rel):
        if isinstance(o, dict):
            for k, v in o.items():
                walk(v, f"{path}.{k}", rel)
        elif isinstance(o, list):
            if o and isinstance(o[-1], str) and o[-1].strip() in ELLIPSIS:
                trunc.append(dict(kind="LIST_ENDS_ELLIPSIS", file=rel, path=path,
                                  stored_len=len(o), tail=o[-3:]))
            if len(o) >= 500:
                big.append(dict(file=rel, path=path, n=len(o)))
            for i, v in enumerate(o):
                walk(v, f"{path}[{i}]", rel)
        elif isinstance(o, str):
            s = o.rstrip()
            if s.endswith("...") or s.endswith("…"):
                # 引文截断是良性的;只有看起来像 id 列表 / repr 的才算事故。
                # 判据:以 '[' 开头(python repr 泄漏),或整串没有句子级空格结构
                # (id 列表形如 "a, b, c, ..." —— 逗号多、无长单词串)。
                body = s[:-3].rstrip().rstrip(",")
                toks = [x.strip() for x in body.split(",") if x.strip()]
                looks_like_repr = s.lstrip().startswith("[")
                looks_like_idlist = (len(toks) >= 3 and
                                     all(" " not in t for t in toks) and
                                     path.split(".")[-1].lower() not in ("quote", "text", "note"))
                sev = "SUSPECT_DATA" if (looks_like_repr or looks_like_idlist) else "LIKELY_QUOTE"
                trunc.append(dict(kind="STR_ENDS_ELLIPSIS", file=rel, path=path,
                                  stored_len=len(o), tail=o[-70:], severity=sev))

    for f in files:
        rel = os.path.relpath(f, ST)
        try:
            d = json.load(open(f))
        except Exception as e:
            parse_fail.append(dict(file=rel, error=str(e)))
            continue
        walk(d, "$", rel)

    rec("FAIL" if parse_fail else "PASS", "D0",
        f"扫描 {len(files)} 个 JSON;解析失败 {len(parse_fail)} 个", dict(parse_fail=parse_fail))

    hard = [t for t in trunc if t["kind"] == "LIST_ENDS_ELLIPSIS"
            or t.get("severity") == "SUSPECT_DATA"]
    soft = [t for t in trunc if t not in hard]
    byfile = collections.Counter(t["file"] for t in hard)
    rec("FAIL" if hard else "PASS", "D1",
        f"截断的数据列表:{len(hard)} 处,分布于 {len(byfile)} 个文件",
        dict(by_file=dict(byfile), items=hard))
    rec("PASS", "D2", f"以 '...' 结尾但判为引文(非数据)的字符串:{len(soft)} 处",
        dict(items=soft))

    # D3:对 5_0_4 的已知事故给出可复算的真值对照
    p = f"{ST}/runs/analysis/addendum/5_0_4_dependency_structure.json"
    if os.path.exists(p):
        d = json.load(open(p))
        ts = d.get("trigger_scope", {})
        rows = {}
        for k, v in ts.items():
            if isinstance(v, dict) and isinstance(v.get("ids"), list):
                ids = v["ids"]
                is_tr = bool(ids) and isinstance(ids[-1], str) and ids[-1].strip() in ELLIPSIS
                rows[k] = dict(declared_n=v.get("n"), stored_ids=len(ids),
                               truncated=is_tr,
                               usable_ids=len(ids) - (1 if is_tr else 0))
        bad = {k: v for k, v in rows.items() if v["truncated"]}
        rec("FAIL" if bad else "PASS", "D3",
            f"5_0_4 trigger_scope:{len(bad)}/{len(rows)} 个簇的 ids 被截断,"
            f"存储 id 数与声明 n 不符 → 不可复用,须重生成", rows)

    rec("PASS", "D4", f"长度 >=500 的列表 {len(big)} 处(仅记录,供人工判读)", dict(items=big[:40]))


# ─────────────────────────── main ───────────────────────────
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()
    os.makedirs(OUT_DIR, exist_ok=True)
    for fn in (check_A, check_B, check_C, check_D):
        try:
            fn()
        except Exception as e:                       # 本检查器自身不许静默失败
            rec("FAIL", fn.__name__, f"检查器自身异常: {type(e).__name__}: {e}")
            raise
    tally = collections.Counter(r["level"] for r in RESULTS)
    out = dict(expected=EXPECT, tally=dict(tally), results=RESULTS)
    json.dump(out, open(OUT_JSON, "w"), ensure_ascii=False, indent=1)
    if not a.quiet:
        for r in RESULTS:
            mark = {"PASS": "  ok ", "WARN": " WARN", "FAIL": " FAIL"}[r["level"]]
            print(f"[{mark}] {r['check']:<16} {r['msg']}")
        print("\n" + "=" * 70)
        print(f"PASS={tally['PASS']}  WARN={tally['WARN']}  FAIL={tally['FAIL']}")
        print("saved", OUT_JSON)
    return 1 if tally["FAIL"] else 0


if __name__ == "__main__":
    sys.exit(main())
