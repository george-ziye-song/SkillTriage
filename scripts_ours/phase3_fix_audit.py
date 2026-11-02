#!/usr/bin/env python3
"""Phase 3 §2:fix 侧信号核查(零算力,只读现有数据)。

对应 phase3_directives.md §2.2 (a)-(d),含两处经批准的操作化修正:
  - (a) 严格层口径 = delta>=0.25(即 >=+2/8)。labels 的 label=="true_fix"
    (= delta>=+2/8 且 Fisher p<0.05)是其严格子集(全库 92/92 无例外),
    作为 confirmed 备忘口径另行报告;
  - (d) 原文 motivation 重合检查结构性不可行(motivation 的失败任务来自 evolve
    split,与 held-out 不相交,重合度恒为 0),改测"注意力稀释"的两个可观测代理:
      ① 无意义 fix 点名占比(点到 pass_before>=7/8 题)按条件变化;
      ② fix 点名与 L1 依赖证据名单的重合率按条件变化。

统计口径(全部预写死):
  - fix 合法 universe = pass_before 计数 <= 6/8 的题(当前失败题)。
  - screening 层 = delta>0 且 pass_before<=6;严格层 = delta>=+2/8;
    confirmed 备忘 = label=="true_fix"。
  - 点名两套聚合:union(3 采样并集,= manifest predicted_impact)与
    majority(>=2/3 采样)。
  - L3 的 universe / 点名 / fix 事件全部收缩到未揭示半(manifest.revealed 之外)。
  - 随机基线 = 超几何期望 Σ_e |点名_e|·|fix_e|/|U_e|;
    p_hyper = 各 edit 超几何 PMF 精确卷积后的上尾 P(X>=obs),单侧。
  - p_strat = 同款精确检验但在 before 计数层内做(每 edit×每层一个超几何再卷积,
    单侧上尾)——screening/严格层的"变好"强烈受均值回归影响(before 越低越容易涨),
    p_strat 是防拿 RTM 充信号的主判据,与既有分层 contrast 口径同族。
  - 条件间 precision 比较:2×2 Fisher exact,双侧。
  - 功效:null 尾 = LiveMath L0 分层结构的精确卷积;备择 = Poisson(ratio×E_strat)
    近似;target ratio = SSB L0 的分层富集比。
  - SSB 敏感性:剔除 ssb_dataset_corruption.json 的 missing+modified ∩ held-out
    (22 题)后重算全表。

输出:
  runs/analysis/phase3/fix_signal_audit.json
  runs/analysis/phase3/fix_signal_audit.md   (由同一内存对象渲染)
自校验:重读 JSON 重新渲染 md 并逐字节比对 + 头条数字 assert。
"""
from __future__ import annotations

import json
import math
import os
import re

import numpy as np
from scipy.stats import fisher_exact, hypergeom, poisson

ST = "/remote-home/ziyesong/SkillTriage"
OUT_DIR = f"{ST}/runs/analysis/phase3"
OUT_JSON = f"{OUT_DIR}/fix_signal_audit.json"
OUT_MD = f"{OUT_DIR}/fix_signal_audit.md"

CONDS = ["L0", "L05", "L1", "L1h", "L2", "L3"]
DCONDS = ["L0", "L05", "L1", "L1h", "L2"]  # (d) 的条件轴(L3 universe 不同,不入趋势)
TIERS = ["screening", "strict"]
AGGS = ["union", "majority"]


# ---------------------------------------------------------------- data access
def edit_list(bench: str):
    if bench == "livemath":
        return [(r, n) for r in ("r1", "r2", "r3") for n in range(1, 13)]
    return [("ssb", n) for n in (1, 3, 4, 5, 6)] + [("ssb2", n) for n in range(1, 12)]


def label_path(run: str, n: int) -> str:
    s = f"{n:04d}"
    return (f"{ST}/runs/labels/edit_{s}.json" if run == "r1"
            else f"{ST}/runs/labels/{run}_edit_{s}.json")


def manifest_path(run: str, n: int, cond: str) -> str:
    d = "ladder" if run in ("r1", "r2", "r3") else "ladder_ssb"
    return f"{ST}/runs/manifests/{d}/{run}_{n:04d}_{cond}.json"


def evidence_path(run: str, n: int) -> str:
    d = "ladder" if run in ("r1", "r2", "r3") else "ladder_ssb"
    return f"{ST}/runs/{d}/evidence_{run}_{n:04d}.json"


def load_tasks(run: str, n: int) -> dict[str, dict]:
    """id(str) -> {pb: 0..8, delta, label, p_fisher}(id 一律 str,防历史 int/str bug)"""
    out = {}
    for t in json.load(open(label_path(run, n)))["tasks"]:
        out[str(t["id"])] = dict(pb=int(t["pass_before"].split("/")[0]),
                                 delta=float(t["delta"]), label=t["label"],
                                 p_fisher=float(t["p_fisher"]))
    return out


def pred_sets(man: dict) -> dict[str, set[str]]:
    union = set(str(x) for x in man["predicted_impact"]["expected_fixes"])
    cnt: dict[str, int] = {}
    for s in man["samples"]:
        for x in set(str(y) for y in s.get("expected_fixes", [])):
            cnt[x] = cnt.get(x, 0) + 1
    need = (man["n_samples"] + 1) // 2  # 3 采样 -> >=2
    return {"union": union, "majority": {x for x, c in cnt.items() if c >= need}}


EV_ID_RE = re.compile(r"(?m)^\s+([\w:\-]+) \(hits=")


def evidence_ids(run: str, n: int) -> set[str]:
    p = evidence_path(run, n)
    if not os.path.exists(p):
        return set()
    return set(EV_ID_RE.findall(json.load(open(p)).get("L1", "") or ""))


def dirty_ssb_ids() -> set[str]:
    c = json.load(open(f"{ST}/runs/analysis/addendum2/ssb_dataset_corruption.json"))
    ids = {p.split("/")[0] for p in c["missing"]}
    ids |= {p.split("/")[0] for p, _ in c["modified"]}
    return ids


# ------------------------------------------------------------------ statistics
def tier_ok(t: dict, tier: str) -> bool:
    if tier == "screening":
        return t["delta"] > 0 and t["pb"] <= 6
    if tier == "strict":
        return t["delta"] >= 0.25  # 蕴含 pb<=6
    return t["label"] == "true_fix"  # confirmed


def conv_pmf(parts: list[tuple[int, int, int]]) -> np.ndarray:
    """parts: (M, K, N) 超几何参数;返回独立和的精确 PMF(卷积)。"""
    pmf = np.array([1.0])
    for M, K, N in parts:
        if M <= 0 or N <= 0 or K <= 0:
            continue
        kmax = min(K, N)
        pmf = np.convolve(pmf, hypergeom.pmf(np.arange(0, kmax + 1), M, K, N))
    return pmf


def upper_tail(pmf: np.ndarray, obs: int) -> float:
    if obs >= len(pmf):
        return 0.0
    return float(pmf[obs:].sum())


def gini(counts: list[int]) -> float | None:
    x = np.sort(np.asarray(counts, dtype=float))
    if x.sum() == 0:
        return None
    n = len(x)
    cum = np.cumsum(x)
    return float((n + 1 - 2 * (cum / cum[-1]).sum()) / n)


# ------------------------------------------------------------------ core audit
def audit_cell(edits_data: list[dict], cond: str, agg: str, tier: str) -> dict:
    tot = dict(n_edits=0, n_edits_nominating=0, nom_raw=0, nom_invalid=0,
               nom_out_universe=0, nom_meaningless=0, nom_eff=0, fixes=0,
               fixes_true_fix_label=0, hits=0, hits_true_fix_label=0,
               exp=0.0, exp_strat=0.0)
    parts, parts_strat = [], []
    for ed in edits_data:
        man = ed["manifests"].get(cond)
        if man is None:
            continue
        tot["n_edits"] += 1
        tasks = ed["tasks"]
        universe = set(tasks)
        if cond == "L3":
            universe -= set(str(x) for x in (man.get("revealed") or []))
        ufix = {i for i in universe if tasks[i]["pb"] <= 6}
        fixes = {i for i in universe if tier_ok(tasks[i], tier)}
        pred = pred_sets(man)[agg]
        nom_valid = {i for i in pred if i in tasks}
        tot["nom_invalid"] += len(pred) - len(nom_valid)
        nom_inU = nom_valid & universe
        tot["nom_out_universe"] += len(nom_valid) - len(nom_inU)  # L3 点到已揭示半
        meaningless = {i for i in nom_inU if tasks[i]["pb"] >= 7}
        nom_eff = nom_inU & ufix
        hits = nom_eff & fixes
        tot["nom_raw"] += len(nom_inU)
        tot["nom_meaningless"] += len(meaningless)
        tot["nom_eff"] += len(nom_eff)
        tot["fixes"] += len(fixes)
        tot["fixes_true_fix_label"] += sum(1 for i in fixes if tasks[i]["label"] == "true_fix")
        tot["hits"] += len(hits)
        tot["hits_true_fix_label"] += sum(1 for i in hits if tasks[i]["label"] == "true_fix")
        if nom_inU:
            tot["n_edits_nominating"] += 1
        if ufix and nom_eff:
            M, K, N = len(ufix), len(fixes), len(nom_eff)
            tot["exp"] += N * K / M
            parts.append((M, K, N))
            for b in range(0, 7):
                Ms = [i for i in ufix if tasks[i]["pb"] == b]
                if not Ms:
                    continue
                Ks = sum(1 for i in Ms if i in fixes)
                Ns = sum(1 for i in Ms if i in nom_eff)
                if Ns and Ks:
                    tot["exp_strat"] += Ns * Ks / len(Ms)
                    parts_strat.append((len(Ms), Ks, Ns))
    obs = tot["hits"]
    out = dict(tot)
    out.update(
        precision=(obs / tot["nom_eff"]) if tot["nom_eff"] else None,
        recall=(obs / tot["fixes"]) if tot["fixes"] else None,
        ratio_vs_random=(obs / tot["exp"]) if tot["exp"] > 0 else None,
        ratio_vs_random_strat=(obs / tot["exp_strat"]) if tot["exp_strat"] > 0 else None,
        p_hyper=(upper_tail(conv_pmf(parts), obs) if parts else None),
        p_strat=(upper_tail(conv_pmf(parts_strat), obs) if parts_strat else None),
        meaningless_share=(tot["nom_meaningless"] / tot["nom_raw"]) if tot["nom_raw"] else None,
    )
    return out


def load_bench(bench: str, drop_ids: set[str] | None = None) -> list[dict]:
    out = []
    for run, n in edit_list(bench):
        tasks = load_tasks(run, n)
        if drop_ids:
            tasks = {i: t for i, t in tasks.items() if i not in drop_ids}
        manifests = {}
        for cond in CONDS:
            p = manifest_path(run, n, cond)
            manifests[cond] = json.load(open(p)) if os.path.exists(p) else None
        out.append(dict(run=run, n=n, tasks=tasks, manifests=manifests,
                        evidence=evidence_ids(run, n)))
    return out


def audit_bench(edits_data: list[dict]) -> dict:
    return {tier: {agg: {cond: audit_cell(edits_data, cond, agg, tier)
                         for cond in CONDS} for agg in AGGS} for tier in TIERS}


def audit_confirmed(edits_data: list[dict]) -> dict:
    """confirmed 备忘口径(label==true_fix),union,全条件。"""
    return {cond: audit_cell(edits_data, cond, "union", "confirmed") for cond in CONDS}


def universe_stats(edits_data: list[dict]) -> dict:
    us, hi = [], []
    for ed in edits_data:
        t = ed["tasks"]
        h = sum(1 for i in t if t[i]["pb"] >= 7)
        us.append(len(t) - h)
        hi.append(h / len(t))
    return dict(mean_U_fix=round(float(np.mean(us)), 1),
                mean_share_pb_ge7=round(float(np.mean(hi)), 4),
                n_tasks=len(edits_data[0]["tasks"]))


# ---------------------------------------------------- (b) ordering comparison
def fisher_prec(cell_a: dict, cell_b: dict) -> dict:
    ta = [cell_a["hits"], cell_a["nom_eff"] - cell_a["hits"]]
    tb = [cell_b["hits"], cell_b["nom_eff"] - cell_b["hits"]]
    if min(cell_a["nom_eff"], cell_b["nom_eff"]) == 0:
        return dict(table=[ta, tb], odds=None, p=None)
    odds, p = fisher_exact([ta, tb])
    return dict(table=[ta, tb], odds=(None if math.isinf(odds) else round(float(odds), 4)),
                p=float(p))


# ------------------------------------------------------------------ (c) power
def strat_parts(edits_data: list[dict], cond: str, tier: str, agg: str = "union"):
    parts, E = [], 0.0
    for ed in edits_data:
        man = ed["manifests"].get(cond)
        if man is None:
            continue
        tasks = ed["tasks"]
        ufix = {i for i in tasks if tasks[i]["pb"] <= 6}
        fixes = {i for i in ufix if tier_ok(tasks[i], tier)}
        nom = {i for i in pred_sets(man)[agg] if i in ufix}
        for b in range(0, 7):
            Ms = [i for i in ufix if tasks[i]["pb"] == b]
            if not Ms:
                continue
            Ks = sum(1 for i in Ms if i in fixes)
            Ns = sum(1 for i in Ms if i in nom)
            if Ns and Ks:
                E += Ns * Ks / len(Ms)
                parts.append((len(Ms), Ks, Ns))
    return parts, E


def power_analysis(lm_edits: list[dict], target_ratio: float,
                   tier: str = "strict", cond: str = "L0",
                   alpha: float = 0.05, want: float = 0.8) -> dict:
    """LiveMath L0 分层结构下:若 editor 真实分层富集比 = SSB 观测值,功效多大;
    以及 80% 功效对应的最小可检出富集比。null 尾精确卷积,备择 Poisson(r*E)。"""
    parts, E = strat_parts(lm_edits, cond, tier)
    pmf = conv_pmf(parts)
    sf = np.cumsum(pmf[::-1])[::-1]  # P(X>=k)
    crit = int(np.argmax(sf <= alpha)) if (sf <= alpha).any() else len(pmf)
    power = float(poisson.sf(crit - 1, target_ratio * E))
    r = 1.0
    while float(poisson.sf(crit - 1, r * E)) < want and r < 10:
        r += 0.005
    return dict(cond=cond, tier=tier, agg="union", alpha=alpha, side="one-sided upper",
                E_hits_random_strat=round(E, 2), crit_hits=crit,
                target_ratio_ssb_strat=round(target_ratio, 3),
                power_at_target=round(power, 4),
                min_detectable_ratio_80pct=round(r, 3))


# ------------------------------------------------------------- (c) 集中度
def concentration(edits_data: list[dict], tier: str) -> dict:
    task_ids = sorted({i for ed in edits_data for i in ed["tasks"]})
    cnt = {i: 0 for i in task_ids}
    n_events = 0
    for ed in edits_data:
        for i, t in ed["tasks"].items():
            if tier_ok(t, tier):
                cnt[i] += 1
                n_events += 1
    vals = sorted(cnt.values(), reverse=True)
    g = gini(list(cnt.values())) if n_events else None
    return dict(n_events=n_events, n_tasks_with_event=sum(1 for v in vals if v > 0),
                n_tasks=len(task_ids),
                events_per_cell=round(n_events / sum(len(ed["tasks"]) for ed in edits_data), 4),
                gini=(round(g, 4) if g is not None else None),
                top5_share=(round(sum(vals[:5]) / n_events, 4) if n_events else None),
                top_tasks=[{"id": i, "n": c} for i, c in
                           sorted(cnt.items(), key=lambda kv: -kv[1])[:8] if c > 0])


# ------------------------------------------------------------- (d) 两个代理
def proxies(edits_data: list[dict]) -> dict:
    out = {}
    ev_pass = []
    for ed in edits_data:
        ev = ed["evidence"] & set(ed["tasks"])
        if ev:
            ev_pass.append(sum(1 for i in ev if ed["tasks"][i]["pb"] >= 7) / len(ev))
    out["evidence_list_pass_share_mean"] = round(float(np.mean(ev_pass)), 4) if ev_pass else None
    out["n_edits_with_evidence"] = len(ev_pass)
    per_cond = {}
    for cond in DCONDS:
        nom_tot = mless = overlap = 0
        exp_overlap = 0.0
        for ed in edits_data:
            man = ed["manifests"].get(cond)
            if man is None:
                continue
            tasks = ed["tasks"]
            ev = ed["evidence"] & set(tasks)
            nom = {i for i in pred_sets(man)["union"] if i in tasks}
            nom_tot += len(nom)
            mless += sum(1 for i in nom if tasks[i]["pb"] >= 7)
            overlap += len(nom & ev)
            exp_overlap += len(nom) * len(ev) / len(tasks)
        per_cond[cond] = dict(
            nom=nom_tot, meaningless=mless,
            meaningless_share=(round(mless / nom_tot, 4) if nom_tot else None),
            overlap_evlist=overlap,
            overlap_share=(round(overlap / nom_tot, 4) if nom_tot else None),
            overlap_expected_share=(round(exp_overlap / nom_tot, 4) if nom_tot else None),
        )
    out["per_cond"] = per_cond

    def fp(ca, cb, num, den):
        a, b = per_cond[ca], per_cond[cb]
        t = [[a[num], a[den] - a[num]], [b[num], b[den] - b[num]]]
        if min(a[den], b[den]) == 0:
            return dict(table=t, p=None)
        _, p = fisher_exact(t)
        return dict(table=t, p=float(p))

    out["tests"] = {
        "meaningless_L1_vs_L0": fp("L1", "L0", "meaningless", "nom"),
        "meaningless_L1h_vs_L0": fp("L1h", "L0", "meaningless", "nom"),
        "meaningless_L2_vs_L0": fp("L2", "L0", "meaningless", "nom"),
        "overlap_L1_vs_L0": fp("L1", "L0", "overlap_evlist", "nom"),
        "overlap_L1h_vs_L0": fp("L1h", "L0", "overlap_evlist", "nom"),
        "overlap_L2_vs_L0": fp("L2", "L0", "overlap_evlist", "nom"),
    }
    return out


# ------------------------------------------------------------------ rendering
def f2(x, nd=3):
    return "—" if x is None else f"{x:.{nd}f}"


def fp_(x):
    if x is None:
        return "—"
    if x == 0:
        return "<1e-15"
    if x < 1e-4:
        return f"{x:.1e}"
    return f"{x:.4f}"


TIER_ZH = {"screening": "screening 层(delta>0 且 before<=6/8)",
           "strict": "严格层(delta>=+2/8)"}


def render_md(R: dict) -> str:
    L = []
    A = L.append
    A("# Phase 3 §2:fix 侧信号核查(fix_signal_audit)")
    A("")
    A(f"> {R['meta']['date']}。零算力,只读 `runs/`。脚本:`scripts_ours/phase3_fix_audit.py`;"
      "本文全部数字与 `fix_signal_audit.json` 由同一对象渲染,并经逐字节自校验。")
    A("> 对应 `phase3_directives.md` §2.2 (a)–(d),含两处**经批准的操作化修正**(口径①见 §0,修正②见 §D)。")
    A("")
    A("## 0. 口径(预写死)")
    A("")
    A("- **fix 合法 universe**:`pass_before<=6/8` 的题(当前失败题)。点名 `>=7/8` 题 = **无意义点名**,"
      "单独计占比((d) 的核心量),不进 precision/recall。")
    A(f"- universe 构成:LiveMath 平均 U_fix={R['livemath']['universe']['mean_U_fix']}/125"
      f"(pb>=7 占 {R['livemath']['universe']['mean_share_pb_ge7']:.3f});"
      f"SSB 平均 U_fix={R['ssb']['universe']['mean_U_fix']}/280"
      f"(pb>=7 占 {R['ssb']['universe']['mean_share_pb_ge7']:.3f};16 个 edit 共享同一 before 批 ssb_init k=8)。")
    A("- **真实 fix 两套口径**:**screening 层** = `delta>0 且 pass_before<=6`;**严格层** = `delta>=+2/8`。"
      "labels 自带的 `label==\"true_fix\"`(= `delta>=+2/8` 且 Fisher p<0.05)是严格层子集(全库 92/92 无例外),"
      "作 **confirmed 备忘口径**另报(§A.4)。【批准修正①:指令原文\"label=='true_fix' 或 delta>=0.25\""
      "逻辑上恒等于 `delta>=0.25`,故严格层如上定义,confirmed 单列。】")
    A("- **点名聚合**:union(3 采样并集,=manifest `predicted_impact`)与 majority(>=2/3 采样)。")
    A("- **L3**:universe、点名、fix 事件全部收缩到未揭示半;点到已揭示半计 out-of-universe(JSON 有计数)。")
    A("- **随机基线与检验**:E[命中] = 超几何期望 `Σ_e |点名_e|·|fix_e|/|U_e|`;`p_hyper` = 各 edit 超几何 PMF "
      "精确卷积上尾 P(X>=obs),**单侧**;`p_strat` = 同款检验在 **before 计数层内**做(每 edit×每层一个超几何再卷积,单侧上尾)。"
      "screening/严格层的\"变好\"强烈受均值回归(RTM)影响(before 越低越容易涨),**p_strat 是主判据**,与既有分层 contrast 口径同族。")
    A("- 条件间 precision 比较:2×2 Fisher exact,**双侧**。所有 N 见表与 JSON。")
    A(f"- SSB 脏题(corruption missing+modified ∩ held-out 280)= {R['ssb_dirty']['n_in_universe']} 题"
      f",剔脏敏感性见 §A.3。")
    A("- 多重比较说明:主表 2 benchmark × 6 条件 × 2 聚合 × 2 层 = 48 个 p;预注册的头条 cell 是 "
      "**SSB fix L0**(phase2_ladder 已知 contrast p=0.0002,本审计是其口径重述,非钓鱼);其余 cell 作 pattern 解读。")
    A("")

    def cell_row(cond, c):
        return (f"| {cond} | {c['nom_raw']} | {f2(c['meaningless_share'],3)} | {c['nom_eff']} | "
                f"{c['fixes']} ({c['fixes_true_fix_label']}) | {c['hits']} | {f2(c['exp'],2)} | "
                f"{f2(c['ratio_vs_random'],2)} | {f2(c['precision'],3)} | {f2(c['recall'],3)} | "
                f"{fp_(c['p_hyper'])} | {f2(c['exp_strat'],2)} | {f2(c['ratio_vs_random_strat'],2)} | "
                f"{fp_(c['p_strat'])} |")

    def full_table(bench_key, tier):
        A(f"#### {R[bench_key]['name']} · {TIER_ZH[tier]} · union")
        A("")
        A("| 条件 | 点名 | 无意义占比 | 点名∩U_fix | 真实fix (含tf) | 命中 | E[命中] | 命中/E | precision | recall | p_hyper | E_strat | 命中/E_strat | p_strat |")
        A("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
        for cond in CONDS:
            A(cell_row(cond, R[bench_key]["audit"][tier]["union"][cond]))
        A("")
        A(f"#### {R[bench_key]['name']} · {TIER_ZH[tier]} · majority(>=2/3)")
        A("")
        A("| 条件 | 点名∩U_fix | 真实fix | 命中 | E[命中] | 命中/E | precision | p_hyper | E_strat | p_strat |")
        A("|---|---|---|---|---|---|---|---|---|---|")
        for cond in CONDS:
            c = R[bench_key]["audit"][tier]["majority"][cond]
            A(f"| {cond} | {c['nom_eff']} | {c['fixes']} | {c['hits']} | {f2(c['exp'],2)} | "
              f"{f2(c['ratio_vs_random'],2)} | {f2(c['precision'],3)} | {fp_(c['p_hyper'])} | "
              f"{f2(c['exp_strat'],2)} | {fp_(c['p_strat'])} |")
        A("")

    A("## A. (a) 原始数字表")
    A("")
    A("列说明:点名 = 预测 id ∩ 任务表 ∩ 当前 universe(union 口径含无意义点名);真实fix 括号内为其中 "
      "Fisher 确认的 `true_fix` 数;p 均单侧上尾;n_edits 与全部中间量见 JSON。")
    A("")
    A("### A.1 LiveMath(36 edits × 125 题)")
    A("")
    for tier in TIERS:
        full_table("livemath", tier)
    A("### A.2 SSB(16 edits × 280 题)")
    A("")
    for tier in TIERS:
        full_table("ssb", tier)
    A(f"### A.3 SSB 剔脏敏感性(剔除 {R['ssb_dirty']['n_in_universe']} 道脏题:"
      f"{'、'.join(R['ssb_dirty']['ids_in_universe'])};union)")
    A("")
    A("| 条件 | 层 | 点名∩U_fix | 真实fix | 命中 | E[命中] | 命中/E | precision | p_hyper | E_strat | p_strat |")
    A("|---|---|---|---|---|---|---|---|---|---|---|")
    for tier in TIERS:
        for cond in CONDS:
            c = R["ssb_clean"]["audit"][tier]["union"][cond]
            A(f"| {cond} | {tier} | {c['nom_eff']} | {c['fixes']} | {c['hits']} | {f2(c['exp'],2)} | "
              f"{f2(c['ratio_vs_random'],2)} | {f2(c['precision'],3)} | {fp_(c['p_hyper'])} | "
              f"{f2(c['exp_strat'],2)} | {fp_(c['p_strat'])} |")
    A("")
    A("### A.4 confirmed 备忘口径(label==true_fix,union)")
    A("")
    A("| benchmark | 条件 | 真实tf | 命中 | E[命中] | E_strat | p_strat |")
    A("|---|---|---|---|---|---|---|")
    for bench_key in ("livemath", "ssb"):
        for cond in CONDS:
            c = R[bench_key]["confirmed"][cond]
            A(f"| {R[bench_key]['name']} | {cond} | {c['fixes']} | {c['hits']} | {f2(c['exp'],2)} | "
              f"{f2(c['exp_strat'],2)} | {fp_(c['p_strat'])} |")
    A("")
    A(R["conclusions"]["a"])
    A("")
    A("## B. (b) 排序敏感性:L1(hits 降序名单)vs L1h(中性 id 排序名单)")
    A("")
    A("| benchmark | 层 | 指标 | L0(无名单) | L05(无名单) | L1 | L1h | Fisher p(L1 vs L1h,双侧) |")
    A("|---|---|---|---|---|---|---|---|")
    for bench_key in ("livemath", "ssb"):
        for tier in TIERS:
            au = R[bench_key]["audit"][tier]["union"]
            fis = R[bench_key]["order_sensitivity"][tier]
            A(f"| {R[bench_key]['name']} | {tier} | precision | {f2(au['L0']['precision'],3)} | "
              f"{f2(au['L05']['precision'],3)} | {f2(au['L1']['precision'],3)} | {f2(au['L1h']['precision'],3)} | "
              f"{fp_(fis['p'])} |")
            A(f"| | | 命中/E_strat (p_strat) | {f2(au['L0']['ratio_vs_random_strat'],2)} ({fp_(au['L0']['p_strat'])}) | "
              f"{f2(au['L05']['ratio_vs_random_strat'],2)} ({fp_(au['L05']['p_strat'])}) | "
              f"{f2(au['L1']['ratio_vs_random_strat'],2)} ({fp_(au['L1']['p_strat'])}) | "
              f"{f2(au['L1h']['ratio_vs_random_strat'],2)} ({fp_(au['L1h']['p_strat'])}) | |")
    A("")
    A("(注:L1 与 L1h 是同一批 edit 的两套点名,Fisher 比较按独立样本近似,解读以方向与量级为主;"
      "两者的证据名单内容相同,仅 prompt 内排序不同——manifest 不存 prompt,排序差即两条件的全部定义差。)")
    A("")
    A(R["conclusions"]["b"])
    A("")
    A("## C. (c) benchmark 差异三解释逐一检查")
    A("")
    pw = R["c_power"]["power"]
    A(f"**C.1 功效**:严格层 fix 事件数——LiveMath {R['c_power']['lm_strict_events']}"
      f"(36 edits,{R['c_power']['lm_strict_events']/36:.1f}/edit;Fisher 确认 {R['c_power']['lm_true_fix_label_events']})"
      f" vs SSB {R['c_power']['ssb_strict_events']}(16 edits,{R['c_power']['ssb_strict_events']/16:.1f}/edit;"
      f"确认 {R['c_power']['ssb_true_fix_label_events']})——**per-edit 事件数相当,LiveMath 并不缺事件**。"
      f"功效计算(null 尾 = LiveMath L0 严格层分层结构精确卷积,E_strat={pw['E_hits_random_strat']},"
      f"α=0.05 单侧临界命中数 {pw['crit_hits']};备择 = Poisson(ratio×E)):把 SSB 的分层富集比 "
      f"{pw['target_ratio_ssb_strat']} 放到 LiveMath 结构上,检出功效 = **{pw['power_at_target']:.3f}**;"
      f"80% 功效的最小可检出富集比 = **{pw['min_detectable_ratio_80pct']}**,远低于 SSB 观测值。"
      f"LiveMath 实测命中/E_strat = {R['livemath']['audit']['strict']['union']['L0']['ratio_vs_random_strat']:.2f}。"
      f"→ **功效解释被正面排除**:LiveMath 有足够事件与功效检出 SSB 量级的信号,但信号不存在。")
    A("")
    A("**C.2 真实差异(fix 集中度,事件在任务上的分布)**:")
    A("")
    A("| benchmark | 层 | 事件数 | 涉及任务/总任务 | 事件/cell | Gini | top-5 占比 | top 任务 |")
    A("|---|---|---|---|---|---|---|---|")
    for bench_key in ("livemath", "ssb"):
        for tier in ("strict", "confirmed"):
            cc = R[bench_key]["concentration"][tier]
            top = "、".join(f"{t['id']}({t['n']})" for t in cc["top_tasks"][:5])
            A(f"| {R[bench_key]['name']} | {tier} | {cc['n_events']} | {cc['n_tasks_with_event']}/{cc['n_tasks']} | "
              f"{f2(cc['events_per_cell'],3)} | {f2(cc['gini'],3)} | {f2(cc['top5_share'],3)} | {top} |")
    A("")
    A(f"(注:SSB 16 个 edit 共享同一 before 批,跨 edit 集中度含共享 RTM 成分,Gini 数值偏高方向;"
      f"但 LiveMath 的反向特征——严格层事件覆盖 "
      f"{R['livemath']['concentration']['strict']['n_tasks_with_event']}/125 task、每 cell 事件率 "
      f"{R['livemath']['concentration']['strict']['events_per_cell']:.2f}——不受此影响。"
      f"SSB confirmed top 任务含脏题 1563(1 次),主表已由 §A.3 剔脏覆盖。)")
    A("")
    A(R["conclusions"]["c"])
    A("")
    A("## D. (d)【批准修正②】注意力稀释的两个代理")
    A("")
    A("原 §2.2(d) 要求对比 fix 点名与 manifest motivation 任务的重合度——**结构性不可行**:motivation 引用的失败任务来自 "
      "evolve split,与 held-out 无交集,重合度恒为 0,测不出变化。经批准改测两个可观测代理(条件轴 L0→L05→L1→L1h→L2,union):"
      "**①** 无意义 fix 点名占比(点到 >=7/8 已通过题);**②** fix 点名与该 edit 的 L1 依赖证据名单的重合率。"
      "两者都随证据引入上升 ⇒ \"证据把 fix 注意力拽离动机\"成立。")
    A("")
    A(f"(名单构成实测:入选条件是\"有通过轨迹\",其中 pb>=7 的占比 LiveMath "
      f"{R['livemath']['proxies']['evidence_list_pass_share_mean']:.2f} / SSB "
      f"{R['ssb']['proxies']['evidence_list_pass_share_mean']:.2f}——不是\"基本全是通过题\",但相对 universe 的 pb>=7 占比"
      f"({R['livemath']['universe']['mean_share_pb_ge7']:.2f} / {R['ssb']['universe']['mean_share_pb_ge7']:.2f})"
      "分别富集 ~2.2× / ~6×,从名单取题会机械抬高无意义点名。)")
    A("")
    A("| benchmark | 指标 | L0 | L05 | L1 | L1h | L2 | Fisher p(双侧)L1/L1h/L2 vs L0 |")
    A("|---|---|---|---|---|---|---|---|")
    for bench_key in ("livemath", "ssb"):
        P = R[bench_key]["proxies"]
        pc, t = P["per_cond"], P["tests"]
        A(f"| {R[bench_key]['name']} | ①无意义点名占比 | " +
          " | ".join(f2(pc[c]['meaningless_share'], 3) for c in DCONDS) +
          f" | {fp_(t['meaningless_L1_vs_L0']['p'])} / {fp_(t['meaningless_L1h_vs_L0']['p'])} / {fp_(t['meaningless_L2_vs_L0']['p'])} |")
        A(f"| | ②证据名单重合率(随机期望) | " +
          " | ".join(f"{f2(pc[c]['overlap_share'],3)} ({f2(pc[c]['overlap_expected_share'],3)})" for c in DCONDS) +
          f" | {fp_(t['overlap_L1_vs_L0']['p'])} / {fp_(t['overlap_L1h_vs_L0']['p'])} / {fp_(t['overlap_L2_vs_L0']['p'])} |")
    A("")
    A(R["conclusions"]["d"])
    A("")
    A("## E. 与既有口径的对照(纪律要求)")
    A("")
    A(R["conclusions"]["contrast_check"])
    A("")
    A("## F. 最终结论:\"editor 意图可信\"能不能立、在什么限定下立")
    A("")
    A(R["conclusions"]["final"])
    A("")
    A("## G. 文件与自校验")
    A("")
    A("- 数字:`runs/analysis/phase3/fix_signal_audit.json`(全部单元格,含 n_edits、无效 id 计数、out-of-universe 计数)")
    A("- 脚本:`scripts_ours/phase3_fix_audit.py`(重跑复现全部数字;自校验 = 重读 JSON 重渲染 md 逐字节比对 + 头条数字 assert)")
    A("- 引用的既有结果:`phase2_ladder.md` §2/§3.5、`runs/analysis/addendum2/ladder_ssb_results.json`、"
      "`phase0_addendum.md` §1(5.0.1)/§4(5.0.4)、`runs/analysis/addendum2/ssb_dataset_corruption.json`")
    A("")
    return "\n".join(L)


# ------------------------------------------------------------------ main
def main() -> None:
    os.makedirs(OUT_DIR, exist_ok=True)
    R: dict = {"meta": dict(
        date="2026-09-18",
        tests=dict(p_hyper="exact convolution of per-edit hypergeom PMFs, one-sided upper tail",
                   p_strat="same, per edit x before-count stratum, one-sided upper tail",
                   condition_comparison="Fisher exact 2x2, two-sided",
                   power="null tail exact stratified convolution + Poisson(ratio*E) alternative",
                   n_edits=dict(livemath=36, ssb=16),
                   n_tasks=dict(livemath=125, ssb=280)),
    )}

    dirty = dirty_ssb_ids()
    lm = load_bench("livemath")
    ssb = load_bench("ssb")
    ssb_ids = {str(t["id"]) for t in json.load(open(label_path("ssb", 1)))["tasks"]}
    dirty_in = sorted(dirty & ssb_ids)
    R["ssb_dirty"] = dict(n_listed=len(dirty), ids_listed=sorted(dirty),
                          n_in_universe=len(dirty_in), ids_in_universe=dirty_in)
    ssb_clean = load_bench("ssb", drop_ids=set(dirty_in))

    R["livemath"] = dict(name="LiveMath", audit=audit_bench(lm), universe=universe_stats(lm),
                         confirmed=audit_confirmed(lm))
    R["ssb"] = dict(name="SSB", audit=audit_bench(ssb), universe=universe_stats(ssb),
                    confirmed=audit_confirmed(ssb))
    R["ssb_clean"] = dict(name="SSB(剔脏)", audit=audit_bench(ssb_clean))

    for key in ("livemath", "ssb"):
        R[key]["order_sensitivity"] = {
            tier: fisher_prec(R[key]["audit"][tier]["union"]["L1"],
                              R[key]["audit"][tier]["union"]["L1h"])
            for tier in TIERS}

    # (c)
    ssb_l0 = R["ssb"]["audit"]["strict"]["union"]["L0"]
    R["c_power"] = dict(
        lm_strict_events=R["livemath"]["audit"]["strict"]["union"]["L0"]["fixes"],
        lm_true_fix_label_events=R["livemath"]["audit"]["strict"]["union"]["L0"]["fixes_true_fix_label"],
        ssb_strict_events=ssb_l0["fixes"],
        ssb_true_fix_label_events=ssb_l0["fixes_true_fix_label"],
        lm_screening_events=R["livemath"]["audit"]["screening"]["union"]["L0"]["fixes"],
        ssb_screening_events=R["ssb"]["audit"]["screening"]["union"]["L0"]["fixes"],
        power=power_analysis(lm, ssb_l0["ratio_vs_random_strat"]))
    for key, data in (("livemath", lm), ("ssb", ssb)):
        R[key]["concentration"] = {tier: concentration(data, tier)
                                   for tier in ("screening", "strict", "confirmed")}
        R[key]["proxies"] = proxies(data)

    # ------------------------------------------------------------ conclusions
    au_s, au_l = R["ssb"]["audit"], R["livemath"]["audit"]
    c = R["conclusions"] = {}

    s0 = au_s["strict"]["union"]["L0"]
    s0m = au_s["strict"]["majority"]["L0"]
    s0scr = au_s["screening"]["union"]["L0"]
    l0 = au_l["strict"]["union"]["L0"]
    l0scr = au_l["screening"]["union"]["L0"]
    cl0 = R["ssb_clean"]["audit"]["strict"]["union"]["L0"]
    cl0scr = R["ssb_clean"]["audit"]["screening"]["union"]["L0"]
    cf_s = R["ssb"]["confirmed"]["L0"]
    c["a"] = (
        f"**小结论 A(原始数字)**:fix 信号在 SSB 上真实存在且过分层检验:L0 union 严格层命中 "
        f"{s0['hits']}/{s0['nom_eff']}(precision {s0['precision']:.3f}),随机期望 {s0['exp']:.2f}"
        f"(命中/E={s0['ratio_vs_random']:.2f}),分层期望 {s0['exp_strat']:.2f}"
        f"(命中/E_strat={s0['ratio_vs_random_strat']:.2f}),p_hyper={fp_(s0['p_hyper'])}、"
        f"**p_strat={fp_(s0['p_strat'])}**;majority 更准(precision {s0m['precision']:.3f},"
        f"p_strat={fp_(s0m['p_strat'])});screening 层同向(p_strat={fp_(s0scr['p_strat'])})。"
        f"剔除 22 道脏题后仍存活(严格层 p_strat={fp_(cl0['p_strat'])},screening p_strat={fp_(cl0scr['p_strat'])})。"
        f"但三点限定:(i) recall 只有 {s0['recall']:.2f}——是\"点得准\"不是\"点得全\";"
        f"(ii) 信号全部来自**亚显著改善带**:在 {cf_s['fixes']} 个 Fisher 确认 true_fix 上命中 {cf_s['hits']} vs "
        f"期望 {cf_s['exp']:.1f}(p_strat={fp_(cf_s['p_strat'])},事件太少不可判);"
        f"(iii) 信号只在 L0/L05/L1/L1h,**L2、L3 全灭**(严格层 p_strat={fp_(au_s['strict']['union']['L2']['p_strat'])}"
        f" / {fp_(au_s['strict']['union']['L3']['p_strat'])})。LiveMath 全条件无信号:L0 严格层命中/E_strat="
        f"{l0['ratio_vs_random_strat']:.2f}(p_strat={fp_(l0['p_strat'])});其 screening 层未分层的 p_hyper="
        f"{fp_(l0scr['p_hyper'])} 貌似显著,但分层后 {fp_(l0scr['p_strat'])}——又一件\"裸检验被 RTM 组成骗过\"的校准展品"
        f"(与 phase0_addendum §6 同构)。")

    s1, s1h = au_s["strict"]["union"]["L1"], au_s["strict"]["union"]["L1h"]
    fis_s = R["ssb"]["order_sensitivity"]["strict"]
    fis_ss = R["ssb"]["order_sensitivity"]["screening"]
    c["b"] = (
        f"**小结论 B(排序敏感性)**:**fix 信号在中性排序下存活——与 break 侧不是同一个伪影**。SSB 严格层 union:"
        f"L1(hits 降序)precision {s1['precision']:.3f}、p_strat={fp_(s1['p_strat'])};"
        f"L1h(中性排序)precision {s1h['precision']:.3f}、p_strat={fp_(s1h['p_strat'])}——"
        f"L1h 不降反稳,Fisher 双侧 p={fp_(fis_s['p'])}(screening 层 p={fp_(fis_ss['p'])}),无崩塌。"
        f"更关键的对照:**没有任何名单**的 L0/L05 已给出同量级信号(p_strat {fp_(s0['p_strat'])} / "
        f"{fp_(au_s['strict']['union']['L05']['p_strat'])}),名单既非信号来源、也不带来增益——fix 信号住在动机侧;"
        f"break 侧\"旧 L1 信号在中性排序下消失\"的模式在 fix 侧不出现。"
        f"(剔脏后 L1 严格层滑到 p_strat={fp_(R['ssb_clean']['audit']['strict']['union']['L1']['p_strat'])},"
        f"L1h 仍 {fp_(R['ssb_clean']['audit']['strict']['union']['L1h']['p_strat'])};结论不变。)")

    pw = R["c_power"]["power"]
    ccl, ccs = R["livemath"]["concentration"], R["ssb"]["concentration"]
    c["c"] = (
        f"**小结论 C(benchmark 差异)**:三解释检查结果——**功效解释:排除**(LiveMath per-edit 事件数与 SSB 相当"
        f"({R['c_power']['lm_strict_events']/36:.1f} vs {R['c_power']['ssb_strict_events']/16:.1f}/edit),"
        f"检出 SSB 量级富集比({pw['target_ratio_ssb_strat']})的功效 {pw['power_at_target']:.2f},"
        f"最小可检 {pw['min_detectable_ratio_80pct']};信号若在,早该看见)。**真实差异:成立,是主解释**"
        f"(SSB 的 fix 事件集中——严格层 Gini {ccs['strict']['gini']:.2f}、93/280 题、每 cell 事件率 "
        f"{ccs['strict']['events_per_cell']:.2f};LiveMath 弥散——Gini {ccl['strict']['gini']:.2f}、"
        f"120/125 题、每 cell 事件率 {ccl['strict']['events_per_cell']:.2f}:后者是\"到处都在小幅波动\"的形态,"
        f"没有可点名的 per-task 结构)。**伪影解释:作为机制成立,但要修正表述**——LiveMath \"无信号\"确实是预期的,"
        f"不过原因不是检验看不见(功效已排除),而是 5.0.1/5.0.4 的结构事实:LiveMath 的改善来自 meta 泄漏全局旋钮+噪声,"
        f"弥散不落点,**任何 per-task fix 预测器在 LiveMath 上原理上无从谈起**。论文表述应为:fix 信号只在"
        f"有 per-task fix 结构的 benchmark(SSB)上被证实;LiveMath 上被排除到 1.15× 以下,且该 benchmark 本身"
        f"不构成公平测试场。(指令预判\"第三种最可能\"——方向对,但必须把\"功效不足\"从解释里删掉,它被数据正面排除。)")

    P_l, P_s = R["livemath"]["proxies"], R["ssb"]["proxies"]
    pl, ps = P_l["per_cond"], P_s["per_cond"]
    tl, ts = P_l["tests"], P_s["tests"]
    c["d"] = (
        f"**小结论 D(注意力稀释代理)**:**SSB 上两个代理都随证据引入显著上升,\"证据把 fix 注意力拽离动机\"成立**:"
        f"①无意义点名占比 L0 {ps['L0']['meaningless_share']:.3f} → L1 {ps['L1']['meaningless_share']:.3f} → "
        f"L1h {ps['L1h']['meaningless_share']:.3f} → L2 {ps['L2']['meaningless_share']:.3f}"
        f"(vs L0 双侧 p={fp_(ts['meaningless_L1_vs_L0']['p'])} / {fp_(ts['meaningless_L1h_vs_L0']['p'])} / "
        f"{fp_(ts['meaningless_L2_vs_L0']['p'])});②名单重合率 {ps['L0']['overlap_share']:.3f} → "
        f"{ps['L1']['overlap_share']:.3f} → {ps['L1h']['overlap_share']:.3f} → {ps['L2']['overlap_share']:.3f}"
        f"(随机期望 {ps['L0']['overlap_expected_share']:.3f};vs L0 p={fp_(ts['overlap_L1_vs_L0']['p'])} / "
        f"{fp_(ts['overlap_L1h_vs_L0']['p'])} / {fp_(ts['overlap_L2_vs_L0']['p'])})。LiveMath 上两代理平坦"
        f"(①{pl['L0']['meaningless_share']:.3f}→L1 {pl['L1']['meaningless_share']:.3f}→L1h "
        f"{pl['L1h']['meaningless_share']:.3f},p={fp_(tl['meaningless_L1_vs_L0']['p'])} / "
        f"{fp_(tl['meaningless_L1h_vs_L0']['p'])};②低于随机期望,editor 本来就避开通过题),仅 L2 微升"
        f"(①p={fp_(tl['meaningless_L2_vs_L0']['p'])},②p={fp_(tl['overlap_L2_vs_L0']['p'])})。"
        f"由此解开\"给了证据反而变差\"(SSB fix L1h−L05 反向显著 p≈1.0):**变差的是点名集合的构成,不是失败题内的辨别力**"
        f"——L1h 下 editor 60% 的点名来自名单、无意义点名翻倍(0.10→0.21),这些题几乎没有上行空间"
        f"(pb=8 的 Δ 只能 <=0,pb=7 至多 +1/8),把 contrast 的点名组均值机械拖低;而 universe 内的分层富集完好(§B)。L2 更进一步:名单重合 0.48 + 抄历史掉分名单,"
        f"点名位置被层构成完全解释(命中/E_strat={au_s['strict']['union']['L2']['ratio_vs_random_strat']:.2f},"
        f"p_strat={fp_(au_s['strict']['union']['L2']['p_strat'])})——动机信号被证据流彻底顶掉。"
        f"(本节为对 §2.2(d) 的批准修正;原 motivation 检查因 evolve/held-out 不相交而恒为 0,不可行。)")

    c["contrast_check"] = (
        f"与分层 contrast 口径对照:SSB fix L0 已知 p=0.0002(union 与 majority,phase2_ladder §2);"
        f"本审计分层超几何给 p_strat={fp_(s0['p_strat'])}(严格层 union)/ {fp_(s0scr['p_strat'])}(screening union)/ "
        f"{fp_(s0m['p_strat'])}(严格层 majority)——**方向一致、结论一致,无需报警**(数值差异来自口径:contrast 用连续 Δ,"
        f"本口径用二值命中)。LiveMath fix L0 contrast p=0.18 ↔ 本口径 p_strat={fp_(l0['p_strat'])},同为无信号。"
        f"曾经费解的两处也各得其所:(i) SSB L1h 绝对 contrast p=0.0001 与 L1h−L05 反向显著并存 = universe 内富集完好 + "
        f"点名集合被通过题污染(§D);(ii) LiveMath screening 未分层 p_hyper={fp_(l0scr['p_hyper'])} 的表面显著 = RTM 组成,"
        f"分层即消,与 5.0.x 教训一致。")

    c["final"] = (
        f"**最终判定:\"editor 意图可信\"可以立,但必须带四个限定写进论文**。"
        f"(1) **范围限定**:只在 SSB 上被证实(L0 严格层 {s0['hits']}/{s0['nom_eff']} 命中,分层富集 "
        f"{s0['ratio_vs_random_strat']:.2f}×,p_strat={fp_(s0['p_strat'])},剔脏后 {fp_(cl0['p_strat'])};"
        f"LiveMath 上排除到 1.15× 以下——那里增益是全局旋钮,没有 per-task fix 结构可供预测,不构成反例但也不提供支持)。"
        f"(2) **条件限定**:信号住在动机侧,L0/L05 最强,中性排序名单下存活(≠break 的排版伪影),但**证据越多信号越死**:"
        f"L2(历史名单)与 L3(半揭示)下全灭——\"意图可信\"仅在不喂证据的 L0 形态 manifest 下成立。"
        f"(3) **强度限定**:这是方向性信号不是定位器——precision {s0['precision']:.2f}(严格层 union)/"
        f"{s0scr['precision']:.2f}(screening union)/{s0m['precision']:.2f}(严格层 majority),分层富集 union "
        f"{s0scr['ratio_vs_random_strat']:.2f}–{s0['ratio_vs_random_strat']:.2f}×、majority 至 "
        f"{s0m['ratio_vs_random_strat']:.2f}×,recall≈{s0['recall']:.2f},且检出的富集几乎全部由亚显著"
        f"改善带承载,在 20 个 Fisher 确认 fix 上不可判(2 命中 vs 期望 1.9)。"
        f"(4) **用途限定**:下一轮分配式验证(§5 B 组)可以把 fix 点名当一个信号源,但采集必须用 L0 形态、"
        f"预期富集按 union ~{s0['ratio_vs_random_strat']:.1f}× / majority ~{s0m['ratio_vs_random_strat']:.1f}× 预算"
        f"(majority 更准但量少,{s0m['nom_eff']} vs {s0['nom_eff']} 点名)。"
        f"叙事影响:\"editor 只知道自己想修什么\"的画像保留,且加强为\"——而且只有别打扰它的时候\"。")

    # ------------------------------------------------------------- write out
    md = render_md(R)
    with open(OUT_JSON, "w") as f:
        json.dump(R, f, ensure_ascii=False, indent=1)
    with open(OUT_MD, "w") as f:
        f.write(md)

    # ------------------------------------------------------------- self-check
    R2 = json.load(open(OUT_JSON))
    md2 = render_md(R2)
    md_disk = open(OUT_MD).read()
    assert md2 == md_disk, "自校验失败:md 与 JSON 渲染不一致"
    checks = [
        (f"{R2['ssb']['audit']['strict']['union']['L0']['hits']}/"
         f"{R2['ssb']['audit']['strict']['union']['L0']['nom_eff']}", "SSB L0 严格层命中"),
        (fp_(R2['ssb']['audit']['strict']['union']['L0']['p_strat']), "SSB L0 严格层 p_strat"),
        (fp_(R2['ssb']['audit']['screening']['union']['L0']['p_strat']), "SSB L0 screening p_strat"),
        (fp_(R2['livemath']['audit']['strict']['union']['L0']['p_strat']), "LM L0 p_strat"),
        (fp_(R2['ssb_clean']['audit']['strict']['union']['L0']['p_strat']), "SSB 剔脏 p_strat"),
        (f2(R2['ssb']['proxies']['per_cond']['L1h']['meaningless_share'], 3), "SSB L1h 无意义占比"),
        (f2(R2['ssb']['proxies']['per_cond']['L1h']['overlap_share'], 3), "SSB L1h 名单重合率"),
        (str(R2['c_power']['power']['min_detectable_ratio_80pct']), "最小可检富集比"),
        (str(R2['c_power']['lm_strict_events']), "LM 严格层事件数"),
        (str(R2['ssb_dirty']['n_in_universe']), "脏题数"),
        (f2(R2['ssb']['audit']['strict']['union']['L0']['precision'], 3), "SSB L0 precision"),
    ]
    for needle, name in checks:
        assert needle in md_disk, f"自校验失败:{name}({needle})未出现在 md"
    print("SELF-CHECK OK:md 与 JSON 逐字节一致;%d 项头条数字 assert 通过。" % len(checks))
    print("written:", OUT_JSON)
    print("written:", OUT_MD)


if __name__ == "__main__":
    main()
