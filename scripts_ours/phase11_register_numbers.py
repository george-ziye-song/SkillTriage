#!/usr/bin/env python3
"""把 Phase 11 §一 的数字登记进 canonical_numbers.json。值全部从来源 JSON 读出。"""
import json, os
ST="/remote-home/ziyesong/SkillTriage"; LEDGER=f"{ST}/runs/analysis/canonical_numbers.json"; TODAY="2026-09-21"
G=json.load(open(f"{ST}/runs/analysis/phase11/granularity.json"))
C=json.load(open(f"{ST}/runs/analysis/phase11/capture.json"))
new={}
def add(k,v,d,s,dat,note=None):
    new[k]=dict(value=v,definition=d,source_script=s,source_data=dat,computed=TODAY,
                cited_by=["phase11_results.md"],supersedes=[],note=note,status="current",superseded_by=None)

SCR="scripts_ours/phase11_granularity.py"; DAT="runs/analysis/phase11/granularity.json"
COMMON=("留出法:125 题随机抽 17 题当模拟 gate 集、其余 108 题当真值集(每次重抽);"
        "gate 集上各按真实通过率抽 1 次伯努利;判据 cand>best 严格大于;N=20000 蒙特卡洛。"
        "**gate 集抽自 held-out 自身 → 对 gate 偏乐观,是上界**")
for k,lab in (("single","单步(候选 vs 自己的 parent)"),("cumulative","累积(链状态两两)")):
    b=G["by_kind"][k]
    add(f"phase11_acc_{k}_balanced", b["balanced_symmetrized"],
        f"LiveMath {lab} 的 Δ 分布上,现行预算(17 题 × k=1)下 gate 判对符号的**平衡准确率**"
        f"(对称集:每对连同其反向;n={b['n_pairs']} 对,中位|Δ|={b['median_abs_delta']} 分)。"+COMMON, SCR, DAT,
        note=f"该组 |Δ| 低于最小刻度 5.88 分的占比 = {b['frac_below_quantum']*100:.0f}%")
add("phase11_frac_single_below_quantum", G["by_kind"]["single"]["frac_below_quantum"],
    "36 个单步候选中,真实 |Δ| **低于 gate 最小刻度 5.88 分**的比例", SCR, DAT,
    note="最小刻度 = 1/17,来自 step_record 的 selection_hard 分母(17 题 × k=1)")
for b in G["by_gap"]:
    if b["gap_edits"]>3: continue
    add(f"phase11_acc_gap{b['gap_edits']}_balanced", b["balanced"],
        f"两个链状态相隔 **{b['gap_edits']} 个已接受改动**时的平衡准确率"
        f"(对称集,n={b['n_pairs']} 对,中位|Δ|={b['median_abs_delta']} 分)。"+COMMON, SCR, DAT,
        note="gap=4/5 两格分别只有 2 对和 1 对,只列不用")
lo=G["by_abs_delta"][0]; hi=G["by_abs_delta"][-1]
add("phase11_acc_below_1p47_balanced", lo["balanced"],
    f"|真实Δ| < 1.47 分时的平衡准确率(n={lo['n_pairs']} 对)。"+COMMON, SCR, DAT,
    note=f"**低于 0.5,比抛硬币还差**;机制 = `cand>best` 严格大于使平局一律判拒 → "
         f"灵敏度仅 {lo['sensitivity']}、特异度 {lo['specificity']}。k=8 噪声解耦后 {lo['balanced_split48']}")
add("phase11_acc_above_17p64_balanced", hi["balanced"],
    f"|真实Δ| > 17.64 分时的平衡准确率(n={hi['n_pairs']} 对)。"+COMMON, SCR, DAT)
add("phase11_sensitivity_bin_1p47_2p94", G["by_abs_delta"][1]["balanced_split48"],
    "k=8 噪声解耦(gate 用 k1-4 估计、真值用 k5-8)后,|Δ| 1.47-2.94 分那一格的平衡准确率",
    SCR, DAT, note=f"共享噪声口径下是 {G['by_abs_delta'][1]['balanced']} → "
                   "**小 |Δ| 区间的准确率是被 k=8 噪声撑上去的**;刻度线以右两口径差 ≤1.5pp")
for r in C:
    if r["m"] not in (1,3): continue
    add(f"phase11_capture_m{r['m']}", round(r["capture"],4),
        f"每 {r['m']} 个已接受改动判一次时,**捕获率** = Σ P(接受)·Δ ÷ ΣΔ,"
        f"在 n={r['n']} 个真实链状态对上算(预算守恒 → 每次判决 17 题 × k={r['k']})",
        "scripts_ours/phase11_budget2.py", "runs/analysis/phase11/capture.json",
        note=f"同批配对的**反向误收率** = {r['false_accept']:.3f}。"
             "只用真实链状态对、无逐题合成;但这些对全来自已被接受的链(幸存者)→ 上界")
    add(f"phase11_false_accept_m{r['m']}", round(r["false_accept"],4),
        f"每 {r['m']} 步判一次时,把**同样大小的坏改动**收下的概率"
        f"(把同一批真实配对反向,真值为负时的接受率)",
        "scripts_ours/phase11_budget2.py", "runs/analysis/phase11/capture.json")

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
