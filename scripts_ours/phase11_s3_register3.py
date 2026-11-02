#!/usr/bin/env python3
"""登记臂B(35B)与同日基线的结果 —— 全项目第一个 SSB 正向改动。"""
import glob,json,math,os
import numpy as np
ST="/remote-home/ziyesong/SkillTriage"; LEDGER=f"{ST}/runs/analysis/canonical_numbers.json"; TODAY="2026-09-24"
INFRA=("task-timeout","llm-call-failed","Connection reset","Broken pipe","chat call failed")
def load(t):
    h,n={},{}
    for f in glob.glob(f"{ST}/runs/rerun/{t}/k*/results.jsonl"):
        for l in open(f):
            r=json.loads(l); k=str(r["id"])
            if any(m in str(r.get("fail_reason","")) for m in INFRA): continue
            n[k]=n.get(k,0)+1; h[k]=h.get(k,0)+(1 if str(r.get("hard","0")).strip() in("1","1.0","True") else 0)
    return {k:h[k]/n[k] for k in n if n[k]}
tags=["x3_init","x3_init_d24","x3a_s4","x3b_s1","x3b_s5"]
D={t:load(t) for t in tags}; com=sorted(set.intersection(*[set(v) for v in D.values()]))
rng=np.random.default_rng(13)
def cmp(a,b):
    d=np.array([100*(D[b][x]-D[a][x]) for x in com]); nz=d[d!=0]
    null=(rng.choice([-1.,1.],size=(20000,len(nz)))*nz).mean(axis=1)
    return round(float(d.mean()),3), round(float((np.abs(null)>=abs(nz.mean())).mean()),4)
led=json.load(open(LEDGER)); nums=led["numbers"]
def add(k,v,dd,note=None):
    nums[k]=dict(value=v,definition=dd,source_script="scripts_ours/phase11_{x3b_heldout,init_today}.py",
                 source_data="runs/rerun/x3b_*, runs/rerun/x3_init_d24",computed=TODAY,
                 cited_by=["phase11_results.md"],supersedes=[],note=note,status="current",superseded_by=None)
BASE=("SSB held-out 280 题 × k=8,T=0.7;**与臂B 同日(09-24)采集的 init 基线**;"
      "两臂同 seed=43、同起点、同 executor(4B)、同 gate、同六处 infra 修复,**唯一变量是 optimizer 模型**;"
      "infra 0.36-1.16% 全部过线;配对符号翻转置换 N=20000")
d1,p1=cmp("x3_init_d24","x3b_s1"); d5,p5=cmp("x3_init_d24","x3b_s5")
dd,pd=cmp("x3_init","x3_init_d24"); dab,pab=cmp("x3a_s4","x3b_s5")
add("phase11_s3_armB_heldout_s1", d1,
    f"臂B(optimizer=**Qwen3.5-35B-A3B**)链状态 s1 相对同日 init 的 held-out Δ,p={p1}。"+BASE,
    note="**全项目第一个在 SSB 上确认为真的正向改动**。对照臂A(9B)的三个状态全为负"
         "(−2.89/−2.71/−1.55pp)。→ **推翻了『SSB 上没有东西可学』**:Phase 12 证明的是"
         "『*initial* skill 没有贡献』,不等于『任何 skill 都没有贡献』;9B 学不到、35B 学得到")
add("phase11_s3_armB_heldout_s5", d5, f"臂B 链状态 s5(终点)相对同日 init 的 held-out Δ,p={p5}。"+BASE)
add("phase11_s3_crossday_drift", dd,
    f"同一份 initial.md 在 09-22 与 09-24 两次采集的 held-out 差(p={pd})",
    note="19.04% vs 19.29%。**跨日漂移可忽略** → 臂B 的正向结果不是时间混淆造成的。"
         "补这一跑的理由:Phase 10/11 已证明时间间隔会凭空造出信号")
add("phase11_s3_armB_minus_armA", dab,
    f"两臂**终点**的 held-out 直接比(35B 终点 − 9B 终点),p={pab}。"+BASE,
    note="**而 gate 给两臂终点的分数完全相同(都是 0.275)** → gate 对『优化器能力差异』完全是瞎的。"
         "与 Phase 11 §一 曲线吻合:现行粒度捕获率 0.662、误收率 0.277。"
         "限定:每臂仅 1 条链 12 步、2-3 个状态,不做普适声称;两臂 skill 文本长度差异大(10,397 vs 16,206 字节)未控制")
led["tally"]={"total":len(nums),"current":sum(1 for v in nums.values() if v.get("status")=="current"),
              "superseded":sum(1 for v in nums.values() if v.get("status")=="superseded")}
led["meta"]["date"]=TODAY
json.dump(led,open(LEDGER+".tmp","w"),ensure_ascii=False,indent=1); os.replace(LEDGER+".tmp",LEDGER)
print(f"台账 tally = {led['tally']}")
