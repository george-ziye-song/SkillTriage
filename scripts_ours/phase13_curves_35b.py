#!/usr/bin/env python3
"""phase13 §四:足迹曲线 + 准确率-粒度 在 SSB 35B 臂(init_d24 → s1 → s5)上复现;9B 臂作对照。零 GPU、描述性。"""
import json, sys, numpy as np
sys.path.insert(0, "/remote-home/ziyesong/SkillTriage/scripts_ours")
import phase9_layers as P, phase10_poscontrol as Q, phase11_granularity as G
ST = P.ST; GATE_N = 40
CHAINS = {"B(35B)": ("x3_init_d24", [("s1", 1, 1, "x3b_s1"), ("s5", 5, 2, "x3b_s5")]),
          "A(9B)": ("x3_init", [("s1", 1, 1, "x3a_s1"), ("s2", 2, 2, "x3a_s2"), ("s4", 4, 3, "x3a_s4")])}
res = {}; rng = np.random.default_rng(1313)
for name, (init, states) in CHAINS.items():
    tasks = sorted(t for t in next(iter(Q.pre(init, "ssb").values())) if t not in P.DIRTY)
    nf_d, nf_p = Q.floor_on(init, "ssb", tasks)
    v0 = G.pass_vec(init, tasks); base = 100 * v0.mean()
    print(f"\n=== {name} 链:before={init},{len(tasks)} 题;噪声底 决策 {nf_d:.4f} 过程 {nf_p:.4f};init 通过率 {base:.2f}%", flush=True)
    pts = []; vecs = {init: v0}
    for lab, steps, nacc, tag in states:
        o = Q.observed(init, tag, "ssb", tasks, n_rep=8); v = G.pass_vec(tag, tasks); vecs[tag] = v
        pts.append(dict(state=lab, steps_spent=steps, n_accepted=nacc, tag=tag, ratio_decision=round(o["decision"] / nf_d, 3), ratio_process=round(o["process"] / nf_p, 3),
                        pass_rate=round(100 * v.mean(), 3), cum_gain_pp=round(100 * (v.mean() - v0.mean()), 3)))
        print(f"  {lab}(第 {steps} 步后,累计接受 {nacc}):决策 {pts[-1]['ratio_decision']}× 过程 {pts[-1]['ratio_process']}× | 通过率 {pts[-1]['pass_rate']:.2f}%(累积 {pts[-1]['cum_gain_pp']:+.2f}pp)", flush=True)
    # 准确率-粒度:gate 40 题 × k=1 模拟
    seq = [("init", 0, 0, init)] + [(l, s, n, t) for l, s, n, t in states]
    sims = []
    for i in range(len(seq)):
        for j in range(i + 1, len(seq)):
            la, sa, na, ta = seq[i]; lb, sb, nb, tb = seq[j]
            r = G.simulate(vecs[ta], vecs[tb], 20000, rng, gate_n=GATE_N)
            d = 100 * (vecs[tb].mean() - vecs[ta].mean())
            sims.append(dict(pair=f"{la}->{lb}", gap_steps=sb - sa, gap_accepts=nb - na, true_delta_pp=round(d, 3), acc=round(r["acc"], 4), accept_rate=round(r["accept_rate"], 4), frac_pos=round(r["frac_pos"], 4)))
            print(f"  gate 模拟 {la}->{lb}(隔 {sb-sa} 步 / {nb-na} 个接受):真 Δ {d:+.2f}pp,判对率 {r['acc']:.3f},接受率 {r['accept_rate']:.3f}", flush=True)
    res[name] = dict(init=init, n_tasks=len(tasks), noise_floor=dict(decision=round(nf_d, 5), process=round(nf_p, 5)), init_pass=round(base, 3), points=pts, gate_sim=sims)
json.dump(res, open(f"{ST}/runs/analysis/phase13/curves_35b.json", "w"), ensure_ascii=False, indent=1)
print("\nP13_CURVES_DONE")
