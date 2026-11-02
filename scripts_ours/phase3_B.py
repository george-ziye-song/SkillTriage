#!/usr/bin/env python3
"""Phase 3 主实验 B:§3 方差分解 + §4 脆弱性可预测性。两 benchmark 分开。

null 组设计(写死):
  - 解析噪声 = mean[p̂b(1-p̂b)/8 + p̂a(1-p̂a)/8](plug-in,0/8 题贡献 0,下界口径,同 5_3)
  - 实测噪声 = 跨臂对(ssb: t05 vs t07 8v8;lm: init_A vs init_B 4v4,×0.5 换算至 8v8 并标注)
  - 多重 null 复本(Gini/Jaccard/α_null/AUC 基线)= 基率参数化 binomial 仿真:
    每复本对每题 before'~Bin(8,p̂t)/8, after'~Bin(8,p̂t)/8,Δnull=after'-before';p̂t 取 parent 池
SSB 主表剔除 22 道污染题(ssb_dataset_corruption);LiveMath 全量。
"""
from __future__ import annotations
import glob, json, os, random, statistics

ST = "/remote-home/ziyesong/SkillTriage"
rng = random.Random(47)
DIRTY = {'1563','191-40','24-23','269-44','280-17','302-1','34210','37229','38703','38823',
         '42216','42515','47842','50521','50952','52575','53449','567-21','57590','59794','7665','82-38'}


def labels(run, n):
    s = f"{n:04d}"
    p = f"{ST}/runs/labels/edit_{s}.json" if run == "r1" else f"{ST}/runs/labels/{run}_edit_{s}.json"
    return json.load(open(p))["tasks"]


def rate_counts(tag):
    c = {}
    for f in sorted(glob.glob(f"{ST}/runs/rerun/{tag}/k*/results.jsonl")):
        for l in open(f):
            r = json.loads(l); tid = str(r["id"])
            a, b = c.get(tid, (0, 0))
            c[tid] = (a + (1 if str(r.get("hard")) in ("1", "1.0") else 0), b + 1)
    return c


def build_grid(bench):
    """→ tasks(list), edits(list), D[e][t]=Δ, B[e][t]=before_rate, manifests dir"""
    if bench == "lm":
        edits = [(r, n) for r in ("r1", "r2", "r3") for n in range(1, 13)]
        excl = set()
    else:
        edits = [("ssb", n) for n in (1, 3, 4, 5, 6)] + [("ssb2", n) for n in range(1, 12)]
        excl = DIRTY
    D, B = {}, {}
    tasks = None
    for run, n in edits:
        lab = labels(run, n)
        row = {str(t["id"]): t["delta"] for t in lab if str(t["id"]) not in excl}
        brow = {str(t["id"]): int(t["pass_before"].split("/")[0]) / 8 for t in lab if str(t["id"]) not in excl}
        D[(run, n)] = row; B[(run, n)] = brow
        ts = set(row)
        tasks = ts if tasks is None else (tasks & ts)
    tasks = sorted(tasks)
    return tasks, edits, D, B


def var(xs):
    m = sum(xs) / len(xs)
    return sum((x - m) ** 2 for x in xs) / len(xs)


def decomposition(bench, out):
    tasks, edits, D, B = build_grid(bench)
    E, T = len(edits), len(tasks)
    grid = [[D[e][t] for t in tasks] for e in edits]
    mu = sum(sum(r) for r in grid) / (E * T)
    a_hat = [sum(grid[i][j] for i in range(E)) / E - mu for j in range(T)]   # α̂(t)
    b_hat = [sum(grid[i][j] for j in range(T)) / T - mu for i in range(E)]   # β̂(e)
    resid = [[grid[i][j] - mu - a_hat[j] - b_hat[i] for j in range(T)] for i in range(E)]
    Vt = var([a_hat[j] for j in range(T)])
    Ve = var([b_hat[i] for i in range(E)])
    Vr = sum(sum(x * x for x in r) for r in resid) / (E * T)
    Vtot = sum(sum((grid[i][j] - mu) ** 2 for j in range(T)) for i in range(E)) / (E * T)
    # 噪声:解析
    Vn_analytic = 0.0
    for i, e in enumerate(edits):
        for j, t in enumerate(tasks):
            pb = B[e][t]; pa = max(0.0, min(1.0, pb + grid[i][j]))
            Vn_analytic += pb * (1 - pb) / 8 + pa * (1 - pa) / 8
    Vn_analytic /= (E * T)
    # 噪声:实测
    if bench == "ssb":
        a, b = rate_counts("ssb_init_t05"), rate_counts("ssb_init")
        common = [t for t in tasks if t in a and t in b]
        Vn_emp = var([a[t][0] / a[t][1] - b[t][0] / b[t][1] for t in common]); emp_note = "t05 vs t07, 8v8, 含跨温系统分"
    else:
        a, b = rate_counts("init_A"), rate_counts("init_B")
        common = [t for t in tasks if t in a and t in b]
        Vn_emp_raw = var([a[t][0] / a[t][1] - b[t][0] / b[t][1] for t in common])
        Vn_emp = Vn_emp_raw * 0.5; emp_note = f"init_A vs init_B 4v4 raw={Vn_emp_raw:.5f},×0.5 换算 8v8(纯二项假设)"
    Vint = Vr - Vn_analytic
    ratio = Vr / Vn_analytic
    verdict = ("交互项不可检测" if ratio <= 1.2 else ("弱交互" if ratio <= 2 else "存在可观交互"))
    # α_fragile:α_real 减 α_null(matched E 复本的 binomial null)
    pool = {t: sum(B[e][t] for e in edits) / E for t in tasks}   # 基率
    def null_alpha():
        acc = [0.0] * T
        for _ in range(E):
            for j, t in enumerate(tasks):
                p = pool[t]
                d = (sum(rng.random() < p for _ in range(8)) - sum(rng.random() < p for _ in range(8))) / 8
                acc[j] += d
        return [x / E for x in acc]
    R = 40
    null_vars = []
    null_alphas = []
    for _ in range(R):
        na = null_alpha(); null_alphas.append(na); null_vars.append(var(na))
    Vn_alpha = sum(null_vars) / R
    p_alpha = (1 + sum(v >= Vt for v in null_vars)) / (R + 1)
    # 分层(base rate 四层)内的超额方差
    strata_p = {}
    qs = sorted(tasks, key=lambda t: pool[t])
    bins = [qs[i * T // 4:(i + 1) * T // 4] for i in range(4)]
    for bi, btasks in enumerate(bins):
        idx = [tasks.index(t) for t in btasks]
        v_real = var([a_hat[j] for j in idx])
        vs_null = [var([na[j] for j in idx]) for na in null_alphas]
        strata_p[f"bin{bi}(base~{sum(pool[t] for t in btasks)/len(btasks):.2f})"] = dict(
            var_real=round(v_real, 6), var_null_mean=round(sum(vs_null) / R, 6),
            p=round((1 + sum(v >= v_real for v in vs_null)) / (R + 1), 3))
    out.update(dict(
        n_edits=E, n_tasks=T, mu_pp=round(mu * 100, 2),
        var_total=round(Vtot, 6), var_task=round(Vt, 6), var_edit=round(Ve, 6),
        var_residual=round(Vr, 6), var_noise_analytic=round(Vn_analytic, 6),
        var_noise_empirical=round(Vn_emp, 6), noise_empirical_note=emp_note,
        var_interaction=round(Vint, 6), ratio_resid_over_noise=round(ratio, 3), verdict=verdict,
        alpha=dict(var_alpha_real=round(Vt, 6), var_alpha_null_mean=round(Vn_alpha, 6),
                   excess_ratio=round(Vt / Vn_alpha, 2), p_perm=round(p_alpha, 3), n_null_replicas=R),
        alpha_strata=strata_p))
    return tasks, edits, D, B, a_hat, pool


def auc(scores, labels01):
    """mid-rank AUC"""
    pairs = sorted(zip(scores, labels01))
    n1 = sum(labels01); n0 = len(labels01) - n1
    if n1 == 0 or n0 == 0: return None
    ranks = {}
    i = 0
    while i < len(pairs):
        j = i
        while j < len(pairs) and pairs[j][0] == pairs[i][0]: j += 1
        r = (i + j + 1) / 2
        for k in range(i, j): ranks[k] = r
        i = j
    s1 = sum(ranks[k] for k, (_, l) in enumerate(pairs) if l)
    return (s1 - n1 * (n1 + 1) / 2) / (n1 * n0)


def fragility(bench, tasks, edits, D, B, pool, out):
    E, T = len(edits), len(tasks)
    loose = {t: sum(1 for e in edits if D[e][t] < 0) for t in tasks}
    strict = {t: sum(1 for e in edits if D[e][t] <= -0.25) for t in tasks}
    def gini(vals):
        v = sorted(vals); n = len(v); s = sum(v)
        if s == 0: return 0.0
        return sum((2 * (i + 1) - n - 1) * x for i, x in enumerate(v)) / (n * s)
    # null 复本(binomial,E 个伪 edit)
    def null_matrix():
        M = {}
        for ei in range(E):
            row = {}
            for t in tasks:
                p = pool[t]
                row[t] = (sum(rng.random() < p for _ in range(8)) - sum(rng.random() < p for _ in range(8))) / 8
            M[ei] = row
        return M
    R = 25
    g_null_loose, g_null_strict, jac_null = [], [], {10: [], 20: [], 40: []}
    auc_null = []
    for _ in range(R):
        M = null_matrix()
        g_null_loose.append(gini([sum(1 for ei in M if M[ei][t] < 0) for t in tasks]))
        g_null_strict.append(gini([sum(1 for ei in M if M[ei][t] <= -0.25) for t in tasks]))
        for m in (10, 20, 40):
            js = []
            keys = list(M)
            for i in range(len(keys)):
                wi = set(sorted(tasks, key=lambda t: M[keys[i]][t])[:m])
                for j in range(i + 1, len(keys)):
                    wj = set(sorted(tasks, key=lambda t: M[keys[j]][t])[:m])
                    js.append(len(wi & wj) / len(wi | wj))
            jac_null[m].append(sum(js) / len(js))
        # null LOO AUC(用 null 矩阵自身)
        vals = []
        for ei in M:
            freq = {t: sum(1 for ej in M if ej != ei and M[ej][t] < 0) for t in tasks}
            lab = [1 if M[ei][t] < 0 else 0 for t in tasks]
            a = auc([freq[t] for t in tasks], lab)
            if a is not None: vals.append(a)
        auc_null.append(sum(vals) / len(vals))
    # 实际 Gini / Jaccard
    g_loose = gini([loose[t] for t in tasks]); g_strict = gini([strict[t] for t in tasks])
    jac_real = {}
    for m in (10, 20, 40):
        js = []
        for i in range(E):
            wi = set(sorted(tasks, key=lambda t: D[edits[i]][t])[:m])
            for j in range(i + 1, E):
                wj = set(sorted(tasks, key=lambda t: D[edits[j]][t])[:m])
                js.append(len(wi & wj) / len(wi | wj))
        jac_real[m] = round(sum(js) / len(js), 4)
    # 留一 AUC:历史频次 vs editor
    loo, loo_strict = [], []
    for i, e in enumerate(edits):
        freq = {t: sum(1 for j, e2 in enumerate(edits) if j != i and D[e2][t] < 0) for t in tasks}
        lab1 = [1 if D[e][t] < 0 else 0 for t in tasks]
        lab2 = [1 if D[e][t] <= -0.25 else 0 for t in tasks]
        a1 = auc([freq[t] for t in tasks], lab1)
        a2 = auc([freq[t] for t in tasks], lab2)
        if a1 is not None: loo.append(a1)
        if a2 is not None: loo_strict.append(a2)
    # editor AUC(L0 union;score=3 采样点名次数)
    mandir = "ladder" if bench == "lm" else "ladder_ssb"
    ed_auc, ed_auc_strict = [], []
    for run, n in edits:
        mp = f"{ST}/runs/manifests/{mandir}/{run}_{n:04d}_L0.json"
        if not os.path.exists(mp): continue
        man = json.load(open(mp))
        score = {t: 0 for t in tasks}
        for s in man["samples"]:
            for x in map(str, s.get("at_risk_regressions", [])):
                if x in score: score[x] += 1
        lab1 = [1 if D[(run, n)][t] < 0 else 0 for t in tasks]
        lab2 = [1 if D[(run, n)][t] <= -0.25 else 0 for t in tasks]
        a1 = auc([score[t] for t in tasks], lab1)
        a2 = auc([score[t] for t in tasks], lab2)
        if a1 is not None: ed_auc.append(a1)
        if a2 is not None: ed_auc_strict.append(a2)
    mean = lambda v: round(sum(v) / len(v), 4) if v else None
    sd = lambda v: round(statistics.pstdev(v), 4) if len(v) > 1 else None
    top10 = sorted(tasks, key=lambda t: (-strict[t], -loose[t]))[:10]
    out.update(dict(
        gini=dict(loose_real=round(g_loose, 4), loose_null=round(sum(g_null_loose) / R, 4),
                  strict_real=round(g_strict, 4), strict_null=round(sum(g_null_strict) / R, 4),
                  p_loose=round((1 + sum(g >= g_loose for g in g_null_loose)) / (R + 1), 3),
                  p_strict=round((1 + sum(g >= g_strict for g in g_null_strict)) / (R + 1), 3)),
        jaccard=dict(real=jac_real, null={m: round(sum(v) / R, 4) for m, v in jac_null.items()},
                     rand_expect={m: round(m / (2 * T - m), 4) for m in (10, 20, 40)}),
        loo_auc=dict(fragility_loose=mean(loo), sd=sd(loo), fragility_strict=mean(loo_strict),
                     null_auc=round(sum(auc_null) / R, 4),
                     editor_L0_loose=mean(ed_auc), editor_sd=sd(ed_auc), editor_L0_strict=mean(ed_auc_strict),
                     n_edits_editor=len(ed_auc)),
        top10=[dict(id=t, n_drop_loose=loose[t], n_drop_strict=strict[t], base=round(pool[t], 3)) for t in top10]))


def main():
    os.makedirs(f"{ST}/runs/analysis/phase3", exist_ok=True)
    for bench, name in (("ssb", "ssb"), ("lm", "livemath")):
        out3, out4 = {}, {}
        tasks, edits, D, B, a_hat, pool = decomposition(bench, out3)
        fragility(bench, tasks, edits, D, B, pool, out4)
        json.dump(out3, open(f"{ST}/runs/analysis/phase3/variance_decomposition_{name}.json", "w"),
                  ensure_ascii=False, indent=1)
        json.dump(out4, open(f"{ST}/runs/analysis/phase3/fragility_structure_{name}.json", "w"),
                  ensure_ascii=False, indent=1)
        print(f"== {name}: E={out3['n_edits']} T={out3['n_tasks']}")
        print(f"   Vtot={out3['var_total']:.5f} = task {out3['var_task']:.5f} + edit {out3['var_edit']:.5f} + resid {out3['var_residual']:.5f}")
        print(f"   noise: analytic {out3['var_noise_analytic']:.5f} vs empirical {out3['var_noise_empirical']:.5f} ({out3['noise_empirical_note']})")
        print(f"   interaction={out3['var_interaction']:.5f}, resid/noise={out3['ratio_resid_over_noise']} → {out3['verdict']}")
        print(f"   α: real {out3['alpha']['var_alpha_real']:.5f} vs null {out3['alpha']['var_alpha_null_mean']:.5f} (×{out3['alpha']['excess_ratio']}, p={out3['alpha']['p_perm']})")
        print(f"   strata: {out3['alpha_strata']}")
        print(f"   Gini {out4['gini']} ")
        print(f"   Jaccard {out4['jaccard']}")
        print(f"   LOO-AUC {out4['loo_auc']}")
        print(f"   top10 {[x['id'] for x in out4['top10']]}", flush=True)


if __name__ == "__main__":
    main()
