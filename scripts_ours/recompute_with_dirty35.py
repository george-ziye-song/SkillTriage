#!/usr/bin/env python3
"""用扩展后的 DIRTY(22 旧 + 13 新 = 35 题)重算全部关键 SSB 结论,并列出 旧值 → 新值。
新 13 题 = 09-24 审计查出的、Phase 2 恢复后又被 executor 改写/删除的 _init.xlsx。"""
import glob,json,math,sys
import numpy as np
sys.path.insert(0,"/remote-home/ziyesong/SkillTriage/scripts_ours"); import phase9_layers as P
ST="/remote-home/ziyesong/SkillTriage"
NEW13=set(json.load(open(f"{ST}/runs/analysis/ssb_corruption_20260924/dirty_extension.json"))["corrupted_after_phase2_restore"])
D35=set(P.DIRTY22)|NEW13
assert D35==set(P.DIRTY), "phase9_layers.DIRTY 应已是 35 题口径"
INFRA=("task-timeout","llm-call-failed","Connection reset","Broken pipe","chat call failed")
def load(t):
    h,n={},{}
    for f in glob.glob(f"{ST}/runs/rerun/{t}/k*/results.jsonl"):
        for l in open(f):
            r=json.loads(l); k=str(r["id"])
            if any(m in str(r.get("fail_reason","")) for m in INFRA): continue
            n[k]=n.get(k,0)+1; h[k]=h.get(k,0)+(1 if str(r.get("hard","0")).strip() in("1","1.0","True") else 0)
    return {k:h[k]/n[k] for k in n if n[k]}
rng=np.random.default_rng(99)
def pair(a,b,excl):
    com=[t for t in a if t in b and t not in excl]
    d=np.array([100*(b[t]-a[t]) for t in com]); nz=d[d!=0]
    if len(nz)<3: return float(d.mean()),1.0,len(com)
    null=(rng.choice([-1.,1.],size=(20000,len(nz)))*nz).mean(axis=1)
    return float(d.mean()), float((np.abs(null)>=abs(nz.mean())).mean()), len(com)
def rate(a,excl): return 100*np.mean([a[t] for t in a if t not in excl])
RATES={}
C={t:load(t) for t in ["x3_init","x3_init_d24","x3a_s1","x3a_s2","x3a_s4","x3b_s1","x3b_s5",
                       "x4_single_noskill","x4_single_init","x4_multi_noskill","x4_multi_init",
                       "x5_single_noskill_9b","x5_single_init_9b","x3_cand9","ssb_init","ssb2_0009"]}
print("DIRTY 22 → 35(新增 13 题)\n")
RES={}
def row(lab,a,b,base_excl=set(P.DIRTY22)):
    d0,p0,n0=pair(C[a],C[b],base_excl); d1,p1,n1=pair(C[a],C[b],D35)
    RES[lab]=dict(old=dict(delta_pp=round(d0,3),p=round(p0,4),n=n0),new=dict(delta_pp=round(d1,3),p=round(p1,4),n=n1),a=a,b=b)
    flag="  ← **变了**" if (p0<0.05)!=(p1<0.05) or abs(d0-d1)>0.5 else ""
    print(f"  {lab:40s} 旧(n={n0}) {d0:+6.2f}pp p={p0:.4f}  →  新(n={n1}) {d1:+6.2f}pp p={p1:.4f}{flag}")
print("=== §三 臂A/B held-out(vs 同日 init x3_init_d24)")
for t in ("x3a_s1","x3a_s2","x3a_s4","x3b_s1","x3b_s5"): row(f"{t} − init_d24","x3_init_d24",t,set())
for t in ("x3a_s1","x3a_s2","x3a_s4"): row(f"{t} − x3_init(台账口径,前一日 init)","x3_init",t,set())
row("35B 终点 − 9B 终点","x3a_s4","x3b_s5",set())
row("跨日漂移 init_d24 − init","x3_init","x3_init_d24",set())
print("\n=== Phase 12 2×2")
row("multi: initial − noskill","x4_multi_noskill","x4_multi_init",set())
row("single: initial − noskill","x4_single_noskill","x4_single_init",set())
row("harness: multi − single (initial)","x4_single_init","x4_multi_init",set())
row("x5 9B: initial − noskill","x5_single_noskill_9b","x5_single_init_9b",set())
row("x5 模型效应 noskill 9B − 4B","x4_single_noskill","x5_single_noskill_9b",set())
print("\n=== 四格绝对通过率(旧 DIRTY 口径 → DIRTY35)")
for c in ("x4_single_noskill","x4_single_init","x4_multi_noskill","x4_multi_init","x5_single_noskill_9b"):
    print(f"  {c:22s} {rate(C[c],set(P.DIRTY22)):.2f}% → {rate(C[c],D35):.2f}%")
print("\n=== ssb2#9(时间匹配 x3_init→x3_cand9;Phase10 口径 ssb_init→ssb2_0009)")
row("时间匹配 聚合 Δ","x3_init","x3_cand9")
row("Phase10 口径 聚合 Δ","ssb_init","ssb2_0009")
for t in ("x4_single_noskill","x4_single_init","x4_multi_noskill","x4_multi_init","x5_single_noskill_9b","x5_single_init_9b"):
    RATES[t]=dict(old=round(rate(C[t],set(P.DIRTY22)),3),new=round(rate(C[t],D35),3))
json.dump(dict(pairs=RES,rates=RATES),open(f"{ST}/runs/analysis/ssb_corruption_20260924/recompute_dirty35.json","w"),ensure_ascii=False,indent=1)
print("saved recompute_dirty35.json")
