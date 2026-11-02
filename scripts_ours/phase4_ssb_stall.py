#!/usr/bin/env python3
"""phase4 §5.2 — SSB 进化停滞诊断（零算力，全部从已落盘数据重算）。

产出 runs/analysis/phase4/ssb_stall_diagnosis.json，并在 --verify 模式下
逐项 assert runs/analysis/phase4/ssb_stall_diagnosis.md 里引用的数字与 json 一致。

用法:
    python3 scripts_ours/phase4_ssb_stall.py          # 计算 + 写 json
    python3 scripts_ours/phase4_ssb_stall.py --verify # 再跑一遍 + 校验 md
"""
from __future__ import annotations

import collections
import glob
import json
import math
import os
import re
import sys

ST = "/remote-home/ziyesong/SkillTriage"
OUT_DIR = os.path.join(ST, "runs/analysis/phase4")
OUT_JSON = os.path.join(OUT_DIR, "ssb_stall_diagnosis.json")
OUT_MD = os.path.join(OUT_DIR, "ssb_stall_diagnosis.md")

CHAINS = ["evolve_ssb", "evolve_ssb2"]
INIT_SKILL = os.path.join(
    ST, "downloads/repos/SkillOpt/skillopt/envs/spreadsheetbench/skills/initial.md"
)

# 候选 -> 对应的 held-out 重跑 tag
def rerun_tag(chain: str, step: int) -> str:
    return ("ssb" if chain == "evolve_ssb" else "ssb2") + f"_{step:04d}"


# ---------------------------------------------------------------- 正则字典
# 写 Excel 公式字符串的代码签名（保守口径：只认显式的 "=FUNC(" 或 赋值成以 = 开头的字符串）
PAT_CODE_FORMULA = re.compile(r"""["']=[A-Z]{2,}\(|=\s*f?["']\s*=""")

# edit 内容里"教模型写公式"的签名
PAT_EDIT_PUSH_FORMULA = re.compile(
    r"formulas? (must|should) start with|start formulas with|writing formulas? (to|in) (cells|openpyxl)"
    r"|assign the formula|write the formulas? to the target|formula construction"
    r"|construct(ing)? (the |an |excel )?formula|=SUMPRODUCT|=SUMIFS|=INDEX\(",
    re.I,
)
# edit 内容里"算出静态值再写"的签名（论文报告 SkillOpt 学到的关键规则）
PAT_EDIT_STATIC_VALUE = re.compile(
    r"compute the result in python|write the numeric value instead of a formula"
    r"|static value|evaluated static",
    re.I,
)
# 论文报告的第二条关键规则：把目标区间填满（含原本空白的结果格）
PAT_EDIT_FILL_ALL = re.compile(
    r"blank result cells|complete target range|fill (all|every|the entire)"
    r"|including (currently )?blank|do not skip (empty|blank)|remaining blanks",
    re.I,
)
# 复述 initial.md 已有 5 条规则
PAT_EDIT_DUP_INITIAL = re.compile(
    r"pandas\.to_excel|never use any other third-party|do not hardcode row counts"
    r"|preserve sheets and cells|inspect headers|list sheets"
    r"|INPUT_PATH.*OUTPUT_PATH.*top",
    re.I,
)
# 单题业务值 / 单题坐标的字面量（instance-specific 泄漏）
INSTANCE_TOKENS = [
    "'PK'", "Chickens", "NS/SCHED", "Hárok1", "Hărok1", "Manual Result",
    "Average Performing", "PL Recon Items", "8CPARK", "Slurry", "CALL PT",
    "FUTURE", "Statement Recon Items", "Consolidated Tracker", "Column E",
    "column G", "R6", "P6", "Q6", "Volym", "Munka1",
]
# 与 initial.md "Preserve sheets and cells not mentioned" 冲突的破坏性指令
PAT_EDIT_DESTRUCTIVE = re.compile(
    r"clear existing content|delete_rows\(2|write starting from row 1"
    r"|rebuild the sheet|ws\.clear", re.I,
)


def pearson(x, y):
    n = len(x)
    mx, my = sum(x) / n, sum(y) / n
    sx = math.sqrt(sum((a - mx) ** 2 for a in x))
    sy = math.sqrt(sum((b - my) ** 2 for b in y))
    return sum((a - mx) * (b - my) for a, b in zip(x, y)) / (sx * sy)


def ranks(v):
    order = sorted(range(len(v)), key=lambda i: v[i])
    r = [0] * len(v)
    for j, i in enumerate(order):
        r[i] = j
    return r


# ------------------------------------------------------- 1. held-out 失败分类
def classify_fail(r: dict) -> str:
    """把一条 rollout 结果归到 6 大类之一（只对失败调用）。"""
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


def scan_rerun(tag: str, need_code: bool = True) -> dict:
    base = os.path.join(ST, "runs/rerun", tag)
    n = npass = nform = 0
    cls = collections.Counter()
    none_with_formula = 0
    for kdir in sorted(glob.glob(base + "/k*")):
        rf = os.path.join(kdir, "results.jsonl")
        if not os.path.exists(rf):
            continue
        for line in open(rf):
            r = json.loads(line)
            n += 1
            npass += r["hard"]
            has_f = False
            if need_code:
                cp = os.path.join(kdir, "predictions", str(r["id"]), "code.py")
                if os.path.exists(cp):
                    try:
                        has_f = bool(PAT_CODE_FORMULA.search(open(cp, errors="ignore").read()))
                    except OSError:
                        has_f = False
                nform += int(has_f)
            if r["ok"]:
                continue
            c = classify_fail(r)
            if c == "AB_none":
                if has_f:
                    c = "A_formula_instead_of_value"
                    none_with_formula += 1
                else:
                    c = "B_target_cell_empty"
            cls[c] += 1
    return {
        "tag": tag, "n": n, "n_pass": npass, "pass_rate": npass / n if n else 0.0,
        "n_formula_write": nform, "formula_write_rate": nform / n if n else 0.0,
        "fail_classes": dict(cls), "n_fail": n - npass,
        "none_with_formula": none_with_formula,
    }


# -------------------------------------------------- 2. 候选 edit 的静态特征
def load_candidates() -> list[dict]:
    out = []
    for chain in CHAINS:
        for d in sorted(glob.glob(os.path.join(ST, "runs", chain, "steps/step_*"))):
            step = int(os.path.basename(d).split("_")[1])
            rec = json.load(open(os.path.join(d, "step_record.json")))
            if rec.get("action") == "skip_no_patches":
                continue
            edits = json.load(open(os.path.join(d, "ranked_edits.json")))["edits"]
            report = json.load(open(os.path.join(d, "edit_apply_report.json")))
            parent_p = os.path.join(ST, "runs", chain, f"skills/skill_v{step-1:04d}.md")
            parent = open(parent_p).read()
            cand = open(os.path.join(d, "candidate_skill.md")).read()

            flags = collections.Counter()
            missing_anchor = []
            per_edit = []
            for i, e in enumerate(edits):
                c = e.get("content") or ""
                t = e.get("target") or ""
                blob = c + " || " + t
                ef = set()
                if PAT_EDIT_PUSH_FORMULA.search(blob):
                    flags["push_formula"] += 1
                    ef.add("push_formula")
                if PAT_EDIT_STATIC_VALUE.search(blob):
                    flags["static_value"] += 1
                    ef.add("static_value")
                if PAT_EDIT_FILL_ALL.search(blob):
                    flags["fill_all_targets"] += 1
                    ef.add("fill_all_targets")
                if PAT_EDIT_DUP_INITIAL.search(blob):
                    flags["dup_initial"] += 1
                    ef.add("dup_initial")
                if PAT_EDIT_DESTRUCTIVE.search(blob):
                    flags["destructive"] += 1
                    ef.add("destructive")
                if any(k in blob for k in INSTANCE_TOKENS):
                    flags["instance_specific"] += 1
                    ef.add("instance_specific")
                per_edit.append(ef)
                if e["op"] != "append" and t and t not in parent and t not in cand[: cand.find(t) + 1]:
                    # 锚点既不在 parent 里；排除"本步前一条 edit 刚创建的小节"这种合法链式锚点
                    created_earlier = any(
                        t.strip() in (edits[j].get("content") or "") for j in range(i)
                    )
                    if not created_earlier:
                        missing_anchor.append(i)
                        ef.add("missing_anchor")

            # 每条 edit 取一个互斥标签：跑偏 > 改得不好 > 没得改 > 中性新增
            edit_labels = []
            for ef in per_edit:
                if {"instance_specific", "missing_anchor"} & ef:
                    edit_labels.append("跑偏")
                elif {"push_formula", "destructive"} & ef:
                    edit_labels.append("改得不好")
                elif "dup_initial" in ef:
                    edit_labels.append("没得改")
                else:
                    edit_labels.append("中性新增")

            # digest 里被"编造"的失败模式：pattern 的 task_ids 全部是 timeout/infra 失败
            dg_p = os.path.join(d, "trajectory_digest.json")
            confab = {"n_patterns": 0, "n_confabulated": 0, "n_tasks_confabulated": 0}
            rows = [json.loads(l) for l in open(os.path.join(d, "rollout/results.jsonl"))]
            bad_ids = {
                str(r["id"]) for r in rows
                if not r["ok"] and classify_fail(r) == "F_timeout_infra"
            }
            if os.path.exists(dg_p):
                dg = json.load(open(dg_p))
                for p in dg.get("failure_patterns", []):
                    ids = {str(x) for x in p.get("task_ids", [])}
                    confab["n_patterns"] += 1
                    if ids and ids <= bad_ids:
                        confab["n_confabulated"] += 1
                        confab["n_tasks_confabulated"] += len(ids)

            roll = collections.Counter()
            for r in rows:
                roll["n"] += 1
                roll["pass"] += r["hard"]
                if not r["ok"]:
                    roll[classify_fail(r)] += 1

            out.append({
                "chain": chain, "step": step, "tag": rerun_tag(chain, step),
                "n_edits_merged": rec["n_edits_merged"], "n_edits_ranked": rec["n_edits_ranked"],
                "edit_budget": rec["edit_budget"],
                "selection_hard": rec["selection_hard"], "current_score": rec["current_score"],
                "action": rec["action"],
                "parent_len": len(parent), "candidate_len": len(cand),
                "growth_x": round(len(cand) / len(parent), 2),
                "apply_status": [r["status"] for r in report],
                "edit_flags": dict(flags), "missing_anchor_idx": missing_anchor,
                "edit_labels": edit_labels,
                "digest": confab,
                "rollout": {
                    "n": roll["n"], "pass": roll["pass"],
                    "timeout_infra": roll["F_timeout_infra"],
                    "crash": roll["E_script_crash"],
                    "eval_none": roll["AB_none"], "eval_wrong": roll["C_wrong_value"],
                    "broken": roll["D_workbook_broken"],
                },
            })
    return out


# ---------------------------------------------------------------- main
def compute() -> dict:
    init = scan_rerun("ssb_init")
    cands = load_candidates()
    for c in cands:
        c["heldout"] = scan_rerun(c["tag"])
        c["heldout"]["net_vs_init"] = c["heldout"]["n_pass"] - init["n_pass"]
        c["delta_formula_rate"] = round(
            c["heldout"]["formula_write_rate"] - init["formula_write_rate"], 4
        )

    # ---- 分类（判据先写死，见 md §4；digest 编造率单独报，不进标签规则）----
    edit_tally = collections.Counter()
    for c in cands:
        f = c["edit_flags"]
        n_off = f.get("instance_specific", 0) + len(c["missing_anchor_idx"])
        n_bad = f.get("push_formula", 0) + f.get("destructive", 0)
        n_dup = f.get("dup_initial", 0)
        c["edit_label_counts"] = dict(collections.Counter(c["edit_labels"]))
        for k, v in c["edit_label_counts"].items():
            edit_tally[k] += v
        if n_bad or c["delta_formula_rate"] >= 0.02:
            c["verdict"] = "改得不好"
            c["verdict_reason"] = (
                "至少一条 edit 把最大的那根杠杆（写公式 vs 写静态值）或"
                "保留性原则朝错误方向推；held-out 上写公式率相对 init 变化 "
                f'{c["delta_formula_rate"]:+.4f}')
        elif n_off:
            c["verdict"] = "跑偏"
            c["verdict_reason"] = "含单题字面量，或锚点在父 skill 里根本不存在"
        elif n_dup:
            c["verdict"] = "没得改"
            c["verdict_reason"] = "改动基本是复述 initial.md 已有规则"
        else:
            c["verdict"] = "中性新增"
            c["verdict_reason"] = "方向对、内容通用，但 held-out 上没兑现"

    tally = collections.Counter(c["verdict"] for c in cands)

    # ---- 公式轴相关性 ----
    xs = [c["delta_formula_rate"] for c in cands]
    ys = [c["heldout"]["net_vs_init"] for c in cands]
    up = [c for c in cands if c["delta_formula_rate"] > 0]
    dn = [c for c in cands if c["delta_formula_rate"] < 0]
    formula_axis = {
        "init_formula_write_rate": round(init["formula_write_rate"], 4),
        "pearson_r": round(pearson(xs, ys), 3),
        "spearman_rho": round(pearson(ranks(xs), ranks(ys)), 3),
        "n": len(cands),
        "n_increased": len(up),
        "mean_net_increased": round(sum(c["heldout"]["net_vs_init"] for c in up) / len(up), 1),
        "n_positive_among_increased": sum(1 for c in up if c["heldout"]["net_vs_init"] > 0),
        "n_decreased": len(dn),
        "mean_net_decreased": round(sum(c["heldout"]["net_vs_init"] for c in dn) / len(dn), 1),
        "n_positive_among_decreased": sum(1 for c in dn if c["heldout"]["net_vs_init"] > 0),
    }

    # ---- 45 条 edit 的整体标签统计 ----
    edit_totals = collections.Counter()
    n_edits = 0
    for c in cands:
        n_edits += c["n_edits_ranked"]
        for k, v in c["edit_flags"].items():
            edit_totals[k] += v
    edit_totals = dict(edit_totals)
    edit_totals["n_edits_total"] = n_edits
    edit_totals["n_missing_anchor"] = sum(len(c["missing_anchor_idx"]) for c in cands)

    # ---- 覆盖检查：45 条 edit 分别对准了哪一类失败 ----
    COVER = {
        "B_bounds_maxrow": r"max_row|max_column|hardcode row|actual data (extent|bounds)|boundary row",
        "C_normalize_lookup": r"\.strip\(\)|\.lower\(\)|case-insensitive|normali[sz]|is not None"
                              r"|None (safety|check)|type (mismatch|conversion)|datetime|serial",
        "E_api_correctness": r"1-based|does not exist in openpyxl|is not a valid"
                             r"|not directly accessible|get_column_letter|MergedCell|StyleProxy",
        "data_only_true": r"data_only\s*=\s*True",
        "data_only_false": r"data_only\s*=\s*False",
    }
    cover = collections.Counter()
    for chain in CHAINS:
        for d in sorted(glob.glob(os.path.join(ST, "runs", chain, "steps/step_*"))):
            f = os.path.join(d, "ranked_edits.json")
            if not os.path.exists(f):
                continue
            for e in json.load(open(f))["edits"]:
                blob = (e.get("content") or "") + " || " + (e.get("target") or "")
                for k, p in COVER.items():
                    if re.search(p, blob, re.I):
                        cover[k] += 1
    cover = dict(cover)

    # ---- 进化期 LLM 调用失败（chain1 专有）----
    llm_failed = 0
    for chain in CHAINS:
        for d in sorted(glob.glob(os.path.join(ST, "runs", chain, "steps/step_*"))):
            for line in open(os.path.join(d, "rollout/results.jsonl")):
                if "llm-call-failed" in line:
                    llm_failed += 1
    cover["llm_call_failed_rollouts"] = llm_failed

    # ---- gate / selection 噪声 ----
    def sel_base(chain):
        p = os.path.join(ST, "runs", chain, "selection_eval_baseline/results.jsonl")
        return {r["id"]: r["hard"] for r in (json.loads(l) for l in open(p))}
    a, b = sel_base("evolve_ssb"), sel_base("evolve_ssb2")
    gate = {
        "selection_split_n": len(a),
        "rollouts_per_task": 1,
        "baseline_ssb": sum(a.values()) / len(a),
        "baseline_ssb2": sum(b.values()) / len(b),
        "baseline_disagree_tasks": sum(1 for i in a if a[i] != b[i]),
        "deltas": [round(c["selection_hard"] - c["current_score"], 4) for c in cands],
    }
    gate["n_below"] = sum(1 for d in gate["deltas"] if d < 0)
    gate["n_tie"] = sum(1 for d in gate["deltas"] if d == 0)
    gate["n_above"] = sum(1 for d in gate["deltas"] if d > 0)
    gate["mean_delta"] = round(sum(gate["deltas"]) / len(gate["deltas"]), 4)
    gate["sign_test_p"] = round(0.5 ** gate["n_below"], 8)

    # ---- 进化期 rollout 的证据污染 ----
    roll = collections.Counter()
    roll_all = collections.Counter()
    for chain in CHAINS:
        for d in sorted(glob.glob(os.path.join(ST, "runs", chain, "steps/step_*"))):
            rows = [json.loads(l) for l in open(os.path.join(d, "rollout/results.jsonl"))]
            rec = json.load(open(os.path.join(d, "step_record.json")))
            has_cand = rec.get("action") != "skip_no_patches"
            for r in rows:
                roll_all["n"] += 1
                roll_all["pass"] += r["hard"]
                if not r["ok"]:
                    roll_all[classify_fail(r)] += 1
                if has_cand:
                    roll["n"] += 1
                    roll["pass"] += r["hard"]
                    if not r["ok"]:
                        roll[classify_fail(r)] += 1
    contamination = {
        "all_24_steps": {
            "n": roll_all["n"], "pass": roll_all["pass"],
            "n_fail": roll_all["n"] - roll_all["pass"],
            "infra_fail": roll_all["F_timeout_infra"],
            "infra_share_of_fail": round(
                roll_all["F_timeout_infra"] / (roll_all["n"] - roll_all["pass"]), 4),
        },
        "16_candidate_steps": {
            "n": roll["n"], "pass": roll["pass"], "n_fail": roll["n"] - roll["pass"],
            "infra_fail": roll["F_timeout_infra"],
            "infra_share_of_fail": round(roll["F_timeout_infra"] / (roll["n"] - roll["pass"]), 4),
            "eval_none": roll["AB_none"], "eval_wrong": roll["C_wrong_value"],
            "crash": roll["E_script_crash"], "broken": roll["D_workbook_broken"],
        },
        "heldout_init_infra_share_of_fail": round(
            init["fail_classes"].get("F_timeout_infra", 0) / init["n_fail"], 4),
        "n_confabulated_patterns": sum(c["digest"]["n_confabulated"] for c in cands),
        "n_patterns_total": sum(c["digest"]["n_patterns"] for c in cands),
        "n_steps_with_confabulation": sum(1 for c in cands if c["digest"]["n_confabulated"]),
    }

    # ---- 确认过的真破坏（ssb2_0009）----
    conf = json.load(open(os.path.join(
        ST, "runs/analysis/addendum2/pc64_ssb2_0009_confirm.json")))
    per_task = {}
    for tid in ["15671", "54274", "45063"]:
        row = {}
        for label, tag in [("init", "ssb_init"), ("cand", "ssb2_0009")]:
            n = p = f = 0
            for kdir in sorted(glob.glob(os.path.join(ST, "runs/rerun", tag, "k*"))):
                rf = os.path.join(kdir, "results.jsonl")
                if not os.path.exists(rf):
                    continue
                for line in open(rf):
                    r = json.loads(line)
                    if str(r["id"]) != tid:
                        continue
                    n += 1
                    p += r["hard"]
                    cp = os.path.join(kdir, "predictions", tid, "code.py")
                    if os.path.exists(cp) and PAT_CODE_FORMULA.search(
                            open(cp, errors="ignore").read()):
                        f += 1
            row[label] = {"n": n, "pass": p, "formula_write": f}
        per_task[tid] = row

    return {
        "meta": {
            "task": "phase4 §5.2 SSB 进化停滞诊断",
            "date": "2026-09-18",
            "compute": "zero-GPU, 全部从已落盘 runs/ 重算",
            "script": "scripts_ours/phase4_ssb_stall.py",
        },
        "init": init,
        "candidates": cands,
        "verdict_tally": dict(tally),
        "edit_level_tally": dict(edit_tally),
        "formula_axis": formula_axis,
        "edit_totals": edit_totals,
        "coverage_edit_counts": cover,
        "gate": gate,
        "contamination": contamination,
        "ssb2_0009_confirm": {"k64": conf, "per_task_k8": per_task},
    }


# --------------------------------------------------------------- md 自校验
def verify(js: dict) -> None:
    md = open(OUT_MD, encoding="utf-8").read()
    # 统一负号/破折号，避免排版用的 U+2212 / U+2013 影响逐字比对
    md = md.replace("−", "-").replace("–", "-")
    init = js["init"]
    fc = init["fail_classes"]
    nf = init["n_fail"]
    ga = js["gate"]
    fa = js["formula_axis"]
    ct = js["contamination"]
    et = js["edit_totals"]
    tl = js["verdict_tally"]
    checks = [
        ("init n rollouts", str(init["n"])),
        ("init pass", str(init["n_pass"])),
        ("init pass rate", f'{init["pass_rate"]*100:.2f}'),
        ("init n_fail", str(nf)),
        ("A count", str(fc["A_formula_instead_of_value"])),
        ("A share", f'{fc["A_formula_instead_of_value"]/nf*100:.1f}'),
        ("B count", str(fc["B_target_cell_empty"])),
        ("B share", f'{fc["B_target_cell_empty"]/nf*100:.1f}'),
        ("C count", str(fc["C_wrong_value"])),
        ("C share", f'{fc["C_wrong_value"]/nf*100:.1f}'),
        ("D count", str(fc["D_workbook_broken"])),
        ("E count", str(fc["E_script_crash"])),
        ("F count", str(fc["F_timeout_infra"])),
        ("gate n", str(ga["selection_split_n"])),
        ("gate disagree", str(ga["baseline_disagree_tasks"])),
        ("gate below", str(ga["n_below"])),
        ("gate mean delta", f'{ga["mean_delta"]*100:.2f}'),
        ("pearson", f'{fa["pearson_r"]:.3f}'),
        ("spearman", f'{fa["spearman_rho"]:.3f}'),
        ("n increased", str(fa["n_increased"])),
        ("mean net increased", f'{fa["mean_net_increased"]:.1f}'),
        ("n decreased", str(fa["n_decreased"])),
        ("mean net decreased", f'{fa["mean_net_decreased"]:.1f}'),
        ("edits total", str(et["n_edits_total"])),
        ("edits push formula", str(et["push_formula"])),
        ("edits static value", str(et["static_value"])),
        ("edits instance", str(et["instance_specific"])),
        ("edits dup", str(et["dup_initial"])),
        ("edits missing anchor", str(et["n_missing_anchor"])),
        ("infra share 16", f'{ct["16_candidate_steps"]["infra_share_of_fail"]*100:.1f}'),
        ("infra share heldout", f'{ct["heldout_init_infra_share_of_fail"]*100:.2f}'),
        ("confab patterns", str(ct["n_confabulated_patterns"])),
        ("patterns total", str(ct["n_patterns_total"])),
        ("rollout n 16 steps", str(ct["16_candidate_steps"]["n"])),
        ("rollout fail 16 steps", str(ct["16_candidate_steps"]["n_fail"])),
        ("rollout infra 16 steps", str(ct["16_candidate_steps"]["infra_fail"])),
        ("sign test p", f'{ga["sign_test_p"]:.3e}'.replace("e-05", "e-05")),
        ("A+B share", f'{(fc["A_formula_instead_of_value"]+fc["B_target_cell_empty"])/nf*100:.1f}'),
        ("ssb2_0009 dformula", f'{[c for c in js["candidates"] if c["tag"]=="ssb2_0009"][0]["delta_formula_rate"]*100:+.2f}'.lstrip("+")),
        ("ssb2_0009 formula rate", f'{[c for c in js["candidates"] if c["tag"]=="ssb2_0009"][0]["heldout"]["formula_write_rate"]*100:.2f}'),
        ("init formula rate", f'{init["formula_write_rate"]*100:.2f}'),
        ("cover maxrow", f'{js["coverage_edit_counts"]["B_bounds_maxrow"]}/45'),
        ("cover normalize", f'{js["coverage_edit_counts"]["C_normalize_lookup"]}/45'),
        ("cover api", f'{js["coverage_edit_counts"]["E_api_correctness"]}/45'),
        ("data_only true", f'`data_only=True` 出现 {js["coverage_edit_counts"]["data_only_true"]} 次'),
        ("data_only false", f'`data_only=False` 出现 {js["coverage_edit_counts"]["data_only_false"]} 次'),
        ("llm call failed", f'{js["coverage_edit_counts"]["llm_call_failed_rollouts"]} 次 `llm-call-failed'),
    ]
    # 候选级三类占比
    for k, v in tl.items():
        checks.append((f"verdict tally {k}", f"{k} **{v}** / 16"))
    # edit 级互斥标签占比
    for k, v in js["edit_level_tally"].items():
        checks.append((f"edit tally {k}", f"{k} **{v}**"))
    bad = []
    for name, val in checks:
        if val not in md:
            bad.append(f"{name}: expected substring {val!r} not found in md")
    # fill_all_targets 必须是 0（论文的第二条关键规则一次都没出现）
    if et.get("fill_all_targets", 0) != 0:
        bad.append("fill_all_targets should be 0")
    # 逐候选表格行必须与 json 完全一致
    for c in js["candidates"]:
        row = (f'| {c["tag"]} | {c["n_edits_ranked"]} | '
               f'{c["parent_len"]}->{c["candidate_len"]} (x{c["growth_x"]:.2f}) | '
               f'{c["selection_hard"]:.3f} vs {c["current_score"]:.3f} | '
               f'{c["delta_formula_rate"]:+.4f} |')
        md_norm = md.replace("×", "x").replace("→", "->")
        if row not in md_norm:
            bad.append(f"candidate row mismatch: {row}")
        net = c["heldout"]["net_vs_init"]
        net_s = "±0" if net == 0 else f"{net:+d}".replace("+", "+")
        if net != 0 and f"| {net_s} |" not in md.replace("-", "-"):
            bad.append(f"net mismatch for {c['tag']}: {net_s}")
    if bad:
        print("VERIFY FAILED:")
        for b in bad:
            print("  -", b)
        sys.exit(1)
    print(f"VERIFY OK — {len(checks)} 项数字 + 三类占比全部与 json 一致")


if __name__ == "__main__":
    os.makedirs(OUT_DIR, exist_ok=True)
    js = compute()
    json.dump(js, open(OUT_JSON, "w"), ensure_ascii=False, indent=1)
    print("wrote", OUT_JSON)
    if "--verify" in sys.argv:
        verify(js)
    else:
        # 打印给人看的摘要
        print(json.dumps({k: v for k, v in js.items()
                          if k not in ("candidates", "init")}, ensure_ascii=False, indent=1))
        print("\ninit:", json.dumps(js["init"], ensure_ascii=False))
        for c in js["candidates"]:
            print(f'  {c["tag"]:11s} sel={c["selection_hard"]:.3f} vs {c["current_score"]:.3f}'
                  f' | grow x{c["growth_x"]:.1f} | dFormula={c["delta_formula_rate"]:+.4f}'
                  f' | net={c["heldout"]["net_vs_init"]:+4d} | {c["verdict"]}'
                  f' | flags={c["edit_flags"]} miss={c["missing_anchor_idx"]}'
                  f' confab={c["digest"]["n_confabulated"]}/{c["digest"]["n_patterns"]}')
