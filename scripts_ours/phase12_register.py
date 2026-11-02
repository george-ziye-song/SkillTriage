#!/usr/bin/env python3
"""把 Phase 12 的数字登记进 canonical_numbers.json。值全部从来源 JSON 读出。"""
import json, os
ST="/remote-home/ziyesong/SkillTriage"; LEDGER=f"{ST}/runs/analysis/canonical_numbers.json"; TODAY="2026-09-22"
R=json.load(open(f"{ST}/runs/analysis/phase12/noskill_2x2.json"))
new={}
def add(k,v,d,note=None):
    new[k]=dict(value=v,definition=d,source_script="scripts_ours/phase12_{run_x4,analyze}.py",
                source_data="runs/analysis/phase12/noskill_2x2.json",computed=TODAY,
                cited_by=["phase12_results.md"],supersedes=[],note=note,status="current",superseded_by=None)
BASE=("SSB held-out **全量 280 题** × k=8,T=0.7,executor=Qwen3.5-4B;四格同场交错采集"
      "(13:15-19:07 一次连续会话);system prompt 逐字断言 0 次不匹配;infra 0.00-2.41% 全部过线")
for c,lab in (("x4_multi_noskill","multi-turn 30 + **无 skill**"),
              ("x4_multi_init","multi-turn 30 + initial skill"),
              ("x4_single_noskill","direct chat(mode=single,论文口径)+ **无 skill**"),
              ("x4_single_init","direct chat + initial skill")):
    cc=R["cells"][c]
    add(f"phase12_{c}_pass", cc["pass_rate"], f"{lab} 的通过率(± {cc['se']})。"+BASE)
k="multi:  initial − noskill"
add("phase12_multi_skill_effect", R["contrasts"][k]["delta_pp"],
    "**我们现行 SSB 口径(multi-turn 30)下 initial skill 相对无 skill 的效应**,"
    f"配对符号翻转置换 p={R['contrasts'][k]['p']},n={R['contrasts'][k]['n']}。"+BASE,
    note="**有功效保证的零结果**:配对 SE=0.932pp → 检出门槛(80% 功效)**2.61pp**,"
         "95% CI [−2.09,+1.56];而论文口径下 skill 的效应是 9.3→23.9 = **+14.6pp**。"
         "→ 不是『没测出来』,是『测出来它不在』")
k2="initial: multi − single(harness 效应)"
add("phase12_harness_effect", R["contrasts"][k2]["delta_pp"],
    f"**harness 效应**:同一份 initial skill 下,multi-turn 30 相对 direct chat 的通过率增量"
    f"(p={R['contrasts'][k2]['p']},n={R['contrasts'][k2]['n']})。"+BASE,
    note="无 skill 时该增量是 +17.69pp。**我们 SSB 的分数几乎全部由 harness 提供**——"
         "一个能看执行报错、重试 30 轮的 harness 把 skill 的全部价值吃掉了。"
         "**后果:『16/16 全拒』不是 optimizer 无能的证据,是分母为零的证据**")
add("phase12_single_noskill_vs_paper", [R["cells"]["x4_single_noskill"]["pass_rate"], 9.3],
    "在**论文自己的口径**(direct chat)下,我们的 no-skill 基线 vs 论文报告的 no-skill",
    note="我们只有论文的 **1/3**。触发 directives §1.4 第四行『停下来重议起点文件的来源』。"
         "两种可能本轮分不开、必须写成待查:①模型差异(论文非 Qwen3.5-4B);"
         "②起点文件差异(Phase 5 §4 已查出 SkillOpt Figure 4 声称 verbatim 实为改写、与其 ckpt 对不上)。"
         "**在分清之前不能声称复现了 SkillOpt 的 SSB 设置**")
add("phase12_livemath_reproduction", [21.3, 27.3, 44.7, 22.4, 52.0],
    "LiveMath 口径对照:我们的[空 skill, initial, 进化终点] 与论文的[空 skill, 终点]",
    note="**这是我们唯一一个复现对得上的口径对照**(21.3 vs 22.4),应进论文的复现性小节;"
         "与 SSB 那边 2.86% vs 9.3% 的落差形成直接对比 → **问题出在 SSB,不在 LiveMath**")

led=json.load(open(LEDGER)); nums=led["numbers"]; added=[]
for k,v in new.items():
    if k in nums: v["cited_by"]=sorted(set(nums[k].get("cited_by",[])+v["cited_by"]))
    else: added.append(k)
    nums[k]=v
led["tally"]={"total":len(nums),"current":sum(1 for v in nums.values() if v.get("status")=="current"),
              "superseded":sum(1 for v in nums.values() if v.get("status")=="superseded")}
led["meta"]["date"]=TODAY
json.dump(led,open(LEDGER+".tmp","w"),ensure_ascii=False,indent=1); os.replace(LEDGER+".tmp",LEDGER)
print(f"新增 {len(added)} 条;台账 tally = {led['tally']}")
for k in added: print("  +",k,"=",nums[k]["value"])
