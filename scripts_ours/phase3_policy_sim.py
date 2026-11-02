#!/usr/bin/env python3
"""§5 前置:回溯政策仿真(零算力)。用 52 个 gated edit 的全量 k=8 数据,
在同预算下模拟三种 gate 验证政策的决策质量,预注册 live A/B 的 B 组规则。

政策(预算 = 该 bench 实际 gate 预算:SSB 40 / LiveMath 17 个 after 侧 rollout):
  A  标准 gate:随机 budget 题 × 1 rollout,accept ⟺ 样本均值 > parent 已知均值(同题)
  B  分配式:⌊budget/4⌋ 个 editor L0 fix 点名 ×2 + 其余预算给 top 脆弱题 ×2;
     accept ⟺ Σ_t (sampled_after_rate − parent_rate) > 0(靶向净估计)
  B' 纯脆弱性:全部预算给 top 脆弱题 ×2,同规则(§5 的退化形态)
  O  oracle 上限:accept ⟺ 真 meanΔ > 0(界)
真值 = phase3_A 的分类(FR/CR/未定)与全量 meanΔ。抽样 = 每题从 8 条记录 rollout
无放回抽取(超几何);parent rate 视为已知历史(两政策同)。脆弱性排名 leave-current-out。
每 edit × 政策 × 200 次 Monte Carlo。SSB 剔 22 污染题。
"""
from __future__ import annotations
import glob, json, os, random

ST = "/remote-home/ziyesong/SkillTriage"
rng = random.Random(61)
N_SIM = 200
DIRTY = {'1563','191-40','24-23','269-44','280-17','302-1','34210','37229','38703','38823',
         '42216','42515','47842','50521','50952','52575','53449','567-21','57590','59794','7665','82-38'}


def labels(run, n):
    s = f"{n:04d}"
    p = f"{ST}/runs/labels/edit_{s}.json" if run == "r1" else f"{ST}/runs/labels/{run}_edit_{s}.json"
    return json.load(open(p))["tasks"]


def bench_cfg(bench):
    if bench == "livemath":
        return dict(edits=[(r, n) for r in ("r1", "r2", "r3") for n in range(1, 13)],
                    budget=17, mandir="ladder", excl=set())
    return dict(edits=[("ssb", n) for n in (1, 3, 4, 5, 6)] + [("ssb2", n) for n in range(1, 12)],
                budget=40, mandir="ladder_ssb", excl=DIRTY)


def load(bench):
    C = bench_cfg(bench)
    data = {}
    truth = {}
    fr_json = json.load(open(f"{ST}/runs/analysis/phase3/false_rejection_{bench}.json"))
    cls = {r["edit"]: (r["cls"], r["mean_delta_pp"]) for r in fr_json["rows"]}
    for run, n in C["edits"]:
        rows = {}
        for t in labels(run, n):
            tid = str(t["id"])
            if tid in C["excl"]: continue
            b = int(t["pass_before"].split("/")[0]); a = int(t["pass_after"].split("/")[0])
            rows[tid] = (b, a)   # counts of 8
        man = json.load(open(f"{ST}/runs/manifests/{C['mandir']}/{run}_{n:04d}_L0.json"))
        # fix 点名按采样计数排序(majority 优先)
        cnt = {}
        for s in man["samples"]:
            for x in map(str, s.get("expected_fixes", [])):
                if x in rows: cnt[x] = cnt.get(x, 0) + 1
        fixes = [t for t, _ in sorted(cnt.items(), key=lambda kv: -kv[1])]
        data[(run, n)] = dict(rows=rows, fixes=fixes)
        truth[(run, n)] = cls[f"{run}#{n}"]
    # 掉分频次(for leave-one-out 脆弱性)
    dropc = {}
    for e, d in data.items():
        for tid, (b, a) in d["rows"].items():
            dropc.setdefault(tid, {})[e] = (1 if a < b else 0) + (10 if a - b <= -2 else 0)
    return C, data, truth, dropc


def frag_rank(dropc, exclude_edit, universe):
    sc = {t: sum(v for e, v in dropc.get(t, {}).items() if e != exclude_edit) for t in universe}
    return sorted(universe, key=lambda t: -sc[t])


def draw_rate(count8, k):
    """从 8 条记录里无放回抽 k 条,返回抽中通过率"""
    picks = rng.sample([1] * count8 + [0] * (8 - count8), k)
    return sum(picks) / k


def simulate(bench):
    C, data, truth, dropc = load(bench)
    budget = C["budget"]
    n_fix = max(1, budget // 4)          # B:fix 题数(每题 2 rollout)
    n_frag_B = max(1, (budget - 2 * n_fix) // 2)
    n_frag_Bp = max(1, budget // 2)      # B':纯脆弱
    res = {}
    for e, d in data.items():
        rows = d["rows"]; ids = list(rows)
        parent_rate = {t: rows[t][0] / 8 for t in ids}
        frag = frag_rank(dropc, e, ids)
        fix_t = d["fixes"][:n_fix]
        fill = [t for t in frag if t not in fix_t]
        fix_t = fix_t + fill[:n_fix - len(fix_t)]           # 点名不足用脆弱题补齐
        frag_B = [t for t in frag if t not in fix_t][:n_frag_B]
        frag_Bp = frag[:n_frag_Bp]
        acc = {p: 0 for p in ("A", "B", "Bp")}
        for _ in range(N_SIM):
            # A:随机 budget 题 × 1
            samp = rng.sample(ids, min(budget, len(ids)))
            sa = sum(draw_rate(rows[t][1], 1) for t in samp) / len(samp)
            pa = sum(parent_rate[t] for t in samp) / len(samp)
            acc["A"] += (sa > pa)
            # B:fix×2 + frag×2,净靶向估计
            est = sum(draw_rate(rows[t][1], 2) - parent_rate[t] for t in fix_t + frag_B)
            acc["B"] += (est > 0)
            # B':纯脆弱
            est2 = sum(draw_rate(rows[t][1], 2) - parent_rate[t] for t in frag_Bp)
            acc["Bp"] += (est2 > 0)
        cls, mdpp = truth[e]
        res[f"{e[0]}#{e[1]}"] = dict(cls=cls, mean_delta_pp=mdpp,
                                     p_accept={p: round(v / N_SIM, 3) for p, v in acc.items()},
                                     oracle=1 if mdpp > 0 else 0)
    return res, dict(budget=budget, n_fix=n_fix, n_frag_B=n_frag_B, n_frag_Bp=n_frag_Bp)


def score(res):
    """决策质量:确定类上的准确率 + 期望 regret(pp)"""
    out = {}
    for p in ("A", "B", "Bp"):
        correct = tot = 0
        regret = 0.0
        for e, r in res.items():
            pa = r["p_accept"][p]
            if r["cls"] in ("false_rejection", "correct_accept"):      # 真值为正:该收
                tot += 1; correct += pa
                regret += (1 - pa) * r["mean_delta_pp"]                # 没收到的正效应
            elif r["cls"] in ("correct_rejection", "false_acceptance"):  # 真值为负:该拒
                tot += 1; correct += (1 - pa)
                regret += pa * (-r["mean_delta_pp"])                   # 收进来的负效应
        out[p] = dict(acc_on_determined=round(correct / tot, 3) if tot else None,
                      expected_regret_pp=round(regret, 2), n_determined=tot)
    return out


def main():
    all_out = {}
    for bench in ("livemath", "ssb"):
        res, cfg = simulate(bench)
        sc = score(res)
        # 误杀救援率(LiveMath 的 3 个 FR)
        rescue = {e: r["p_accept"] for e, r in res.items() if r["cls"] == "false_rejection"}
        all_out[bench] = dict(config=cfg, per_edit=res, policy_scores=sc, fr_rescue=rescue)
        print(f"== {bench} (budget={cfg['budget']}, B: {cfg['n_fix']}fix×2+{cfg['n_frag_B']}frag×2, B': {cfg['n_frag_Bp']}frag×2)")
        print(f"   决策质量: {sc}")
        print(f"   误杀救援 p_accept: {rescue}", flush=True)
    json.dump(all_out, open(f"{ST}/runs/analysis/phase3/policy_sim.json", "w"), ensure_ascii=False, indent=1)
    print("saved runs/analysis/phase3/policy_sim.json")


if __name__ == "__main__":
    main()
