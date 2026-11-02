#!/usr/bin/env python3
"""phase7 §1(腿三):gate 的验证预算花在了"能不能动"的题上?(零算力)

§1.2 掉分余地
    一道题能不能被测出掉分,取决于它现在过不过。
    掉分余地 = Σ p̂ over split(能被测出掉分的期望题数)
    修复余地 = Σ (1−p̂)
    单次配对采样出现 discordant 的概率 = p_b(1−p_a) + (1−p_b)p_a;检测掉分一侧主导项是 p_b。

    **数据来源说明(重要)**:selection split(valid_seen)与 held-out test **完全不相交**
    (实测 LiveMath 0/17、SSB 0/40 重叠),所以不能用 runs/rerun/init 的 k=8 来估它。
    改用 selection_eval 自身的测量池:LiveMath 每题 35 次、SSB 每题 16 次(来自各步的
    selection_eval,**不同 step 用的是不同 skill**,故这是"该题在进化中的典型通过率",
    正是 gate 面对的那个量)。另报 baseline(init skill)口径作对照:LiveMath k=3、SSB k=2。

§1.3 四臂留一仿真
    从 held-out 里按各规则选同样题数当"模拟 gate",用**其余**题当真值,
    比较各臂判对 accept/reject 的准确率。脆弱性排名只用**其他** edit 算(留一,避免循环)。
    四臂:随机 / top-N 历史掉分频次 / top-N 掉分余地 / top-N base rate 最接近 0.5(对照)。
    **开跑前先算检出门槛**(见 detectability 段)。
"""
from __future__ import annotations
import collections, glob, json, os, random, statistics

ST = "/remote-home/ziyesong/SkillTriage"
rng = random.Random(7071)
DIRTY = {'1563','191-40','24-23','269-44','280-17','302-1','34210','37229','38703','38823',
         '42216','42515','47842','50521','50952','52575','53449','567-21','57590','59794','7665','82-38'}
BENCH = {
    "livemath": dict(chains=("r1", "r2", "r3"), n_sel=17, excl=set(),
                     edits=[(r, n) for r in ("r1", "r2", "r3") for n in range(1, 13)]),
    "ssb": dict(chains=("ssb", "ssb2"), n_sel=40, excl=DIRTY,
                edits=[("ssb", n) for n in (1, 3, 4, 5, 6)] + [("ssb2", n) for n in range(1, 12)]),
}


def sel_pool(chains):
    """selection split 逐题:(通过次数, 总次数) —— 汇总各步 selection_eval"""
    per = collections.defaultdict(list)
    for run in chains:
        for f in sorted(glob.glob(f"{ST}/runs/evolve_{run}/steps/step_*/selection_eval/results.jsonl")):
            for l in open(f):
                r = json.loads(l); per[str(r["id"])].append(int(float(r["hard"])))
    return {t: (sum(v), len(v)) for t, v in per.items()}


def sel_baseline(chains):
    per = collections.defaultdict(list)
    for run in chains:
        for f in glob.glob(f"{ST}/runs/evolve_{run}/selection_eval_baseline/results.jsonl"):
            for l in open(f):
                r = json.loads(l); per[str(r["id"])].append(int(float(r["hard"])))
    return {t: (sum(v), len(v)) for t, v in per.items()}


def labels(run, n):
    s = f"{n:04d}"
    p = f"{ST}/runs/labels/edit_{s}.json" if run == "r1" else f"{ST}/runs/labels/{run}_edit_{s}.json"
    return json.load(open(p))["tasks"]


def heldout_rates(bench):
    """held-out 逐题 before 通过率(取第一个 edit 的 pass_before,同 parent 组内一致)"""
    C = BENCH[bench]
    run, n = C["edits"][0]
    return {str(t["id"]): int(t["pass_before"].split("/")[0]) / 8
            for t in labels(run, n) if str(t["id"]) not in C["excl"]}


def headroom(bench, out):
    C = BENCH[bench]
    pool = sel_pool(C["chains"]); base = sel_baseline(C["chains"])
    ho = heldout_rates(bench)
    def summarize(cnt, label):
        p = {t: a / b for t, (a, b) in cnt.items()}
        drop = sum(p.values()); fix = sum(1 - v for v in p.values())
        k = list(cnt.values())[0][1]
        dist = collections.Counter(round(v * k) for v in p.values())
        return dict(source=label, n_tasks=len(p), k_per_task=k,
                    pass_count_dist={str(i): dist.get(i, 0) for i in range(k + 1) if dist.get(i, 0)},
                    drop_headroom=round(drop, 2), fix_headroom=round(fix, 2),
                    mean_pass_rate=round(drop / len(p), 4))
    s_pool = summarize(pool, f"selection split 测量池({C['chains']} 各步,跨 skill)")
    s_base = summarize(base, "selection split baseline(init skill)")
    # 对照 A:整个 held-out 的均值(按同样题数折算)
    N = C["n_sel"]
    ho_mean = sum(ho.values()) / len(ho)
    # 对照 B:按 p̂ 从高到低挑同样题数的上界(用 held-out 的 p̂,因为 split 是从同一池子选的)
    top = sorted(ho.values(), reverse=True)[:N]
    out["headroom"] = dict(
        note="selection split 与 held-out test 不相交,故 split 的 p̂ 来自 selection_eval 自身测量池",
        selection_pooled=s_pool, selection_baseline=s_base,
        control_A_heldout=dict(n_tasks=len(ho), mean_pass_rate=round(ho_mean, 4),
                               drop_headroom_if_N_random=round(ho_mean * N, 2)),
        control_B_best_possible=dict(n_picked=N, drop_headroom=round(sum(top), 2),
                                     note="从 held-out 按 p̂ 降序挑 N 题的上界"),
        capture_ratio_pooled=round(s_pool["drop_headroom"] / sum(top), 3),
        capture_ratio_baseline=round(s_base["drop_headroom"] / sum(top), 3))
    h = out["headroom"]
    print(f"\n=== {bench} §1.2 掉分余地 ===")
    print(f"  split 测量池({s_pool['k_per_task']}次/题): 掉分余地 {s_pool['drop_headroom']}/{N} 题, "
          f"修复余地 {s_pool['fix_headroom']}, 平均通过率 {s_pool['mean_pass_rate']}")
    print(f"    通过次数分布 {s_pool['pass_count_dist']}")
    print(f"  split baseline(init): 掉分余地 {s_base['drop_headroom']}/{N}, 平均通过率 {s_base['mean_pass_rate']}")
    print(f"  对照A held-out 均值 {h['control_A_heldout']['mean_pass_rate']} → 随机挑 {N} 题期望 {h['control_A_heldout']['drop_headroom_if_N_random']}")
    print(f"  对照B 最优挑选上界 {h['control_B_best_possible']['drop_headroom']}")
    print(f"  ⇒ 捕获率:测量池口径 {h['capture_ratio_pooled']}, baseline 口径 {h['capture_ratio_baseline']}")


# ---------------- §1.3 四臂留一仿真 ----------------
def loo_sim(bench, out, N_SIM=200):
    C = BENCH[bench]; E = C["edits"]
    N = C["n_sel"]
    D, B = {}, {}
    tasks = None
    for e in E:
        lab = labels(*e)
        D[e] = {str(t["id"]): t["delta"] for t in lab if str(t["id"]) not in C["excl"]}
        B[e] = {str(t["id"]): int(t["pass_before"].split("/")[0]) / 8
                for t in lab if str(t["id"]) not in C["excl"]}
        s = set(D[e]); tasks = s if tasks is None else (tasks & s)
    tasks = sorted(tasks)
    truth = {e: (sum(D[e][t] for t in tasks) / len(tasks) > 0) for e in E}  # 真值:整体 Δ>0 该收
    def arm_pick(e, rule):
        base = {t: B[e][t] for t in tasks}
        if rule == "random":
            return rng.sample(tasks, N)
        if rule == "headroom":                       # p̂ 最高
            return sorted(tasks, key=lambda t: -base[t])[:N]
        if rule == "mid_base":                       # base rate 最接近 0.5(对照)
            return sorted(tasks, key=lambda t: abs(base[t] - 0.5))[:N]
        if rule == "fragility":                      # 留一:只用其他 edit 的掉分频次
            freq = {t: sum(1 for e2 in E if e2 != e and D[e2][t] < 0) for t in tasks}
            return sorted(tasks, key=lambda t: -freq[t])[:N]
    def draw(p, k=1):
        return sum(rng.random() < p for _ in range(k)) / k
    res = {}
    for rule in ("random", "headroom", "fragility", "mid_base"):
        acc = []
        for e in E:
            picks = arm_pick(e, rule)
            hit = 0
            for _ in range(N_SIM):
                # 模拟 gate:在选中的题上各采 1 次(与现行 gate 同预算),比较候选 vs parent
                d = 0.0
                for t in picks:
                    pb = B[e][t]; pa = max(0.0, min(1.0, pb + D[e][t]))
                    d += draw(pa) - draw(pb)
                hit += ((d > 0) == truth[e])
            acc.append(hit / N_SIM)
        res[rule] = dict(mean_acc=round(sum(acc) / len(acc), 4),
                         sd=round(statistics.pstdev(acc), 4), n_edits=len(acc),
                         per_edit=[round(a, 3) for a in acc])
    # 检出门槛:同预算下两臂准确率差多大才可辨(基于 edit 级配对 sd)
    pairs = [(res["headroom"]["per_edit"][i] - res["random"]["per_edit"][i]) for i in range(len(E))]
    se = statistics.pstdev(pairs) / (len(pairs) ** 0.5) if len(pairs) > 1 else None
    out["loo_sim"] = dict(
        n_tasks_pool=len(tasks), n_picked=N, n_edits=len(E), n_mc=N_SIM,
        arms=res,
        detectability=dict(paired_se=round(se, 4) if se else None,
                           min_detectable_diff_80pct=round(2.8 * se, 4) if se else None,
                           note="配对(同 edit)差值的标准误;80% 功效双侧 α=0.05 约需 2.8×SE"),
        truth_note="真值 = 该 edit 在全部 held-out 上的平均 Δ>0 则应 accept")
    print(f"\n=== {bench} §1.3 四臂留一仿真(选 {N} 题,每题 1 次,{len(E)} 个 edit × {N_SIM} 次 MC) ===")
    for r in ("random", "headroom", "fragility", "mid_base"):
        print(f"  {r:10s}: 准确率 {res[r]['mean_acc']:.4f} ± {res[r]['sd']:.4f}")
    d = out["loo_sim"]["detectability"]
    print(f"  可辨门槛:配对 SE={d['paired_se']}, 80% 功效需差 ≥{d['min_detectable_diff_80pct']}")


def main():
    os.makedirs(f"{ST}/runs/analysis/phase7", exist_ok=True)
    out = {}
    for bench in ("livemath", "ssb"):
        out[bench] = {}
        headroom(bench, out[bench])
        loo_sim(bench, out[bench])
    json.dump(out, open(f"{ST}/runs/analysis/phase7/gate_headroom.json", "w"),
              ensure_ascii=False, indent=1)
    print("\nsaved runs/analysis/phase7/gate_headroom.json")


if __name__ == "__main__":
    main()
