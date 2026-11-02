#!/usr/bin/env python3
"""phase5 §1:用"共用 before"结构重造 null,重算脆弱性四件套。

问题(方法论侧 §1.1 提出,主会话核实成立):phase3_B.py 的 null 里,每个伪 edit
各自独立采 before;而真实数据中同一 parent 下的多个 edit **共用一批 before 测量**。
共用 before 的噪声对某题是所有 edit 上的同一个常数 → 全部落在 α(题效应)上,
把 Gini / Jaccard / 留一 AUC / Var(α) 四个量同时同方向推高。

本脚本:
  (a) 报事实:旧 null 的构造(见 phase3_B.py 行内注释,本文件 §0 复述)
  (b) 重造 null:before 结构与真实数据逐字节一致
        SSB      = 16 edit 共用一次 before 抽样
        LiveMath = 按各 edit 的真实 parent 分组,组内共用、组间独立
      重算 Var(α)、Gini(宽松/严格)、Jaccard(m=10/20/40)、留一 AUC(宽松/严格)
  (c) parent 结构表(LiveMath 36 edit 有几个不同 parent、各带几个 edit)
  (d) split-half 修复:init k=8 拆 A(4)+B(4),A 建排名、B 做评估;报检出门槛
  (f) PC 5 变体与 16 自然 edit 是否共用同一批 init 作 before
预注册:超额判据沿用 phase3(比值与置换 p);k=4 口径的检出门槛用仿真给出。
"""
from __future__ import annotations
import glob, json, math, os, random, statistics

ST = "/remote-home/ziyesong/SkillTriage"
rng = random.Random(911)
R_NULL = 200          # null 复本数(比 phase3 的 40 更多,因为这次要定分支)
DIRTY = {'1563','191-40','24-23','269-44','280-17','302-1','34210','37229','38703','38823',
         '42216','42515','47842','50521','50952','52575','53449','567-21','57590','59794','7665','82-38'}


# ─────────────── 数据 ───────────────
def labels(run, n):
    s = f"{n:04d}"
    p = f"{ST}/runs/labels/edit_{s}.json" if run == "r1" else f"{ST}/runs/labels/{run}_edit_{s}.json"
    return json.load(open(p))["tasks"]


def parent_map(run):
    """(run,n) -> parent 标识(rerun tag 风格);accept 才换 parent"""
    cur = "init"
    out = {}
    for f in sorted(glob.glob(f"{ST}/runs/evolve_{run}/steps/step_*/step_record.json")):
        rec = json.load(open(f)); n = rec["step"]
        out[n] = cur
        if rec["action"].startswith("accept"):
            cur = f"{run}_step{n}"
    return out


def build(bench):
    """→ tasks, edits, D[e][t]=Δ, B[e][t]=before_rate, group[e]=parent 键"""
    if bench == "ssb":
        edits = [("ssb", n) for n in (1, 3, 4, 5, 6)] + [("ssb2", n) for n in range(1, 12)]
        excl = DIRTY
        group = {e: "ssb_init" for e in edits}          # 全部以 init 为 parent
    else:
        edits = [(r, n) for r in ("r1", "r2", "r3") for n in range(1, 13)]
        excl = set()
        pm = {r: parent_map(r) for r in ("r1", "r2", "r3")}
        group = {(r, n): f"{r}:{pm[r][n]}" for (r, n) in edits}
    D, B, tasks = {}, {}, None
    for e in edits:
        lab = labels(*e)
        D[e] = {str(t["id"]): t["delta"] for t in lab if str(t["id"]) not in excl}
        B[e] = {str(t["id"]): int(t["pass_before"].split("/")[0]) / 8 for t in lab if str(t["id"]) not in excl}
        ts = set(D[e]); tasks = ts if tasks is None else (tasks & ts)
    return sorted(tasks), edits, D, B, group


# ─────────────── 统计量 ───────────────
def var(xs):
    m = sum(xs) / len(xs)
    return sum((x - m) ** 2 for x in xs) / len(xs)


def gini(vals):
    v = sorted(vals); n = len(v); s = sum(v)
    if s == 0: return 0.0
    return sum((2 * (i + 1) - n - 1) * x for i, x in enumerate(v)) / (n * s)


def auc(scores, lab01):
    pairs = sorted(zip(scores, lab01))
    n1 = sum(lab01); n0 = len(lab01) - n1
    if n1 == 0 or n0 == 0: return None
    ranks = {}; i = 0
    while i < len(pairs):
        j = i
        while j < len(pairs) and pairs[j][0] == pairs[i][0]: j += 1
        r = (i + j + 1) / 2
        for k in range(i, j): ranks[k] = r
        i = j
    s1 = sum(ranks[k] for k, (_, l) in enumerate(pairs) if l)
    return (s1 - n1 * (n1 + 1) / 2) / (n1 * n0)


def four_stats(tasks, edit_keys, Dmat):
    """Dmat[e][t] → 四个量"""
    E = len(edit_keys)
    a_hat = [sum(Dmat[e][t] for e in edit_keys) / E for t in tasks]
    mu = sum(a_hat) / len(a_hat)
    v_alpha = var([x - mu for x in a_hat])
    loose = [sum(1 for e in edit_keys if Dmat[e][t] < 0) for t in tasks]
    strict = [sum(1 for e in edit_keys if Dmat[e][t] <= -0.25) for t in tasks]
    jac = {}
    for m in (10, 20, 40):
        js = []
        for i in range(E):
            wi = set(sorted(tasks, key=lambda t: Dmat[edit_keys[i]][t])[:m])
            for j in range(i + 1, E):
                wj = set(sorted(tasks, key=lambda t: Dmat[edit_keys[j]][t])[:m])
                js.append(len(wi & wj) / len(wi | wj))
        jac[m] = sum(js) / len(js)
    loo_l, loo_s = [], []
    for i, e in enumerate(edit_keys):
        freq = {t: sum(1 for j, e2 in enumerate(edit_keys) if j != i and Dmat[e2][t] < 0) for t in tasks}
        sc = [freq[t] for t in tasks]
        a1 = auc(sc, [1 if Dmat[e][t] < 0 else 0 for t in tasks])
        a2 = auc(sc, [1 if Dmat[e][t] <= -0.25 else 0 for t in tasks])
        if a1 is not None: loo_l.append(a1)
        if a2 is not None: loo_s.append(a2)
    return dict(var_alpha=v_alpha, gini_loose=gini(loose), gini_strict=gini(strict),
                jaccard={str(k): v for k, v in jac.items()},
                loo_auc_loose=sum(loo_l) / len(loo_l) if loo_l else None,
                loo_auc_strict=sum(loo_s) / len(loo_s) if loo_s else None)


def draw(p, k=8):
    return sum(rng.random() < p for _ in range(k)) / k


def null_replica(tasks, edits, group, pool, shared: bool):
    """shared=True:同 group 内共用一次 before 抽样(复刻真实结构)
       shared=False:每个 edit 各自独立采 before(= phase3 旧 null)"""
    M = {}
    if shared:
        bef = {}
        for g in set(group.values()):
            bef[g] = {t: draw(pool[t]) for t in tasks}
        for e in edits:
            b = bef[group[e]]
            M[e] = {t: draw(pool[t]) - b[t] for t in tasks}
    else:
        for e in edits:
            M[e] = {t: draw(pool[t]) - draw(pool[t]) for t in tasks}
    return M


def run_bench(bench, out):
    tasks, edits, D, B, group = build(bench)
    E, T = len(edits), len(tasks)
    # 真实基率:用共用 before 的那一批观测(SSB 全同;LiveMath 取各 edit 自己的 parent 观测均值)
    pool = {t: sum(B[e][t] for e in edits) / E for t in tasks}
    real = four_stats(tasks, edits, D)
    out["n_edits"], out["n_tasks"] = E, T
    out["parent_structure"] = {g: sum(1 for e in edits if group[e] == g)
                               for g in sorted(set(group.values()))}
    out["n_distinct_parents"] = len(set(group.values()))
    out["real"] = {k: (round(v, 4) if isinstance(v, float) else
                       {kk: round(vv, 4) for kk, vv in v.items()} if isinstance(v, dict) else v)
                   for k, v in real.items()}
    # 两种 null
    for tag, shared in (("null_independent_before(phase3 旧)", False),
                        ("null_shared_before(修正)", True)):
        reps = [four_stats(tasks, edits, null_replica(tasks, edits, group, pool, shared))
                for _ in range(R_NULL)]
        def agg(key, sub=None):
            vals = [(r[key][sub] if sub else r[key]) for r in reps if (r[key] is not None)]
            return vals
        summ = {}
        for key in ("var_alpha", "gini_loose", "gini_strict", "loo_auc_loose", "loo_auc_strict"):
            vals = agg(key)
            obs = real[key]
            p = (1 + sum(v >= obs for v in vals)) / (len(vals) + 1)
            summ[key] = dict(null_mean=round(sum(vals) / len(vals), 4),
                             null_sd=round(statistics.pstdev(vals), 4),
                             obs=round(obs, 4),
                             ratio=round(obs / (sum(vals) / len(vals)), 3) if sum(vals) else None,
                             p_perm=round(p, 4))
        for m in ("10", "20", "40"):
            vals = agg("jaccard", m)
            obs = real["jaccard"][m]
            p = (1 + sum(v >= obs for v in vals)) / (len(vals) + 1)
            summ[f"jaccard_m{m}"] = dict(null_mean=round(sum(vals) / len(vals), 4),
                                         null_sd=round(statistics.pstdev(vals), 4),
                                         obs=round(obs, 4),
                                         ratio=round(obs / (sum(vals) / len(vals)), 3),
                                         p_perm=round(p, 4))
        out[tag] = summ
    # 解析预期(方法论侧 §1.2 的推导)
    sig2 = sum(pool[t] * (1 - pool[t]) / 8 for t in tasks) / T
    out["analytic"] = dict(
        sigma2_one_side=round(sig2, 5),
        var_noise_delta=round(2 * sig2, 5),
        expected_var_alpha_independent=round(2 * sig2 / E, 5),
        expected_var_alpha_shared=round(sig2 / E + sig2, 5),
        note="独立 before 的 null:2σ²/E;共用 before:σ²/E + σ²(题级常数不被 E 平均掉)")
    return tasks, edits, D, B, group, pool


# ─────────────── (d) split-half ───────────────
def kdir_flags(tag):
    out = {}
    for f in sorted(glob.glob(f"{ST}/runs/rerun/{tag}/k*/results.jsonl")):
        for l in open(f):
            r = json.loads(l); out.setdefault(str(r["id"]), []).append(
                1 if str(r.get("hard")) in ("1", "1.0") else 0)
    return out


def split_half(out):
    tasks, edits, D, B, group = build("ssb")
    flags = kdir_flags("ssb_init")
    flags = {t: v for t, v in flags.items() if len(v) == 8 and t in set(tasks)}
    tasks = sorted(flags)
    # after 侧每个 edit 的通过次数:由 Δ 与 before 还原
    after = {e: {t: round((D[e][t] + B[e][t]) * 8) for t in tasks} for e in edits}
    E = len(edits)
    def one_split():
        idx = list(range(8)); rng.shuffle(idx)
        A, Bh = idx[:4], idx[4:]
        bA = {t: sum(flags[t][i] for i in A) / 4 for t in tasks}
        bB = {t: sum(flags[t][i] for i in Bh) / 4 for t in tasks}
        # 排名用 A 当 before;评估用 B 当 before
        rank_drop = {t: sum(1 for e in edits if after[e][t] / 8 - bA[t] < 0) for t in tasks}
        aucs = []
        for i, e in enumerate(edits):
            freq = {t: sum(1 for j, e2 in enumerate(edits) if j != i and after[e2][t] / 8 - bA[t] < 0)
                    for t in tasks}
            lab = [1 if after[e][t] / 8 - bB[t] < 0 else 0 for t in tasks]
            a = auc([freq[t] for t in tasks], lab)
            if a is not None: aucs.append(a)
        return sum(aucs) / len(aucs), gini([rank_drop[t] for t in tasks])
    obs = [one_split() for _ in range(20)]
    auc_obs = sum(x for x, _ in obs) / len(obs)
    # null:同 split-half 口径,但 after 由基率重采(无真实题效应)
    pool = {t: sum(flags[t]) / 8 for t in tasks}
    def one_null():
        idx = list(range(8)); rng.shuffle(idx)
        A, Bh = idx[:4], idx[4:]
        f2 = {t: [1 if rng.random() < pool[t] else 0 for _ in range(8)] for t in tasks}
        bA = {t: sum(f2[t][i] for i in A) / 4 for t in tasks}
        bB = {t: sum(f2[t][i] for i in Bh) / 4 for t in tasks}
        aft = {e: {t: draw(pool[t]) for t in tasks} for e in edits}
        aucs = []
        for i, e in enumerate(edits):
            freq = {t: sum(1 for j, e2 in enumerate(edits) if j != i and aft[e2][t] - bA[t] < 0)
                    for t in tasks}
            lab = [1 if aft[e][t] - bB[t] < 0 else 0 for t in tasks]
            a = auc([freq[t] for t in tasks], lab)
            if a is not None: aucs.append(a)
        return sum(aucs) / len(aucs)
    nulls = [one_null() for _ in range(60)]
    nm = sum(nulls) / len(nulls)
    p = (1 + sum(v >= auc_obs for v in nulls)) / (len(nulls) + 1)
    # 检出门槛:注入已知强度的题效应,看多大才能显著
    def power_at(eff):
        hits = 0
        for _ in range(20):
            f2 = {t: [1 if rng.random() < pool[t] else 0 for _ in range(8)] for t in tasks}
            idx = list(range(8)); rng.shuffle(idx); A, Bh = idx[:4], idx[4:]
            bA = {t: sum(f2[t][i] for i in A) / 4 for t in tasks}
            bB = {t: sum(f2[t][i] for i in Bh) / 4 for t in tasks}
            frag = set(sorted(tasks, key=lambda t: -pool[t])[:int(len(tasks) * 0.15)])
            aft = {e: {t: draw(max(0.0, pool[t] - (eff if t in frag else 0.0))) for t in tasks} for e in edits}
            aucs = []
            for i, e in enumerate(edits):
                freq = {t: sum(1 for j, e2 in enumerate(edits) if j != i and aft[e2][t] - bA[t] < 0) for t in tasks}
                lab = [1 if aft[e][t] - bB[t] < 0 else 0 for t in tasks]
                a = auc([freq[t] for t in tasks], lab)
                if a is not None: aucs.append(a)
            if sum(aucs) / len(aucs) >= sorted(nulls)[int(len(nulls) * 0.95)]: hits += 1
        return hits / 20
    thresholds = {f"{e:.2f}": power_at(e) for e in (0.0, 0.10, 0.20, 0.30)}
    out["split_half"] = dict(
        n_tasks=len(tasks), n_splits=20,
        loo_auc_obs=round(auc_obs, 4), null_mean=round(nm, 4),
        null_p95=round(sorted(nulls)[int(len(nulls) * 0.95)], 4), p_perm=round(p, 4),
        detection_power=thresholds,
        note="排名用 init 的 A 半(k=4)当 before,评估用 B 半(k=4);两侧噪声独立,共用 before 伪影消失。"
             "power 表 = 在 15% 的题上注入指定幅度的真实掉分时的检出率")


# ─────────────── (f) PC 与自然 edit 是否共用 before ───────────────
def pc_check(out):
    info = {}
    for tag in ("ssb_init", "ssb_init_t05", "pc_del_1", "pc_del_5"):
        fs = sorted(glob.glob(f"{ST}/runs/rerun/{tag}/k*/results.jsonl"))
        info[tag] = dict(n_kdirs=len(fs), exists=bool(fs))
    lab_nat = json.load(open(f"{ST}/runs/labels/ssb2_edit_0009.json"))["tasks"]
    nat_before = {str(t["id"]): t["pass_before"] for t in lab_nat}
    init_cnt = {}
    for f in sorted(glob.glob(f"{ST}/runs/rerun/ssb_init/k*/results.jsonl")):
        for l in open(f):
            r = json.loads(l); tid = str(r["id"])
            a, b = init_cnt.get(tid, (0, 0))
            init_cnt[tid] = (a + (1 if str(r.get("hard")) in ("1", "1.0") else 0), b + 1)
    match = sum(1 for t, v in nat_before.items()
                if t in init_cnt and v == f"{init_cnt[t][0]}/{init_cnt[t][1]}")
    out["pc_vs_natural_before"] = dict(
        tags=info,
        natural_before_equals_ssb_init=f"{match}/{len(nat_before)}",
        pc_screen_before="runs/rerun/ssb_init(T=0.7) —— 与自然 edit 同一批",
        pc_final_before="runs/pcfinal/init_full(24 次 fresh, T=0.5) + runs/rerun/ssb_init_t05 —— 独立",
        verdict=("PC 的 k=8 筛查层与 16 个自然 edit 共用同一批 ssb_init before;"
                 "PC 的定案层(k=32/64)用独立重采,不共用。"
                 "故 phase3 §4(d) 的'跨类型一致性'若基于 k=8 层,伪影风险成立;"
                 "基于 k=64 定案层的 54274(38/64→22/64)不受影响。"))


def main():
    os.makedirs(f"{ST}/runs/analysis/phase5", exist_ok=True)
    res = {"criteria": {
        "shared_before_null": "同 parent 组内共用一次 before 抽样,组间独立;与真实数据结构一致",
        "old_null": "phase3_B.py:每个伪 edit 各自独立采 before(本轮判定为错误设定)"}}
    for bench in ("ssb", "lm"):
        res[bench] = {}
        run_bench(bench, res[bench])
        print(f"\n===== {bench.upper()} (E={res[bench]['n_edits']}, T={res[bench]['n_tasks']}, "
              f"parents={res[bench]['n_distinct_parents']}) =====")
        print("  parent 结构:", res[bench]["parent_structure"])
        print("  解析预期:", json.dumps(res[bench]["analytic"], ensure_ascii=False))
        for tag in ("null_independent_before(phase3 旧)", "null_shared_before(修正)"):
            print(f"  --- {tag}")
            for k, v in res[bench][tag].items():
                print(f"      {k}: obs={v['obs']} null={v['null_mean']}±{v['null_sd']} "
                      f"ratio={v['ratio']} p={v['p_perm']}")
    split_half(res["ssb"])
    print("\n===== split-half (§1.3d) =====")
    print(" ", json.dumps(res["ssb"]["split_half"], ensure_ascii=False))
    pc_check(res)
    print("\n===== PC vs 自然 before (§1.3f) =====")
    print(" ", json.dumps(res["pc_vs_natural_before"], ensure_ascii=False))
    json.dump(res, open(f"{ST}/runs/analysis/phase5/shared_before_null.json", "w"),
              ensure_ascii=False, indent=1)
    print("\nsaved runs/analysis/phase5/shared_before_null.json")


if __name__ == "__main__":
    main()
