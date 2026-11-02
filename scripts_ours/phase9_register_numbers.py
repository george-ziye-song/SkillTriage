#!/usr/bin/env python3
"""把 Phase 9 的数字登记进 runs/analysis/canonical_numbers.json。

台账规则(meta.rule):新增数字必须同时填 口径定义 / 来源脚本 / 来源数据文件 /
计算日期 / 状态。所有 value 都从来源 JSON 里**读出来**而不是手敲,免得台账和
数据漂移。已存在的键会原地更新 value 并保留其 cited_by。
"""
from __future__ import annotations
import json, os, sys

ST = "/remote-home/ziyesong/SkillTriage"
LEDGER = f"{ST}/runs/analysis/canonical_numbers.json"
TODAY = "2026-09-21"

L = json.load(open(f"{ST}/runs/analysis/phase9/layers.json"))
D = json.load(open(f"{ST}/runs/analysis/phase9/direction_accuracy.json"))
V9 = json.load(open(f"{ST}/runs/analysis/phase8/lstate_score_v2.json"))
V35L = json.load(open(f"{ST}/runs/analysis/phase9/lstate_v2_35b_merged.json"))["lm"]
V35S = json.load(open(f"{ST}/runs/analysis/phase9/lstate_v2_35b_ssb.json"))

CELLS = ("same_batch_primary", "split_half_primary", "same_batch_weighted", "split_half_weighted")
SRC9 = "runs/analysis/phase8/lstate_score_v2.json"
SRC35L = "runs/analysis/phase9/lstate_v2_35b_merged.json"
SRC35S = "runs/analysis/phase9/lstate_v2_35b_ssb.json"
SCR = "scripts_ours/phase8_lstate_score_mp.py + phase9_shard_scan.py + phase9_merge_shards.py"

new = {}


def add(key, value, definition, script, data, note=None, cited=None):
    new[key] = dict(value=value, definition=definition, source_script=script, source_data=data,
                    computed=TODAY, cited_by=cited or ["phase9_results.md"], supersedes=[],
                    note=note, status="current", superseded_by=None)


# ---- §一 分层度量:噪声底比值(本轮最有价值的描述性结果)----
for bench, tag, name in (("livemath", "lm", "LiveMath"), ("ssb", "ssb", "SSB")):
    for layer, ldesc in (("decision", "决策层"), ("process", "过程层")):
        add(f"phase9_layer_ratio_{tag}_{layer}",
            L[bench][f"median_ratio_{layer}"],
            f"{name} {ldesc}:parent→cand 的观测分布距离 / 同 skill k=8 拆 4v4 噪声底,"
            f"逐 edit 比值的中位数(n={L[bench]['n']})。距离定义 = {L['metrics_frozen'][f'{tag}_{layer}']},"
            f"开跑前写死不许事后换;噪声底 = {L[bench]['noise_floor'][layer]:.5f}(12 次重复取均值)",
            "scripts_ours/phase9_layers.py", "runs/analysis/phase9/layers.json",
            note="比值≈1 意味着一次 skill 改动的行为影响与同一份 skill 自己重跑一遍同量级")

add("phase9_layer_rho_process_lm_within_parent", L["livemath"]["rho_process_within_parent"]["rho"],
    f"LiveMath 过程层(无符号 JS 距离)与 held-out 真 meanΔ 的 Spearman ρ,**parent 组内口径**"
    f"(n={L['livemath']['rho_process_within_parent']['n']},置换 p="
    f"{L['livemath']['rho_process_within_parent']['p']})",
    "scripts_ours/phase9_layers.py", "runs/analysis/phase9/layers.json",
    note=f"裸口径 ρ={L['livemath']['rho_process']['rho']} p={L['livemath']['rho_process']['p']} 看似强,"
         f"组内塌到不显著——又一次同家族伪影;引用必须用组内这个")

# ---- §三 方向正确率:裸准确率 vs 边际白送 ----
for k, lab in (("9B_lm", "9B/LiveMath"), ("9B_ssb", "9B/SSB"),
               ("35B_lm", "35B/LiveMath"), ("35B_ssb", "35B/SSB")):
    d = D[k]
    add(f"phase9_direction_excess_{k.lower()}", round(d["excess"], 4),
        f"{lab} 断言方向正确率的**边际扣除后超额** = 裸准确率 {d['acc']:.4f} − 边际白送 "
        f"{d['chance_from_marginals']:.4f};分母 n={d['n']} 条有效断言(Δ行为率恰为 0 的 "
        f"{d['excluded_zero']} 条已排除,排除率 {d['exclusion_rate']}%);"
        f"独立性用 Fisher 精确检验双侧 p={d['fisher_p']}",
        "scripts_ours/phase9_direction_mp.py", "runs/analysis/phase9/direction_accuracy.json",
        note=f"裸准确率对 50% 的二项 p={d['binom_p_vs_50']:.3g} 极显著但**不能引用**:模型说 up 占 "
             f"{d['said_up']:.3f}、实测 Δ>0 占 {d['actual_up']:.3f},光靠边际就白送 "
             f"{d['chance_from_marginals']:.3f}。四格超额全不显著")

# ---- §四 Phase 8 重试(只改修法 1)----
add("phase9_lstate_v2_lm_9b_within_parent_best", V9["lm"]["split_half_weighted_within_parent"]["rho"],
    "§四(只改修法 1)9B/LiveMath **parent 组内**四格里最强的一格 = split_half·加权,"
    f"n={V9['lm']['split_half_weighted_within_parent']['n_used']},组内置换 "
    f"p={V9['lm']['split_half_weighted_within_parent']['p_perm']};预注册门槛 0.407",
    SCR, SRC9,
    note="本项目第一个挺住 parent 组内检验的正面信号(同场地 gate 分数判据组内才 +0.288),**但 35B 不复现**;"
         "四格不是四次独立检验,实质是一个 n=32 的结果,按纪律记为未复现的异常、不进主张")
add("phase9_lstate_v2_lm_35b_within_parent_max", max(V35L[f"{c}_within_parent"]["rho"] for c in CELLS),
    "§四 35B/LiveMath **parent 组内**四格的最大值(同 edit 同题同协议,与 9B 直接可比),n=32",
    SCR, SRC35L,
    note="9B 同口径四格是 +0.409~+0.518 全过线,35B 是 +0.007~+0.144 全不过线(p=0.43~0.97)——不复现")
add("phase9_lstate_v2_ssb_9b_max", max(V9["ssb"][c]["rho"] for c in CELLS),
    "§四 9B/SSB 四格最大值(n=16;SSB 只有 1 个 parent 故无组内口径);预注册门槛 0.497",
    SCR, SRC9, note="八个 SSB 格子(两模型)全部不过线,35B 还有两格为负")
add("phase9_lstate_v2_ssb_35b_max", max(V35S[c]["rho"] for c in CELLS),
    "§四 35B/SSB 四格最大值(n=16);预注册门槛 0.497", SCR, SRC35S,
    note="原 mp 跑在 lm 段被 OOM killed、ssb 结果只进了日志;用 phase9_ssb35b_redo.py 同代码路径补算落盘,"
         f"与日志逐位一致(matches_log={V35S['matches_log']})")

# ---- §四 新引入的排除:正则回溯超时 ----
n_to_ev = V35L["n_timed_out_regexes"]
n_scan = 2 * (V35L["n_edits"] + 312)
add("phase9_regex_timeout_event_rate", round(n_to_ev / n_scan, 4),
    f"§四 35B/LiveMath 分片扫描里因灾难性回溯被 90 秒 SIGALRM 丢弃的**扫描事件**占比 = "
    f"{n_to_ev} / {n_scan} 次扫描(扫描数 = 2 方案 × (36 主断言槽 + 312 条有效断言))",
    "scripts_ours/phase9_shard_scan.py", "runs/analysis/phase9/shards/*.json",
    note="对应 8 条**不同**断言(2 条在两个方案里各超时一次)= 312 条有效断言的 2.6%;"
         "10 次超时全落在加权槽,36 个 edit 的主断言槽一条未丢(四格 n 仍为 36)。"
         "**该保护只存在于 35B/LiveMath 这条分片路径**,其余三臂走原 mp 脚本、根本没有超时机制,"
         "不能表述成它们'丢弃 0 条'")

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
for k in added: print("  +", k, "=", nums[k]["value"])
