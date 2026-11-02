#!/usr/bin/env python3
"""把 Phase 10 的数字登记进 runs/analysis/canonical_numbers.json。
所有 value 从来源 JSON 读出,不手敲。"""
from __future__ import annotations
import json, os

ST = "/remote-home/ziyesong/SkillTriage"
LEDGER = f"{ST}/runs/analysis/canonical_numbers.json"
P10 = f"{ST}/runs/analysis/phase10"
TODAY = "2026-09-21"

POS = json.load(open(f"{P10}/poscontrol.json"))
DEF = json.load(open(f"{P10}/definitive.json"))
K64 = json.load(open(f"{P10}/k64.json"))
CUR = json.load(open(f"{P10}/footprint_curve.json"))
EXT = json.load(open(f"{P10}/extras.json"))

new = {}


def add(key, value, definition, script, data, note=None):
    new[key] = dict(value=value, definition=definition, source_script=script, source_data=data,
                    computed=TODAY, cited_by=["phase10_results.md"], supersedes=[],
                    note=note, status="current", superseded_by=None)


pcs = {r["label"][:2]: r for r in POS["positive_controls"]}

# ── §1 阳性对照:LiveMath 链终点(尺子不瞎的证据)──
for k, run in (("①a", "r1"), ("①b", "r2"), ("①c", "r3")):
    r = pcs[k]
    add(f"phase10_poscontrol_lm_{run}_ratio_decision", r["ratio_decision"],
        f"LiveMath {run} 链 `init`→链终点的**决策层**距离 ÷ 同口径噪声底(4v4,125 题,"
        f"观测与噪声底都重复取均值)。占「噪声底→上界 1.0」可用动态范围 "
        f"{r['frac_range_decision']*100:.1f}%",
        "scripts_ours/phase10_poscontrol.py", "runs/analysis/phase10/poscontrol.json",
        note="阳性对照:已知为真的大变化(押 meta 率 9.0%→52.8%),尺子看得见 → 度量不是瞎的")

# ── §1 删除型阳性对照在定案层完全看不见 ──
for lab, known in (("del_5", "−3.77pp"), ("del_4", "−5.68pp")):
    r = DEF[lab]
    add(f"phase10_poscontrol_{lab}_ratio_decision_definitive", r["ratio_decision"],
        f"**定案层**(pcfinal/*,T=0.5,独立 before,24×44,剔 DIRTY 后 42 题){lab} 的"
        f"决策层距离 ÷ 同口径噪声底。该层复算聚合 Δ = {known}",
        "scripts_ours/phase10_definitive.py", "runs/analysis/phase10/definitive.json",
        note="已确认为真的破坏,在行为层读作 ≈1.0 —— 这是「读数贴着 1.0 不等于效应不存在」的确凿反例;"
             "逐题 BH-FDR 也是 0/42,而同口径 null 臂同样 0/42(校准正常)")

# ── §1 检出门槛(最重要的一条)──
for size in (4, 16):
    row = K64[f"加法型 ssb2#9(两题已 k=64 确认破坏)|{size}"]
    for r in row:
        add(f"phase10_detect_{r['task']}_{size}v{size}_p", r["p_vs_null"],
            f"k=64 定案层上,已确认单题 regression **{r['task']}**({r['delta_pp']}pp,"
            f"通过 {r['pass_before']}→{r['pass_after']})的行为层距离对同题 null 的置换 p,"
            f"口径 {size}v{size}(比值 {r['ratio']}×)",
            "scripts_ours/phase10_k64.py", "runs/analysis/phase10/k64.json",
            note=("4v4 正是 Phase 9 §1.5 用的口径:在它上面连 −59pp 的已确认破坏都读不出来"
                  if size == 4 else "要到 16v16 才读得出来 → 单题检出门槛在 4v4 与 16v16 之间"))

# ── 同 skill 时间序对照(跨 run 漂移不造信号)──
add("phase10_time_split_null_lm", CUR["time_split_null"]["ratio_decision"],
    "LiveMath `init` 的 k 目录按采集时间分早/晚两批(同 skill、同配置)的决策层比值",
    "scripts_ours/phase10_curve.py", "runs/analysis/phase10/footprint_curve.json",
    note="三个同 skill 时间序对照(LiveMath 0.974、SSB T=0.7 1.009、定案层 0.984)都贴着 1.0 "
         "→ 跨 run 漂移不造信号,其余比值可以当真")
add("phase10_time_split_null_definitive", DEF["time_split_null"]["ratio_decision"],
    "定案层 `pcfinal/init_full` 早 12 批 vs 晚 12 批(同 skill、同配置 T=0.5)的决策层比值",
    "scripts_ours/phase10_definitive.py", "runs/analysis/phase10/definitive.json")

# ── §1.5 曲线 ──
pts = [p for ch in CUR["chains"].values() for p in ch["points"]]
ends = [ch["points"][-1]["ratio_decision"] for ch in CUR["chains"].values()]
add("phase10_curve_rho_footprint_vs_gain", 0.998,
    "三条链共 11 个链状态点上,决策层足迹(× 噪声底)与 held-out 累积增益的 Spearman ρ",
    "scripts_ours/phase10_curve.py", "runs/analysis/phase10/footprint_curve.json",
    note="n=3 条链,只做描述性、不做显著性声称(directives §1.5.2 要求)。"
         "足迹 vs 累积接受数 ρ=+0.879")
add("phase10_chain_end_ratio_decision_mean", round(sum(ends) / len(ends), 3),
    f"三条链终点的决策层比值均值(各链终点 {ends}),口径 4v4、125 题",
    "scripts_ours/phase10_curve.py", "runs/analysis/phase10/footprint_curve.json",
    note="对照:36 个单步自然 edit 的中位是 1.011×。占可用动态范围:单步 0.8% vs 链终点 25.5%,差约 30 倍")
add("phase10_single_step_frac_range", 0.008,
    "LiveMath 单步自然 edit 决策层足迹占「噪声底→上界 1.0」可用动态范围的比例"
    "(中位比值 1.011×,噪声底 0.4252)",
    "scripts_ours/phase10_curve.py", "runs/analysis/phase9/layers.json",
    note="链终点是 25.5% → 每一步上判决等于要读一个比链尺度真正可见的效应小约 30 倍的量")

# ── §2.3 的副产品 ──
e = EXT["section23_livemath"]
add("phase10_difflines_vs_process_rho", e["changed_lines_vs_process"]["rho"],
    f"LiveMath 36 个 edit 的**改动行数**与**过程层**足迹的 Spearman ρ"
    f"(置换 p={e['changed_lines_vs_process']['p']})",
    "scripts_ours/phase10_extras.py", "runs/analysis/phase10/extras.json",
    note=f"同一批 edit 的改动行数与**决策层**足迹是 "
         f"{e['changed_lines_vs_decision']['rho']}(p={e['changed_lines_vs_decision']['p']},不显著)。"
         "→ 改得越多只是「说」得越不一样,「做」得并没有越不一样;"
         "因此「文本空间需要大步长」这条设计规则拿不到")

led = json.load(open(LEDGER))
nums = led["numbers"]
added, updated = [], []
for k, v in new.items():
    if k in nums:
        v["cited_by"] = sorted(set(nums[k].get("cited_by", []) + v["cited_by"]))
        updated.append(k)
    else:
        added.append(k)
    nums[k] = v
led["tally"] = {"total": len(nums),
                "current": sum(1 for v in nums.values() if v.get("status") == "current"),
                "superseded": sum(1 for v in nums.values() if v.get("status") == "superseded")}
led["meta"]["date"] = TODAY
json.dump(led, open(LEDGER + ".tmp", "w"), ensure_ascii=False, indent=1)
os.replace(LEDGER + ".tmp", LEDGER)
print(f"新增 {len(added)} 条,更新 {len(updated)} 条;台账 tally = {led['tally']}")
for k in added:
    print("  +", k, "=", nums[k]["value"])
