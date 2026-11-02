#!/usr/bin/env python3
"""phase5 §1.3(e) 前置 + §6 前置(均零成本)。

(A) 跨臂脆弱性检验:split-half 的 k=4 功效不足(只能检出 ≥20-30pp)。
    但我们已有两批**相互独立**的 init 测量:
        ssb_init      k=8 @T=0.7(自然 edit 的 after 也在 T=0.7,故它是"评估侧"的正确 before)
        ssb_init_t05  k=8 @T=0.5(独立采样)
        ssb_init_t03  k=8 @T=0.3(独立采样)
    用 t05/t03 当"排名侧 before"、t07 当"评估侧 before" → 排名与评估的 before 噪声互相独立,
    共用-before 伪影被打断,且两侧都是 k=8(功效高于 split-half 的 k=4)。
    **温度不匹配是缺点**:它给排名侧加了一个逐题偏置。但该偏置与评估侧噪声无关,
    **只能削弱真实信号、不能凭空造出信号** → 本检验是单侧保守的:
        出信号 ⇒ 脆弱性为真;不出信号 ⇒ 在"无 ~x pp 脆弱性"与"温度偏置抹掉了它"之间不可判。
    null:两侧 before 与全部 after 都按各自臂的基率独立重抽(结构匹配)。

(B) §6 前置:5 变体 × 44 题下 Jaccard 的检出门槛(开跑前必须写进报告)。
"""
from __future__ import annotations
import glob, json, math, os, random, statistics

ST = "/remote-home/ziyesong/SkillTriage"
rng = random.Random(20260919)
DIRTY = {'1563','191-40','24-23','269-44','280-17','302-1','34210','37229','38703','38823',
         '42216','42515','47842','50521','50952','52575','53449','567-21','57590','59794','7665','82-38'}
EDITS = [("ssb", n) for n in (1, 3, 4, 5, 6)] + [("ssb2", n) for n in range(1, 12)]


def counts(tag):
    c = {}
    for f in sorted(glob.glob(f"{ST}/runs/rerun/{tag}/k*/results.jsonl")):
        for l in open(f):
            r = json.loads(l); t = str(r["id"])
            a, b = c.get(t, (0, 0))
            c[t] = (a + (1 if str(r.get("hard")) in ("1", "1.0") else 0), b + 1)
    return c


def auc(scores, lab):
    pairs = sorted(zip(scores, lab))
    n1 = sum(lab); n0 = len(lab) - n1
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


def draw(p, k=8):
    return sum(rng.random() < p for _ in range(k)) / k


def loo_auc(tasks, after, rank_before, eval_before, strict=False):
    thr = -0.25 if strict else 0.0
    aucs = []
    for i, e in enumerate(EDITS):
        freq = {t: sum(1 for j, e2 in enumerate(EDITS)
                       if j != i and after[e2][t] - rank_before[t] < 0) for t in tasks}
        lab = [1 if after[e][t] - eval_before[t] < thr + (0 if strict else 0) else 0 for t in tasks]
        if strict:
            lab = [1 if after[e][t] - eval_before[t] <= -0.25 else 0 for t in tasks]
        a = auc([freq[t] for t in tasks], lab)
        if a is not None: aucs.append(a)
    return sum(aucs) / len(aucs) if aucs else None


def part_A(out):
    c07 = counts("ssb_init"); c05 = counts("ssb_init_t05"); c03 = counts("ssb_init_t03")
    after = {}
    for e in EDITS:
        tag = f"{e[0]}_{e[1]:04d}"
        ce = counts(tag)
        after[e] = {t: v[0] / v[1] for t, v in ce.items()}
    tasks = sorted(set(c07) & set(c05) & set(c03)
                   & set.intersection(*[set(after[e]) for e in EDITS]) - DIRTY)
    b07 = {t: c07[t][0] / c07[t][1] for t in tasks}
    b05 = {t: c05[t][0] / c05[t][1] for t in tasks}
    b03 = {t: c03[t][0] / c03[t][1] for t in tasks}
    res = {"n_tasks": len(tasks), "n_edits": len(EDITS),
           "design": "排名侧 before 用独立臂(t05 或 t03),评估侧 before 用 t07(与 after 同温);"
                     "两侧 before 相互独立 → 共用-before 伪影被打断。单侧保守:出信号即为真。"}
    R = 120
    for name, brank in (("t05", b05), ("t03", b03)):
        for strict in (False, True):
            obs = loo_auc(tasks, after, brank, b07, strict)
            nulls = []
            for _ in range(R):
                bn_rank = {t: draw(brank[t]) for t in tasks}
                bn_eval = {t: draw(b07[t]) for t in tasks}
                an = {e: {t: draw(b07[t]) for t in tasks} for e in EDITS}
                v = loo_auc(tasks, an, bn_rank, bn_eval, strict)
                if v is not None: nulls.append(v)
            nm = sum(nulls) / len(nulls)
            p = (1 + sum(v >= obs for v in nulls)) / (len(nulls) + 1)
            res[f"rank_{name}_{'strict' if strict else 'loose'}"] = dict(
                obs=round(obs, 4), null_mean=round(nm, 4), null_sd=round(statistics.pstdev(nulls), 4),
                ratio=round(obs / nm, 3), p_perm=round(p, 4))
            print(f"  排名侧={name} {'严格' if strict else '宽松'}: AUC={obs:.4f} null={nm:.4f}±{statistics.pstdev(nulls):.4f} p={p:.4f}")
    # 同臂对照(排名与评估都用 t07 = 共用 before,应重现虚高)
    obs_same = loo_auc(tasks, after, b07, b07, True)
    res["control_same_arm_t07_strict"] = dict(obs=round(obs_same, 4),
        note="排名与评估共用同一批 before(= phase3 口径),用于对照显示伪影幅度")
    print(f"  [对照] 共用 t07 严格: AUC={obs_same:.4f}  ← 与上面独立臂口径的差 = 伪影幅度")
    # 检出门槛:在 15% 的题上注入指定幅度掉分,看跨臂口径能检出多大
    def power(eff, strict=True, R2=20):
        base = res["rank_t05_strict"]["null_mean"]; sd = res["rank_t05_strict"]["null_sd"]
        crit = base + 1.645 * sd
        hit = 0
        for _ in range(R2):
            frag = set(sorted(tasks, key=lambda t: -b07[t])[:int(len(tasks) * .15)])
            bn_rank = {t: draw(b05[t]) for t in tasks}
            bn_eval = {t: draw(b07[t]) for t in tasks}
            an = {e: {t: draw(max(0.0, b07[t] - (eff if t in frag else 0))) for t in tasks} for e in EDITS}
            v = loo_auc(tasks, an, bn_rank, bn_eval, strict)
            if v is not None and v >= crit: hit += 1
        return hit / R2
    res["detection_power_crossarm"] = {f"{e:.2f}": power(e) for e in (0.0, 0.05, 0.10, 0.20)}
    print(f"  跨臂口径检出功效(15% 题注入): {res['detection_power_crossarm']}")
    out["A_crossarm_fragility"] = res


def part_B(out):
    """§6 前置:5 变体 × 44 题下 Jaccard 的检出门槛"""
    m44 = sorted({str(x["id"]) for x in json.load(open(f"{ST}/runs/pc/minisplit/test/items.json"))})
    c05 = counts("ssb_init_t05")
    p = {t: c05[t][0] / c05[t][1] for t in m44 if t in c05}
    tasks = sorted(p)
    NV = 5
    def jac(sets):
        js = []
        for i in range(len(sets)):
            for j in range(i + 1, len(sets)):
                u = sets[i] | sets[j]
                js.append(len(sets[i] & sets[j]) / len(u) if u else 0.0)
        return sum(js) / len(js)
    def sim(eff, m=10, R2=200):
        vals = []
        for _ in range(R2):
            frag = set(sorted(tasks, key=lambda t: -p[t])[:int(len(tasks) * .25)]) if eff > 0 else set()
            bn = {t: draw(p[t]) for t in tasks}
            sets = []
            for _v in range(NV):
                a = {t: draw(max(0.0, p[t] - (eff if t in frag else 0))) for t in tasks}
                d = {t: a[t] - bn[t] for t in tasks}
                sets.append(set(sorted(tasks, key=lambda t: d[t])[:m]))
            vals.append(jac(sets))
        return vals
    out["B_ssb6_jaccard_threshold"] = {}
    for m in (10, 20):
        null = sim(0.0, m); nm = sum(null) / len(null); crit = sorted(null)[int(len(null) * .95)]
        row = dict(n_tasks=len(tasks), n_variants=NV, m=m,
                   null_mean=round(nm, 4), null_p95=round(crit, 4),
                   rand_expect=round(m / (2 * len(tasks) - m), 4))
        for eff in (0.10, 0.20, 0.30):
            v = sim(eff, m); row[f"power_at_{eff:.2f}"] = round(sum(1 for x in v if x >= crit) / len(v), 3)
            row[f"mean_jaccard_at_{eff:.2f}"] = round(sum(v) / len(v), 4)
        out["B_ssb6_jaccard_threshold"][f"m{m}"] = row
        print(f"  §6 m={m}: null={nm:.4f} (p95={crit:.4f}), "
              f"功效 @0.10={row['power_at_0.10']} @0.20={row['power_at_0.20']} @0.30={row['power_at_0.30']}")


def main():
    os.makedirs(f"{ST}/runs/analysis/phase5", exist_ok=True)
    out = {}
    print("=== (A) 跨臂独立 before 的脆弱性检验 ===")
    part_A(out)
    print("=== (B) §6 Jaccard 检出门槛(5 变体 × 44 题) ===")
    part_B(out)
    json.dump(out, open(f"{ST}/runs/analysis/phase5/crossarm_and_ssb6_power.json", "w"),
              ensure_ascii=False, indent=1)
    print("saved runs/analysis/phase5/crossarm_and_ssb6_power.json")


if __name__ == "__main__":
    main()
