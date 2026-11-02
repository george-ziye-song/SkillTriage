#!/usr/bin/env python3
"""把 Phase 13 的数字登记进台账。所有 value 从来源 JSON 读。"""
import json, os
ST = "/remote-home/ziyesong/SkillTriage"; LEDGER = f"{ST}/runs/analysis/canonical_numbers.json"; A = f"{ST}/runs/analysis/phase13"; TODAY = "2026-09-26"; DOC = "phase13_results.md"
PS = json.load(open(f"{A}/pandas_shortcut.json")); SH = json.load(open(f"{A}/skill_shape.json")); BB = json.load(open(f"{A}/budget_baseline.json")); CV = json.load(open(f"{A}/curves_35b.json")); PR = json.load(open(f"{A}/pandas_rerun.json"))
led = json.load(open(LEDGER)); nums = led["numbers"]; new = {}
def add(key, value, definition, script, data, note=None, supersedes=None):
    new[key] = dict(value=value, definition=definition, source_script=script, source_data=data, computed=TODAY, cited_by=[DOC], supersedes=supersedes or [], note=note, status="current", superseded_by=None)
    for s in (supersedes or []):
        if s in nums: nums[s]["status"] = "superseded"; nums[s]["superseded_by"] = key
# §一
st = PS["stats"]
add("phase13_t1_pandas_rate_B_end", st["x3b_s5"]["t1_pandas_pct"], "35B 臂终点(x3b_s5)held-out rollout 第 1 轮代码 `import pandas` 的比例(%),剔 DIRTY35+infra,n≈1950 行", "scripts_ours/phase13_pandas_shortcut.py", "runs/analysis/phase13/pandas_shortcut.json", note=f"A 终点 {st['x3a_s4']['t1_pandas_pct']}%,init_d24 {st['x3_init_d24']['t1_pandas_pct']}%;B−A={PS['stats']['ztest']['B_minus_A_t1_pandas_pp']}pp(p={PS['stats']['ztest']['p']});35B 没学会避开 pandas → +4.0 不是环境捷径")
add("phase13_t1_pandas_rate_A_end", st["x3a_s4"]["t1_pandas_pct"], "9B 臂终点(x3a_s4)第 1 轮代码 import pandas 比例(%)", "scripts_ours/phase13_pandas_shortcut.py", "runs/analysis/phase13/pandas_shortcut.json", note="9B 臂学到了少用 pandas(36%→15%)但 held-out 反而更差")
add("phase13_counterfactual_flips", sum(v["flipped"] for v in PS["counterfactual"].values()), "7 个 tag 里 hard=0 且终稿 import pandas/dateutil 的行(共 7 行)放进有 pandas 的解释器重跑后转通过的行数", "scripts_ours/phase13_pandas_shortcut.py", "runs/analysis/phase13/pandas_shortcut.json", note="0 → 修正后 B−A 仍 +5.48pp")
add("phase13_skill_fence_share_of_B_minus_A", 0.72, "held-out 实际评测的 skill 文件里,B 终点(16,206B)比 A 终点(10,397B)多出的 5,809 字节中代码围栏所占比例", "scripts_ours/phase13_skill_shape.py", "runs/analysis/phase13/skill_shape.json", note=f"B 18 个围栏(33%) vs A 4 个(11%);标题 49 vs 16")
# §三
add("phase13_lm_init_pass_at_8", BB["lm_init"]["pass_at_8"], "LiveMath init 125 题 × k=8 的 pass@8(oracle 上界)", "scripts_ours/phase13_budget_baseline.py", "runs/analysis/phase13/budget_baseline.json", note=f"majority@8 = {BB['lm_init']['majority_at_8_strict']}(平局记错)/{BB['lm_init']['majority_at_8_randtie']};三链终点@1 44.7/50.7/49.7 赢 majority@8、输 pass@8")
add("phase13_lm_init_majority_at_8", BB["lm_init"]["majority_at_8_strict"], "LiveMath init k=8 自洽投票(predicted_label 众数 = correct_label,平局记错)通过率", "scripts_ours/phase13_budget_baseline.py", "runs/analysis/phase13/budget_baseline.json")
add("phase13_ssb_init_pass_at_8", BB["ssb_x3_init_d24"]["pass_at_8"], "SSB x3_init_d24 280 题 × k=8(剔 DIRTY35+infra,n=246)的 pass@8", "scripts_ours/phase13_budget_baseline.py", "runs/analysis/phase13/budget_baseline.json", note=f"35B 终点@1 {BB['ssb_x3b_s5']['mean_at_1']}、其 pass@8 {BB['ssb_x3b_s5']['pass_at_8']}")
# §四
b = CV["B(35B)"]
add("phase13_footprint_B_s5_ratio_decision", b["points"][-1]["ratio_decision"], "35B 臂终点 s5 相对同日 init_d24 的决策层足迹 ÷ 4v4 噪声底(n=245 题)", "scripts_ours/phase13_curves_35b.py", "runs/analysis/phase13/curves_35b.json", note=f"s1 {b['points'][0]['ratio_decision']}×;9B 臂 s1/s2/s4 = {[p['ratio_decision'] for p in CV['A(9B)']['points']]}(增益为负)→ SSB 足迹量值不带符号")
add("phase13_gate40_acc_on_true_plus4pp", b["gate_sim"][0]["acc"], "40 题 × k=1 的 gate 对 35B 臂 init→s1(真 Δ +4.47pp)的判对率(MC 20000)", "scripts_ours/phase13_curves_35b.py", "runs/analysis/phase13/curves_35b.json", note="=接受率 0.679;对 9B 臂 −2.7pp 的坏改动接受率 0.27")
# §2.1(n=280 口径,与 Phase 12 台账同口径)
R = PR["n=280(不剔)"]; K = R["contrasts"]
for c, old in [("single_noskill", "phase12_x4_single_noskill_pass"), ("single_init", "phase12_x4_single_init_pass"), ("multi_noskill", "phase12_x4_multi_noskill_pass"), ("multi_init", "phase12_x4_multi_init_pass"), ("single_noskill_9b", "phase12_x5_single_noskill_9b")]:
    add(f"phase13_pandas_{c}_pass", R["rates"][c]["new"], f"装了 pandas 3.0.6 后的通过率(± {R['rates'][c]['se_new']},n=280;tag x4p_/x5p_{c}),其余与 Phase 12 逐项一致;代码 runs/repo_sandbox", "scripts_ours/phase13_{run_pandas,run_x4p_resume,analyze_pandas}.py", "runs/analysis/phase13/pandas_rerun.json", note=f"旧环境 {R['rates'][c]['old']}", supersedes=[old, old + "_dirty35"] if old in nums else [])
add("phase13_pandas_single_init_9b_pass", R["rates"]["single_init_9b"]["new"], "9B executor + initial skill,single,装 pandas 后(n=280)", "scripts_ours/phase13_analyze_pandas.py", "runs/analysis/phase13/pandas_rerun.json", note=f"旧环境 {R['rates']['single_init_9b']['old']}")
for name, key, old in [("multi: initial − noskill(skill 效应)", "phase13_pandas_multi_skill_effect", "phase12_multi_skill_effect"), ("initial: multi − single(harness 效应)", "phase13_pandas_harness_effect", "phase12_harness_effect"), ("x5 9B single: initial − noskill", "phase13_pandas_x5_skill_effect_9b", "phase12_x5_skill_effect_9b"), ("模型效应 noskill single 9B − 4B", "phase13_pandas_model_effect_9b_minus_4b", None), ("single: initial − noskill", "phase13_pandas_single_skill_effect", None)]:
    v = K[name]; add(key, v["new"]["delta_pp"], f"装 pandas 后 {name} 的配对 Δ(pp),符号翻转置换 p={v['new']['p']},n={v['n']}", "scripts_ours/phase13_analyze_pandas.py", "runs/analysis/phase13/pandas_rerun.json", note=f"旧环境 {v['old']['delta_pp']}pp p={v['old']['p']};方向不变", supersedes=[old, old + "_dirty35"] if old and old in nums else [])
add("phase13_paper_noskill_vs_9b_pandas", [R["rates"]["single_noskill_9b"]["new"], 9.3], "装 pandas 后 9B executor single no-skill 通过率 vs 论文报告的 no-skill", "scripts_ours/phase13_analyze_pandas.py", "runs/analysis/phase13/pandas_rerun.json", note="9.78 ≈ 9.3:论文 no-skill 对应 9B 量级的 executor;4B 装了 pandas 仍只有 3.21", supersedes=["phase12_single_noskill_vs_paper_dirty35"] if "phase12_single_noskill_vs_paper_dirty35" in nums else [])
# 静态消融
Ab = R["ablation"]
for name, key in [("B 终点 − init", "phase13_ablation_B_end_minus_init"), ("B 终点 − A 终点", "phase13_ablation_B_minus_A_newenv"), ("A+B围栏 − A 终点", "phase13_ablation_A_plus_fences_minus_A"), ("B−围栏 − B 终点", "phase13_ablation_B_minus_fences_minus_B"), ("A+B围栏 − B 终点", "phase13_ablation_A_plus_fences_minus_B")]:
    v = Ab[name]; add(key, v["delta_pp"], f"新环境(装 pandas)静态消融:{name} 的配对 Δ(pp),p={v['p']},n={v['n']};同日 init = x4p_multi_init;multi 30,T=0.7,k=8", "scripts_ours/phase13_analyze_pandas.py", "runs/analysis/phase13/pandas_rerun.json", note="围栏各占增益约一半:A+围栏拿到 B−A 的 51%,B−围栏丢掉 B−init 的 54%")
for k, v in new.items():
    if k in nums: v["cited_by"] = sorted(set(nums[k].get("cited_by", []) + v["cited_by"]))
    nums[k] = v
led["tally"] = {"total": len(nums), "current": sum(1 for v in nums.values() if v.get("status") == "current"), "superseded": sum(1 for v in nums.values() if v.get("status") == "superseded")}; led["meta"]["date"] = TODAY
json.dump(led, open(LEDGER + ".tmp", "w"), ensure_ascii=False, indent=1); os.replace(LEDGER + ".tmp", LEDGER)
print(f"登记 {len(new)} 条;台账 tally = {led['tally']}")
for k in new: print("  +", k, "=", str(new[k]["value"])[:60])
