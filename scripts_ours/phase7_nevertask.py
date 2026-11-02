#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""phase7 §4 —— "从来没有一条 trajectory 做对过"的那批题的失败模式交叉表

零算力。只读 runs/rerun/{ssb_init,init}/k1..k8/。不调用任何模型、不产生任何 rollout。

要回答的:那批 0/8 的题,是 skill 没写对导致的,还是能力天花板?

口径全部预先写死:
  · 子集划分:NEVER = init k=8 下 0/8;MOVABLE = >=1/8
  · SSB 失败模式 6 分类逐字复用 scripts_ours/phase4_ssb_stall.py 的判据
    (classify_fail + PAT_CODE_FORMULA),本脚本第一步就复核 phase4 的 18.3% / 32.3%
  · 主检验放在**题**这一层(2240 条 rollout 聚在 280 道题里,不独立);
    rollout 层的卡方同时给出,但明确标成反保守
  · LiveMath 是 MCQ,**不套用 SSB 的 6 分类**,只报输出层面真正能看见的粒度

产出:
  runs/analysis/phase7/never_pass_crosstab.json
  runs/analysis/phase7/never_pass_crosstab.md

用法:
  python3 scripts_ours/phase7_nevertask.py
  python3 scripts_ours/phase7_nevertask.py --verify
"""
from __future__ import annotations

import argparse
import collections
import glob
import json
import math
import os
import re
import sys

from scipy.stats import fisher_exact, chi2_contingency, mannwhitneyu, norm

ST = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(ST, "runs", "analysis", "phase7")
OUT_JSON = os.path.join(OUT_DIR, "never_pass_crosstab.json")
OUT_MD = os.path.join(OUT_DIR, "never_pass_crosstab.md")

K = 8

# ============================================================ SSB 失败分类判据
# 逐字复用 scripts_ours/phase4_ssb_stall.py:38 与 :97-112,不做任何修改。
PAT_CODE_FORMULA = re.compile(r"""["']=[A-Z]{2,}\(|=\s*f?["']\s*=""")

CLASS_ORDER = [
    "A_formula_instead_of_value",
    "B_target_cell_empty",
    "C_wrong_value",
    "D_workbook_broken",
    "E_script_crash",
    "F_timeout_infra",
]
CLASS_LABEL = {
    "A_formula_instead_of_value": "A 该写值却写了公式",
    "B_target_cell_empty": "B 目标格空着",
    "C_wrong_value": "C 值算错",
    "D_workbook_broken": "D 工作簿结构被破坏",
    "E_script_crash": "E 脚本运行时崩溃",
    "F_timeout_infra": "F 超时 / infra",
}
KEY_CLASSES = ["A_formula_instead_of_value", "B_target_cell_empty"]  # 论文 Figure 4 覆盖的那两类


def classify_fail(r: dict) -> str:
    """phase4_ssb_stall.py:97-112 原样。"""
    fr = r.get("fail_reason") or ""
    if fr.startswith("task-timeout"):
        return "F_timeout_infra"
    if fr == "no-test-cases" or r.get("phase") == "setup":
        return "F_timeout_infra"
    if fr.startswith("exec-error") or fr.startswith("unexpected:"):
        return "E_script_crash"
    if fr.startswith("eval-mismatch: worksheet not found") or fr.startswith(
        "eval-mismatch: load error"
    ):
        return "D_workbook_broken"
    if fr.startswith("eval-mismatch: value@"):
        return "AB_none" if fr.endswith("pred=None") else "C_wrong_value"
    return "F_timeout_infra"


# ==================================================================== 统计工具
def wilson(k: int, n: int, z: float = 1.959963985) -> tuple[float, float]:
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return ((c - h) / d, (c + h) / d)


def cliffs_delta(a: list[float], b: list[float]) -> float:
    """a 相对 b 的 Cliff's delta。O(n log n) 做法:用秩和换算。"""
    na, nb = len(a), len(b)
    if na == 0 or nb == 0:
        return float("nan")
    allv = sorted([(v, 0) for v in a] + [(v, 1) for v in b])
    # 统计 a>b 与 a<b 的对数
    gt = lt = 0
    # O(na*nb) 对 n<=280 完全够
    bs = sorted(b)
    import bisect
    for v in a:
        lt += bisect.bisect_left(bs, v)          # b < v 的个数
        gt += nb - bisect.bisect_right(bs, v)    # b > v 的个数
    return (lt - gt) / (na * nb)


def h_cohen(p1: float, p2: float) -> float:
    """比例差的效应量 Cohen's h。"""
    return 2 * math.asin(math.sqrt(p1)) - 2 * math.asin(math.sqrt(p2))


def two_prop_mde(n1: int, n2: int, p_pool: float, alpha=0.05, power=0.8) -> float:
    """两比例检验在给定 n 下能检出的最小差(pp)。"""
    if n1 == 0 or n2 == 0:
        return float("nan")
    za = norm.ppf(1 - alpha / 2)
    zb = norm.ppf(power)
    se = math.sqrt(p_pool * (1 - p_pool) * (1 / n1 + 1 / n2))
    return (za + zb) * se


def holm(pvals: dict) -> dict:
    items = sorted(pvals.items(), key=lambda x: x[1])
    m = len(items)
    out, prev = {}, 0.0
    for i, (k, p) in enumerate(items):
        adj = min(1.0, max(prev, (m - i) * p))
        out[k] = adj
        prev = adj
    return out


# ==================================================================== SSB 载入
def load_ssb() -> dict:
    base = os.path.join(ST, "runs/rerun/ssb_init")
    tasks: dict[str, dict] = {}
    n_rollout = 0
    for kdir in sorted(glob.glob(base + "/k*")):
        rf = os.path.join(kdir, "results.jsonl")
        assert os.path.exists(rf), rf
        for line in open(rf):
            r = json.loads(line)
            n_rollout += 1
            tid = str(r["id"])
            t = tasks.setdefault(tid, {
                "id": tid, "n": 0, "n_pass": 0, "fails": [],
                "task_type": r.get("task_type"), "instruction_type": r.get("instruction_type"),
            })
            t["n"] += 1
            t["n_pass"] += int(r["hard"])
            if r["ok"]:
                continue
            c = classify_fail(r)
            if c == "AB_none":
                cp = os.path.join(kdir, "predictions", tid, "code.py")
                has_f = False
                if os.path.exists(cp):
                    try:
                        has_f = bool(PAT_CODE_FORMULA.search(open(cp, errors="ignore").read()))
                    except OSError:
                        has_f = False
                c = "A_formula_instead_of_value" if has_f else "B_target_cell_empty"
            t["fails"].append(c)
    for t in tasks.values():
        assert t["n"] == K, (t["id"], t["n"])
        t["subset"] = "NEVER" if t["n_pass"] == 0 else "MOVABLE"
        t["n_fail"] = len(t["fails"])
        assert t["n_fail"] == K - t["n_pass"], t["id"]
        cnt = collections.Counter(t["fails"])
        t["class_counts"] = dict(cnt)
        t["AB_frac"] = (sum(cnt[c] for c in KEY_CLASSES) / t["n_fail"]) if t["n_fail"] else None
        t["dominant_class"] = cnt.most_common(1)[0][0] if cnt else None
    return {"tasks": tasks, "n_rollout": n_rollout}


# =============================================================== LiveMath 载入
META_STEM = "One of the remaining options is correct"
CHOICES_RE = re.compile(r"^##\s*Choices\s*$", re.M)
OPT_RE = re.compile(r"^([A-Z])\.\s", re.M)


def parse_choices(prompt_path: str) -> dict:
    """从 target_user_prompt.txt 里解析选项:标签列表、meta 选项在不在、是哪个标签。"""
    if not os.path.exists(prompt_path):
        return {"labels": [], "has_meta": None, "meta_label": None, "n_options": None}
    txt = open(prompt_path, errors="ignore").read()
    m = CHOICES_RE.search(txt)
    body = txt[m.end():] if m else txt
    labels, meta_label = [], None
    pos = [(mm.start(), mm.group(1)) for mm in OPT_RE.finditer(body)]
    for i, (st, lab) in enumerate(pos):
        en = pos[i + 1][0] if i + 1 < len(pos) else len(body)
        labels.append(lab)
        if META_STEM.lower() in body[st:en].lower():
            meta_label = lab
    return {"labels": labels, "has_meta": meta_label is not None,
            "meta_label": meta_label, "n_options": len(labels)}


def load_livemath() -> dict:
    base = os.path.join(ST, "runs/rerun/init")
    tasks: dict[str, dict] = {}
    n_rollout = 0
    for kdir in sorted(glob.glob(base + "/k*")):
        rf = os.path.join(kdir, "results.jsonl")
        assert os.path.exists(rf), rf
        for line in open(rf):
            r = json.loads(line)
            n_rollout += 1
            tid = str(r["id"])
            t = tasks.setdefault(tid, {
                "id": tid, "n": 0, "n_pass": 0, "preds": [], "wrong_preds": [],
                "correct_label": r.get("correct_label"),
                "task_type": r.get("task_type"),
                "correct_is_meta": META_STEM.lower() in (r.get("correct_text") or "").lower(),
                "n_unparsed": 0, "n_agent_fail": 0,
            })
            t["n"] += 1
            t["n_pass"] += int(r["hard"])
            pl = r.get("predicted_label")
            t["preds"].append(pl)
            if not pl:
                t["n_unparsed"] += 1
            if not r.get("agent_ok", True):
                t["n_agent_fail"] += 1
            if not r["hard"]:
                t["wrong_preds"].append(pl)
    # 选项结构(用 k1 的 prompt,同题 prompt 逐字节相同)
    for tid, t in tasks.items():
        p = os.path.join(base, "k1", "predictions", tid, "target_user_prompt.txt")
        t.update(parse_choices(p))
        assert t["n"] == K, (tid, t["n"])
        t["subset"] = "NEVER" if t["n_pass"] == 0 else "MOVABLE"
        t["n_fail"] = K - t["n_pass"]
        wc = collections.Counter([x for x in t["wrong_preds"] if x])
        t["modal_wrong"] = wc.most_common(1)[0][0] if wc else None
        t["modal_wrong_n"] = wc.most_common(1)[0][1] if wc else 0
        t["modal_wrong_frac"] = (t["modal_wrong_n"] / t["n_fail"]) if t["n_fail"] else None
        t["n_distinct_wrong"] = len(wc)
        pc = collections.Counter([x for x in t["preds"] if x])
        t["n_distinct_pred"] = len(pc)
        t["bet_meta_n"] = sum(1 for x in t["preds"] if t.get("meta_label") and x == t["meta_label"])
    return {"tasks": tasks, "n_rollout": n_rollout}


# ==================================================================== 交叉表
def crosstab(tasks: dict, class_order: list[str]) -> dict:
    sub = {"NEVER": collections.Counter(), "MOVABLE": collections.Counter()}
    nfail = {"NEVER": 0, "MOVABLE": 0}
    ntask = {"NEVER": 0, "MOVABLE": 0}
    for t in tasks.values():
        s = t["subset"]
        ntask[s] += 1
        nfail[s] += t["n_fail"]
        for c, v in t["class_counts"].items():
            sub[s][c] += v
    out = {"n_tasks": ntask, "n_fail_rollouts": nfail, "counts": {}, "shares": {}}
    for s in ("NEVER", "MOVABLE"):
        out["counts"][s] = {c: sub[s][c] for c in class_order}
        out["shares"][s] = {c: (sub[s][c] / nfail[s] if nfail[s] else None) for c in class_order}
    out["counts"]["ALL"] = {c: sub["NEVER"][c] + sub["MOVABLE"][c] for c in class_order}
    tot = nfail["NEVER"] + nfail["MOVABLE"]
    out["shares"]["ALL"] = {c: (out["counts"]["ALL"][c] / tot if tot else None) for c in class_order}
    out["n_fail_rollouts"]["ALL"] = tot
    out["n_tasks"]["ALL"] = ntask["NEVER"] + ntask["MOVABLE"]
    return out


def ssb_stats(S: dict) -> dict:
    tasks = S["tasks"]
    ct = crosstab(tasks, CLASS_ORDER)
    nev = [t for t in tasks.values() if t["subset"] == "NEVER"]
    mov = [t for t in tasks.values() if t["subset"] == "MOVABLE"]

    # ---- 关键量:A+B 在两个子集里的占比(rollout 层,= §4 原文问法)
    ab = {}
    for s, lst in (("NEVER", nev), ("MOVABLE", mov)):
        k = sum(ct["counts"][s][c] for c in KEY_CLASSES)
        n = ct["n_fail_rollouts"][s]
        lo, hi = wilson(k, n)
        ab[s] = {"k": k, "n": n, "share": k / n if n else None, "ci95": [lo, hi]}
    k_all = sum(ct["counts"]["ALL"][c] for c in KEY_CLASSES)
    n_all = ct["n_fail_rollouts"]["ALL"]
    ab["ALL"] = {"k": k_all, "n": n_all, "share": k_all / n_all, "ci95": list(wilson(k_all, n_all))}

    # ---- 检验 1(反保守,仅作参考):rollout 层 2x2
    tab = [[ab["NEVER"]["k"], ab["NEVER"]["n"] - ab["NEVER"]["k"]],
           [ab["MOVABLE"]["k"], ab["MOVABLE"]["n"] - ab["MOVABLE"]["k"]]]
    chi2, p_chi, dof, exp = chi2_contingency(tab, correction=False)
    orv, p_fish = fisher_exact(tab)
    # 设计效应修正:每题最多 8 条失败 rollout,题内相关 -> 用 ICC 粗估 deff
    #   deff = 1 + (mbar-1)*ICC,ICC 用题内 A+B 指示变量的 ANOVA 估计
    icc, mbar = icc_oneway([[1 if c in KEY_CLASSES else 0 for c in t["fails"]]
                            for t in tasks.values() if t["n_fail"] > 0])
    deff = 1 + (mbar - 1) * icc if not math.isnan(icc) else float("nan")
    chi2_corr = chi2 / deff if deff and not math.isnan(deff) else float("nan")
    from scipy.stats import chi2 as chi2dist
    p_chi_corr = float(chi2dist.sf(chi2_corr, 1)) if not math.isnan(chi2_corr) else float("nan")

    # ---- 检验 2(主检验,题为单位):每题的 A+B 占比 -> Mann-Whitney
    a_fr = [t["AB_frac"] for t in nev if t["AB_frac"] is not None]
    b_fr = [t["AB_frac"] for t in mov if t["AB_frac"] is not None]
    u, p_mw = mannwhitneyu(a_fr, b_fr, alternative="two-sided")
    delta = cliffs_delta(a_fr, b_fr)

    # ---- 检验 3(主检验二,题为单位的 2x2):题的多数失败类是否落在 A/B
    def maj(t):
        return t["AB_frac"] is not None and t["AB_frac"] > 0.5
    t2 = [[sum(1 for t in nev if maj(t)), sum(1 for t in nev if t["AB_frac"] is not None and not maj(t))],
          [sum(1 for t in mov if maj(t)), sum(1 for t in mov if t["AB_frac"] is not None and not maj(t))]]
    or2, p2 = fisher_exact(t2)
    p_nev = t2[0][0] / (t2[0][0] + t2[0][1]) if sum(t2[0]) else None
    p_mov = t2[1][0] / (t2[1][0] + t2[1][1]) if sum(t2[1]) else None

    # ---- 逐类:两子集占比差 + Fisher + Holm
    per_class = {}
    raw_p = {}
    for c in CLASS_ORDER:
        kN, nN = ct["counts"]["NEVER"][c], ct["n_fail_rollouts"]["NEVER"]
        kM, nM = ct["counts"]["MOVABLE"][c], ct["n_fail_rollouts"]["MOVABLE"]
        tb = [[kN, nN - kN], [kM, nM - kM]]
        o, p = fisher_exact(tb)
        exp_min = min(min(r) for r in
                      chi2_contingency(tb, correction=False)[3].tolist()) if min(nN, nM) > 0 else 0
        raw_p[c] = float(p)
        per_class[c] = {
            "label": CLASS_LABEL[c],
            "never": {"k": kN, "n": nN, "share": kN / nN if nN else None,
                      "ci95": list(wilson(kN, nN))},
            "movable": {"k": kM, "n": nM, "share": kM / nM if nM else None,
                        "ci95": list(wilson(kM, nM))},
            "diff_pp": ((kN / nN) - (kM / nM)) * 100 if nN and nM else None,
            "odds_ratio": float(o), "p_fisher_raw": float(p),
            "cohen_h": h_cohen(kN / nN, kM / nM) if nN and nM else None,
            "min_expected_cell": float(exp_min),
            "small_sample_flag": bool(exp_min < 5),
        }
    hp = holm(raw_p)
    for c in CLASS_ORDER:
        per_class[c]["p_fisher_holm"] = float(hp[c])

    # ---- 检出能力(必须写明)
    p_pool_r = ab["ALL"]["share"]
    mde_rollout = two_prop_mde(ab["NEVER"]["n"], ab["MOVABLE"]["n"], p_pool_r)
    p_pool_t = ((t2[0][0] + t2[1][0]) / (sum(t2[0]) + sum(t2[1]))) if (sum(t2[0]) + sum(t2[1])) else 0
    mde_task = two_prop_mde(sum(t2[0]), sum(t2[1]), p_pool_t)

    return {
        "crosstab": ct,
        "AB_key": ab,
        "AB_diff_pp": (ab["NEVER"]["share"] - ab["MOVABLE"]["share"]) * 100,
        "AB_cohen_h": h_cohen(ab["NEVER"]["share"], ab["MOVABLE"]["share"]),
        "test_rollout_level": {
            "table_2x2_[AB, notAB] x [NEVER, MOVABLE]": tab,
            "chi2": float(chi2), "p_chi2": float(p_chi),
            "odds_ratio": float(orv), "p_fisher": float(p_fish),
            "note": "2240 条 rollout 聚在 280 道题里,题内不独立;此 p 值反保守,只作参考",
            "icc_within_task": float(icc), "mean_cluster_size": float(mbar),
            "design_effect": float(deff),
            "chi2_deff_corrected": float(chi2_corr), "p_chi2_deff_corrected": float(p_chi_corr),
        },
        "test_task_level_mannwhitney": {
            "n_never": len(a_fr), "n_movable": len(b_fr),
            "mean_AB_frac_never": sum(a_fr) / len(a_fr) if a_fr else None,
            "mean_AB_frac_movable": sum(b_fr) / len(b_fr) if b_fr else None,
            "median_AB_frac_never": sorted(a_fr)[len(a_fr) // 2] if a_fr else None,
            "median_AB_frac_movable": sorted(b_fr)[len(b_fr) // 2] if b_fr else None,
            "U": float(u), "p": float(p_mw), "cliffs_delta": float(delta),
        },
        "test_task_level_majority_2x2": {
            "table_[majAB, not] x [NEVER, MOVABLE]": t2,
            "share_never": p_nev, "share_movable": p_mov,
            "diff_pp": (p_nev - p_mov) * 100 if p_nev is not None and p_mov is not None else None,
            "odds_ratio": float(or2), "p_fisher": float(p2),
            "ci95_never": list(wilson(t2[0][0], sum(t2[0]))),
            "ci95_movable": list(wilson(t2[1][0], sum(t2[1]))),
            "cohen_h": h_cohen(p_nev, p_mov) if p_nev is not None and p_mov is not None else None,
        },
        "per_class": per_class,
        "detection_power": {
            "mde_rollout_level_pp": mde_rollout * 100,
            "mde_task_level_pp": mde_task * 100,
            "note": "alpha=0.05 双侧、power=0.8 下的最小可检出比例差;"
                    "rollout 层那个数因为题内聚类而偏乐观,真实门槛约要乘 sqrt(design_effect)",
            "mde_rollout_level_pp_deff_adj": mde_rollout * 100 * (math.sqrt(deff) if deff and not math.isnan(deff) else float("nan")),
        },
    }


# ============================== "换一份 skill 就过了吗" —— 天花板 vs skill 没写对
# 其余已落盘的 skill 状态(每个 280/125 题 × k=8)。只看过没过,不读 code.py。
SSB_OTHER = ["ssb_0001", "ssb_0003", "ssb_0004", "ssb_0005", "ssb_0006"] + \
            [f"ssb2_{i:04d}" for i in range(1, 12)]
LM_OTHER = [f"cand_{i:04d}" for i in range(1, 13)] + \
           [f"r2_{i:04d}" for i in range(1, 13)] + \
           [f"r3_{i:04d}" for i in range(1, 13)]


def load_pass_counts(tags: list[str]) -> dict:
    """返回 {task_id: {"n": 总采样数, "n_pass": 通过数, "n_states_pass": 至少过一次的状态数}}。"""
    agg: dict[str, dict] = {}
    used = []
    for tag in tags:
        base = os.path.join(ST, "runs/rerun", tag)
        kdirs = sorted(glob.glob(base + "/k*/results.jsonl"))
        if len(kdirs) != K:
            continue
        used.append(tag)
        per_state: dict[str, int] = collections.Counter()
        for rf in kdirs:
            for line in open(rf):
                r = json.loads(line)
                tid = str(r["id"])
                a = agg.setdefault(tid, {"n": 0, "n_pass": 0, "n_states_pass": 0})
                a["n"] += 1
                a["n_pass"] += int(r["hard"])
                per_state[tid] += int(r["hard"])
        for tid, v in per_state.items():
            if v > 0:
                agg[tid]["n_states_pass"] += 1
    return {"per_task": agg, "tags_used": used, "n_states": len(used)}


def rescue_block(never_tasks: list[dict], other: dict, group_fn, group_names) -> dict:
    """在 NEVER 子集内部比较两组的「被别的 skill 状态救活」率。

    两组的额外采样量完全相同(同样 n_states × 8 次),所以重采样带来的救活概率
    对两组是同一个偏置,组间比较是干净的。
    """
    per = other["per_task"]
    rows = []
    for t in never_tasks:
        a = per.get(t["id"])
        if a is None:
            continue
        rows.append({"id": t["id"], "grp": group_fn(t), "rescued": a["n_states_pass"] > 0,
                     "n_extra": a["n"], "n_pass_extra": a["n_pass"],
                     "n_states_pass": a["n_states_pass"]})
    g1 = [r for r in rows if r["grp"]]
    g0 = [r for r in rows if not r["grp"]]
    k1 = sum(1 for r in g1 if r["rescued"])
    k0 = sum(1 for r in g0 if r["rescued"])
    tb = [[k1, len(g1) - k1], [k0, len(g0) - k0]]
    o, p = fisher_exact(tb)
    n_extra = rows[0]["n_extra"] if rows else 0
    p_pool = (k1 + k0) / (len(g1) + len(g0)) if rows else 0

    # 连续版:二值"救活"在多采 n_extra 次之后会撞天花板,所以同时比较通过率本身
    r1 = [x["n_pass_extra"] / x["n_extra"] for x in g1 if x["n_extra"]]
    r0 = [x["n_pass_extra"] / x["n_extra"] for x in g0 if x["n_extra"]]
    if r1 and r0:
        u_c, p_c = mannwhitneyu(r1, r0, alternative="two-sided")
        cont = {
            "mean_rate_g1": sum(r1) / len(r1), "mean_rate_g0": sum(r0) / len(r0),
            "median_rate_g1": sorted(r1)[len(r1) // 2], "median_rate_g0": sorted(r0)[len(r0) // 2],
            "diff_pp": (sum(r1) / len(r1) - sum(r0) / len(r0)) * 100,
            "mannwhitney_U": float(u_c), "p": float(p_c),
            "cliffs_delta": float(cliffs_delta(r1, r0)),
        }
    else:
        cont = None

    return {
        "continuous": cont,
        "group_names": group_names,
        "n_tasks_checked": len(rows),
        "n_extra_samples_per_task": n_extra,
        "overall_rescued": k1 + k0,
        "overall_rescue_rate": p_pool,
        "g1": {"name": group_names[0], "k": k1, "n": len(g1),
               "rate": k1 / len(g1) if g1 else None, "ci95": list(wilson(k1, len(g1)))},
        "g0": {"name": group_names[1], "k": k0, "n": len(g0),
               "rate": k0 / len(g0) if g0 else None, "ci95": list(wilson(k0, len(g0)))},
        "diff_pp": ((k1 / len(g1)) - (k0 / len(g0))) * 100 if g1 and g0 else None,
        "odds_ratio": float(o), "p_fisher": float(p),
        "cohen_h": h_cohen(k1 / len(g1), k0 / len(g0)) if g1 and g0 else None,
        "table": tb,
        "mde_pp": two_prop_mde(len(g1), len(g0), p_pool) * 100 if g1 and g0 else None,
        "mde_degenerate": bool(p_pool in (0.0, 1.0)),
        "resampling_caveat": {
            "note": "同一道题在别的 skill 状态下多采了 n_extra 次,真实通过率 p>0 的题"
                    "本来就会被「救活」,概率 1-(1-p)^n_extra。组间比较不受此影响(两组 n_extra 相同),"
                    "但「总救活率」这个绝对数受影响,不能单独解读。",
            "p_0.005": 1 - 0.995 ** n_extra if n_extra else None,
            "p_0.01": 1 - 0.99 ** n_extra if n_extra else None,
            "p_0.02": 1 - 0.98 ** n_extra if n_extra else None,
        },
    }


def icc_oneway(groups: list[list[int]]) -> tuple[float, float]:
    """单因素随机效应 ICC(1),用于估计题内聚类强度。"""
    groups = [g for g in groups if len(g) > 0]
    k = len(groups)
    if k < 2:
        return (float("nan"), float("nan"))
    N = sum(len(g) for g in groups)
    gm = sum(sum(g) for g in groups) / N
    msb_num = sum(len(g) * (sum(g) / len(g) - gm) ** 2 for g in groups)
    msb = msb_num / (k - 1)
    msw_num = sum(sum((x - sum(g) / len(g)) ** 2 for x in g) for g in groups)
    dfw = N - k
    msw = msw_num / dfw if dfw > 0 else float("nan")
    sizes = [len(g) for g in groups]
    m0 = (N - sum(s * s for s in sizes) / N) / (k - 1)
    if msw != msw or msb + (m0 - 1) * msw == 0:
        return (float("nan"), N / k)
    icc = (msb - msw) / (msb + (m0 - 1) * msw)
    return (max(0.0, min(1.0, icc)), m0)


def livemath_stats(L: dict) -> dict:
    tasks = L["tasks"]
    nev = [t for t in tasks.values() if t["subset"] == "NEVER"]
    mov = [t for t in tasks.values() if t["subset"] == "MOVABLE"]

    # 数据集捷径复核:meta 选项在场 <=> 它就是正确答案?
    has_meta = [t for t in tasks.values() if t.get("has_meta")]
    meta_correct = [t for t in tasks.values() if t["correct_is_meta"]]
    shortcut_ok = all(t["correct_is_meta"] for t in has_meta) and \
                  all(t.get("has_meta") for t in meta_correct)

    feats = {}

    def prop_block(name, pred):
        kN = sum(1 for t in nev if pred(t))
        kM = sum(1 for t in mov if pred(t))
        nN, nM = len(nev), len(mov)
        tb = [[kN, nN - kN], [kM, nM - kM]]
        o, p = fisher_exact(tb)
        try:
            exp_min = min(min(r) for r in chi2_contingency(tb, correction=False)[3].tolist())
        except ValueError:      # 某一行/列全 0(例:该特征在两个子集里都是 0 次)
            exp_min = 0.0
        feats[name] = {
            "never": {"k": kN, "n": nN, "share": kN / nN, "ci95": list(wilson(kN, nN))},
            "movable": {"k": kM, "n": nM, "share": kM / nM, "ci95": list(wilson(kM, nM))},
            "diff_pp": (kN / nN - kM / nM) * 100,
            "odds_ratio": float(o), "p_fisher_raw": float(p),
            "cohen_h": h_cohen(kN / nN, kM / nM),
            "min_expected_cell": float(exp_min), "small_sample_flag": bool(exp_min < 5),
            "table": tb,
        }

    # 只留一个选项结构特征:meta 选项在场与否。
    # (「正确答案是 meta」与它在本数据上是同一个指示变量,见 shortcut_check 的 54/54 恒等式,
    #  再列一行只会让 Holm 白白加倍惩罚一个重复检验。)
    prop_block("meta_option_present", lambda t: bool(t.get("has_meta")))

    hp = holm({k: v["p_fisher_raw"] for k, v in feats.items()})
    for k in feats:
        feats[k]["p_fisher_holm"] = float(hp[k])

    # -------- 答案集中度:必须做**等失败次数**匹配,否则结构性不可比 --------
    # NEVER 每题恒有 8 次失败,MOVABLE 只有 8-n_pass 次;失败次数越少,"众数占比"
    # 机械地越高(1 次失败 -> 占比恒为 100%)。所以固定 m=7,只取每题按 k 序的前 7 次失败,
    # NEVER 全部可用,MOVABLE 取 n_pass=1(恰好 7 次失败)的那批。
    M_MATCH = 7

    def conc_at_m(t, m=M_MATCH):
        wp = [x for x in t["wrong_preds"][:m] if x]
        if len(wp) < m:
            return None
        c = collections.Counter(wp)
        return {"modal_frac": c.most_common(1)[0][1] / m, "n_distinct": len(c),
                "all_same": len(c) == 1}

    nev_m = [c for c in (conc_at_m(t) for t in nev) if c]
    mov_m = [c for c in (conc_at_m(t) for t in mov) if c]
    matched = None
    if nev_m and mov_m:
        a = [x["modal_frac"] for x in nev_m]
        b = [x["modal_frac"] for x in mov_m]
        u_m, p_m = mannwhitneyu(a, b, alternative="two-sided")
        kA = sum(1 for x in nev_m if x["all_same"])
        kB = sum(1 for x in mov_m if x["all_same"])
        tbm = [[kA, len(nev_m) - kA], [kB, len(mov_m) - kB]]
        o_m, pf_m = fisher_exact(tbm)
        matched = {
            "m": M_MATCH,
            "rule": "每题按 k1..k8 顺序取前 7 次失败;NEVER 全 45 题可用,"
                    "MOVABLE 只有 n_pass=1(恰好 7 次失败)的那批可用",
            "n_never": len(nev_m), "n_movable": len(mov_m),
            "modal_frac": {
                "never_mean": sum(a) / len(a), "movable_mean": sum(b) / len(b),
                "never_median": sorted(a)[len(a) // 2], "movable_median": sorted(b)[len(b) // 2],
                "diff_pp": (sum(a) / len(a) - sum(b) / len(b)) * 100,
                "mannwhitney_U": float(u_m), "p": float(p_m),
                "cliffs_delta": float(cliffs_delta(a, b)),
            },
            "all_same_label": {
                "never": {"k": kA, "n": len(nev_m), "share": kA / len(nev_m),
                          "ci95": list(wilson(kA, len(nev_m)))},
                "movable": {"k": kB, "n": len(mov_m), "share": kB / len(mov_m),
                            "ci95": list(wilson(kB, len(mov_m)))},
                "diff_pp": (kA / len(nev_m) - kB / len(mov_m)) * 100,
                "odds_ratio": float(o_m), "p_fisher": float(pf_m),
                "cohen_h": h_cohen(kA / len(nev_m), kB / len(mov_m)),
                "mde_pp": two_prop_mde(len(nev_m), len(mov_m),
                                       (kA + kB) / (len(nev_m) + len(mov_m))) * 100,
                "table": tbm,
            },
        }

    # 未匹配版(仅作对照,**结构性不可比**,不可单独引用)
    def conc(lst):
        v = [t["modal_wrong_frac"] for t in lst if t["modal_wrong_frac"] is not None]
        return {"n": len(v), "mean": sum(v) / len(v) if v else None,
                "median": sorted(v)[len(v) // 2] if v else None}
    u, p_mw = mannwhitneyu(
        [t["modal_wrong_frac"] for t in nev if t["modal_wrong_frac"] is not None],
        [t["modal_wrong_frac"] for t in mov if t["modal_wrong_frac"] is not None],
        alternative="two-sided")
    delta = cliffs_delta([t["modal_wrong_frac"] for t in nev if t["modal_wrong_frac"] is not None],
                         [t["modal_wrong_frac"] for t in mov if t["modal_wrong_frac"] is not None])

    p_pool = sum(1 for t in tasks.values() if t.get("has_meta")) / len(tasks)
    return {
        "n_tasks": len(tasks), "n_rollout": L["n_rollout"],
        "n_never": len(nev), "n_movable": len(mov),
        "never_share": len(nev) / len(tasks),
        "never_ci95": list(wilson(len(nev), len(tasks))),
        "shortcut_check": {
            "n_tasks_with_meta_option": len(has_meta),
            "n_tasks_whose_correct_is_meta": len(meta_correct),
            "meta_present_iff_meta_correct": bool(shortcut_ok),
        },
        "features": feats,
        "n_rollouts_unparsed": sum(t["n_unparsed"] for t in tasks.values()),
        "n_rollouts_agent_fail": sum(t["n_agent_fail"] for t in tasks.values()),
        "concentration_matched": matched,
        "modal_wrong_concentration_UNMATCHED": {
            "warning": "NEVER 每题 8 次失败、MOVABLE 1~7 次,失败次数少则众数占比机械偏高;"
                       "此块结构性不可比,只作对照,不可单独引用。干净版见 concentration_matched。",
            "never": conc(nev), "movable": conc(mov),
            "mannwhitney_U": float(u), "p": float(p_mw), "cliffs_delta": float(delta),
        },
        "pass_count_hist": dict(collections.Counter(t["n_pass"] for t in tasks.values())),
        "init_pass_rate": sum(t["n_pass"] for t in tasks.values()) / L["n_rollout"],
        "n_options_values": sorted({t["n_options"] for t in tasks.values() if t["n_options"]}),
        "random_guess_baseline": (1 / max({t["n_options"] for t in tasks.values() if t["n_options"]})
                                  if any(t["n_options"] for t in tasks.values()) else None),
        "detection_power": {
            "mde_task_level_pp": two_prop_mde(len(nev), len(mov), p_pool) * 100,
            "note": "对 125 题、NEVER/MOVABLE 两子集,alpha=0.05 双侧、power=0.8 下"
                    "能检出的最小比例差(以 meta 题占比的合并基线算)",
        },
    }


# ======================================================================== 主体
def compute() -> dict:
    S = load_ssb()
    L = load_livemath()
    st = ssb_stats(S)
    lt = livemath_stats(L)

    # ---- 天花板 vs skill 没写对:换别的 skill 状态还过不过
    ssb_never = [t for t in S["tasks"].values() if t["subset"] == "NEVER"]
    lm_never = [t for t in L["tasks"].values() if t["subset"] == "NEVER"]
    ssb_other = load_pass_counts(SSB_OTHER)
    lm_other = load_pass_counts(LM_OTHER)
    st["rescue"] = rescue_block(
        ssb_never, ssb_other,
        lambda t: t["AB_frac"] is not None and t["AB_frac"] > 0.5,
        ("多数失败是 A/B", "其余"))
    st["rescue"]["tags_used"] = ssb_other["tags_used"]
    st["rescue"]["n_states"] = ssb_other["n_states"]
    lt["rescue"] = rescue_block(
        lm_never, lm_other, lambda t: bool(t.get("has_meta")),
        ("有 meta 选项", "无 meta 选项"))
    lt["rescue"]["tags_used"] = lm_other["tags_used"]
    lt["rescue"]["n_states"] = lm_other["n_states"]

    tasks = S["tasks"]
    hist = collections.Counter(t["n_pass"] for t in tasks.values())
    n_never = hist[0]
    n_tasks = len(tasks)
    total_pass = sum(t["n_pass"] for t in tasks.values())
    total_fail = S["n_rollout"] - total_pass

    # phase4 §5.2 复核
    repro = {
        "source": "runs/analysis/phase4/ssb_stall_diagnosis.md §三",
        "n_rollout": S["n_rollout"], "n_pass": total_pass,
        "pass_rate": total_pass / S["n_rollout"], "n_fail": total_fail,
        "classes": {c: st["crosstab"]["counts"]["ALL"][c] for c in CLASS_ORDER},
        "class_share_of_fail": {c: st["crosstab"]["counts"]["ALL"][c] / total_fail
                                for c in CLASS_ORDER},
        "A_plus_B": st["AB_key"]["ALL"]["k"],
        "A_plus_B_share": st["AB_key"]["ALL"]["share"],
        "phase4_reported": {"n_rollout": 2240, "n_pass": 449, "pass_rate": 0.2004,
                            "n_fail": 1791, "A": 327, "A_share": 0.183,
                            "B": 579, "B_share": 0.323, "C": 797, "C_share": 0.445,
                            "D": 31, "D_share": 0.017, "E": 42, "E_share": 0.023,
                            "F": 15, "F_share": 0.008, "AB_share": 0.506},
    }
    rep = repro["phase4_reported"]
    repro["match"] = {
        "n_rollout": S["n_rollout"] == rep["n_rollout"],
        "n_pass": total_pass == rep["n_pass"],
        "n_fail": total_fail == rep["n_fail"],
        "A": st["crosstab"]["counts"]["ALL"]["A_formula_instead_of_value"] == rep["A"],
        "B": st["crosstab"]["counts"]["ALL"]["B_target_cell_empty"] == rep["B"],
        "C": st["crosstab"]["counts"]["ALL"]["C_wrong_value"] == rep["C"],
        "D": st["crosstab"]["counts"]["ALL"]["D_workbook_broken"] == rep["D"],
        "E": st["crosstab"]["counts"]["ALL"]["E_script_crash"] == rep["E"],
        "F": st["crosstab"]["counts"]["ALL"]["F_timeout_infra"] == rep["F"],
        "AB_share_within_0.002": abs(st["AB_key"]["ALL"]["share"] - rep["AB_share"]) < 0.002,
    }

    return {
        "meta": {
            "analysis": "phase7 §4 —— 0/8 题的失败模式交叉表",
            "date": "2026-09-20",
            "compute": "零算力,只读 runs/rerun/{ssb_init,init}/k1..k8",
            "script": "scripts_ours/phase7_nevertask.py",
            "subset_rule": "NEVER = init k=8 下 0/8;MOVABLE = >=1/8",
            "ssb_class_rule_source":
                "scripts_ours/phase4_ssb_stall.py:38 (PAT_CODE_FORMULA) 与 :97-112 (classify_fail),逐字复用",
            "primary_test": "题为单位(Mann-Whitney on per-task A+B share;以及多数类 2x2 Fisher)",
        },
        "ssb": {
            "n_tasks": n_tasks, "n_rollout": S["n_rollout"],
            "pass_count_hist": {str(i): hist[i] for i in range(K + 1)},
            "n_never": n_never, "never_share": n_never / n_tasks,
            "never_ci95": list(wilson(n_never, n_tasks)),
            "n_movable": n_tasks - n_never,
            "n_always": hist[K],
            "reproduction_of_phase4": repro,
            **st,
        },
        "livemath": lt,
        "livemath_per_task": {
            tid: {k: t[k] for k in ["n_pass", "subset", "correct_label", "correct_is_meta",
                                    "has_meta", "meta_label", "n_options", "modal_wrong",
                                    "modal_wrong_n", "modal_wrong_frac", "n_distinct_wrong",
                                    "bet_meta_n", "task_type"]}
            for tid, t in L["tasks"].items()
        },
        "ssb_per_task": {
            tid: {"n_pass": t["n_pass"], "subset": t["subset"],
                  "class_counts": t["class_counts"], "AB_frac": t["AB_frac"],
                  "dominant_class": t["dominant_class"],
                  "instruction_type": t["instruction_type"]}
            for tid, t in tasks.items()
        },
    }


# ======================================================================== md
def pct(x, nd=1):
    return "—" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{100*x:.{nd}f}%"


def f(x, nd=3):
    return "—" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x:.{nd}f}"


def pfmt(p):
    if p is None or (isinstance(p, float) and math.isnan(p)):
        return "—"
    return f"{p:.3g}" if p >= 1e-4 else f"{p:.2e}"


def write_md(R: dict) -> str:
    S = R["ssb"]
    L = R["livemath"]
    ct = S["crosstab"]
    AB = S["AB_key"]
    L_ = []
    w = L_.append

    w("# phase7 §4 —— \"从来没有一条 trajectory 做对过\"的那批题:失败模式交叉表")
    w("")
    w("**日期**:2026-09-20 ｜ **算力**:零(只读 `runs/rerun/ssb_init/k1..k8/` 与 "
      "`runs/rerun/init/k1..k8/`,无模型调用、无 rollout)")
    w("**脚本**:`scripts_ours/phase7_nevertask.py`(`--verify` 逐项 assert 本文数字 == json)")
    w("**产出**:`runs/analysis/phase7/never_pass_crosstab.json` + 本文")
    w("**子集定义(预先写死)**:`NEVER` = init k=8 下 **0/8**;`MOVABLE` = **≥1/8**")
    w("")
    w("---")
    w("")
    w("## 〇、一句话结论")
    w("")
    w(f"SSB 280 题里 **{S['n_never']} 道是 0/8**({pct(S['never_share'])},"
      f"Wilson 95% CI [{pct(S['never_ci95'][0])}, {pct(S['never_ci95'][1])}])。")
    w("")
    w(f"论文 Figure 4 那条规则覆盖的 A+B 两类,在**从未通过**子集里占失败题次 "
      f"**{pct(AB['NEVER']['share'])}**({AB['NEVER']['k']}/{AB['NEVER']['n']}),"
      f"在**能动**子集里占 **{pct(AB['MOVABLE']['share'])}**({AB['MOVABLE']['k']}/{AB['MOVABLE']['n']}),"
      f"差 **{S['AB_diff_pp']:+.1f} pp**。")
    w("")
    mw = S["test_task_level_mannwhitney"]
    mj = S["test_task_level_majority_2x2"]
    w(f"以**题**为单位的主检验:每题 A+B 占比的 Mann–Whitney U = {f(mw['U'],0)},"
      f"**p = {pfmt(mw['p'])}**,Cliff's δ = {f(mw['cliffs_delta'])};"
      f"\"多数失败落在 A/B\"的题占比 {pct(mj['share_never'])} vs {pct(mj['share_movable'])},"
      f"Fisher **p = {pfmt(mj['p_fisher'])}**,OR = {f(mj['odds_ratio'],2)},"
      f"Cohen's h = {f(mj['cohen_h'])}。")
    w("")
    rsc = S["rescue"]["continuous"]
    w(f"**但换一份 skill 看的直接证据不支持把这句话说满**:在 NEVER 子集内部,"
      f"\"多数失败是 A/B\"的题在**我们实际进化出来的 {S['rescue']['n_states']} 份 skill** 下"
      f"(每题额外 {S['rescue']['n_extra_samples_per_task']} 次采样)通过率均值 "
      f"{pct(rsc['mean_rate_g1'])},\"其余\"是 {pct(rsc['mean_rate_g0'])},"
      f"Mann–Whitney p = {pfmt(rsc['p'])}、Cliff's δ = {f(rsc['cliffs_delta'])} —— 一份都没救到。")
    w("")
    lmw = L["features"]["meta_option_present"]
    lrc = L["rescue"]["continuous"]
    w(f"LiveMath 125 题里 **{L['n_never']} 道是 0/8**({pct(L['never_share'])})。"
      f"MCQ 看不到失败\"机制\",只能看选项结构:meta 选项在场的题在 NEVER 子集里占 "
      f"{pct(lmw['never']['share'])}、在 MOVABLE 子集里占 {pct(lmw['movable']['share'])}"
      f"(Fisher p = {pfmt(lmw['p_fisher_raw'])})。**LiveMath 这边拿到了 SSB 拿不到的那种直接证据**:"
      f"init 判 0/8 的 45 题里,那 {lmw['never']['k']} 道有 meta 选项的题在别的 skill 下通过率均值 "
      f"**{pct(lrc['mean_rate_g1'])}**,另外 {L['rescue']['g0']['n']} 道只有 "
      f"**{pct(lrc['mean_rate_g0'])}**(Cliff's δ = {f(lrc['cliffs_delta'])},"
      f"p = {pfmt(lrc['p'])})—— 这批\"永远不过\"里 {pct(lmw['never']['share'])} 不是能力天花板,"
      f"是 init skill 少写了一条(捷径)规则。")
    w("")
    mid_s0 = S["n_tasks"] - S["n_never"] - S["n_always"]
    n_al = sum(v for k, v in L["pass_count_hist"].items() if int(k) == K)
    mid_l0 = L["n_tasks"] - L["n_never"] - n_al
    w(f"顺带一个 §4 点名要的数字:在 k=8 这个预算里\"看得见能上能下\"的题(既非 0/8 也非 8/8),"
      f"SSB 只有 **{mid_s0}/{S['n_tasks']} = {pct(mid_s0/S['n_tasks'])}**、"
      f"LiveMath 只有 **{mid_l0}/{L['n_tasks']} = {pct(mid_l0/L['n_tasks'])}**。")
    w("")
    w("---")
    w("")

    # ---------------- §1 复核
    rp = S["reproduction_of_phase4"]
    w("## 一、先复核 phase4 §5.2 的 18.3% / 32.3%,并贴出分类规则")
    w("")
    w("### 1.1 分类规则(逐字复用,未改一个字符)")
    w("")
    w("本节不新写分类器。判据直接取自 `scripts_ours/phase4_ssb_stall.py`:")
    w("")
    w("**(a) `phase4_ssb_stall.py:38` —— 判\"这次生成的代码有没有往单元格里写 Excel 公式字符串\"**")
    w("")
    w("```python")
    w('PAT_CODE_FORMULA = re.compile(r"""["\']=[A-Z]{2,}\\(|=\\s*f?["\']\\s*=""")')
    w("```")
    w("")
    w("即只认两种显式签名:引号紧跟 `=FUNC(`,或\"赋值成一个以 `=` 开头的字符串\"。"
      "用 f-string 拼半截公式的**不算**,所以 A 类是下界。"
      "扫的文件是 `runs/rerun/ssb_init/k{1..8}/predictions/<task_id>/code.py`。")
    w("")
    w("**(b) `phase4_ssb_stall.py:97-112` —— 6 分类**")
    w("")
    w("```python")
    w("def classify_fail(r):")
    w('    fr = r.get("fail_reason") or ""')
    w('    if fr.startswith("task-timeout"):                      return "F_timeout_infra"')
    w('    if fr == "no-test-cases" or r.get("phase") == "setup":  return "F_timeout_infra"')
    w('    if fr.startswith("exec-error") or fr.startswith("unexpected:"):')
    w('                                                            return "E_script_crash"')
    w('    if fr.startswith("eval-mismatch: worksheet not found") \\')
    w('       or fr.startswith("eval-mismatch: load error"):       return "D_workbook_broken"')
    w('    if fr.startswith("eval-mismatch: value@"):')
    w('        return "AB_none" if fr.endswith("pred=None") else "C_wrong_value"')
    w('    return "F_timeout_infra"')
    w("```")
    w("")
    w("`AB_none`(目标格读出来是 `None`)再用 (a) 劈成两类:")
    w("代码里有公式签名 -> **A 该写值却写了公式**;没有 -> **B 目标格空着**。")
    w("")
    w("### 1.2 复核结果")
    w("")
    w("| 量 | 本次重算 | phase4 §三报的 | 一致? |")
    w("|---|---|---|---|")
    w(f"| rollout 总数 | {rp['n_rollout']} | {rp['phase4_reported']['n_rollout']} | "
      f"{'✅' if rp['match']['n_rollout'] else '❌'} |")
    w(f"| 通过 | {rp['n_pass']} ({pct(rp['pass_rate'],2)}) | {rp['phase4_reported']['n_pass']} "
      f"({pct(rp['phase4_reported']['pass_rate'],2)}) | {'✅' if rp['match']['n_pass'] else '❌'} |")
    w(f"| 失败 | {rp['n_fail']} | {rp['phase4_reported']['n_fail']} | "
      f"{'✅' if rp['match']['n_fail'] else '❌'} |")
    for c, key in [("A_formula_instead_of_value", "A"), ("B_target_cell_empty", "B"),
                   ("C_wrong_value", "C"), ("D_workbook_broken", "D"),
                   ("E_script_crash", "E"), ("F_timeout_infra", "F")]:
        w(f"| {CLASS_LABEL[c]} | {rp['classes'][c]} ({pct(rp['class_share_of_fail'][c])}) | "
          f"{rp['phase4_reported'][key]} ({pct(rp['phase4_reported'][key+'_share'])}) | "
          f"{'✅' if rp['match'][key] else '❌'} |")
    w(f"| **A+B** | **{rp['A_plus_B']} ({pct(rp['A_plus_B_share'])})** | "
      f"**{pct(rp['phase4_reported']['AB_share'])}** | "
      f"{'✅' if rp['match']['AB_share_within_0.002'] else '❌'} |")
    w("")
    allmatch = all(rp["match"].values())
    w(f"**{'全部逐项复现' if allmatch else '有不一致项,见上表 ❌'}。**"
      + ("" if allmatch else " 后续结论以本次重算为准,并在此标明差异。"))
    w("")
    w("---")
    w("")

    # ---------------- §2 SSB 交叉表
    w("## 二、SSB:0/8 是多少题,两个子集的失败模式交叉表")
    w("")
    w("### 2.1 §4-问题 1:280 题里 init k=8 为 0/8 的有几道")
    w("")
    w("| 通过数 | 题数 |")
    w("|---|---|")
    for i in range(K + 1):
        w(f"| {i}/8 | {S['pass_count_hist'][str(i)]} |")
    w("")
    w(f"**0/8 共 {S['n_never']} 道 / 280 = {pct(S['never_share'])}**"
      f"(Wilson 95% CI [{pct(S['never_ci95'][0])}, {pct(S['never_ci95'][1])}]);"
      f"8/8 共 {S['n_always']} 道;能动(≥1/8)共 {S['n_movable']} 道。")
    w("")
    w("> 口径提醒(沿用 phase7 §1.1 的更正):0/8 **不等于**\"物理上不可能做对\"。"
      "k=8 全败时真实通过率的 95% 上界仍有 0.31。这里 `NEVER` 只是\"在 k=8 这个预算里一次都没看见过成功\"。")
    w("")
    w("**顺带给\"涨分的分母其实小得多\"一个具体数字**:")
    w("")
    mid_s = S["n_tasks"] - S["n_never"] - S["n_always"]
    mid_l = L["n_tasks"] - L["n_never"] - sum(v for k, v in L["pass_count_hist"].items()
                                              if int(k) == K)
    n_always_l = sum(v for k, v in L["pass_count_hist"].items() if int(k) == K)
    w("| | 全部 | 0/8(看不出能不能动) | 8/8(没有上涨余地) | **两头都不是** |")
    w("|---|---|---|---|---|")
    w(f"| SSB | {S['n_tasks']} | {S['n_never']} ({pct(S['n_never']/S['n_tasks'])}) | "
      f"{S['n_always']} ({pct(S['n_always']/S['n_tasks'])}) | "
      f"**{mid_s} ({pct(mid_s/S['n_tasks'])})** |")
    w(f"| LiveMath | {L['n_tasks']} | {L['n_never']} ({pct(L['n_never']/L['n_tasks'])}) | "
      f"{n_always_l} ({pct(n_always_l/L['n_tasks'])}) | "
      f"**{mid_l} ({pct(mid_l/L['n_tasks'])})** |")
    w("")
    w(f"也就是说,在 k=8 这个观测预算里**看得见能上能下**的题,SSB 只有 {mid_s}/{S['n_tasks']} = "
      f"{pct(mid_s/S['n_tasks'])}、LiveMath 只有 {mid_l}/{L['n_tasks']} = {pct(mid_l/L['n_tasks'])}。"
      "报出来的涨分是在这么小的分母上发生的。(再次强调:0/8 那一列不是\"不可能\",只是\"这个预算下看不出来\"。)")
    w("")
    w("### 2.2 §4-问题 2:两个子集分别的失败模式占比")
    w("")
    w(f"分母是**失败题次**:NEVER 子集 {ct['n_fail_rollouts']['NEVER']} 次"
      f"(= {S['n_never']} 题 × 8,全败),MOVABLE 子集 {ct['n_fail_rollouts']['MOVABLE']} 次。")
    w("")
    w("| 失败类 | 从未通过(0/8) | 占比 | 95% CI | 能动(≥1/8) | 占比 | 95% CI | 差(pp) | Cohen's h | Fisher p(原始) | Holm 校正 | 小样本? |")
    w("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for c in CLASS_ORDER:
        pc = S["per_class"][c]
        w(f"| {CLASS_LABEL[c]} | {pc['never']['k']} | {pct(pc['never']['share'])} | "
          f"[{pct(pc['never']['ci95'][0])}, {pct(pc['never']['ci95'][1])}] | "
          f"{pc['movable']['k']} | {pct(pc['movable']['share'])} | "
          f"[{pct(pc['movable']['ci95'][0])}, {pct(pc['movable']['ci95'][1])}] | "
          f"{pc['diff_pp']:+.1f} | {f(pc['cohen_h'])} | {pfmt(pc['p_fisher_raw'])} | "
          f"{pfmt(pc['p_fisher_holm'])} | {'**是**' if pc['small_sample_flag'] else '否'} |")
    w(f"| **A+B(论文 Figure 4 覆盖的)** | **{AB['NEVER']['k']}** | **{pct(AB['NEVER']['share'])}** | "
      f"[{pct(AB['NEVER']['ci95'][0])}, {pct(AB['NEVER']['ci95'][1])}] | "
      f"**{AB['MOVABLE']['k']}** | **{pct(AB['MOVABLE']['share'])}** | "
      f"[{pct(AB['MOVABLE']['ci95'][0])}, {pct(AB['MOVABLE']['ci95'][1])}] | "
      f"**{S['AB_diff_pp']:+.1f}** | {f(S['AB_cohen_h'])} | — | — | 否 |")
    w("")
    w("\"小样本?\"列的判据:2×2 表最小期望格 < 5 记为是。")
    w("")
    pa = S["per_class"]["A_formula_instead_of_value"]
    pb = S["per_class"]["B_target_cell_empty"]
    pc_ = S["per_class"]["C_wrong_value"]
    w(f"**这张表里的 A+B 差不是两类平分的**:A(该写值却写了公式)差 {pa['diff_pp']:+.1f} pp"
      f"(Holm p = {pfmt(pa['p_fisher_holm'])}),B(目标格空着)只差 {pb['diff_pp']:+.1f} pp"
      f"(Holm p = {pfmt(pb['p_fisher_holm'])},不显著)。"
      f"镜像的一类是 C(值算错):{pc_['diff_pp']:+.1f} pp(Holm p = {pfmt(pc_['p_fisher_holm'])})。"
      "读法是:**\"从未通过\"的题更多地卡在\"写了公式所以读出来是 None\",\"能动\"的题更多地卡在\"算错了值\"**。")
    w("")
    w("> 这一列 Fisher p 全部在 **rollout 层**算,与 §2.3 的 ③ 同样**忽略了题内聚类、偏乐观**。"
      "它们只用来给出各类差异的相对次序,不作为独立结论;唯一被当成结论的 A+B 差有题层主检验(§2.3)。")
    w("")

    # ---------------- §3 关键检验
    w("### 2.3 §4-问题 3(核心):那 50.6% 的两类在两个子集里差多少 —— 带检验与效应量")
    w("")
    w("**统计纪律**:2240 条 rollout 聚在 280 道题里,同一题的 8 次采样不独立。"
      "所以**主检验放在题这一层**,rollout 层的卡方只作参考并标成反保守。")
    w("")
    rl = S["test_rollout_level"]
    w("| 检验 | 单位 | 统计量 | p | 效应量 | 备注 |")
    w("|---|---|---|---|---|---|")
    w(f"| **① 每题 A+B 占比的 Mann–Whitney U** | 题 | U = {f(mw['U'],0)}"
      f"(n={mw['n_never']} vs {mw['n_movable']}) | **{pfmt(mw['p'])}** | "
      f"Cliff's δ = {f(mw['cliffs_delta'])} | **主检验** |")
    w(f"| **② \"多数失败落在 A/B\"的题占比 2×2 Fisher** | 题 | "
      f"OR = {f(mj['odds_ratio'],2)} | **{pfmt(mj['p_fisher'])}** | "
      f"Cohen's h = {f(mj['cohen_h'])};差 {mj['diff_pp']:+.1f} pp | **主检验二** |")
    w(f"| ③ rollout 层 2×2 卡方 | rollout | χ² = {f(rl['chi2'],2)} | {pfmt(rl['p_chi2'])} | "
      f"OR = {f(rl['odds_ratio'],2)} | **反保守**,忽略题内聚类 |")
    w(f"| ④ ③ 做设计效应修正 | rollout | χ²/deff = {f(rl['chi2_deff_corrected'],2)} | "
      f"{pfmt(rl['p_chi2_deff_corrected'])} | ICC = {f(rl['icc_within_task'])}、"
      f"deff = {f(rl['design_effect'],2)} | 聚类修正后 |")
    w("")
    w(f"两个子集的逐题 A+B 占比:NEVER 均值 {pct(mw['mean_AB_frac_never'])}、"
      f"中位数 {pct(mw['median_AB_frac_never'])};MOVABLE 均值 {pct(mw['mean_AB_frac_movable'])}、"
      f"中位数 {pct(mw['median_AB_frac_movable'])}。")
    w("")
    w(f"\"多数失败落在 A/B\"的题:NEVER {mj['table_[majAB, not] x [NEVER, MOVABLE]'][0][0]}/"
      f"{sum(mj['table_[majAB, not] x [NEVER, MOVABLE]'][0])} = {pct(mj['share_never'])} "
      f"(CI [{pct(mj['ci95_never'][0])}, {pct(mj['ci95_never'][1])}]);"
      f"MOVABLE {mj['table_[majAB, not] x [NEVER, MOVABLE]'][1][0]}/"
      f"{sum(mj['table_[majAB, not] x [NEVER, MOVABLE]'][1])} = {pct(mj['share_movable'])} "
      f"(CI [{pct(mj['ci95_movable'][0])}, {pct(mj['ci95_movable'][1])}])。")
    w("")
    dp = S["detection_power"]
    w("**实测检出能力(§八纪律要求,开跑前就算)**:在现有 n 下、α=0.05 双侧、power=0.8,")
    w("")
    w(f"- rollout 层能检出的最小 A+B 占比差 = **{dp['mde_rollout_level_pp']:.1f} pp**;"
      f"按 deff={f(rl['design_effect'],2)} 修正后 ≈ **{dp['mde_rollout_level_pp_deff_adj']:.1f} pp**")
    w(f"- 题层(多数类 2×2)能检出的最小差 = **{dp['mde_task_level_pp']:.1f} pp**")
    w("")
    w("也就是说,本节**没有**能力否定小于上述门槛的差异;任何\"没差别\"的说法都只在这个门槛之内成立。")
    w("")
    w("### 2.4 天花板还是 skill 没写对:把这批题拿去别的 skill 状态下看一眼")
    w("")
    rs = S["rescue"]
    w(f"§4 真正要回答的是\"是 skill 没写对,还是能力天花板\"。占比差是相关证据;"
      f"**直接证据**是:同一道 0/8 的题,换一份 skill 还过不过。硬盘上现成有 "
      f"{rs['n_states']} 份别的 skill 状态的 held-out 重跑"
      f"(`runs/rerun/{{{', '.join(rs['tags_used'][:3])}, ...}}/k1..k8`),每题额外 "
      f"**{rs['n_extra_samples_per_task']} 次采样**。")
    w("")
    w(f"init 判 0/8 的 {rs['n_tasks_checked']} 道题里,**{rs['overall_rescued']} 道"
      f"({pct(rs['overall_rescue_rate'])})在至少一份别的 skill 下通过过至少一次**。")
    w("")
    rc = rs["resampling_caveat"]
    w(f"> **这个绝对数不能单独解读**:多采 {rs['n_extra_samples_per_task']} 次本身就会救活一批题。"
      f"真实通过率 p=0.005 的题被救活的概率是 {pct(rc['p_0.005'])}、p=0.01 是 {pct(rc['p_0.01'])}、"
      f"p=0.02 是 {pct(rc['p_0.02'])}。所以**只有组间比较是干净的**(两组额外采样次数完全相同)。")
    w("")
    w("| NEVER 子集内分组 | 被救活 | 救活率 | 95% CI |")
    w("|---|---|---|---|")
    for g in ("g1", "g0"):
        v = rs[g]
        w(f"| {v['name']} | {v['k']}/{v['n']} | {pct(v['rate'])} | "
          f"[{pct(v['ci95'][0])}, {pct(v['ci95'][1])}] |")
    w("")
    w(f"差 **{rs['diff_pp']:+.1f} pp**,OR = {f(rs['odds_ratio'],2)},"
      f"Cohen's h = {f(rs['cohen_h'])},Fisher **p = {pfmt(rs['p_fisher'])}**;"
      f"本比较的检出门槛(α=.05 双侧、power=.8)是 **{rs['mde_pp']:.1f} pp**"
      + ("(注:两组都在 0% 或 100%,这个门槛数退化,不可解读)" if rs["mde_degenerate"] else "") + "。")
    w("")
    if rs["continuous"]:
        cc = rs["continuous"]
        w(f"二值\"救活\"在多采这么多次之后容易撞天花板,所以同时比连续量 —— 每题在那 "
          f"{rs['n_extra_samples_per_task']} 次里的**通过率**:"
          f"{rs['g1']['name']} 均值 {pct(cc['mean_rate_g1'])}(中位数 {pct(cc['median_rate_g1'])})、"
          f"{rs['g0']['name']} 均值 {pct(cc['mean_rate_g0'])}(中位数 {pct(cc['median_rate_g0'])}),"
          f"差 {cc['diff_pp']:+.1f} pp,Mann–Whitney **p = {pfmt(cc['p'])}**,"
          f"Cliff's δ = {f(cc['cliffs_delta'])}。")
        w("")
    w("---")
    w("")

    # ---------------- §4 LiveMath
    w("## 三、LiveMath:同样做一遍,但只做到 MCQ 真能支持的粒度")
    w("")
    w("### 3.1 先说清楚能做到什么粒度(不硬套 SSB 的分类)")
    w("")
    w("SSB 的 6 分类之所以成立,是因为每条 rollout 留下了**可执行的中间产物**"
      "(`code.py`、写出来的 `.xlsx`、`fail_reason` 里带 `pred=` 的实际读数),"
      "从这些东西能读出失败的**机制**。LiveMath 是 5 选 1 的 MCQ,一条 rollout 落盘的判定信息只有一个标签:"
      "`fail_reason` 的全部形态是 `MCQ=0: predicted '<label>'...`,除此之外没有任何机制信号。")
    w("")
    w("实测:`runs/rerun/init/k*/results.jsonl` 里 "
      f"`agent_ok=False` 的有 0 条、`predicted_label` 解析不出来的有 0 条 —— "
      "**连\"格式坏掉\"这一类都是空的**。所以 LiveMath 这边**不存在**与 A/B/C/D/E/F 对应的失败模式分类,"
      "硬套只会造出假类别。下面报的是**选项结构**与**答案分布**这两个真能看见的粒度。")
    w("")
    w("### 3.2 §4-问题 4:125 题里多少道 0/8")
    w("")
    w("| 通过数 | 题数 |")
    w("|---|---|")
    for i in range(K + 1):
        w(f"| {i}/8 | {L['pass_count_hist'].get(i, L['pass_count_hist'].get(str(i), 0))} |")
    w("")
    w(f"**0/8 共 {L['n_never']} 道 / 125 = {pct(L['never_share'])}**"
      f"(Wilson 95% CI [{pct(L['never_ci95'][0])}, {pct(L['never_ci95'][1])}]);"
      f"能动 {L['n_movable']} 道。")
    w("")
    sc = L["shortcut_check"]
    w(f"**数据集捷径复核**(从 `runs/rerun/init/k1/predictions/<id>/target_user_prompt.txt` 的 "
      f"`## Choices` 段解析):含 meta 选项的题 {sc['n_tasks_with_meta_option']} 道,"
      f"meta 选项就是正确答案的题 {sc['n_tasks_whose_correct_is_meta']} 道,"
      f"\"在场 ⟺ 即正确\" {'**成立**' if sc['meta_present_iff_meta_correct'] else '**不成立**'}。")
    w("")
    w("### 3.3 两个子集在可观测特征上的对比")
    w("")
    w("**(a) 选项结构**")
    w("")
    w("| 特征 | 从未通过(0/8) | 能动(≥1/8) | 差(pp) | OR | Cohen's h | Fisher p | Holm | 小样本? |")
    w("|---|---|---|---|---|---|---|---|---|")
    fl = {"meta_option_present": "题里有 meta 选项(= 有捷径可走)"}
    for k, lab in fl.items():
        v = L["features"][k]
        w(f"| {lab} | {v['never']['k']}/{v['never']['n']} = {pct(v['never']['share'])} | "
          f"{v['movable']['k']}/{v['movable']['n']} = {pct(v['movable']['share'])} | "
          f"{v['diff_pp']:+.1f} | {f(v['odds_ratio'],2)} | {f(v['cohen_h'])} | "
          f"{pfmt(v['p_fisher_raw'])} | {pfmt(v['p_fisher_holm'])} | "
          f"{'**是**' if v['small_sample_flag'] else '否'} |")
    w("")
    w("只列这一个特征:由 §3.2 复核过的恒等式(meta 选项在场 ⟺ 它就是答案,54/54),"
      "\"正确答案是 meta\" 与它是同一个指示变量,再列一行只会让 Holm 白白惩罚一个重复检验。")
    w("")
    w(f"**(b) 格式层**:全部 1000 条 rollout 里 `predicted_label` 解析不出来的 "
      f"{L['n_rollouts_unparsed']} 条、`agent_ok=False` 的 {L['n_rollouts_agent_fail']} 条。"
      "两个子集都是 0,**没有可比的格式失败**,不做检验。")
    w("")
    w("**(c) 答案集中度 —— 必须做等失败次数匹配**")
    w("")
    w("这里有一个**结构性陷阱**:NEVER 每题恒有 8 次失败,MOVABLE 只有 8−n_pass 次。"
      "失败次数越少,\"众数选项占比\"机械地越高(只失败 1 次时占比恒为 100%)。"
      "直接比两个子集等于在比失败次数,不是在比集中度。")
    cm = L["concentration_matched"]
    if cm:
        mf, asl = cm["modal_frac"], cm["all_same_label"]
        w("")
        w(f"**匹配口径(预先写死)**:固定 m = {cm['m']},每题按 `k1..k8` 的顺序取**前 {cm['m']} 次失败**;"
          f"NEVER 的 {cm['n_never']} 题全部可用,MOVABLE 只有 n_pass=1(恰好 {cm['m']} 次失败)的 "
          f"{cm['n_movable']} 题可用。")
        w("")
        w("| 量(m=%d 匹配后) | 从未通过 | 能动(n_pass=1) | 差 | 检验 | 效应量 |" % cm["m"])
        w("|---|---|---|---|---|---|")
        w(f"| 众数错误选项占比(均值 / 中位数) | {pct(mf['never_mean'])} / {pct(mf['never_median'])} | "
          f"{pct(mf['movable_mean'])} / {pct(mf['movable_median'])} | {mf['diff_pp']:+.1f} pp | "
          f"Mann–Whitney p = {pfmt(mf['p'])} | Cliff's δ = {f(mf['cliffs_delta'])} |")
        w(f"| {cm['m']} 次全错在**同一个**选项上 | {asl['never']['k']}/{asl['never']['n']} = "
          f"{pct(asl['never']['share'])} | {asl['movable']['k']}/{asl['movable']['n']} = "
          f"{pct(asl['movable']['share'])} | {asl['diff_pp']:+.1f} pp | "
          f"Fisher p = {pfmt(asl['p_fisher'])} | OR = {f(asl['odds_ratio'],2)}、"
          f"h = {f(asl['cohen_h'])} |")
        w("")
        w(f"\"全错在同一个选项\"这一格的检出门槛是 **{asl['mde_pp']:.1f} pp**"
          f"(n = {asl['never']['n']} vs {asl['movable']['n']},样本量小,已标注)。")
        w("")
    mc = L["modal_wrong_concentration_UNMATCHED"]
    w(f"> 对照(**结构性不可比,不可单独引用**):不做匹配时 NEVER 众数占比均值 "
      f"{pct(mc['never']['mean'])}、MOVABLE {pct(mc['movable']['mean'])},"
      f"Mann–Whitney p = {pfmt(mc['p'])}、Cliff's δ = {f(mc['cliffs_delta'])} —— "
      f"这个数里混着失败次数的差异,列在这里只是为了说明为什么要做上面的匹配。")
    w("")
    w(f"**实测检出能力**:125 题拆成 {L['n_never']} / {L['n_movable']} 两个子集后,"
      f"α=0.05 双侧、power=0.8 下能检出的最小比例差是 **{L['detection_power']['mde_task_level_pp']:.1f} pp**。"
      "小于这个差的\"无差别\"在本数据上判不了。")
    w("")
    w("### 3.4 天花板还是 skill 没写对:换别的 skill 状态看一眼")
    w("")
    lr = L["rescue"]
    lrc = lr["resampling_caveat"]
    w(f"和 §2.4 同一个做法。硬盘上有 {lr['n_states']} 份别的 LiveMath skill 状态的 held-out 重跑,"
      f"每题额外 **{lr['n_extra_samples_per_task']} 次采样**。")
    w("")
    w(f"init 判 0/8 的 {lr['n_tasks_checked']} 道题里,**{lr['overall_rescued']} 道"
      f"({pct(lr['overall_rescue_rate'])})在至少一份别的 skill 下通过过**。")
    w("")
    w(f"> 同样的重采样警告:p=0.005 的题在 {lr['n_extra_samples_per_task']} 次里被救活的概率是 "
      f"{pct(lrc['p_0.005'])}、p=0.01 是 {pct(lrc['p_0.01'])}。只有组间比较干净。")
    w("")
    w("| NEVER 子集内分组 | 被救活 | 救活率 | 95% CI |")
    w("|---|---|---|---|")
    for g in ("g1", "g0"):
        v = lr[g]
        w(f"| {v['name']} | {v['k']}/{v['n']} | {pct(v['rate'])} | "
          f"[{pct(v['ci95'][0])}, {pct(v['ci95'][1])}] |")
    w("")
    w(f"差 **{lr['diff_pp']:+.1f} pp**,OR = {f(lr['odds_ratio'],2)},"
      f"Cohen's h = {f(lr['cohen_h'])},Fisher **p = {pfmt(lr['p_fisher'])}**;"
      f"检出门槛 **{lr['mde_pp']:.1f} pp**"
      + ("(注:两组都在 0% 或 100%,这个门槛数退化,不可解读)" if lr["mde_degenerate"] else "") + "。")
    w("")
    if lr["continuous"]:
        cc = lr["continuous"]
        w(f"二值\"救活\"在这里**完全撞了天花板**(两组都 100%),所以必须看连续量 —— "
          f"每题在那 {lr['n_extra_samples_per_task']} 次里的**通过率**:"
          f"{lr['g1']['name']} 均值 {pct(cc['mean_rate_g1'])}(中位数 {pct(cc['median_rate_g1'])})、"
          f"{lr['g0']['name']} 均值 {pct(cc['mean_rate_g0'])}(中位数 {pct(cc['median_rate_g0'])}),"
          f"差 **{cc['diff_pp']:+.1f} pp**,Mann–Whitney **p = {pfmt(cc['p'])}**,"
          f"Cliff's δ = {f(cc['cliffs_delta'])}。")
        w("")
    w("---")
    w("")

    # ---------------- §5 判读
    w("## 四、判读(§4 预先写死的两行)")
    w("")
    w("> | 结果 | 结论 |")
    w("> |---|---|")
    w("> | 主导失败模式集中在\"从未通过\"子集 | \"永远不过\"有相当一部分是 skill 没写对,不是能力天花板 |")
    w("> | 分布与\"能动\"子集无差别 | 该线索不成立,照实报 |")
    w("")
    sig_mw = mw["p"] < 0.05
    sig_mj = mj["p_fisher"] < 0.05
    direction = "高于" if S["AB_diff_pp"] > 0 else "低于"
    w(f"**SSB 落在哪一行**:A+B 在 NEVER 子集占 {pct(AB['NEVER']['share'])}、"
      f"在 MOVABLE 子集占 {pct(AB['MOVABLE']['share'])},NEVER {direction} MOVABLE "
      f"{abs(S['AB_diff_pp']):.1f} pp。")
    w("")
    if sig_mw and sig_mj and S["AB_diff_pp"] > 0:
        w("两个题层主检验都显著、方向一致(NEVER 更集中在 A+B),"
          "**按 §4 写死的判读口径,落在第一行**:主导失败模式确实更集中在\"从未通过\"子集。")
        w("")
        rsc = S["rescue"]["continuous"]
        w(f"**但 §2.4 的直接证据不支持把这句话说满。** 在 NEVER 子集内部,"
          f"\"多数失败是 A/B\"的题被别的 skill 状态救活的比例是 {pct(S['rescue']['g1']['rate'])},"
          f"\"其余\"是 {pct(S['rescue']['g0']['rate'])}(Fisher p = {pfmt(S['rescue']['p_fisher'])},"
          f"检出门槛 {S['rescue']['mde_pp']:.1f} pp);连续量(那 "
          f"{S['rescue']['n_extra_samples_per_task']} 次里的通过率)是 "
          f"{pct(rsc['mean_rate_g1'])} vs {pct(rsc['mean_rate_g0'])}"
          f"(Mann–Whitney p = {pfmt(rsc['p'])},Cliff's δ = {f(rsc['cliffs_delta'])})。"
          f"**我们实际进化出来的 16 份 skill,一份都没把这批 A/B 题救得更多。**")
        w("")
        w("所以 SSB 上准确的说法是:**\"永远不过\"的题确实更集中在那两类论文点名的、原则上 skill 能写的失败模式上"
          "(相关证据成立),但我们这条进化链产出的 skill 没有一份兑现了这个可能性(干预证据缺席)。** "
          "这两句话不矛盾 —— 它恰好和 phase4 §5.2 的结论咬合:我们的 optimizer 在 A 类上是**朝反方向**推的"
          "(45 条 ranked edit 里说对 1 条、说反 11 条,见 `runs/analysis/phase4/ssb_stall_diagnosis.md` §三)。")
    elif (not sig_mw) and (not sig_mj):
        w(f"两个题层主检验都不显著(p = {pfmt(mw['p'])} / {pfmt(mj['p_fisher'])}),"
          f"**落在第二行**:该线索在本数据上不成立,照实报。"
          f"注意这不是\"无效应\"的断言 —— 本节的检出门槛是题层 "
          f"{dp['mde_task_level_pp']:.1f} pp,小于它的真实差异测不出来。")
    else:
        w(f"两个题层主检验结论不一致(Mann–Whitney p = {pfmt(mw['p'])}、"
          f"多数类 Fisher p = {pfmt(mj['p_fisher'])}),**不能干净地落在任何一行**,照实报。"
          f"检出门槛:题层 {dp['mde_task_level_pp']:.1f} pp。")
    w("")
    w(f"**LiveMath 落在哪一行**:没有失败模式可分类(§3.1),所以 §4 那两行**字面上不适用**。"
      f"可观测特征里最强的信号是 meta 选项在场与否:"
      f"{pct(lmw['never']['share'])} vs {pct(lmw['movable']['share'])},"
      f"Fisher p = {pfmt(lmw['p_fisher_raw'])}、Holm 校正后 {pfmt(lmw['p_fisher_holm'])}、"
      f"Cohen's h = {f(lmw['cohen_h'])}。")
    w("")
    lrc = L["rescue"]["continuous"]
    w(f"**而 §3.4 在 LiveMath 上给出了 SSB 拿不到的那种直接证据。** init 判 0/8 的 45 道题里,"
      f"{L['features']['meta_option_present']['never']['k']} 道有 meta 选项。这 "
      f"{L['features']['meta_option_present']['never']['k']} 道在别的 skill 状态下的通过率均值是 "
      f"**{pct(lrc['mean_rate_g1'])}**(中位数 {pct(lrc['median_rate_g1'])}),"
      f"另外 {L['rescue']['g0']['n']} 道无 meta 选项的只有 **{pct(lrc['mean_rate_g0'])}**"
      f"(中位数 {pct(lrc['median_rate_g0'])});差 {lrc['diff_pp']:+.1f} pp,"
      f"Mann–Whitney p = {pfmt(lrc['p'])},**Cliff's δ = {f(lrc['cliffs_delta'])}**(近乎完全分离)。")
    w("")
    w(f"这是**落在第一行的存在性证明**:LiveMath 的\"从未通过\"里有 "
      f"{L['features']['meta_option_present']['never']['k']}/{L['n_never']} = "
      f"{pct(lmw['never']['share'])} 不是能力天花板,而是 init skill 少写了一条规则 —— "
      f"证据不是推断,是同一批题在别的 skill 文本下真的过了一半以上。"
      f"代价是这条规则恰好是 benchmark 的捷径(meta 选项在场 ⟺ 它就是答案),"
      f"所以\"skill 能救\"与\"skill 学到了真本事\"在 LiveMath 上是两回事。")
    w("")
    w("---")
    w("")
    w("## 五、口径与局限(逐条)")
    w("")
    w("1. **A 类是下界**。`PAT_CODE_FORMULA` 只认显式的 `\"=FUNC(\"` 与\"赋值成以 `=` 开头的字符串\","
      "用 f-string 拼半截公式的没算进去(`phase4_ssb_stall.py:37-38` 的原注)。"
      "若真实 A 类更大,A/B 的内部切分会变,但 **A+B 合计不受影响** —— 两类的并集就是"
      "\"`eval-mismatch: value@… pred=None`\",与代码扫描无关。所以核心问题用的是 A+B 而不是单独的 A。")
    w("2. **0/8 ≠ 不可能**。见 §2.1 的口径提醒。`NEVER` 是\"k=8 预算内没见过成功\"。")
    w("3. **NEVER 子集的失败题次恒等于 8×题数**,MOVABLE 子集每题只有 8−n_pass 次失败。"
      "所以两个子集的 rollout 层分母天然不同,占比才是可比的量,绝对计数不是。")
    w("4. **主检验用题为单位**,因为 rollout 在题内强相关"
      f"(实测 ICC = {f(rl['icc_within_task'])}、design effect = {f(rl['design_effect'],2)})。"
      "rollout 层的 p 值(③)比真实情况乐观,已在表里标注。")
    w("5. **逐类比较做了 Holm 校正**(SSB 6 类一族)。最小期望格 < 5 的类已在表里标 \"小样本\"。")
    w("6. **§2.4 / §3.4 的\"救活率\"绝对数不可单独引用**。别的 skill 状态给每题多采了 "
      f"{S['rescue']['n_extra_samples_per_task']}(SSB)/ {L['rescue']['n_extra_samples_per_task']}"
      "(LiveMath)次,真实通过率略大于 0 的题本来就会被采出来。**只有组间比较干净**"
      "(两组额外采样次数逐次相等),所以判读只用组间差,不用绝对数。")
    w("7. **§2.4 的\"别的 skill\"只是我们这条链产出的那 "
      f"{S['rescue']['n_states']} 份**,而 phase4 已判定它们整体是负收益"
      "(16 个 edit 合计净 −388,`runs/analysis/addendum2/5_4_ssb_gross.md`)。"
      "所以那里的阴性只能写成\"**我们产出的 skill 没把这批 A/B 题救到**\","
      "**不能**写成\"任何 skill 都救不到\" —— 后者本实验没有测过。"
      "LiveMath 那边(§3.4)是阳性,不受这条限制。")
    w("8. **§3.3(c) 的集中度必须匹配失败次数**。未匹配版已标成结构性不可比。"
      f"匹配版 n 很小({cm['n_never'] if cm else '—'} vs {cm['n_movable'] if cm else '—'}),"
      "检出门槛已随表给出。")
    nopt = L["n_options_values"]
    base = L["random_guess_baseline"]
    w(f"9. **LiveMath 的 {L['n_tasks']} 题全部是 {nopt[0]} 选 1**"
      f"(实测 `n_options` 取值集合 = {nopt}),所以\"随机猜\"的基线是 {pct(base)},"
      f"`init` 的 {pct(L['init_pass_rate'])} 只比它高 {100*(L['init_pass_rate']-base):.1f} pp。")
    w("10. **本文所有\"无差别 / 不成立\"的表述都带检出门槛**(§2.3、§2.4、§3.3、§3.4),"
      "不写成\"没有效应\"。")
    w("")
    return "\n".join(L_) + "\n"


# ==================================================================== verify
def verify(R: dict, md: str) -> None:
    S, L = R["ssb"], R["livemath"]
    ct, AB = S["crosstab"], S["AB_key"]
    n = 0

    def need(sub, why):
        nonlocal n
        assert sub in md, f"VERIFY FAIL [{why}]: {sub!r} not in md"
        n += 1

    need(f"**{S['n_never']} 道是 0/8**", "ssb never count")
    need(f"{AB['NEVER']['k']}/{AB['NEVER']['n']}", "AB never")
    need(f"{AB['MOVABLE']['k']}/{AB['MOVABLE']['n']}", "AB movable")
    need(f"**{S['AB_diff_pp']:+.1f} pp**", "AB diff")
    for c, lab in [("A_formula_instead_of_value", "A decomp"),
                   ("B_target_cell_empty", "B decomp"), ("C_wrong_value", "C decomp")]:
        need(f"{S['per_class'][c]['diff_pp']:+.1f} pp", lab)
        need(f"Holm p = {pfmt(S['per_class'][c]['p_fisher_holm'])}", lab + " p")
    for i in range(K + 1):
        need(f"| {i}/8 | {S['pass_count_hist'][str(i)]} |", f"ssb hist {i}")
    for c in CLASS_ORDER:
        pc = S["per_class"][c]
        need(f"| {CLASS_LABEL[c]} | {pc['never']['k']} | {pct(pc['never']['share'])} | ",
             f"class row {c}")
        need(f"{pc['movable']['k']} | {pct(pc['movable']['share'])} | ", f"class row mov {c}")
    rp = S["reproduction_of_phase4"]
    for c, key in [("A_formula_instead_of_value", "A"), ("B_target_cell_empty", "B"),
                   ("C_wrong_value", "C"), ("D_workbook_broken", "D"),
                   ("E_script_crash", "E"), ("F_timeout_infra", "F")]:
        need(f"| {CLASS_LABEL[c]} | {rp['classes'][c]} ({pct(rp['class_share_of_fail'][c])}) |",
             f"repro {key}")
    need(f"| **A+B** | **{rp['A_plus_B']} ({pct(rp['A_plus_B_share'])})** |", "repro AB")
    mw, mj, rl = (S["test_task_level_mannwhitney"], S["test_task_level_majority_2x2"],
                  S["test_rollout_level"])
    need(f"**{pfmt(mw['p'])}**", "mw p")
    need(f"Cliff's δ = {f(mw['cliffs_delta'])}", "mw delta")
    need(f"**{pfmt(mj['p_fisher'])}**", "maj p")
    need(f"OR = {f(mj['odds_ratio'],2)}", "maj or")
    need(f"χ² = {f(rl['chi2'],2)}", "chi2")
    need(f"ICC = {f(rl['icc_within_task'])}", "icc")
    need(f"deff = {f(rl['design_effect'],2)}", "deff")
    dp = S["detection_power"]
    need(f"**{dp['mde_rollout_level_pp']:.1f} pp**", "mde rollout")
    need(f"**{dp['mde_task_level_pp']:.1f} pp**", "mde task")
    need(f"**{L['n_never']} 道是 0/8**", "lm never")
    need(f"/ 125 = {pct(L['never_share'])}**", "lm never share")
    for k, v in L["features"].items():
        need(f"{v['never']['k']}/{v['never']['n']} = {pct(v['never']['share'])} | "
             f"{v['movable']['k']}/{v['movable']['n']} = {pct(v['movable']['share'])} |",
             f"lm feat {k}")
    cm = L["concentration_matched"]
    if cm:
        mf, asl = cm["modal_frac"], cm["all_same_label"]
        need(f"{pct(mf['never_mean'])} / {pct(mf['never_median'])}", "lm matched modal never")
        need(f"{pct(mf['movable_mean'])} / {pct(mf['movable_median'])}", "lm matched modal mov")
        need(f"Cliff's δ = {f(mf['cliffs_delta'])} |", "lm matched delta")
        need(f"{asl['never']['k']}/{asl['never']['n']} = {pct(asl['never']['share'])}",
             "lm matched allsame never")
        need(f"{asl['movable']['k']}/{asl['movable']['n']} = {pct(asl['movable']['share'])}",
             "lm matched allsame mov")
        need(f"**{asl['mde_pp']:.1f} pp**", "lm matched mde")
    need(f"解析不出来的 {L['n_rollouts_unparsed']} 条", "lm unparsed")
    need(f"取值集合 = {L['n_options_values']}", "lm n_options")
    need(f"`init` 的 {pct(L['init_pass_rate'])}", "lm init pass rate")
    assert abs(L["init_pass_rate"] - 0.273) < 1e-9, L["init_pass_rate"]
    n += 1
    sc = L["shortcut_check"]
    need(f"含 meta 选项的题 {sc['n_tasks_with_meta_option']} 道", "lm meta present")
    need(f"meta 选项就是正确答案的题 {sc['n_tasks_whose_correct_is_meta']} 道", "lm meta correct")
    need(f"**{L['detection_power']['mde_task_level_pp']:.1f} pp**", "lm mde")
    for side, blk in (("ssb", S["rescue"]), ("lm", L["rescue"])):
        need(f"**{blk['overall_rescued']} 道", f"{side} rescue total")
        need(f"差 **{blk['diff_pp']:+.1f} pp**,OR = {f(blk['odds_ratio'],2)}", f"{side} rescue diff")
        need(f"Fisher **p = {pfmt(blk['p_fisher'])}**", f"{side} rescue p")
        for g in ("g1", "g0"):
            v = blk[g]
            need(f"| {v['name']} | {v['k']}/{v['n']} | {pct(v['rate'])} |", f"{side} rescue {g}")
        if blk["continuous"]:
            cc = blk["continuous"]
            need(f"均值 {pct(cc['mean_rate_g1'])}(中位数 {pct(cc['median_rate_g1'])})",
                 f"{side} cont g1")
            need(f"均值 {pct(cc['mean_rate_g0'])}(中位数 {pct(cc['median_rate_g0'])})",
                 f"{side} cont g0")
            need(f"Cliff's δ = {f(cc['cliffs_delta'])}", f"{side} cont delta")
        assert blk["g1"]["n"] + blk["g0"]["n"] == blk["n_tasks_checked"], side
        assert blk["g1"]["k"] + blk["g0"]["k"] == blk["overall_rescued"], side
        n += 2

    # 内部一致性
    assert S["n_never"] + S["n_movable"] == S["n_tasks"] == 280
    assert sum(int(v) for v in S["pass_count_hist"].values()) == 280
    assert ct["n_fail_rollouts"]["NEVER"] == S["n_never"] * K
    assert ct["n_fail_rollouts"]["ALL"] == \
        ct["n_fail_rollouts"]["NEVER"] + ct["n_fail_rollouts"]["MOVABLE"]
    assert sum(ct["counts"]["ALL"].values()) == ct["n_fail_rollouts"]["ALL"]
    for s in ("NEVER", "MOVABLE"):
        assert sum(ct["counts"][s].values()) == ct["n_fail_rollouts"][s], s
    assert L["n_never"] + L["n_movable"] == L["n_tasks"] == 125
    assert L["n_rollout"] == 1000 and S["n_rollout"] == 2240
    n += 9
    print(f"[verify] OK — {n} 项逐项通过(md 数字 == json)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--verify", action="store_true")
    a = ap.parse_args()
    os.makedirs(OUT_DIR, exist_ok=True)
    R = compute()
    md = write_md(R)
    with open(OUT_JSON, "w") as fh:
        json.dump(R, fh, ensure_ascii=False, indent=1)
    with open(OUT_MD, "w") as fh:
        fh.write(md)
    print(f"wrote {OUT_JSON}")
    print(f"wrote {OUT_MD}")
    if a.verify:
        verify(json.load(open(OUT_JSON)), open(OUT_MD).read())

    S, L = R["ssb"], R["livemath"]
    AB = S["AB_key"]
    print(f"\n[SSB] 0/8 = {S['n_never']}/280 = {pct(S['never_share'])}")
    print(f"      A+B share  NEVER {pct(AB['NEVER']['share'])} ({AB['NEVER']['k']}/{AB['NEVER']['n']})"
          f"  vs MOVABLE {pct(AB['MOVABLE']['share'])} ({AB['MOVABLE']['k']}/{AB['MOVABLE']['n']})"
          f"  diff {S['AB_diff_pp']:+.1f}pp")
    mw = S["test_task_level_mannwhitney"]; mj = S["test_task_level_majority_2x2"]
    print(f"      task-level MW p={pfmt(mw['p'])} delta={f(mw['cliffs_delta'])} | "
          f"majority Fisher p={pfmt(mj['p_fisher'])} OR={f(mj['odds_ratio'],2)}")
    print(f"      rollout chi2 p={pfmt(S['test_rollout_level']['p_chi2'])} -> deff-corrected "
          f"p={pfmt(S['test_rollout_level']['p_chi2_deff_corrected'])}")
    print(f"      MDE task {S['detection_power']['mde_task_level_pp']:.1f}pp / "
          f"rollout(deff-adj) {S['detection_power']['mde_rollout_level_pp_deff_adj']:.1f}pp")
    rs = S["rescue"]
    print(f"      rescue: {rs['overall_rescued']}/{rs['n_tasks_checked']} "
          f"({pct(rs['overall_rescue_rate'])}) by {rs['n_states']} other skills "
          f"(+{rs['n_extra_samples_per_task']} samples) | "
          f"{rs['g1']['name']} {pct(rs['g1']['rate'])} vs {rs['g0']['name']} {pct(rs['g0']['rate'])} "
          f"p={pfmt(rs['p_fisher'])} MDE={rs['mde_pp']:.1f}pp")
    print(f"[LM ] 0/8 = {L['n_never']}/125 = {pct(L['never_share'])}")
    for k, v in L["features"].items():
        print(f"      {k:26s} NEVER {pct(v['never']['share']):>6s} vs MOVABLE "
              f"{pct(v['movable']['share']):>6s}  p={pfmt(v['p_fisher_raw'])} "
              f"holm={pfmt(v['p_fisher_holm'])}")
    lr = L["rescue"]
    print(f"      rescue: {lr['overall_rescued']}/{lr['n_tasks_checked']} "
          f"({pct(lr['overall_rescue_rate'])}) by {lr['n_states']} other skills "
          f"(+{lr['n_extra_samples_per_task']} samples) | "
          f"{lr['g1']['name']} {pct(lr['g1']['rate'])} vs {lr['g0']['name']} {pct(lr['g0']['rate'])} "
          f"p={pfmt(lr['p_fisher'])} MDE={lr['mde_pp']:.1f}pp")


if __name__ == "__main__":
    sys.exit(main())
