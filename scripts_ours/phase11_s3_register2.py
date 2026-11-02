#!/usr/bin/env python3
"""登记 Phase 11 §三 的科学结果(infra 那四条已在 s3_register 登记过)。"""
import glob, json, math, os
import numpy as np
ST="/remote-home/ziyesong/SkillTriage"; LEDGER=f"{ST}/runs/analysis/canonical_numbers.json"; TODAY="2026-09-23"
INFRA=("task-timeout","llm-call-failed","Connection reset","Broken pipe","chat call failed")
def load(t):
    h,n={},{}
    for f in glob.glob(f"{ST}/runs/rerun/{t}/k*/results.jsonl"):
        for l in open(f):
            r=json.loads(l); k=str(r["id"])
            if any(m in str(r.get("fail_reason","")) for m in INFRA): continue
            n[k]=n.get(k,0)+1; h[k]=h.get(k,0)+(1 if str(r.get("hard","0")).strip() in("1","1.0","True") else 0)
    return {k:h[k]/n[k] for k in n if n[k]}
D={t:load(t) for t in ("x3_init","x3a_s1","x3a_s2","x3a_s4")}
com=sorted(set.intersection(*[set(v) for v in D.values()]))
rng=np.random.default_rng(7); res={}
for t in ("x3a_s1","x3a_s2","x3a_s4"):
    d=np.array([100*(D[t][x]-D["x3_init"][x]) for x in com]); nz=d[d!=0]
    null=(rng.choice([-1.,1.],size=(20000,len(nz)))*nz).mean(axis=1)
    res[t]=(round(float(d.mean()),3), round(float((np.abs(null)>=abs(nz.mean())).mean()),4))
S=json.load(open(f"{ST}/runs/analysis/phase11/section3_ssb29.json"))
new={}
def add(k,v,d,note=None):
    new[k]=dict(value=v,definition=d,source_script="scripts_ours/phase11_{x3a_heldout,x3_ssb29}.py",
                source_data="runs/rerun/x3a_*, runs/analysis/phase11/section3_ssb29.json",
                computed=TODAY,cited_by=["phase11_results.md"],supersedes=[],note=note,
                status="current",superseded_by=None)
BASE=("SSB held-out 280 题 × k=8,T=0.7;before = 本轮**新鲜**的 x3_init(同期同温);"
      "四臂 infra 0.49-0.94% 全部过线;配对符号翻转置换 N=20000")
add("phase11_s3_armA_accepts", 3,
    "**干净 infra 下**(infra 2.5%)SSB 进化 12 步中被接受的改动数,gate 分数 0.150→0.225→0.275",
    note="历史那轮是 **16/16 全拒**。但见 phase11_s3_armA_heldout_* —— 三个被接受的改动在 held-out 上全部低于起点")
for t,lab in (("x3a_s1","step1 accept"),("x3a_s2","step2 accept"),("x3a_s4","step4 accept(链终点)")):
    dd,pp=res[t]
    add(f"phase11_s3_armA_heldout_{t}", dd,
        f"臂A 链状态 {t}({lab})相对新鲜 init 的 held-out Δ,配对置换 p={pp}。"+BASE,
        note="新鲜 init 的 held-out = 19.04%。**gate 分数单调上升而 held-out 单调低于起点** → "
             "一次完整的假接受级联;与 Phase 11 §一 的曲线一致(现行粒度误收率 27.7%)")
add("phase11_s3_ssb29_timematched_bh", S["pertask"]["①时间匹配"]["n_bh_sig"],
    "ssb2#9 在**两侧都新鲜、同场同期**的数据上,逐题混池置换 + BH-FDR 的幸存题数"
    f"(受检 {S['pertask']['①时间匹配']['n_tasks']} 题)",
    note=f"Phase 10 只能报上界 52/253(before/after 隔 3 天);时间匹配后是 "
         f"{S['pertask']['①时间匹配']['n_bh_sig']},而**同口径 null(新 before 早/晚对分)是 "
         f"{S['pertask']['null_time_split']['n_bh_sig']}/{S['pertask']['null_time_split']['n_tasks']}** → "
         "**从上界变成结论**。聚合 Δ 也从 −4.81pp 收缩到 "
         f"{S['arms']['①新before × 新after(时间匹配)']['mean_delta_pp']}pp。"
         "**但两道已 k=64 确认的 outcome regression 行为层仍认不出**:15671 p=0.0075 未过 BH、54274 p=0.815")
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
