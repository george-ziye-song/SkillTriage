#!/usr/bin/env python3
"""LiveMath k-sweep 的 meta 检查:selection 17 题(10 meta / 7 非)与 held-out 125 题(54 / 71)分开算,
每个候选的 Δ 有多少来自 meta 题;gate 判决准确率曲线在"只看非 meta 题"与"按 held-out 比例重加权"口径下各是多少。零成本。"""
import glob, json, math, sys, collections, os
import numpy as np
sys.path.insert(0, "/remote-home/ziyesong/SkillTriage/scripts_ours"); import phase9_layers as P, phase11_granularity as G
ST = P.ST; rng = np.random.default_rng(1616); KS = [1, 4, 8, 32]; R = 1000
CANON = "One of the remaining options is correct, but a stronger result can be proven"
META_HO = set(map(str, json.load(open(f"{ST}/runs/analysis/phase5/meta_subsets.json"))["meta_determination"]["meta_ids"]))
META_SEL = {str(it["id"]) for it in json.load(open(f"{ST}/runs/livemath_split_official/val/items.json")) if any(CANON in ch["text"] for ch in it["choices"])}
lm_tasks = sorted(str(json.loads(l)["id"]) for l in open(f"{ST}/runs/rerun/init/k1/results.jsonl"))
def draws(tag):
    per = collections.defaultdict(list)
    for f in sorted(glob.glob(f"{ST}/runs/ksweep/lm/{tag}/k*/results.jsonl")):
        for l in open(f): r = json.loads(l); per[str(r["id"])].append(1 if str(r.get("hard", "0")).strip() in ("1", "1.0", "True") else 0)
    return per
def vec(tag): return G.pass_vec(tag, lm_tasks)
rows = []
for run in ("r1", "r2", "r3"):
    for n in range(1, 13):
        tag = f"{run}_{n:04d}"; ctag = f"cand_{n:04d}" if run == "r1" else f"{run}_{n:04d}"; pt = P.ptag("lm", run, n); ptag = "init" if pt == "init" else f"{run}_{int(pt.split('_')[1]):04d}"
        vc, vp = vec(ctag), vec(pt)
        if vc is None or vp is None: continue
        d = vc - vp; meta_mask = np.array([t in META_HO for t in lm_tasks])
        ho_all = 100 * d.mean(); ho_meta = 100 * d[meta_mask].mean(); ho_non = 100 * d[~meta_mask].mean()
        dc, dp = draws(tag), draws(ptag)
        sel_all = 100 * np.mean([np.mean(dc[t]) - np.mean(dp[t]) for t in dc if t in dp]); sel_meta = 100 * np.mean([np.mean(dc[t]) - np.mean(dp[t]) for t in dc if t in dp and t in META_SEL]); sel_non = 100 * np.mean([np.mean(dc[t]) - np.mean(dp[t]) for t in dc if t in dp and t not in META_SEL])
        rows.append(dict(tag=tag, parent=ptag, ho_all=ho_all, ho_meta=ho_meta, ho_non=ho_non, sel_all=sel_all, sel_meta=sel_meta, sel_non=sel_non, dc=dc, dp=dp))
print(f"候选 {len(rows)};selection meta {len(META_SEL)}/17,held-out meta {len(META_HO)}/125")
print("=== 每个候选 held-out Δ 的来源(pp):全体 / meta 题 / 非 meta 题;selection 32 次均值 Δ:全体 / meta / 非 meta")
for r in rows: print(f"  {r['tag']:8s} held-out {r['ho_all']:+6.2f} = meta {r['ho_meta']:+6.2f} | non {r['ho_non']:+6.2f}    sel@32 {r['sel_all']:+6.2f} = meta {r['sel_meta']:+6.2f} | non {r['sel_non']:+6.2f}")
# 汇总:held-out Δ 由 meta 题主导的候选比例;两类题上 Δ 的符号一致性
dom = sum(1 for r in rows if abs(r["ho_meta"]) > abs(r["ho_non"])); agree = sum(1 for r in rows if np.sign(r["ho_meta"]) == np.sign(r["ho_non"]) and r["ho_meta"] != 0)
print(f"\nheld-out Δ 里 |meta 分量| > |非 meta 分量| 的候选:{dom}/{len(rows)};meta 与非 meta 分量同号:{agree}/{len(rows)}")
rho_sel = P.spearman([r["sel_meta"] for r in rows], [r["ho_meta"] for r in rows]); rho_non = P.spearman([r["sel_non"] for r in rows], [r["ho_non"] for r in rows]); rho_all = P.spearman([r["sel_all"] for r in rows], [r["ho_all"] for r in rows])
print(f"selection@32 Δ vs held-out Δ 的 Spearman:全体 {rho_all:+.3f} | 只 meta 题 {rho_sel:+.3f} | 只非 meta 题 {rho_non:+.3f}")
# gate 准确率曲线:三种口径
def curve(sel_filter, truth_key, w=None):
    out = {}
    for k in KS:
        hits = []
        for r in rows:
            tv = r[truth_key]
            if tv == 0: continue
            tasks = [t for t in r["dc"] if t in r["dp"] and sel_filter(t)]
            if not tasks: continue
            ok = 0
            for _ in range(R):
                sc = np.mean([rng.choice(r["dc"][t], k).mean() * (w[t] if w else 1) for t in tasks]); sp = np.mean([rng.choice(r["dp"][t], k).mean() * (w[t] if w else 1) for t in tasks])
                ok += ((sc > sp) == (tv > 0))
            hits.append((ok / R, tv > 0))
        P_ = [h for h, p in hits if p]; N_ = [h for h, p in hits if not p]; out[k] = round((np.mean(P_) + np.mean(N_)) / 2, 3) if P_ and N_ else None
    return out
w_share = {t: (0.432 / (len(META_SEL) / 17) if t in META_SEL else 0.568 / (1 - len(META_SEL) / 17)) for t in (set(META_SEL) | {str(it["id"]) for it in json.load(open(f"{ST}/runs/livemath_split_official/val/items.json"))})}
c_all = curve(lambda t: True, "ho_all"); c_non = curve(lambda t: t not in META_SEL, "ho_non"); c_meta = curve(lambda t: t in META_SEL, "ho_meta"); c_w = curve(lambda t: True, "ho_all", w_share); c_non_vs_all = curve(lambda t: t not in META_SEL, "ho_all")
print("\n=== gate 平衡准确率(严格 >,有放回重抽 1000 次):")
print(f"  {'k':>3s} {'全题 vs 全 held-out':>20s} {'只非 meta 题 vs 非 meta held-out':>30s} {'只 meta 题 vs meta held-out':>26s} {'重加权 vs 全 held-out':>22s} {'只非 meta 题 vs 全 held-out':>26s}")
for k in KS: print(f"  {k:3d} {str(c_all[k]):>20s} {str(c_non[k]):>30s} {str(c_meta[k]):>26s} {str(c_w[k]):>22s} {str(c_non_vs_all[k]):>26s}")
json.dump(dict(n=len(rows), meta_dominant=dom, same_sign=agree, rho_all=rho_all, rho_meta=rho_sel, rho_non=rho_non, curves=dict(all=c_all, non_meta=c_non, meta=c_meta, reweighted=c_w, non_meta_sel_vs_all_ho=c_non_vs_all),
               rows=[{k: v for k, v in r.items() if k not in ("dc", "dp")} for r in rows]), open(f"{ST}/runs/analysis/phase15_lm_meta_check.json", "w"), ensure_ascii=False, indent=1, default=float)
print("saved runs/analysis/phase15_lm_meta_check.json")
