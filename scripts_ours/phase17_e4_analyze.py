#!/usr/bin/env python3
"""E4 SkillCome-lite 候选质量:每步候选 − parent 的 test 400×8 真值 Δ(配对 SE),|Δ| 中位、≥1.5pp 占比、正占比;原版 gate(k=1 参照缓存)的判决对真值符号的准确率;
对照 Phase 15 的 SkillOpt(SQ_A1/B1)候选:|Δ| 中位 0.62pp。val 扫描(k1-8)若已有,再报 k=1/k=8 新鲜参照的 TPR。"""
import json, glob, os, collections, numpy as np
from math import sqrt
import hashlib
ST="/remote-home/ziyesong/SkillTriage"; S=json.load(open(f"{ST}/runs/analysis/phase17_e4_states.json")); _md5tag={hashlib.md5(open(x["path"],"rb").read()).hexdigest():x["tag"] for x in S}
class _T(dict):
    def get(self, path, default=None):
        try: return _md5tag.get(hashlib.md5(open(path,"rb").read()).hexdigest(), default)
        except Exception: return default
    def __getitem__(self, path): return self.get(path)
tag_of=_T()   # 按文件 md5 找 tag(同一内容的 cand / parent 共用一个态)
def truth(tag, bench="sqho"):
    per=collections.defaultdict(list)
    for f in glob.glob(f"{ST}/runs/ksweep/{bench}/{tag}/k*/results.jsonl"):
        for l in open(f): r=json.loads(l); per[str(r["id"])].append(1.0 if str(r.get("hard","0")).strip() in ("1","1.0","True") else 0.0)
    return per
def paired(a,b):
    com=[t for t in a if t in b]; d=np.array([np.mean(b[t])-np.mean(a[t]) for t in com]); return 100*d.mean(), 100*d.std(ddof=1)/sqrt(len(d)), len(com)
R=[json.load(open(f)) for f in sorted(glob.glob(f"{ST}/runs/x17/evolve_SC43/steps/step_*/step_record.json"))]
rows=[]
for r in R:
    st=r["step"]; cand=os.path.abspath(f"{ST}/runs/x17/evolve_SC43/steps/step_{st:04d}/candidate_skill.md"); par=os.path.abspath(f"{ST}/runs/x17/evolve_SC43/skills/skill_v{st-1:04d}.md")
    tc,tp=tag_of.get(cand),tag_of.get(par)
    if not tc or not tp: continue
    Tc,Tp=truth(tc),truth(tp)
    if len(Tc)<380 or len(Tp)<380: continue
    d,se,n=paired(Tp,Tc); acc=str(r["action"]).startswith("accept")
    rows.append(dict(step=st,delta=round(d,2),se=round(se,2),accepted=acc,cand_k1=r.get("selection_hard"),cur=r.get("current_score"),len_kb=round((r.get("candidate_skill_len") or 0)/1024,1)))
D=np.array([x["delta"] for x in rows]); A=np.array([x["accepted"] for x in rows])
print(f"=== E4 SC43:{len(rows)} 个候选有真值(test 400×8,配对 parent)")
print(f"  Δ 中位 {np.median(D):+.2f}pp,|Δ| 中位 **{np.median(np.abs(D)):.2f}pp**(停止规则 <1.5 → 停);|Δ|≥1.5pp 的 {np.mean(np.abs(D)>=1.5):.0%},Δ>0 的 {np.mean(D>0):.0%},Δ≥+1.5 的 {np.mean(D>=1.5):.0%};真值 SE 中位 {np.median([x['se'] for x in rows]):.2f}")
print(f"  对照 SkillOpt 9B(Phase 15,SQ_A1/B1 78 候选):|Δ| 中位 0.62pp,12 正 26 负(A1)")
pos=D>0; tpr=np.mean(A[pos]) if pos.any() else float('nan'); tnr=np.mean(~A[~pos]) if (~pos).any() else float('nan')
print(f"  原版 gate(k=1 参照缓存)判决:接受 {A.sum()}/{len(A)};对真值符号 TPR {tpr:.2f}(正 {pos.sum()}),TNR {tnr:.2f}(负 {(~pos).sum()}),平衡 {np.nanmean([tpr,tnr]):.2f}")
rel=np.abs(D)>=2*np.array([x['se'] for x in rows]); print(f"  可靠真值(|Δ|≥2SE)n={rel.sum()}:其中正 {int((D[rel]>0).sum())},被收 {int(A[rel & (D>0)].sum())}/{int((rel&(D>0)).sum())}")
print("  逐步:", " ".join(f"{x['step']}:{x['delta']:+.1f}{'A' if x['accepted'] else ''}" for x in rows))
# val 扫描(若有):k=1 / k=8 新鲜参照 gate 的 TPR/TNR(2000 次重抽)
rng=np.random.default_rng(4); have=[x for x in rows if len(truth(tag_of[os.path.abspath(f"{ST}/runs/x17/evolve_SC43/steps/step_{x['step']:04d}/candidate_skill.md")],"sq"))>=190]
if have:
    print(f"=== val 扫描已有 {len(have)} 个候选:新鲜参照 gate 判对率(严格 >)")
    for k in (1,2,4,8):
        agree=[]
        for x in have:
            st=x["step"]; Dc=truth(tag_of[os.path.abspath(f"{ST}/runs/x17/evolve_SC43/steps/step_{st:04d}/candidate_skill.md")],"sq"); Dp=truth(tag_of[os.path.abspath(f"{ST}/runs/x17/evolve_SC43/skills/skill_v{st-1:04d}.md")],"sq")
            nk=min(min(len(v) for v in Dc.values()), min(len(v) for v in Dp.values()))
            if nk<k: continue
            Mc=np.array([v[:nk] for v in Dc.values()]); Mp=np.array([v[:nk] for v in Dp.values()])
            sc=Mc[np.arange(Mc.shape[0])[:,None], rng.integers(0,nk,size=(Mc.shape[0],k))].mean(); sp=Mp[np.arange(Mp.shape[0])[:,None], rng.integers(0,nk,size=(Mp.shape[0],k))].mean()
            a=[]; 
            for _ in range(500):
                sc=Mc[np.arange(Mc.shape[0])[:,None], rng.integers(0,nk,size=(Mc.shape[0],k))].mean(); sp=Mp[np.arange(Mp.shape[0])[:,None], rng.integers(0,nk,size=(Mp.shape[0],k))].mean(); a.append((sc>sp)==(x["delta"]>0))
            agree.append((np.mean(a), x["delta"]>0))
        P=[a for a,p in agree if p]; N=[a for a,p in agree if not p]
        if agree: print(f"  k={k}: n={len(agree)} TPR {np.mean(P) if P else float('nan'):.2f} TNR {np.mean(N) if N else float('nan'):.2f} 平衡 {np.nanmean([np.mean(P) if P else np.nan, np.mean(N) if N else np.nan]):.2f}")
json.dump(dict(rows=rows, abs_delta_median=float(np.median(np.abs(D))), delta_median=float(np.median(D)), frac_ge15=float(np.mean(np.abs(D)>=1.5)), frac_pos=float(np.mean(D>0)), gate_tpr=float(tpr), gate_tnr=float(tnr)), open(f"{ST}/runs/analysis/phase17_e4.json","w"), indent=1)
print("→ runs/analysis/phase17_e4.json")
