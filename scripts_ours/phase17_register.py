#!/usr/bin/env python3
"""Phase 17 数字登记:SearchQA 13 链终点(test 1400 × k=8)− init 与按 seed 配对;E1 回放;prefix caching A/B;SSB 开 caching 复测。"""
import json, os
ST = "/remote-home/ziyesong/SkillTriage"; LEDGER = f"{ST}/runs/analysis/canonical_numbers.json"; TODAY = "2026-10-14"; DOC = "phase16_results.md §3.2 / phase17_results.md"
led = json.load(open(LEDGER)); nums = led["numbers"]; new = {}
def add(key, value, definition, script, data, note=None, supersedes=None):
    new[key] = dict(value=value, definition=definition, source_script=script, source_data=data, computed=TODAY, cited_by=[DOC], supersedes=supersedes or [], note=note, status="current", superseded_by=None)
    for s in (supersedes or []):
        if s in nums: nums[s]["status"] = "superseded"; nums[s]["superseded_by"] = key
J = json.load(open(f"{ST}/runs/analysis/phase17_sq_endpoints.json")); S = "scripts_ours/phase17_sq_endpoints_analyze.py"; D = "runs/analysis/phase17_sq_endpoints.json"
for n, v in J["vs_init"].items(): add(f"phase17_sq_{n}_vs_init", v["delta_pp"], f"SearchQA 链 {n} 终点 − init(66.75)的配对 Δ(pp),test 1400 × k=8,sign-flip p={v['p']},EM={J['rates'][n]['em']}", S, D, note="init/A1/B1 关 caching 测,其余开 caching")
for lab, v in J["pairs"].items(): add("phase17_sq_pair_" + lab.replace(" ", "").replace(":", "_").replace("−", "minus").replace("原版", "orig"), v["delta_pp"], f"SearchQA 按 seed 配对 {lab}(pp),test 1400 × k=8,p={v['p']}", S, D)
E = json.load(open(f"{ST}/runs/analysis/phase17_e1_replay.json"))
for cn, v in E.items(): add(f"phase17_e1_{cn}_k8_pick_true_best", v["k8"]["p_pick_true_best"], f"E1 回放:{cn} 的 {len(v['states'])} 个态用 val k=8 重判(2000 次重抽,严格 >)选中 held-out 真最好态的概率;期望增益 vs 终点 {v['k8']['exp_gain_vs_end']}pp;k=1 口径选对率 {v['k1']['p_pick_true_best']}", "scripts_ours/phase17_e1_replay.py", "runs/analysis/phase17_e1_replay.json")
add("phase17_prefix_caching_speedup", round(652 / 239, 2), "同一 56KB 链状态 test 400 × 1 draw 墙钟:关 caching 662/642 s vs 开 239/239 s(4B vLLM 0.19.1);命中率 91.9%;超时 10/8 → 1/1", "scripts_ours/x17_prefix_ab.sh", "runs/logs/x17_prefix_ab.log")
add("phase17_ssb_timeouts_caching_Bseg44v2_k1", [42, 3], "SSB held-out k=1(280 题)Bseg44v2 终点的 task-timeout 数:关 caching 42 → 开 3;hard 0.243 → 0.246", "scripts_ours/x14_heldout.py", "runs/logs/x17_pc_ssb.log", note="B12:70 → 4;init 1 → 2。超时税 ≈ server 配置的税")
for k, v in new.items():
    if k in nums: v["cited_by"] = sorted(set(nums[k].get("cited_by", []) + v["cited_by"]))
    nums[k] = v
led["tally"] = {"total": len(nums), "current": sum(1 for v in nums.values() if v.get("status") == "current"), "superseded": sum(1 for v in nums.values() if v.get("status") == "superseded")}; led["meta"]["date"] = TODAY
json.dump(led, open(LEDGER + ".tmp", "w"), ensure_ascii=False, indent=1); os.replace(LEDGER + ".tmp", LEDGER); print(f"登记 {len(new)} 条;台账 tally = {led['tally']}")
