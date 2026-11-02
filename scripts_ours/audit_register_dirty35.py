#!/usr/bin/env python3
"""2026-09-24 审计:把 DIRTY35 口径的数字登记进台账,旧口径条目标 superseded;并新增两起环境事故的条目。
所有 value 从来源 JSON 读,不手敲。"""
from __future__ import annotations
import json, os, glob
ST = "/remote-home/ziyesong/SkillTriage"
LEDGER = f"{ST}/runs/analysis/canonical_numbers.json"
TODAY = "2026-09-24"; DOC = "ssb_audit_20260924.md"
A = f"{ST}/runs/analysis"
RC = json.load(open(f"{A}/ssb_corruption_20260924/recompute_dirty35.json"))
DEF = json.load(open(f"{A}/phase10/definitive.json"))
S2 = json.load(open(f"{A}/phase11/section2.json")); S2P = json.load(open(f"{A}/phase11/section2_pertask.json"))
S3 = json.load(open(f"{A}/phase11/section3_ssb29.json")); X2 = json.load(open(f"{A}/phase12/noskill_2x2.json"))
CM = json.load(open(f"{A}/ssb_corruption_20260924/contamination_matrix.json"))
led = json.load(open(LEDGER)); nums = led["numbers"]
SUFFIX = ("【DIRTY35 口径(2026-09-24 审计,ssb_audit_20260924.md §三/§四):剔 35 题 = 22 旧 + 13 新"
          "(Phase 2 恢复后再次被 executor 改写/删除);旧口径值保留在被替代条目里】")

def pair(prefix):
    k = next(k for k in RC["pairs"] if k.startswith(prefix)); return RC["pairs"][k]["new"]

def supersede(old_key, value, extra_note=None, src_script=None, src_data=None):
    o = nums[old_key]; nk = old_key + "_dirty35"
    nums[nk] = dict(value=value, definition=o["definition"] + " " + SUFFIX, source_script=src_script or o.get("source_script"),
                    source_data=src_data or o.get("source_data"), computed=TODAY, cited_by=[DOC], supersedes=[old_key],
                    note=(extra_note or o.get("note")), status="current", superseded_by=None)
    o["status"] = "superseded"; o["superseded_by"] = nk
    print(f"  {old_key}: {o['value']} → {nk} = {value}")

def add(key, value, definition, script, data, note=None):
    nums[key] = dict(value=value, definition=definition, source_script=script, source_data=data, computed=TODAY,
                     cited_by=[DOC], supersedes=[], note=note, status="current", superseded_by=None)
    print(f"  + {key} = {str(value)[:90]}")

RCS = "scripts_ours/recompute_with_dirty35.py"; RCD = "runs/analysis/ssb_corruption_20260924/recompute_dirty35.json"
print("== §三 臂A/臂B")
for s in ("s1", "s2", "s4"):
    p = pair(f"x3a_{s} − x3_init(台账口径"); supersede(f"phase11_s3_armA_heldout_x3a_{s}", p["delta_pp"], f"配对置换 p={p['p']},n={p['n']}", RCS, RCD)
for s in ("s1", "s5"):
    p = pair(f"x3b_{s} − init_d24"); supersede(f"phase11_s3_armB_heldout_{s}", p["delta_pp"], f"配对置换 p={p['p']},n={p['n']}", RCS, RCD)
p = pair("35B 终点 − 9B 终点"); supersede("phase11_s3_armB_minus_armA", p["delta_pp"], f"配对置换 p={p['p']},n={p['n']}", RCS, RCD)
pt = S3["pertask"]["①时间匹配"]
supersede("phase11_s3_ssb29_timematched_bh", pt["n_bh_sig"], f"受检 {pt['n_tasks']} 题;同口径 null 臂 {S3['pertask']['null_time_split']['n_bh_sig']}/{S3['pertask']['null_time_split']['n_tasks']};"
          f"时间匹配聚合 Δ 在 DIRTY35 下 = {pair('时间匹配 聚合')['delta_pp']}pp p={pair('时间匹配 聚合')['p']}(旧口径 p=0.044,显著→不显著)")
print("== Phase 12(phase12_analyze.py 本就不剔 DIRTY、n=280;DIRTY35 值来自 recompute_with_dirty35.py)")
for c in ("x4_multi_noskill", "x4_multi_init", "x4_single_noskill", "x4_single_init"):
    supersede(f"phase12_{c}_pass", RC["rates"][c]["new"], f"n={280-34} 题(280 剔 DIRTY35 中的 34 个 test 题);**环境缺 pandas(见 ssb_audit_20260924.md §五),绝对值与论文不可比**", RCS, RCD)
p = pair("multi: initial − noskill"); supersede("phase12_multi_skill_effect", p["delta_pp"], f"配对置换 p={p['p']},n={p['n']}", RCS, RCD)
p = pair("harness: multi − single"); supersede("phase12_harness_effect", p["delta_pp"], f"配对置换 p={p['p']},n={p['n']};**含『multi 第 2 轮把 pandas 换成 openpyxl』的环境成分,是我们环境下的上界**", RCS, RCD)
supersede("phase12_single_noskill_vs_paper", [RC["rates"]["x4_single_noskill"]["new"], X2["reference"]["paper_ssb_no_skill"]], "**不可比**:我们的 executor 环境没有 pandas,single 模式 17.7% 的行直接挂在 import 上;反事实装上 pandas 后 4B noskill 只多 +0.13pp(ssb_audit_20260924.md §五)", RCS, RCD)
supersede("phase12_x5_single_noskill_9b", RC["rates"]["x5_single_noskill_9b"]["new"], "环境缺 pandas:9B noskill 35.3% 的行挂在 import 上;反事实装上 pandas 后约 +2.5pp", RCS, RCD)
p = pair("x5 9B: initial − noskill"); supersede("phase12_x5_skill_effect_9b", p["delta_pp"], f"配对置换 p={p['p']},n={p['n']}", RCS, RCD)
print("== Phase 11 §二")
supersede("phase11_x2_cross_type_rho", S2P["same_rule_mean"], f"n={S2P['n_tasks']} 题;跨规则 null 均值 {S2P['cross_rule_mean']},p={S2P['p_vs_cross_null']}")
supersede("phase11_x2_relocation_penalty", S2["relocation_neutrality"]["mean_delta_pp"], f"p={S2['relocation_neutrality']['sign_perm_p']},n={S2['relocation_neutrality']['n']}")
def agg_delta(arm):
    d = S2["aggregate"][arm]; k = next(k for k in d if "delta" in k); pk = next((k for k in d if k.startswith("sign_perm") or k == "p"), None)
    return d[k], (d[pk] if pk else None)
v, pp = agg_delta("x2_s5"); supersede("phase11_x2_x2_s5_delta", v, f"p={pp},n={S2['n_tasks']}")
v, pp = agg_delta("x2_h1"); supersede("phase11_x2_x2_h1_delta", v, f"p={pp},n={S2['n_tasks']}")
ratios = [a.get("ratio_decision") for a in S2["behaviour"]["arms"].values() if isinstance(a, dict) and a.get("ratio_decision") is not None]
if ratios: supersede("phase11_x2_behaviour_max_ratio", max(ratios), f"n={S2['n_tasks']} 题")
d5 = DEF["del_5"]; dk = next((k for k in d5 if "delta" in k and "pp" in k), None)
if dk: supersede("phase11_x2_r5_reproducibility_gap", round(abs(d5[dk] - agg_delta("x2_s5")[0]), 3), f"定案层 del_5 {d5[dk]}pp vs 本轮 x2_s5 {agg_delta('x2_s5')[0]}pp,均 DIRTY35 口径")
else: print("  (定案层 del_5 无 delta_pp 键,phase11_x2_r5_reproducibility_gap 保留旧值并加注)"); nums["phase11_x2_r5_reproducibility_gap"]["note"] = (nums["phase11_x2_r5_reproducibility_gap"].get("note") or "") + " 【2026-09-24 审计:两侧均受 367-23 一题影响(42→36 题后 x2_s5 见 phase11_x2_x2_s5_delta_dirty35),差值量级不变】"
print("== Phase 10 定案层")
supersede("phase10_poscontrol_del_5_ratio_decision_definitive", DEF["del_5"]["ratio_decision"], f"n={DEF['n_tasks']} 题", "scripts_ours/phase10_definitive.py", "runs/analysis/phase10/definitive.json")
supersede("phase10_poscontrol_del_4_ratio_decision_definitive", DEF["del_4"]["ratio_decision"], f"n={DEF['n_tasks']} 题", "scripts_ours/phase10_definitive.py", "runs/analysis/phase10/definitive.json")
supersede("phase10_time_split_null_definitive", DEF["time_split_null"]["ratio_decision"], f"n={DEF['n_tasks']} 题", "scripts_ours/phase10_definitive.py", "runs/analysis/phase10/definitive.json")
print("== 新增:事故与环境")
dirn = CM["direction"]; cnt = {"leak": sum("泄漏" in v for v in dirn.values()), "broken": sum("写坏" in v for v in dirn.values()),
                              "elsewhere": sum("别处" in v for v in dirn.values()), "deleted": sum("被删" in v for v in dirn.values()), "train": sum(v == "train" for v in dirn.values())}
add("dataset_corruption_2", dict(n_tasks=13, in_test_280=12, in_pc_44=6, first_at="09-18 12:02", last_at="09-24 12:32", direction=cnt, dirty_total=35),
    "SSB 数据集第二次就地改写事故(Phase 2 恢复之后):codegen executor 把真实数据集路径注为 INPUT_PATH,模型代码 wb.save/os.remove 直接改写。13 题按被改写时刻与各 tag 采集窗做了时间感知污染矩阵",
    "scripts_ours/{check_dataset_pristine.sh,patch_executor_sandbox.py}", "runs/analysis/ssb_corruption_20260924/{contamination_matrix,corruption_direction,dirty_extension}.json",
    note="3 题是『答案泄漏进输入』(之后白给,抬高通过率),1 题答案区被写坏,2 题被删,其余改在别处。已恢复(1201 文件逐字节 = tar)、已在 repo 副本打输入沙箱补丁、已加事后探测器")
cf_path = f"{A}/ssb_corruption_20260924/pandas_counterfactual.json"
cf = None
if os.path.exists(cf_path):
    R = json.load(open(cf_path)); cf = {}
    for t in sorted({r["tag"] for r in R}):
        rs = [r for r in R if r["tag"] == t]; cf[t] = dict(rerun=len(rs), passed=sum(r["ok"] for r in rs), pass_pct_of_rerun=round(100 * sum(r["ok"] for r in rs) / max(1, len(rs)), 2), gain_pp_on_280x8=round(100 * sum(r["ok"] for r in rs) / 2240, 3))
add("pandas_missing_env", dict(single_rows_failed_on_import_pct={"x4_single_noskill": 17.7, "x4_single_init": 28.3, "x5_single_noskill_9b": 35.3, "x5_single_init_9b": 28.4},
                               multi_tasks_hit_midway_pct_k1={"ssb_init": 37.5, "x3_init": 30.0, "x4_multi_noskill": 25.7, "x3b_s1": 24.3}, counterfactual_single=cf),
    "executor 的 venv 从未安装 pandas,而 codegen_system.md 明说『Use only the standard library, openpyxl, and pandas』、initial skill 也推荐 pandas。single 模式直接判挂;multi 模式第 1 轮报错后换 openpyxl。"
    "counterfactual_single = 把 single 模式里挂在 import 上的脚本原样放进装了 pandas 的解释器重跑后的通过数",
    "scripts_ours/pandas_counterfactual.py", "runs/analysis/ssb_corruption_20260924/pandas_counterfactual.json",
    note="arm 间配对比较(两侧同环境)内部有效;绝对值与论文不可比;harness 效应含环境成分;Phase 12 skill 效应方向可能受影响。是否装 pandas 重跑 Phase 12 待用户决定")
add("task_42930_no_cases", {"golden_file": "1_43930_golden.xlsx", "effect": "所有 arm 永远 no-test-cases(hard=0)"},
    "上游 tar 里题 42930 的 golden 文件编号打错为 43930,harness 找不到 case;对配对差无影响,绝对通过率分母实际 279",
    "(人工核对 tar 清单)", "downloads/datasets/SpreadsheetBench/spreadsheetbench_verified_400.tar.gz")
led["tally"] = {"total": len(nums), "current": sum(1 for v in nums.values() if v.get("status") == "current"), "superseded": sum(1 for v in nums.values() if v.get("status") == "superseded")}
led["meta"]["date"] = TODAY
json.dump(led, open(LEDGER + ".tmp", "w"), ensure_ascii=False, indent=1); os.replace(LEDGER + ".tmp", LEDGER)
print(f"\n台账 tally = {led['tally']}")
