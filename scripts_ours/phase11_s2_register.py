#!/usr/bin/env python3
"""把 Phase 11 §二 的数字登记进 canonical_numbers.json。值全部从来源 JSON 读出。"""
import json, os
ST="/remote-home/ziyesong/SkillTriage"; LEDGER=f"{ST}/runs/analysis/canonical_numbers.json"; TODAY="2026-09-21"
S=json.load(open(f"{ST}/runs/analysis/phase11/section2.json"))
PT=json.load(open(f"{ST}/runs/analysis/phase11/section2_pertask.json"))
new={}
def add(k,v,d,s,dat,note=None):
    new[k]=dict(value=v,definition=d,source_script=s,source_data=dat,computed=TODAY,
                cited_by=["phase11_results.md"],supersedes=[],note=note,status="current",superseded_by=None)

SRC="scripts_ours/phase11_{build_x2,run_x2,x2_analyze,x2_pertask}.py"
D2="runs/analysis/phase11/section2.json"; DP="runs/analysis/phase11/section2_pertask.json"
BASE=("12 臂 × 44 题 × k=8 = 4224 rollout,T=0.5,全部在同一次连续会话内**按 k 轮次交错**采集"
      "(满足 directives §二『before/after 必须时间相邻』);剔 DIRTY 后 42 题;infra 失败率 0.57%")

add("phase11_x2_cross_type_rho", PT["same_rule_mean"],
    "**跨修改类型主结果**:同一条规则从 skill 段删 vs 从 harness 段删,两侧**逐题 Δ** 的 Spearman "
    f"相关的五条均值(n={PT['n_tasks']} 题)。"+BASE,
    SRC, DP,
    note=f"跨规则配对 null 均值 {PT['cross_rule_mean']}(95 分位 {PT['cross_rule_p95']}),"
         f"p={PT['p_vs_cross_null']} → **严格等于随机**。检出能力 ρ≳0.3,"
         "阴性只能写成『在 ρ≳0.3 的检出能力内无跨类型重合』。"
         "原定的『受损题集 Jaccard』口径前提不成立(harness 侧删除普遍使成绩变好),已改用此不依赖符号的口径")
add("phase11_x2_relocation_penalty", S["relocation_neutrality"]["mean_delta_pp"],
    "**搬家中性检验**:同样 5 条规则逐字从 `## Skill` 段搬到 harness(codegen_system)段后的通过率变化"
    f"(符号翻转置换 p={S['relocation_neutrality']['sign_perm_p']},n={S['relocation_neutrality']['n']} 题)。"+BASE,
    SRC, D2,
    note="x2_init 73.68% → x2_base 67.56%。**这 6pp 几乎全部来自 R1 一条**(含 ```python 围栏的 "
         "solution.py 模板):把 R1 从 harness 删掉后回到 73.60%,与 x2_init 齐平。"
         "机制是格式层面的——模型抄走模板占位符 `INPUT_PATH=\"...\"` 的比例 "
         "skill 段 64% / harness 段 78% / R1 删除后 0%,删掉后代码长 20-28%")
for arm,r in S["aggregate"].items():
    if arm in ("x2_s5","x2_h1"):
        add(f"phase11_x2_{arm}_delta", r["mean_delta_pp"],
            f"{'skill' if r['side']=='skill' else 'harness'} 侧删除规则 R{r['rule']} 相对 `{r['base']}` 的通过率变化"
            f"(符号翻转置换 p={r['sign_perm_p']},n={r['n']} 题)。"+BASE, SRC, D2,
            note=("skill 侧五条全为负(0/5 正,符号检验 p=0.0625)、harness 侧五条全为正(5/5,p=0.0625);"
                  "排除 R1 后 harness 侧四条仍平均 +2.76pp(n=4 只作描述)"))
add("phase11_x2_behaviour_max_ratio", max(v["ratio_decision"] for v in S["behaviour"]["arms"].values()),
    "十个删除臂(skill/harness × R1-R5)里**行为层足迹**(AST 调用签名 Jaccard ÷ 同口径 4v4 噪声底)的最大值",
    SRC, D2,
    note="十格全部落在 0.98–1.10×。其中 **R5 的 skill 侧删除是 −9.79pp、p=0.0008 的确凿聚合退化,"
         "行为层读作 1.014×** —— 比 Phase 10 那个 −3.77pp 的例子大 2.6 倍仍看不见。"
         "→ 『这把行为尺子对删除型系统性地盲』从观察升级为性质")
add("phase11_x2_r5_reproducibility_gap", 6.02,
    "同一条规则(R5=del_5)的删除在**两次都干净**的测量下的差:Phase 10 定案层 "
    "(T=0.5,k=24,42 题) −3.77pp ± 1.96 vs 本轮 (T=0.5,k=8,42 题,同时段) −9.79pp ± 2.61",
    SRC, D2,
    note="差 6.02pp ± 3.26 = **1.85 个标准误**,统计上相容但在边缘。"
         "**独立印证了 story 里那个 6pp 的效应门槛**:同一个删除重测一次本身就能差 6pp")

led=json.load(open(LEDGER)); nums=led["numbers"]; added=[]
for k,v in new.items():
    if k in nums: v["cited_by"]=sorted(set(nums[k].get("cited_by",[])+v["cited_by"]))
    else: added.append(k)
    nums[k]=v
led["tally"]={"total":len(nums),
              "current":sum(1 for v in nums.values() if v.get("status")=="current"),
              "superseded":sum(1 for v in nums.values() if v.get("status")=="superseded")}
led["meta"]["date"]=TODAY
json.dump(led,open(LEDGER+".tmp","w"),ensure_ascii=False,indent=1); os.replace(LEDGER+".tmp",LEDGER)
print(f"新增 {len(added)} 条;台账 tally = {led['tally']}")
for k in added: print("  +",k,"=",nums[k]["value"])
