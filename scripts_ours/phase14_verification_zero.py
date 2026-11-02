#!/usr/bin/env python3
"""verification_side_analysis §八 的零成本三项(对既有 36 LiveMath + 16 SSB 决策重算):
 1 平局规则反事实:d ≥ 0 下重判,报翻转数、翻转是否朝 held-out 真值、挽回的增益
 2 切分组成反事实(LiveMath):17 题按 held-out 的 meta 比例重加权,重判 36 个决策
 3 SNR 表:每个决策的 SE(n,k=1,p)与 held-out |Δ| 之比;Φ(Δ/SE) 预测的接受率 vs 实际
决策级反事实(不是链级):翻一个决策后后续链会分叉,这里只看"这一个判决对不对"。"""
import glob, json, math, sys, collections
import numpy as np
sys.path.insert(0, "/remote-home/ziyesong/SkillTriage/scripts_ours")
import phase9_layers as P, phase11_granularity as G
ST = P.ST
def find_key(o, key):
    if isinstance(o, dict):
        if key in o: return o[key]
        for v in o.values():
            r = find_key(v, key)
            if r is not None: return r
    if isinstance(o, list):
        for v in o:
            r = find_key(v, key)
            if r is not None: return r
    return None
META = set(map(str, json.load(open(f"{ST}/runs/analysis/phase5/meta_subsets.json"))["meta_determination"]["meta_ids"]))
assert META, "meta_ids 没找到"
Phi = lambda z: 0.5 * (1 + math.erf(z / math.sqrt(2)))
def sel_rows(path): return {str(json.loads(l)["id"]): float(json.loads(l)["hard"]) for l in open(path)} if __import__("os").path.exists(path) else None
def step_recs(run): return {r["step"]: r for r in (json.load(open(f)) for f in sorted(glob.glob(f"{ST}/runs/evolve_{run}/steps/step_*/step_record.json")))}
rows = []
# ---------- LiveMath ----------
lm_tasks = sorted(str(json.loads(l)["id"]) for l in open(f"{ST}/runs/rerun/init/k1/results.jsonl"))
ho_meta_share = sum(t in META for t in lm_tasks) / len(lm_tasks)
sel_ids = sorted(str(json.loads(l)["id"]) for l in open(f"{ST}/runs/evolve_r1/steps/step_0001/selection_eval/results.jsonl"))
# selection(val)与 held-out(test)不相交,meta 判定按 phase5 同一规则对 val 题面重算
CANON = "One of the remaining options is correct, but a stronger result can be proven"
META_SEL = {str(it["id"]) for it in json.load(open(f"{ST}/runs/livemath_split_official/val/items.json")) if any(CANON in ch["text"] for ch in it["choices"])}
assert set(sel_ids) <= {str(it["id"]) for it in json.load(open(f"{ST}/runs/livemath_split_official/val/items.json"))}
sel_meta_share = sum(t in META_SEL for t in sel_ids) / len(sel_ids)
w = {t: (ho_meta_share / sel_meta_share if t in META_SEL else (1 - ho_meta_share) / (1 - sel_meta_share)) for t in sel_ids}
print(f"LiveMath:held-out meta 占比 {ho_meta_share:.3f}({sum(t in META for t in lm_tasks)}/{len(lm_tasks)}),selection 17 题 meta 占比 {sel_meta_share:.3f}({sum(t in META_SEL for t in sel_ids)}/17);重加权 w_meta={ho_meta_share/sel_meta_share:.3f} w_nonmeta={(1-ho_meta_share)/(1-sel_meta_share):.3f}")
def wmean(d): return sum(w[t] * d[t] for t in d if t in w) / sum(w[t] for t in d if t in w)
vec_cache = {}
def vec(tag, tasks): 
    if tag not in vec_cache: vec_cache[tag] = G.pass_vec(tag, tasks)
    return vec_cache[tag]
for run in ("r1", "r2", "r3"):
    recs = step_recs(run); base = sel_rows(f"{ST}/runs/evolve_{run}/selection_eval_baseline/results.jsonl")
    prev_cur = sum(base.values()) / len(base); parent_sel = base
    for n in range(1, 13):
        r = recs[n]; cand_tag = f"cand_{n:04d}" if run == "r1" else f"{run}_{n:04d}"; ptag = P.ptag("lm", run, n)
        cand_sel = sel_rows(f"{ST}/runs/evolve_{run}/steps/step_{n:04d}/selection_eval/results.jsonl")
        vc, vp = vec(cand_tag, lm_tasks), vec(ptag, lm_tasks)
        if vc is None or vp is None: continue
        d_ho = 100 * float(vc.mean() - vp.mean()); p = float(vp.mean()); n_sel = 17
        se = 100 * math.sqrt(2 * p * (1 - p) / n_sel); cand_score = r["selection_hard"]
        row = dict(bench="LiveMath", run=run, step=n, cand_tag=cand_tag, parent=ptag, cand_sel=cand_score, prev_current=round(prev_cur, 4), action=r["action"],
                   accepted=r["action"].startswith("accept"), tie=abs(cand_score - prev_cur) < 1e-9, heldout_delta_pp=round(d_ho, 3), se_pp=round(se, 2),
                   snr=round(abs(d_ho) / se, 3), p_accept_pred=round(Phi(d_ho / se), 3))
        row["decision_ge"] = cand_score >= prev_cur - 1e-9
        if cand_sel is not None and parent_sel is not None:
            wc, wp = wmean(cand_sel), wmean(parent_sel); row.update(cand_sel_reweighted=round(wc, 4), parent_sel_reweighted=round(wp, 4), decision_reweighted=wc > wp + 1e-9)
        rows.append(row)
        if r["action"].startswith("accept"):
            prev_cur = r["current_score"]; parent_sel = cand_sel if cand_sel is not None else parent_sel
        else: prev_cur = r["current_score"]
# ---------- SSB ----------
ssb_tasks = sorted(t for t in vec("ssb_init", None) or []) if False else None
ssb_tasks = sorted(t for t in {str(json.loads(l)["id"]) for l in open(f"{ST}/runs/rerun/ssb_init/k1/results.jsonl")} if t not in P.DIRTY)
for run, steps in (("ssb", [1, 3, 4, 5, 6]), ("ssb2", list(range(1, 12)))):
    recs = step_recs(run); base = sel_rows(f"{ST}/runs/evolve_{run}/selection_eval_baseline/results.jsonl"); prev_cur = sum(base.values()) / len(base)
    for n in steps:
        r = recs[n]; tag = f"{run}_{n:04d}"; vc, vp = vec(tag, ssb_tasks), vec("ssb_init", ssb_tasks)
        if vc is None or vp is None: continue
        d_ho = 100 * float(vc.mean() - vp.mean()); p = float(vp.mean()); se = 100 * math.sqrt(2 * p * (1 - p) / 40); cs = r["selection_hard"]
        rows.append(dict(bench="SSB", run=run, step=n, cand_tag=tag, parent="ssb_init", cand_sel=cs, prev_current=round(prev_cur, 4), action=r["action"], accepted=False,
                         tie=abs(cs - prev_cur) < 1e-9, heldout_delta_pp=round(d_ho, 3), se_pp=round(se, 2), snr=round(abs(d_ho) / se, 3), p_accept_pred=round(Phi(d_ho / se), 3), decision_ge=cs >= prev_cur - 1e-9))
# ---------- 汇总 ----------
out = {"rows": rows, "livemath_meta_share": dict(heldout=round(ho_meta_share, 3), selection=round(sel_meta_share, 3))}
for bench in ("LiveMath", "SSB"):
    R = [r for r in rows if r["bench"] == bench]
    ties = [r for r in R if r["tie"]]; flips = [r for r in ties if not r["accepted"]]
    print(f"\n=== {bench}:{len(R)} 个决策,实际接受 {sum(r['accepted'] for r in R)};平局 {len(ties)} 个(全部被严格 > 判拒)")
    print("  1 平局规则 d≥0:翻转 " + str(len(flips)) + " 个 → " + ", ".join(f"{r['run']}#{r['step']} held-out {r['heldout_delta_pp']:+.2f}pp" for r in flips))
    good = [r for r in flips if r["heldout_delta_pp"] > 0]
    print(f"    朝真值的 {len(good)}/{len(flips)};挽回增益合计 {sum(r['heldout_delta_pp'] for r in good):+.2f}pp;误收的 {len(flips)-len(good)} 个合计 {sum(r['heldout_delta_pp'] for r in flips if r['heldout_delta_pp'] <= 0):+.2f}pp")
    out[f"{bench}_tie"] = dict(n=len(R), ties=len(ties), flips=[dict(run=r["run"], step=r["step"], heldout=r["heldout_delta_pp"]) for r in flips], recovered_pp=round(sum(r["heldout_delta_pp"] for r in good), 3))
    if bench == "LiveMath":
        RW = [r for r in R if "decision_reweighted" in r]; ch = [r for r in RW if r["decision_reweighted"] != r["accepted"]]
        print(f"  2 切分重加权(meta {sel_meta_share:.2f}→{ho_meta_share:.2f}):{len(RW)} 个可算,翻转 {len(ch)} 个:" + ", ".join(f"{r['run']}#{r['step']} {'收→拒' if r['accepted'] else '拒→收'} held-out {r['heldout_delta_pp']:+.2f}" for r in ch))
        toward = sum(1 for r in ch if (r["decision_reweighted"] and r["heldout_delta_pp"] > 0) or ((not r["decision_reweighted"]) and r["heldout_delta_pp"] < 0))
        acc0 = np.mean([(r["accepted"] and r["heldout_delta_pp"] > 0) or ((not r["accepted"]) and r["heldout_delta_pp"] < 0) for r in RW]); acc1 = np.mean([(r["decision_reweighted"] and r["heldout_delta_pp"] > 0) or ((not r["decision_reweighted"]) and r["heldout_delta_pp"] < 0) for r in RW])
        print(f"    翻转朝真值 {toward}/{len(ch)};判对率 现行 {acc0:.3f} → 重加权 {acc1:.3f}(n={len(RW)})")
        out["LiveMath_reweight"] = dict(n=len(RW), flips=len(ch), toward_truth=toward, acc_original=round(float(acc0), 3), acc_reweighted=round(float(acc1), 3), flip_list=[dict(run=r["run"], step=r["step"], to="accept" if r["decision_reweighted"] else "reject", heldout=r["heldout_delta_pp"]) for r in ch])
    snr = np.array([r["snr"] for r in R]); pa = np.array([r["p_accept_pred"] for r in R]); ac = np.array([r["accepted"] for r in R], float)
    print(f"  3 SNR:中位 {np.median(snr):.2f},分位 25/75 = {np.percentile(snr,25):.2f}/{np.percentile(snr,75):.2f};SE 中位 {np.median([r['se_pp'] for r in R]):.1f}pp;|Δ| 中位 {np.median([abs(r['heldout_delta_pp']) for r in R]):.2f}pp")
    print(f"    直方图 SNR<0.25:{(snr<0.25).sum()} 0.25–0.5:{((snr>=0.25)&(snr<0.5)).sum()} 0.5–1:{((snr>=0.5)&(snr<1)).sum()} ≥1:{(snr>=1).sum()}")
    print(f"    Φ(Δ/SE) 预测接受率均值 {pa.mean():.3f} vs 实际接受率 {ac.mean():.3f};真 Δ>0 的决策:预测 {pa[np.array([r['heldout_delta_pp']>0 for r in R])].mean() if any(r['heldout_delta_pp']>0 for r in R) else float('nan'):.3f} 实际 {ac[np.array([r['heldout_delta_pp']>0 for r in R])].mean() if any(r['heldout_delta_pp']>0 for r in R) else float('nan'):.3f}")
    out[f"{bench}_snr"] = dict(median=round(float(np.median(snr)), 3), q25=round(float(np.percentile(snr, 25)), 3), q75=round(float(np.percentile(snr, 75)), 3), pred_accept_mean=round(float(pa.mean()), 3), actual_accept_mean=round(float(ac.mean()), 3),
                               hist={"<0.25": int((snr < 0.25).sum()), "0.25-0.5": int(((snr >= 0.25) & (snr < 0.5)).sum()), "0.5-1": int(((snr >= 0.5) & (snr < 1)).sum()), ">=1": int((snr >= 1).sum())})
json.dump(out, open(f"{ST}/runs/analysis/phase14/verification_zero.json", "w"), ensure_ascii=False, indent=1, default=float)
print("\nsaved runs/analysis/phase14/verification_zero.json")
