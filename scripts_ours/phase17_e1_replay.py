#!/usr/bin/env python3
"""E1 零成本回放:终点改用 val k=8 重判挑 best-of-chain,比终点态在 held-out 上好多少;并报"选对率"(k=8 选出的态是不是 held-out 最好的)。
链状态 = init + 接受态(Phase 16 zero.json 的 pairs 里出现的 tag);val 真值 = runs/ksweep/sq/<tag>/k*(32 次 draw);held-out = runs/ksweep/sqho/<tag>/k*(test 400 × 8)。
重抽 2000 次:每个态从 32 次 draw 里有放回抽 8 次取均值 → argmax(平局取靠后的态,与 SkillOpt best_skill 的 > 规则一致:只有严格更高才换)。"""
import json, glob, os, collections, numpy as np
ST = "/remote-home/ziyesong/SkillTriage"; rng = np.random.default_rng(1)
def draws(bench, tag):
    per = collections.defaultdict(list)
    for f in sorted(glob.glob(f"{ST}/runs/ksweep/{bench}/{tag}/k*/results.jsonl")):
        for l in open(f): r = json.loads(l); per[str(r["id"])].append(1 if str(r.get("hard", "0")).strip() in ("1", "1.0", "True") else 0)
    return per
z = json.load(open(f"{ST}/runs/analysis/phase16/zero.json"))["sq_accum"]["pairs"]
chains = {}
for p in z:
    chains.setdefault(p["chain"], set()).update([p["a"], p["b"]])
out = {}
for cn, tags in chains.items():
    order = sorted(tags, key=lambda t: (t != "init", t)); ho = {}; vd = {}
    for t in order:
        h = draws("sqho", t); ho[t] = 100 * np.mean([np.mean(v) for v in h.values()]) if h else None
        d = draws("sq", t); vd[t] = np.array([v for v in d.values()], dtype=np.int8) if d else None
    order = [t for t in order if ho[t] is not None and vd[t] is not None]
    end = order[-1]; best_true = max(order, key=lambda t: ho[t])
    # 重抽:k=8 val 均值选态
    R = 2000; picks = collections.Counter(); gain = []
    mats = {t: vd[t] for t in order}
    for _ in range(R):
        sc = {}
        for t in order:
            D = mats[t]; idx = rng.integers(0, D.shape[1], size=(D.shape[0], 8)); sc[t] = D[np.arange(D.shape[0])[:, None], idx].mean()
        pick = order[0]
        for t in order[1:]:
            if sc[t] > sc[pick]: pick = t   # 严格 >:后来的态只有更高才换(SkillOpt best_skill 规则)
        picks[pick] += 1; gain.append(ho[pick] - ho[end])
    # k=1 口径(原版 best_skill):同样重抽但每态 1 次
    picks1 = collections.Counter(); gain1 = []
    for _ in range(R):
        sc = {t: mats[t][np.arange(mats[t].shape[0]), rng.integers(0, mats[t].shape[1], size=mats[t].shape[0])].mean() for t in order}
        pick = order[0]
        for t in order[1:]:
            if sc[t] > sc[pick]: pick = t
        picks1[pick] += 1; gain1.append(ho[pick] - ho[end])
    out[cn] = dict(states=order, heldout={t: round(ho[t], 2) for t in order}, endpoint=end, true_best=best_true, true_best_minus_end=round(ho[best_true] - ho[end], 2),
                   k8=dict(pick_dist={t: picks[t] / R for t in order}, p_pick_true_best=picks[best_true] / R, exp_gain_vs_end=round(float(np.mean(gain)), 2)),
                   k1=dict(p_pick_true_best=picks1[best_true] / R, exp_gain_vs_end=round(float(np.mean(gain1)), 2)))
    print(f"=== {cn}: {len(order)} 态;held-out − init: " + ", ".join(f"{t.split('_')[-1]}:{ho[t]-ho['init']:+.2f}" for t in order) + f"\n  终点 {end}(−init {ho[end]-ho['init']:+.2f});真最好 {best_true}(比终点 {ho[best_true]-ho[end]:+.2f}pp)\n  k=8 重判:选中真最好的概率 {picks[best_true]/R:.2f},期望 held-out 增益(vs 终点){np.mean(gain):+.2f}pp;选态分布 " + ", ".join(f"{t.split('_')[-1]}:{picks[t]/R:.2f}" for t in order if picks[t]) + f"\n  k=1(原版 best_skill 口径):选对率 {picks1[best_true]/R:.2f},期望增益 {np.mean(gain1):+.2f}pp;随机选的选对率 = 1/{len(order)} = {1/len(order):.2f}")
json.dump(out, open(f"{ST}/runs/analysis/phase17_e1_replay.json", "w"), indent=1); print("→ runs/analysis/phase17_e1_replay.json")
