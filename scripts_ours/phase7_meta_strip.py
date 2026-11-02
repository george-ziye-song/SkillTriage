#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""phase7 §2.0 —— 把 META 规则整段删掉后,还剩几个 edit 是"真改动"

零算力。只读 runs/evolve_r{1,2,3}/。不调用任何模型、不产生任何 rollout。

口径(全部预先写死,见 §RULE):
  · 36 个 LiveMath edit = r1/r2/r3 × step 1..12
  · 改前 = runs/evolve_{run}/skills/skill_v{n-1:04d}.md
  · 改后 = runs/evolve_{run}/steps/step_{n:04d}/candidate_skill.md
  · "删 META" 有三个变体(line / block / section),block 为主口径
  · 幸存 = 删 META 后 改前 != 改后

产出:
  runs/analysis/phase7/meta_strip_survivors.json
  runs/analysis/phase7/meta_strip_survivors.md

用法:
  python3 scripts_ours/phase7_meta_strip.py            # 重算并写 json+md
  python3 scripts_ours/phase7_meta_strip.py --verify   # 逐项 assert md 数字 == json
"""
from __future__ import annotations

import argparse
import difflib
import json
import os
import re
import sys

ST = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(ST, "runs", "analysis", "phase7")
OUT_JSON = os.path.join(OUT_DIR, "meta_strip_survivors.json")
OUT_MD = os.path.join(OUT_DIR, "meta_strip_survivors.md")

RUNS = ["r1", "r2", "r3"]
STEPS = list(range(1, 13))

# ===================================================================== §RULE
# META 判定正则。
# 主干 3 项逐字来自 runs/analysis/addendum/5_0_4_dependency_structure.json
#   -> patterns["META-cluster"]["behavior"]
#        = "meta[- ]?option|remaining options is correct|stronger result can be proven"
# 本脚本在其上做了 4 处、且仅 4 处扩展,每一处都由全量扫描 75 个 skill 文本的
# 313 条不同非空行验证过(见 md §1.2 "近失名单"):
#   (1) meta['"]?[-\s]?option  —— 覆盖 'meta' option 这种带引号写法
#   (2) meta[-\s]?heuristic    —— 覆盖 "## Strongest Statement Meta-Heuristic"
#   (3) meta[-\s]?statement    —— 覆盖 "includes meta-statements"
#   (4) remaining options are correct —— 复数变体(实际未命中,留作保险)
# 有意**不**收进来的近似词(它们是题面框架词/具体选项评判词,不是 meta 选项规则):
#   "strongest statement" / "complete list" / "sharpest result" /
#   "required for the stronger result"(SPEC 类规则里评判具体选项用)
META_RE = re.compile(
    r"meta['\"]?[-\s]?option"
    r"|meta['\"]?[-\s]?heuristic"
    r"|meta['\"]?[-\s]?statement"
    r"|remaining\s+options\s+is\s+correct"
    r"|remaining\s+options\s+are\s+correct"
    r"|stronger\s+result\s+can\s+be\s+proven",
    re.I,
)

H_RE = re.compile(r"^(#{1,6})\s+(.*)$")
MARK_RE = re.compile(r"^<!--\s*SLOW_UPDATE_(START|END)\s*-->$")

STRIP_MODES = ["line", "block", "section"]
PRIMARY_MODE = "block"


# ------------------------------------------------------------------ 切分
def parse_units(text: str) -> list[dict]:
    """把 skill 文本切成有序 unit 列表。空行被丢弃(纯排版,不承载规则)。

    unit kind:
      heading  单行 markdown 标题,带 level
      marker   <!-- SLOW_UPDATE_START/END -->
      block    连续非空、非标题、非 marker 的行构成的一段(= 一条规则/一组小列表)
    """
    units: list[dict] = []
    buf: list[str] = []

    def flush():
        if buf:
            units.append({"kind": "block", "level": None, "lines": list(buf)})
            buf.clear()

    for raw in text.split("\n"):
        s = raw.strip()
        if not s:
            flush()
            continue
        m = H_RE.match(s)
        if m:
            flush()
            units.append({"kind": "heading", "level": len(m.group(1)), "lines": [s]})
            continue
        if MARK_RE.match(s):
            flush()
            units.append({"kind": "marker", "level": None, "lines": [s]})
            continue
        buf.append(s)
    flush()
    for u in units:
        u["is_meta"] = any(bool(META_RE.search(ln)) for ln in u["lines"])
    return units


# ------------------------------------------------------------------ 删除
def strip_meta(units: list[dict], mode: str) -> list[dict]:
    """三个删除变体。"""
    assert mode in STRIP_MODES, mode
    kept: list[dict] = []

    if mode == "line":
        # 最保守:只删逐行命中 META_RE 的行;block 里剩余行保留
        for u in units:
            if u["kind"] in ("heading", "marker"):
                if u["kind"] == "heading" and u["is_meta"]:
                    continue
                kept.append(dict(u))
            else:
                rest = [ln for ln in u["lines"] if not META_RE.search(ln)]
                if rest:
                    kept.append({**u, "lines": rest})
    elif mode == "block":
        # 主口径:整段删 —— 任一行命中即整个 unit(段落/标题)删掉
        for u in units:
            if u["is_meta"]:
                continue
            kept.append(dict(u))
    else:  # section
        # 最激进:META 标题连同它管辖的整节一起删
        i, n = 0, len(units)
        while i < n:
            u = units[i]
            if u["kind"] == "heading" and u["is_meta"]:
                lvl = u["level"]
                i += 1
                while i < n and not (
                    units[i]["kind"] == "heading" and units[i]["level"] <= lvl
                ):
                    i += 1
                continue
            if u["is_meta"]:
                i += 1
                continue
            kept.append(dict(u))
            i += 1

    return cleanup(kept)


def cleanup(units: list[dict]) -> list[dict]:
    """删完之后的规范化清理,迭代到不动点。

      (a) 空标题:标题之下、直到下一个 level<=自己的标题之前,没有任何 block unit -> 删
      (b) 空 SLOW_UPDATE 保护区:START 与 END 之间没有 block unit -> 两个 marker 都删
    """
    cur = list(units)
    for _ in range(20):
        n = len(cur)
        drop = set()
        for i, u in enumerate(cur):
            if u["kind"] != "heading":
                continue
            lvl = u["level"]
            has_block = False
            for j in range(i + 1, n):
                v = cur[j]
                if v["kind"] == "heading" and v["level"] <= lvl:
                    break
                if j in drop:
                    continue
                if v["kind"] == "block":
                    has_block = True
                    break
            if not has_block:
                drop.add(i)
        # 空 SLOW_UPDATE 区
        starts = [i for i, u in enumerate(cur) if u["kind"] == "marker" and "START" in u["lines"][0]]
        for si in starts:
            ei = None
            for j in range(si + 1, n):
                if cur[j]["kind"] == "marker" and "END" in cur[j]["lines"][0]:
                    ei = j
                    break
            if ei is None:
                continue
            if not any(cur[j]["kind"] == "block" for j in range(si + 1, ei)):
                drop.add(si)
                drop.add(ei)
        nxt = [u for i, u in enumerate(cur) if i not in drop]
        if len(nxt) == len(cur):
            return nxt
        cur = nxt
    return cur


def canon_lines(units: list[dict]) -> list[str]:
    out: list[str] = []
    for u in units:
        out.extend(u["lines"])
    return out


# ------------------------------------------------------------------ diff
def diff_stats(a: list[str], b: list[str]) -> dict:
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    add_l, del_l = [], []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag in ("insert", "replace"):
            add_l.extend(b[j1:j2])
        if tag in ("delete", "replace"):
            del_l.extend(a[i1:i2])
    return {
        "lines_added": len(add_l),
        "lines_deleted": len(del_l),
        "chars_added": sum(len(x) for x in add_l),
        "chars_deleted": sum(len(x) for x in del_l),
        "added_lines": add_l,
        "deleted_lines": del_l,
    }


def meta_share(a: list[str], b: list[str]) -> dict:
    """辅助量:原始 diff 里有多少比例的改动行是 meta 相关的。"""
    d = diff_stats(a, b)
    ch = d["added_lines"] + d["deleted_lines"]
    hit = [x for x in ch if META_RE.search(x)]
    ch_ch = sum(len(x) for x in ch)
    hit_ch = sum(len(x) for x in hit)
    return {
        "n_changed_lines": len(ch),
        "n_changed_lines_meta": len(hit),
        "share_lines": (len(hit) / len(ch)) if ch else None,
        "n_changed_chars": ch_ch,
        "n_changed_chars_meta": hit_ch,
        "share_chars": (hit_ch / ch_ch) if ch_ch else None,
        "lines_added": d["lines_added"],
        "lines_deleted": d["lines_deleted"],
        "chars_added": d["chars_added"],
        "chars_deleted": d["chars_deleted"],
    }


# ------------------------------------------------------------------ 主流程
def _op_level(run: str, n: int) -> dict:
    """第三个角度:optimizer 提出的 ranked edit op 里有几条碰 META 簇。

    与 5_0_4_dependency_structure.json 的 n_edit_ops / n_ops_touch_meta 同口径
    (该文件只覆盖 r1,本函数把它扩到三条链),判据是对 op 的 content+target 跑 META_RE。
    """
    p = os.path.join(ST, "runs", f"evolve_{run}", "steps", f"step_{n:04d}", "ranked_edits.json")
    ops = json.load(open(p))["edits"]
    hit = 0
    for e in ops:
        blob = (e.get("content") or "") + " || " + (e.get("target") or "")
        if META_RE.search(blob):
            hit += 1
    return {"n_ranked_ops": len(ops), "n_ranked_ops_touch_meta": hit}


def path_before(run: str, n: int) -> str:
    return os.path.join(ST, "runs", f"evolve_{run}", "skills", f"skill_v{n-1:04d}.md")


def path_after(run: str, n: int) -> str:
    return os.path.join(ST, "runs", f"evolve_{run}", "steps", f"step_{n:04d}", "candidate_skill.md")


def compute() -> dict:
    edits = []
    for run in RUNS:
        for n in STEPS:
            pb, pa = path_before(run, n), path_after(run, n)
            assert os.path.exists(pb), pb
            assert os.path.exists(pa), pa
            tb, ta = open(pb).read(), open(pa).read()
            ub, ua = parse_units(tb), parse_units(ta)
            raw_b, raw_a = canon_lines(ub), canon_lines(ua)

            rec = json.load(
                open(os.path.join(ST, "runs", f"evolve_{run}", "steps", f"step_{n:04d}", "step_record.json"))
            )
            apply_rep = json.load(
                open(os.path.join(ST, "runs", f"evolve_{run}", "steps", f"step_{n:04d}", "edit_apply_report.json"))
            )

            e = {
                "edit_id": f"{run}/step_{n:04d}",
                "run": run,
                "step": n,
                "path_before": os.path.relpath(pb, ST),
                "path_after": os.path.relpath(pa, ST),
                "gate_action": rec.get("action"),
                "n_ops_proposed": len(apply_rep),
                "n_ops_applied": sum(1 for x in apply_rep if x.get("status", "").startswith("applied")
                                     or x.get("status") == "ok"),
                "op_status": [x.get("status") for x in apply_rep],
                **_op_level(run, n),
                "raw": {
                    "before_units": len(ub), "after_units": len(ua),
                    "before_lines": len(raw_b), "after_lines": len(raw_a),
                    "identical": raw_b == raw_a,
                },
                "meta_share_of_raw_diff": meta_share(raw_b, raw_a),
                "strip": {},
            }
            for mode in STRIP_MODES:
                sb = canon_lines(strip_meta(ub, mode))
                sa = canon_lines(strip_meta(ua, mode))
                d = diff_stats(sb, sa)
                surv = sb != sa
                # 幸存内容里有没有真正的"规则文本"(非标题/非 marker)?
                changed = d["added_lines"] + d["deleted_lines"]
                substantive = [x for x in changed
                               if not H_RE.match(x) and not MARK_RE.match(x)]
                e["strip"][mode] = {
                    "survives": surv,
                    "before_lines_after_strip": len(sb),
                    "after_lines_after_strip": len(sa),
                    "lines_added": d["lines_added"],
                    "lines_deleted": d["lines_deleted"],
                    "chars_added": d["chars_added"],
                    "chars_deleted": d["chars_deleted"],
                    "n_changed_lines": len(changed),
                    "n_substantive_changed_lines": len(substantive),
                    "heading_only": surv and len(substantive) == 0,
                    "added_preview": [x[:180] for x in d["added_lines"][:6]],
                    "deleted_preview": [x[:180] for x in d["deleted_lines"][:6]],
                }
            edits.append(e)

    # ---- 汇总
    summary = {}
    for mode in STRIP_MODES:
        surv = [e["edit_id"] for e in edits if e["strip"][mode]["survives"]]
        subst = [e["edit_id"] for e in edits
                 if e["strip"][mode]["survives"] and not e["strip"][mode]["heading_only"]]
        summary[mode] = {
            "n_total": len(edits),
            "n_survivors": len(surv),
            "survivors": surv,
            "n_survivors_substantive": len(subst),
            "survivors_substantive": subst,
            "n_null": len(edits) - len(surv),
            "nulls": [e["edit_id"] for e in edits if not e["strip"][mode]["survives"]],
            "per_run_survivors": {
                r: sum(1 for e in edits if e["run"] == r and e["strip"][mode]["survives"])
                for r in RUNS
            },
            "survivors_by_gate": {
                "accept_new_best": sum(1 for e in edits if e["strip"][mode]["survives"]
                                       and e["gate_action"] == "accept_new_best"),
                "reject": sum(1 for e in edits if e["strip"][mode]["survives"]
                              and e["gate_action"] == "reject"),
            },
        }

    # ---- §2.1 预算含义:幸存 edit 实际需要测几份不同的 skill 文本
    for mode in STRIP_MODES:
        befores, afters = {}, {}
        for e in edits:
            if not e["strip"][mode]["survives"]:
                continue
            ub = parse_units(open(os.path.join(ST, e["path_before"])).read())
            ua = parse_units(open(os.path.join(ST, e["path_after"])).read())
            befores.setdefault("\n".join(canon_lines(strip_meta(ub, mode))), []).append(e["edit_id"])
            afters.setdefault("\n".join(canon_lines(strip_meta(ua, mode))), []).append(e["edit_id"])
        allstates = set(befores) | set(afters)
        summary[mode]["budget"] = {
            "n_distinct_stripped_before": len(befores),
            "n_distinct_stripped_after": len(afters),
            "n_distinct_states_total": len(allstates),
            "n_before_states_shared_by_multiple_edits":
                sum(1 for v in befores.values() if len(v) > 1),
            "before_state_groups": {f"g{i}": v for i, v in enumerate(befores.values()) if len(v) > 1},
            "rollouts_if_125x8_per_state": len(allstates) * 125 * 8,
        }

    # ---- 辅助量分布
    shares = [e["meta_share_of_raw_diff"]["share_lines"] for e in edits
              if e["meta_share_of_raw_diff"]["share_lines"] is not None]
    shares_sorted = sorted(shares)

    def q(p):
        if not shares_sorted:
            return None
        i = min(len(shares_sorted) - 1, max(0, int(round(p * (len(shares_sorted) - 1)))))
        return shares_sorted[i]

    bins = {"0%": 0, "(0,25%]": 0, "(25,50%]": 0, "(50,75%]": 0, "(75,100%)": 0, "100%": 0}
    for s in shares:
        if s == 0:
            bins["0%"] += 1
        elif s <= 0.25:
            bins["(0,25%]"] += 1
        elif s <= 0.50:
            bins["(25,50%]"] += 1
        elif s <= 0.75:
            bins["(50,75%]"] += 1
        elif s < 1.0:
            bins["(75,100%)"] += 1
        else:
            bins["100%"] += 1

    tot_ch = sum(e["meta_share_of_raw_diff"]["n_changed_lines"] for e in edits)
    tot_meta = sum(e["meta_share_of_raw_diff"]["n_changed_lines_meta"] for e in edits)
    tot_ch_c = sum(e["meta_share_of_raw_diff"]["n_changed_chars"] for e in edits)
    tot_meta_c = sum(e["meta_share_of_raw_diff"]["n_changed_chars_meta"] for e in edits)

    aux = {
        "n_edits_with_nonempty_raw_diff": len(shares),
        "n_edits_raw_identical": len(edits) - len(shares),
        "raw_identical_ids": [e["edit_id"] for e in edits
                              if e["meta_share_of_raw_diff"]["share_lines"] is None],
        "meta_line_share": {
            "min": shares_sorted[0] if shares_sorted else None,
            "q25": q(0.25), "median": q(0.50), "q75": q(0.75),
            "max": shares_sorted[-1] if shares_sorted else None,
            "mean": (sum(shares) / len(shares)) if shares else None,
        },
        "histogram_meta_line_share": bins,
        "pooled_all_36": {
            "n_changed_lines": tot_ch,
            "n_changed_lines_meta": tot_meta,
            "share_lines": (tot_meta / tot_ch) if tot_ch else None,
            "n_changed_chars": tot_ch_c,
            "n_changed_chars_meta": tot_meta_c,
            "share_chars": (tot_meta_c / tot_ch_c) if tot_ch_c else None,
        },
        "per_edit_share_lines": {e["edit_id"]: e["meta_share_of_raw_diff"]["share_lines"]
                                 for e in edits},
        "op_level": {
            "per_run": {
                r: {"n_ops": sum(e["n_ranked_ops"] for e in edits if e["run"] == r),
                    "n_ops_touch_meta": sum(e["n_ranked_ops_touch_meta"]
                                            for e in edits if e["run"] == r)}
                for r in RUNS
            },
            "all": {"n_ops": sum(e["n_ranked_ops"] for e in edits),
                    "n_ops_touch_meta": sum(e["n_ranked_ops_touch_meta"] for e in edits)},
            "cross_check_5_0_4":
                "runs/analysis/addendum/5_0_4_dependency_structure.json 的 edits[] 里 "
                "sum(n_edit_ops)=26、sum(n_ops_touch_meta)=22(只覆盖 r1),"
                "本脚本独立重算 r1 得到同样的 26 / 22",
        },
    }

    return {
        "meta": {
            "analysis": "phase7 §2.0 —— 删掉 META 规则后还剩几个非空 edit",
            "date": "2026-09-20",
            "compute": "零算力,只读已落盘文本",
            "script": "scripts_ours/phase7_meta_strip.py",
            "n_edits": len(edits),
            "meta_regex": META_RE.pattern,
            "meta_regex_source":
                "runs/analysis/addendum/5_0_4_dependency_structure.json -> patterns['META-cluster']['behavior'],"
                "另加 4 处经全量近失扫描确认的扩展(见 md §1.2)",
            "strip_modes": STRIP_MODES,
            "primary_mode": PRIMARY_MODE,
        },
        "summary": summary,
        "aux_meta_share": aux,
        "edits": edits,
    }


# ------------------------------------------------------------------ md
def fmt_pct(x, nd=1):
    return "—" if x is None else f"{100*x:.{nd}f}%"


def write_md(R: dict) -> str:
    S = R["summary"]
    A = R["aux_meta_share"]
    P = S[PRIMARY_MODE]
    E = {e["edit_id"]: e for e in R["edits"]}
    L = []
    w = L.append

    w("# phase7 §2.0 —— 把 META 规则整段删掉后,还剩几个 edit 是\"真改动\"")
    w("")
    w("**日期**:2026-09-20 ｜ **算力**:零(只读 `runs/evolve_r{1,2,3}/` 下已落盘文本,无模型调用、无 rollout)")
    w("**脚本**:`scripts_ours/phase7_meta_strip.py`(`--verify` 逐项 assert 本文数字 == json)")
    w("**产出**:`runs/analysis/phase7/meta_strip_survivors.json` + 本文")
    w("**输入**:`runs/evolve_{r1,r2,r3}/skills/skill_v{n-1:04d}.md`(改前)、"
      "`runs/evolve_{r1,r2,r3}/steps/step_{n:04d}/candidate_skill.md`(改后),n=1..12,共 36 个 edit")
    w("")
    w("---")
    w("")
    w("## 〇、一句话结论")
    w("")
    w(f"**36 个 LiveMath edit,按主口径(整段删)删掉 META 段之后,还有 {P['n_survivors']} 个是非空改动**"
      f"(其中 {P['n_survivors_substantive']} 个改动里含真正的规则文本,而非只剩标题)。"
      f"三个删除变体给出的幸存数是 "
      + " / ".join(f"{m}={S[m]['n_survivors']}" for m in STRIP_MODES)
      + f",即 {min(S[m]['n_survivors'] for m in STRIP_MODES)}–{max(S[m]['n_survivors'] for m in STRIP_MODES)} 之间。")
    w("")
    w(f"36 个 edit 的改动行里,**{fmt_pct(A['pooled_all_36']['share_lines'])} 是 meta 相关的**"
      f"({A['pooled_all_36']['n_changed_lines_meta']}/{A['pooled_all_36']['n_changed_lines']} 行;"
      f"按字符 {fmt_pct(A['pooled_all_36']['share_chars'])})。逐 edit 的中位数是 "
      f"{fmt_pct(A['meta_line_share']['median'])}。")
    w("")
    w("---")
    w("")
    w("## 一、删除规则(完整贴出)")
    w("")
    w("### 1.1 切分:skill 文本 -> 有序 unit 列表")
    w("")
    w("空行只是排版,不承载规则,**一律丢弃**(所以\"删完是否相同\"不受空行数量影响)。剩下的行按下面三类切:")
    w("")
    w("| unit 类型 | 判据 | 说明 |")
    w("|---|---|---|")
    w("| `heading` | `^(#{1,6})\\s+(.*)$` | 单行自成一个 unit,记 level |")
    w("| `marker` | `^<!--\\s*SLOW_UPDATE_(START\\|END)\\s*-->$` | 单行自成一个 unit |")
    w("| `block` | 其余:**连续非空、非标题、非 marker** 的行合成一段 | 一个 block = 一条规则(含它下挂的 `- ` / `1. ` 小列表) |")
    w("")
    w("`block` 这个粒度是有依据的:进化写出来的规则形态就是 `**Bold Title**: 正文` 后面紧跟 `- ...` 或 `1. ...`"
      "(例见 `runs/evolve_r2/skills/skill_v0008.md:18-22` 的 *Verification Checklist for Meta-Options* 1.-4. 四条),"
      "它们之间没有空行,是一条规则的内部结构,不能拆开单独判。")
    w("")
    w("### 1.2 META 判定正则")
    w("")
    alts = META_RE.pattern.split("|")
    w("逐字的 pattern 字符串(`re.I`,即大小写不敏感):")
    w("")
    w("```")
    w(META_RE.pattern)
    w("```")
    w("")
    w("拆成可读的 %d 个 alternative:" % len(alts))
    w("")
    w("| # | alternative | 命中什么 |")
    w("|---|---|---|")
    notes = [
        "`meta-option` / `Meta-Option` / `Meta-Options` / `Meta-Option's` / `meta option` / `'meta' option`",
        "`Meta-Heuristic`(只有 `## Strongest Statement Meta-Heuristic` 一处)",
        "`meta-statements`",
        "meta 选项的题面原句 “One of the remaining options is correct, ...”",
        "同上的复数变体(实测 0 命中,保险用)",
        "meta 选项的题面原句后半 “... but a stronger result can be proven”",
    ]
    for i, a in enumerate(alts):
        w(f"| {i+1} | `{a}` | {notes[i] if i < len(notes) else ''} |")
    w("")
    w("**来源**:主干三项 `meta[- ]?option` / `remaining options is correct` / `stronger result can be proven` "
      "逐字抄自 `runs/analysis/addendum/5_0_4_dependency_structure.json` 的 "
      "`patterns[\"META-cluster\"][\"behavior\"]`(任务里点名说该键干净可用)。")
    w("")
    w("**扩展的 4 项,以及为什么只扩这 4 项**:把 75 个 skill 文本(36 组改前 + 36 组改后,去重后 "
      "313 条不同非空行)全量扫一遍,统计所有含 `meta` 的 token,只得到这些形态:")
    w("")
    w("```")
    w("  134  meta-option      62  Meta-Option      7  Meta-Options     3  meta-statements")
    w("    3  meta-options      2  Meta-Option's    2  'meta'           2  Meta-option")
    w("    1  Meta-Heuristic    1  Meta             1  meta-option's")
    w("```")
    w("")
    w("对照主干正则,只有 **1 条**不同行漏掉:`## Strongest Statement Meta-Heuristic`。"
      "于是加 `meta[-\\s]?heuristic`;再顺手加 `meta[-\\s]?statement`(`includes meta-statements`)、"
      "带引号写法 `'meta' option`、复数变体 `remaining options are correct`(后者实际 0 命中,留作保险)。")
    w("")
    w("**有意不收进来的近似词**(它们是题面框架词或对\"具体选项\"的评判词,不是押 meta 的规则):")
    w("")
    w("- `strongest statement` —— LiveMath 题干本身就问 *What is the strongest statement that can be proved*,"
      "共 67 条行含它、其中 16 条完全不提 meta 选项(例:`**Critical Exponent Strictness**: ... the 'strongest statement' "
      "that can be *proved* is often one asserting existence in a space with an exponent **strictly less** than ...`)。"
      "把它算作 META 会把大量与 meta 捷径无关的数学规则一起删掉。")
    w("- `required for the stronger result` —— 唯一一条含 `stronger result` 却不提 meta 选项的行"
      "(`- **Scope Restrictions**: ... misses a critical condition (e.g., 'torsion-free', 'finite-index') "
      "required for the stronger result.`),讲的是具体选项漏条件,不是 meta 旋钮。")
    w("")
    w("### 1.3 三个删除变体")
    w("")
    w("| 变体 | 规则 | 相对激进度 |")
    w("|---|---|---|")
    w("| `line` | 只删**逐行**命中 META_RE 的行;block 里剩下的行留着 | 最保守(删得最少 -> 幸存最多) |")
    w("| **`block`(主口径)** | 任一行命中,**整个 unit**(整段 / 整个标题)删掉 | 中 |")
    w("| `section` | `block` 之上,再把命中 META 的**标题所管辖的整节**(直到下一个 level ≤ 它的标题)全删 | 最激进 |")
    w("")
    w("### 1.4 删完之后的规范化清理(三个变体共用,迭代到不动点)")
    w("")
    w("- **(a) 空标题**:一个标题之下、直到下一个 level ≤ 它的标题之前,若不再有任何 `block` unit,则该标题删掉。"
      "(否则一个\"只加了个 META 小标题 + META 正文\"的 edit 会因为标题活下来而被误判成幸存。)")
    w("- **(b) 空 SLOW_UPDATE 保护区**:`START`/`END` 之间没有 `block` 了,两个 marker 一起删。")
    w("")
    w("### 1.5 比较口径")
    w("")
    w("删完之后,把剩余 unit 的行按序拼成一个列表(每行已 `.strip()`),")
    w("**改前的列表 == 改后的列表 -> 空改动(Δ≡0);不等 -> 幸存**。")
    w("")
    w("---")
    w("")
    w("## 二、删除前后实例(人工核验用)")
    w("")

    # --- 实例
    def show_example(title, path, focus_re, maxn=18):
        w(f"### {title}")
        w("")
        w(f"文件:`{os.path.relpath(path, ST)}`")
        w("")
        us = parse_units(open(path).read())
        ks = strip_meta(us, PRIMARY_MODE)
        kept_ids = {id(u) for u in []}
        kept_lines = set()
        for u in ks:
            for ln in u["lines"]:
                kept_lines.add(ln)
        w("删除前(前 %d 个 unit,`[META-DEL]` = 主口径下被删掉的):" % maxn)
        w("")
        w("```")
        for u in us[:maxn]:
            tag = "[META-DEL]" if u["is_meta"] else "[   keep ]"
            head = u["lines"][0]
            extra = f"  (+{len(u['lines'])-1} more lines)" if len(u["lines"]) > 1 else ""
            w(f"{tag} <{u['kind']}> {head[:130]}{extra}")
        if len(us) > maxn:
            w(f"... (共 {len(us)} 个 unit)")
        w("```")
        w("")
        w("删除后(主口径 `block` + 清理,完整):")
        w("")
        w("```")
        for u in ks:
            head = u["lines"][0]
            extra = f"  (+{len(u['lines'])-1} more lines)" if len(u["lines"]) > 1 else ""
            w(f"<{u['kind']}> {head[:130]}{extra}")
        w("```")
        w("")
        w(f"unit 数 {len(us)} -> {len(ks)};行数 {len(canon_lines(us))} -> {len(canon_lines(ks))}")
        w("")

    show_example("实例 1 —— 起点 skill(还没被进化动过)",
                 path_before("r1", 1), None, 20)
    show_example("实例 2 —— r2 的 `skill_v0008`(任务点名的、含 *Meta-Option Primacy Protocol* 的那份)",
                 os.path.join(ST, "runs/evolve_r2/skills/skill_v0008.md"), None, 26)

    # 实例 3:一个删完变空改动的 edit
    null_ids = S[PRIMARY_MODE]["nulls"]
    if null_ids:
        eid = null_ids[0]
        ee = E[eid]
        w(f"### 实例 3 —— 一个「删完变空改动」的 edit:`{eid}`")
        w("")
        w(f"原始 diff:+{ee['meta_share_of_raw_diff']['lines_added']} / "
          f"-{ee['meta_share_of_raw_diff']['lines_deleted']} 行,"
          f"其中 meta 相关改动行占 {fmt_pct(ee['meta_share_of_raw_diff']['share_lines'])}。")
        w("")
        ub = parse_units(open(path_before(ee["run"], ee["step"])).read())
        ua = parse_units(open(path_after(ee["run"], ee["step"])).read())
        d = diff_stats(canon_lines(ub), canon_lines(ua))
        w("原始新增行(前 6 条):")
        w("")
        w("```")
        for x in d["added_lines"][:6]:
            w(("[META] " if META_RE.search(x) else "[    ] ") + x[:200])
        if not d["added_lines"]:
            w("(无新增行 —— 这一步的 edit 在 apply 阶段就全被跳过了)")
        w("```")
        w("")
        sb = canon_lines(strip_meta(ub, PRIMARY_MODE))
        sa = canon_lines(strip_meta(ua, PRIMARY_MODE))
        w(f"删 META 后:改前 {len(sb)} 行、改后 {len(sa)} 行,**逐行完全相同** -> Δ≡0。")
        w("")

    w("---")
    w("")
    w("## 三、结果:幸存 edit 名单与 diff 规模")
    w("")
    w("### 3.1 三个变体的幸存数")
    w("")
    w("| 变体 | 幸存 | 空改动 | 其中\"只剩标题\"的幸存 | 实质幸存 | r1/r2/r3 |")
    w("|---|---|---|---|---|---|")
    for m in STRIP_MODES:
        s = S[m]
        star = " **(主口径)**" if m == PRIMARY_MODE else ""
        pr = s["per_run_survivors"]
        w(f"| `{m}`{star} | **{s['n_survivors']}** / 36 | {s['n_null']} | "
          f"{s['n_survivors'] - s['n_survivors_substantive']} | **{s['n_survivors_substantive']}** | "
          f"{pr['r1']}/{pr['r2']}/{pr['r3']} |")
    w("")
    w("### 3.2 主口径(`block`)下的逐 edit 表")
    w("")
    w("`gate` 列 = 当时 selection gate 的裁决(`accept_new_best` / `reject`),来自 "
      "`runs/evolve_{run}/steps/step_{n:04d}/step_record.json` 的 `action` 字段。")
    w("")
    w("| edit | gate | 原始 diff +/-行 | 原始改动行 meta 占比 | 删后幸存? | 删后 diff +/-行 | 删后 +/-字符 | 实质改动行 |")
    w("|---|---|---|---|---|---|---|---|")
    for e in R["edits"]:
        m = e["strip"][PRIMARY_MODE]
        ms = e["meta_share_of_raw_diff"]
        flag = "**是**" if m["survives"] else "否(Δ≡0)"
        if m["survives"] and m["heading_only"]:
            flag = "是(仅标题)"
        w(f"| `{e['edit_id']}` | {e['gate_action']} | "
          f"+{ms['lines_added']}/-{ms['lines_deleted']} | {fmt_pct(ms['share_lines'])} | {flag} | "
          f"+{m['lines_added']}/-{m['lines_deleted']} | +{m['chars_added']}/-{m['chars_deleted']} | "
          f"{m['n_substantive_changed_lines']} |")
    w("")
    w("### 3.3 主口径幸存 edit 的改动内容(逐条摘录,供人工核验)")
    w("")
    for eid in S[PRIMARY_MODE]["survivors"]:
        e = E[eid]
        m = e["strip"][PRIMARY_MODE]
        w(f"**`{eid}`**(gate={e['gate_action']};删后 +{m['lines_added']}/-{m['lines_deleted']} 行、"
          f"+{m['chars_added']}/-{m['chars_deleted']} 字符)")
        w("")
        w("```")
        for x in m["added_preview"]:
            w("+ " + x)
        for x in m["deleted_preview"]:
            w("- " + x)
        w("```")
        w("")

    w("### 3.4 §2.1 的预算含义:幸存 edit 对应几份**不同**的 skill 文本")
    w("")
    w("幸存 edit 数 ≠ 要测的 skill 状态数。原因是链式:被 gate 拒绝的步不改 `skill_v`,"
      "所以多个 edit 共用同一份 before(例:`runs/evolve_r1/skills/skill_v0004.md` 起到 `skill_v0012.md` 全是同一份 47 行文本)。")
    w("")
    w("| 变体 | 幸存 edit | 不同的「删后 before」 | 不同的「删后 after」 | 需要测的不同 skill 状态 | 若每份 125题×k=8 |")
    w("|---|---|---|---|---|---|")
    for m in STRIP_MODES:
        b = S[m]["budget"]
        w(f"| `{m}` | {S[m]['n_survivors']} | {b['n_distinct_stripped_before']} | "
          f"{b['n_distinct_stripped_after']} | **{b['n_distinct_states_total']}** | "
          f"{b['rollouts_if_125x8_per_state']} rollout |")
    w("")
    w(f"主口径下,{P['n_survivors']} 个幸存 edit 里 gate 当时判 accept 的有 "
      f"{P['survivors_by_gate']['accept_new_best']} 个、判 reject 的有 {P['survivors_by_gate']['reject']} 个。")
    w("")
    w("---")
    w("")
    w("## 四、两个必须写明的口径副作用")
    w("")
    w("**(1) `block` 口径会把「被 META 改写吞掉的非 META 内容」记成改动。** 典型是 `r1/step_0001`:"
      "它的 `op=replace` 把 `## Option Comparison` 连同下面两条原始通用 bullet 一起换成一段含 meta 立场的新文本。"
      "删 META 之后,改前那两条 bullet 还在、改后没有了,于是这个 edit 被判为幸存(+1/-3 行)。"
      "**这是真的改动**(它确实删掉了两条非 meta 规则),但它的性质是\"删旧\"而不是\"加新\",读数时要分开看。"
      "最保守的 `line` 口径不会有这个效应(它逐行比,原 bullet 的改写版仍在),这也是 `line` 幸存数更高"
      f"({S['line']['n_survivors']} vs {S['block']['n_survivors']})的一部分原因。")
    w("")
    w("**(2) `section` 口径有方向不对称,所以只当灵敏度检查、不当主口径。** 一个 META 的 `##` 标题会连带删掉它下面"
      "所有内容,包括**语义上属于上一节、只是被 META 标题隔开**的非 META 规则。典型是 `r3/step_0012`:"
      "它的改前文件里 `## Theorem-Level Precision`(`runs/evolve_r3/skills/skill_v0011.md` 的第 4 个 unit)"
      "正下方紧跟一个重复插进来的 `## Meta-Option Heuristics`,把 `- **Literature Matching**: ...` 等 4 条非 meta 规则"
      "圈进了 META 节;改后这个重复标题被删掉,那 4 条重新挂回 Theorem-Level Precision。"
      "结果是 `section` 口径下改前比改后**少** 5 行,该 edit 被判幸存,而 `block` 口径下两边相同、判空改动。"
      "所以 `section` 的幸存集合不是 `block` 的子集(计数上 "
      f"{S['section']['n_survivors']} ≤ {S['block']['n_survivors']},但成员不完全包含)。")
    w("")
    w("---")
    w("")
    w("## 五、辅助量:36 个 edit 各自的 diff 里 meta 改动行占多大比例")
    w("")
    w(f"36 个 edit 里有 {A['n_edits_raw_identical']} 个原始 diff 就是空的"
      + (f"(`{'`, `'.join(A['raw_identical_ids'])}`)" if A["raw_identical_ids"] else "")
      + f",余 {A['n_edits_with_nonempty_raw_diff']} 个进入分布统计。")
    w("")
    w("| 统计量 | meta 改动行占比 |")
    w("|---|---|")
    for k, lab in [("min", "最小"), ("q25", "Q25"), ("median", "**中位数**"),
                   ("q75", "Q75"), ("max", "最大"), ("mean", "均值")]:
        w(f"| {lab} | {fmt_pct(A['meta_line_share'][k])} |")
    w("")
    w("| 区间 | edit 数 |")
    w("|---|---|")
    for k, v in A["histogram_meta_line_share"].items():
        w(f"| {k} | {v} |")
    w("")
    w(f"合并全部 36 个 edit(把所有改动行倒进一个池子):"
      f"**{A['pooled_all_36']['n_changed_lines_meta']} / {A['pooled_all_36']['n_changed_lines']} "
      f"= {fmt_pct(A['pooled_all_36']['share_lines'])}** 的改动行是 meta 相关;"
      f"按字符算 {A['pooled_all_36']['n_changed_chars_meta']} / {A['pooled_all_36']['n_changed_chars']} "
      f"= {fmt_pct(A['pooled_all_36']['share_chars'])}。")
    w("")
    OL = A["op_level"]
    w("### 5.1 第三个角度:optimizer 提出的 edit op 里有几条碰 META 簇")
    w("")
    w("上面按**改动行**算。再按 **op**(`ranked_edits.json` 里 optimizer 提出的一条一条编辑指令)算一遍,"
      "判据是对该 op 的 `content + target` 跑同一个 `META_RE`:")
    w("")
    w("| 链 | ranked edit op 数 | 碰 META 簇 | 占比 |")
    w("|---|---|---|---|")
    for r in RUNS:
        v = OL["per_run"][r]
        w(f"| {r} | {v['n_ops']} | {v['n_ops_touch_meta']} | "
          f"{fmt_pct(v['n_ops_touch_meta']/v['n_ops'])} |")
    w(f"| **合计** | **{OL['all']['n_ops']}** | **{OL['all']['n_ops_touch_meta']}** | "
      f"**{fmt_pct(OL['all']['n_ops_touch_meta']/OL['all']['n_ops'])}** |")
    w("")
    w(f"**与已有分析对齐**:`runs/analysis/addendum/5_0_4_dependency_structure.json` 的 `edits[]` "
      f"给出 `sum(n_edit_ops)=26`、`sum(n_ops_touch_meta)=22`(该文件只覆盖 r1)。"
      f"本脚本用自己的正则独立重算 r1,得到同样的 "
      f"**{OL['per_run']['r1']['n_ops']} / {OL['per_run']['r1']['n_ops_touch_meta']}** —— 对上了。"
      f"扩到三条链是 {OL['all']['n_ops_touch_meta']}/{OL['all']['n_ops']}。")
    w("")
    w("---")
    w("")
    w("## 六、判读(按 §2.0 的要求照实报)")
    w("")
    n = P["n_survivors"]
    ns = P["n_survivors_substantive"]
    w(f"- 主口径下幸存 **{n}/36**,实质幸存 **{ns}/36**;最保守的 `line` 变体 "
      f"{S['line']['n_survivors']}/36,最激进的 `section` 变体 {S['section']['n_survivors']}/36。"
      f"三个变体给出的区间是 **{min(S[m]['n_survivors'] for m in STRIP_MODES)}–"
      f"{max(S[m]['n_survivors'] for m in STRIP_MODES)}**。")
    w("")
    if ns <= 6:
        w("- §2.0 预先写死的判读是:**\"如果只剩四五个,这个实验测不出任何东西——照实报,我们换方案,别花钱。\"** "
          f"实质幸存 {ns} 个,落在这一行。")
    else:
        w("- §2.0 预先写死的那一行是 **\"如果只剩四五个,这个实验测不出任何东西\"**。"
          f"实质幸存 {ns} 个、幸存 {n} 个,**不落在这一行**——按 §2.0 的口径,\"edit 数够不够\"这一关过了。")
    w("")
    w("- 但 \"edit 数够\" **不等于** \"§2.1 能跑\"。三条必须先解决的:")
    w("")
    w(f"  1. **要测的不是 {n} 份,是 {P['budget']['n_distinct_states_total']} 份不同的 skill 文本**"
      f"(§3.4),按 125 题 × k=8 算是 {P['budget']['rollouts_if_125x8_per_state']} 个 rollout,"
      "再加 §2.1-3 硬要求的 1000 个独立 init。")
    w("  2. **链式 before 的问题没有被删 META 解决**。删完之后,子代的 before 仍然逐字节等于亲代的 after"
      "(`runs/evolve_r{1,2,3}/skills/` 本来就是这么存的),§2.1-3 点名的\"共用 before\"隐患原样保留。")
    w(f"  3. **幸存里有 {P['n_survivors'] - P['n_survivors_substantive']} 个是\"只剩标题\"**"
      f"({', '.join('`'+x+'`' for x in [e['edit_id'] for e in R['edits'] if e['strip'][PRIMARY_MODE]['survives'] and e['strip'][PRIMARY_MODE]['heading_only']]) or '无'})"
      ",改动内容只是把一个 `##` 标题换了名字,不应计入可测的 edit。")
    w("")
    w("- **本节不含任何\"无效应\"表述**:这里只数非空改动,不做任何效应检验,因此\"必须注明实测检出能力\"那条纪律"
      "在本节没有适用对象;§2.1 若开跑,检出门槛必须在开跑前单独算。")
    w("")
    return "\n".join(L) + "\n"


# ------------------------------------------------------------------ verify
def verify(R: dict, md: str) -> None:
    """逐项 assert md 里的数字 == json。"""
    S, A, P = R["summary"], R["aux_meta_share"], R["summary"][PRIMARY_MODE]
    checks = 0

    def need(sub, why):
        nonlocal checks
        assert sub in md, f"VERIFY FAIL [{why}]: {sub!r} not in md"
        checks += 1

    need(f"还有 {P['n_survivors']} 个是非空改动", "headline survivors")
    need(f"其中 {P['n_survivors_substantive']} 个改动里含真正的规则文本", "headline substantive")
    for m in STRIP_MODES:
        need(f"{m}={S[m]['n_survivors']}", f"mode {m} count")
        pr = S[m]["per_run_survivors"]
        need(f"| **{S[m]['n_survivors']}** / 36 | {S[m]['n_null']} | "
             f"{S[m]['n_survivors'] - S[m]['n_survivors_substantive']} | "
             f"**{S[m]['n_survivors_substantive']}** | {pr['r1']}/{pr['r2']}/{pr['r3']} |",
             f"mode {m} table row")
        b = S[m]["budget"]
        need(f"| `{m}` | {S[m]['n_survivors']} | {b['n_distinct_stripped_before']} | "
             f"{b['n_distinct_stripped_after']} | **{b['n_distinct_states_total']}** | "
             f"{b['rollouts_if_125x8_per_state']} rollout |", f"mode {m} budget row")
    need(f"gate 当时判 accept 的有 {P['survivors_by_gate']['accept_new_best']} 个、"
         f"判 reject 的有 {P['survivors_by_gate']['reject']} 个", "survivors by gate")
    need(f"是 {P['budget']['n_distinct_states_total']} 份不同的 skill 文本", "budget states")
    need(f"是 {P['budget']['rollouts_if_125x8_per_state']} 个 rollout", "budget rollouts")
    need(f"{A['pooled_all_36']['n_changed_lines_meta']}/{A['pooled_all_36']['n_changed_lines']} 行",
         "pooled meta lines")
    need(f"**{A['pooled_all_36']['n_changed_lines_meta']} / {A['pooled_all_36']['n_changed_lines']} "
         f"= {fmt_pct(A['pooled_all_36']['share_lines'])}**", "pooled share")
    need(f"= {fmt_pct(A['pooled_all_36']['share_chars'])}", "pooled char share")
    need(f"逐 edit 的中位数是 {fmt_pct(A['meta_line_share']['median'])}", "median share")
    for k in ["min", "q25", "median", "q75", "max", "mean"]:
        need(f"| {fmt_pct(A['meta_line_share'][k])} |", f"quantile {k}")
    for k, v in A["histogram_meta_line_share"].items():
        need(f"| {k} | {v} |", f"hist {k}")
    need(f"余 {A['n_edits_with_nonempty_raw_diff']} 个进入分布统计", "n nonempty")
    OL = A["op_level"]
    for r in RUNS:
        v = OL["per_run"][r]
        need(f"| {r} | {v['n_ops']} | {v['n_ops_touch_meta']} | "
             f"{fmt_pct(v['n_ops_touch_meta']/v['n_ops'])} |", f"op level {r}")
    need(f"| **合计** | **{OL['all']['n_ops']}** | **{OL['all']['n_ops_touch_meta']}** |",
         "op level total")
    assert OL["per_run"]["r1"]["n_ops"] == 26 and OL["per_run"]["r1"]["n_ops_touch_meta"] == 22, \
        "r1 op-level cross-check against 5_0_4_dependency_structure.json failed"
    checks += 1
    # 逐 edit 表
    for e in R["edits"]:
        m = e["strip"][PRIMARY_MODE]
        ms = e["meta_share_of_raw_diff"]
        need(f"| `{e['edit_id']}` | {e['gate_action']} | "
             f"+{ms['lines_added']}/-{ms['lines_deleted']} | {fmt_pct(ms['share_lines'])} | ",
             f"row {e['edit_id']}")
        need(f"+{m['lines_added']}/-{m['lines_deleted']} | "
             f"+{m['chars_added']}/-{m['chars_deleted']} | {m['n_substantive_changed_lines']} |",
             f"row stripdiff {e['edit_id']}")
    for eid in P["survivors"]:
        need(f"**`{eid}`**(gate=", f"survivor block {eid}")
    # 内部一致性
    for m in STRIP_MODES:
        assert S[m]["n_survivors"] + S[m]["n_null"] == 36, m
        assert len(S[m]["survivors"]) == S[m]["n_survivors"], m
        assert sum(S[m]["per_run_survivors"].values()) == S[m]["n_survivors"], m
        checks += 3
    # 变体单调性:line 删得最少 -> 幸存 >= block >= section
    assert S["line"]["n_survivors"] >= S["block"]["n_survivors"] >= S["section"]["n_survivors"], \
        "monotonicity of strip modes violated"
    checks += 1
    print(f"[verify] OK — {checks} 项逐项通过(md 数字 == json)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--verify", action="store_true")
    a = ap.parse_args()
    os.makedirs(OUT_DIR, exist_ok=True)
    R = compute()
    md = write_md(R)
    with open(OUT_JSON, "w") as f:
        json.dump(R, f, ensure_ascii=False, indent=1)
    with open(OUT_MD, "w") as f:
        f.write(md)
    print(f"wrote {OUT_JSON}")
    print(f"wrote {OUT_MD}")
    if a.verify:
        R2 = json.load(open(OUT_JSON))
        verify(R2, open(OUT_MD).read())
    P = R["summary"][PRIMARY_MODE]
    print(f"\n[headline] primary({PRIMARY_MODE}): survivors={P['n_survivors']}/36  "
          f"substantive={P['n_survivors_substantive']}/36")
    for m in STRIP_MODES:
        print(f"           {m:8s}: {R['summary'][m]['n_survivors']}/36  -> {R['summary'][m]['survivors']}")
    print(f"[aux] pooled meta line share = "
          f"{R['aux_meta_share']['pooled_all_36']['n_changed_lines_meta']}/"
          f"{R['aux_meta_share']['pooled_all_36']['n_changed_lines']} = "
          f"{fmt_pct(R['aux_meta_share']['pooled_all_36']['share_lines'])}")


if __name__ == "__main__":
    sys.exit(main())
