#!/usr/bin/env python3
"""phase13 §三:预算拉平的最笨基线。LiveMath: init 的 pass@8 / majority@8 vs 三条链终点@1;SSB: init 的 pass@8 vs 35B 臂终点@1。零 GPU。"""
import glob, json, collections, sys
import numpy as np
sys.path.insert(0, "/remote-home/ziyesong/SkillTriage/scripts_ours"); import phase9_layers as P
ST = P.ST
def load(tag, excl=set()):
    per = collections.defaultdict(list)
    for f in sorted(glob.glob(f"{ST}/runs/rerun/{tag}/k*/results.jsonl")):
        for l in open(f):
            r = json.loads(l); t = str(r["id"])
            if t in excl or any(m in str(r.get("fail_reason", "")) for m in P.INFRA): continue
            per[t].append((str(r.get("hard", "0")).strip() in ("1", "1.0", "True"), str(r.get("predicted_label", "")).strip(), str(r.get("correct_label", "")).strip()))
    return per
def metrics(per):
    m1 = np.mean([np.mean([h for h, _, _ in v]) for v in per.values()])
    p8 = np.mean([any(h for h, _, _ in v) for v in per.values()])
    maj_strict = []; maj_rand = []
    for v in per.values():
        labs = [pl for _, pl, _ in v if pl]; cl = v[0][2]
        if not labs or not cl: continue
        c = collections.Counter(labs); top = max(c.values()); winners = [l for l, n in c.items() if n == top]
        maj_strict.append(len(winners) == 1 and winners[0] == cl); maj_rand.append((cl in winners) / len(winners))
    return dict(n_tasks=len(per), mean_at_1=round(100 * m1, 2), pass_at_8=round(100 * p8, 2),
                majority_at_8_strict=round(100 * np.mean(maj_strict), 2) if maj_strict else None, majority_at_8_randtie=round(100 * np.mean(maj_rand), 2) if maj_rand else None,
                k_median=float(np.median([len(v) for v in per.values()])))
out = {}
print("=== LiveMath(125 题 × k=8,剔 infra)")
acc = {}
for run in ("r1", "r2", "r3"):
    acc[run] = [json.load(open(f))["step"] for f in sorted(glob.glob(f"{ST}/runs/evolve_{run}/steps/step_*/step_record.json")) if json.load(open(f))["action"].startswith("accept")]
ends = {"r1": f"cand_{acc['r1'][-1]:04d}", "r2": f"r2_{acc['r2'][-1]:04d}", "r3": f"r3_{acc['r3'][-1]:04d}"}
for lab, tag in [("init", "init")] + [(f"{r} 终点({t})", t) for r, t in ends.items()]:
    m = metrics(load(tag)); out[f"lm_{lab}"] = m
    print(f"  {lab:22s} mean@1 {m['mean_at_1']:6.2f}  pass@8 {m['pass_at_8']:6.2f}  majority@8 {m['majority_at_8_strict']:6.2f}(平局随机 {m['majority_at_8_randtie']:6.2f})  n={m['n_tasks']}")
e = np.mean([out[f"{r} 终点({t})"]["mean_at_1"] for r, t in ends.items()] if False else [out[k]["mean_at_1"] for k in out if "终点" in k])
print(f"  → init pass@8 {out['lm_init']['pass_at_8']} / majority@8 {out['lm_init']['majority_at_8_strict']}  vs  三链终点@1 均值 {e:.2f}")
print("\n=== SSB(280 题 × k=8,剔 DIRTY35 + infra)")
for lab, tag in [("x3_init_d24(09-24 init)", "x3_init_d24"), ("x3_init(09-22 init)", "x3_init"), ("x4_multi_init", "x4_multi_init"), ("x4_multi_noskill", "x4_multi_noskill"), ("A 终点 x3a_s4", "x3a_s4"), ("B(35B) 终点 x3b_s5", "x3b_s5"), ("B s1 x3b_s1", "x3b_s1")]:
    m = metrics(load(tag, set(P.DIRTY))); out[f"ssb_{tag}"] = m
    print(f"  {lab:24s} mean@1 {m['mean_at_1']:6.2f}  pass@8 {m['pass_at_8']:6.2f}  n={m['n_tasks']}")
print(f"  → init_d24 pass@8 {out['ssb_x3_init_d24']['pass_at_8']}  vs  35B 终点@1 {out['ssb_x3b_s5']['mean_at_1']}(其 pass@8 {out['ssb_x3b_s5']['pass_at_8']})")
json.dump(out, open(f"{ST}/runs/analysis/phase13/budget_baseline.json", "w"), ensure_ascii=False, indent=1)
