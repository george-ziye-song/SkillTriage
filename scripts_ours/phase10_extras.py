#!/usr/bin/env python3
"""phase10 §2.1 + §2.3 + §1.3(3)。零 rollout,全部在既有数据上重算。

§2.1 无符号距离该配无符号结果:距离 vs **|held-out Δ|**(含 parent 组内口径)。
     (方法论侧 §2.1 自认 phase9 的设计错误——把无符号距离配有符号 Δ;
      修法不是改成有符号投影,那会重新引入特征选择,而是把因变量也换成无符号。)
§2.3 改动大小 vs 行为足迹:小步长的足迹如果落在噪声底以下,"小学习率"纪律
     搬进文本空间就是反的。
§1.3(3) 按 meta 相关度分组看比值分布。
"""
from __future__ import annotations
import collections, difflib, glob, json, os, re, sys

sys.path.insert(0, "/remote-home/ziyesong/SkillTriage/scripts_ours")
import phase9_layers as P

ST = P.ST
OUT = f"{ST}/runs/analysis/phase10"


def diff_size(run, n):
    """该 edit 相对其 parent 的 diff 规模(改动行数 / 改动字符数)"""
    skdir = f"{ST}/runs/evolve_{run}/skills"
    par = f"{skdir}/skill_v{n-1:04d}.md"
    cand = f"{ST}/runs/evolve_{run}/steps/step_{n:04d}/candidate_skill.md"
    if not (os.path.exists(par) and os.path.exists(cand)):
        return None
    a = open(par, errors="ignore").read().splitlines(True)
    b = open(cand, errors="ignore").read().splitlines(True)
    add = rem = 0
    addc = remc = 0
    body = []
    for l in difflib.unified_diff(a, b, n=0):
        if l.startswith("+++") or l.startswith("---") or l.startswith("@@"):
            continue
        if l.startswith("+"):
            add += 1; addc += len(l) - 1; body.append(l[1:])
        elif l.startswith("-"):
            rem += 1; remc += len(l) - 1; body.append(l[1:])
    return dict(added_lines=add, removed_lines=rem, changed_lines=add + rem,
                changed_chars=addc + remc, parent_chars=sum(len(x) for x in a),
                frac_changed=round((addc + remc) / max(1, sum(len(x) for x in a)), 4),
                diff_text="".join(body))


def summ(v):
    if not v:
        return None
    s = sorted(v)
    def qq(p):
        return s[min(len(s) - 1, max(0, int(round(p * (len(s) - 1)))))]
    return dict(min=round(s[0], 4), q1=round(qq(.25), 4), median=round(qq(.5), 4),
                q3=round(qq(.75), 4), max=round(s[-1], 4), n=len(s))


def mannwhitney_p(x, y, N=20000):
    import random
    rng = random.Random(77)
    obs = sum(1 for a in x for b in y if a > b) + 0.5 * sum(1 for a in x for b in y if a == b)
    pool = list(x) + list(y); n = len(x); hits = 0
    for _ in range(N):
        rng.shuffle(pool)
        a, b = pool[:n], pool[n:]
        s = sum(1 for u in a for v in b if u > v) + 0.5 * sum(1 for u in a for v in b if u == v)
        if abs(s - len(x) * len(y) / 2) >= abs(obs - len(x) * len(y) / 2):
            hits += 1
    return (hits + 1) / (N + 1)


def main():
    os.makedirs(OUT, exist_ok=True)
    L = json.load(open(f"{ST}/runs/analysis/phase9/layers.json"))
    res = {}

    for bench, name in (("livemath", "LiveMath"), ("ssb", "SSB")):
        rows = [r for r in L[bench]["rows"] if r.get("heldout") is not None]
        xs_d = [r["ratio_decision"] for r in rows]
        xs_p = [r["ratio_process"] for r in rows]
        ys_abs = [abs(r["heldout"]) for r in rows]
        ys_sgn = [r["heldout"] for r in rows]
        out = {"n": len(rows)}
        print(f"\n=== §2.1 {name}(n={len(rows)}):距离 vs |held-out Δ|", flush=True)
        for lab, xs in (("decision", xs_d), ("process", xs_p)):
            o = P.spearman(xs, ys_abs)
            out[f"rho_{lab}_abs"] = dict(rho=round(o, 3), p=round(P.perm_p(xs, ys_abs, o), 4))
            o2 = P.spearman(xs, ys_sgn)
            out[f"rho_{lab}_signed"] = dict(rho=round(o2, 3), p=round(P.perm_p(xs, ys_sgn, o2), 4))
            if bench == "livemath":
                w = P.within([r["group"] for r in rows], xs, ys_abs)
                if w:
                    out[f"rho_{lab}_abs_within_parent"] = w
            print(f"  {lab}: 对 |Δ| ρ={out[f'rho_{lab}_abs']['rho']:+.3f} "
                  f"(p={out[f'rho_{lab}_abs']['p']})"
                  + (f" | parent 组内 ρ={out[f'rho_{lab}_abs_within_parent']['rho']:+.3f} "
                     f"(p={out[f'rho_{lab}_abs_within_parent']['p']})"
                     if f"rho_{lab}_abs_within_parent" in out else "")
                  + f" | 对有符号 Δ ρ={o2:+.3f}", flush=True)
        res[f"section21_{bench}"] = out

        # ---- §2.3 改动大小 vs 足迹 ----
        ds, keep = [], []
        for r in rows:
            run, n = r["edit"].split("#")
            d = diff_size(run, int(n))
            if d is None:
                continue
            ds.append(d); keep.append(r)
        if ds:
            print(f"=== §2.3 {name}(n={len(ds)}):改动规模 vs 行为足迹", flush=True)
            o23 = {"n": len(ds)}
            for key in ("changed_lines", "changed_chars", "frac_changed"):
                xv = [d[key] for d in ds]
                for lab, yv in (("decision", [r["ratio_decision"] for r in keep]),
                                ("process", [r["ratio_process"] for r in keep])):
                    o = P.spearman(xv, yv)
                    o23[f"{key}_vs_{lab}"] = dict(rho=round(o, 3), p=round(P.perm_p(xv, yv, o), 4))
                print(f"  {key}: vs 决策 ρ={o23[f'{key}_vs_decision']['rho']:+.3f}"
                      f"(p={o23[f'{key}_vs_decision']['p']}) | vs 过程 "
                      f"ρ={o23[f'{key}_vs_process']['rho']:+.3f}"
                      f"(p={o23[f'{key}_vs_process']['p']})", flush=True)
            o23["changed_lines_summary"] = summ([d["changed_lines"] for d in ds])
            # 分箱:小改动 vs 大改动(按中位数切)
            med = sorted(d["changed_lines"] for d in ds)[len(ds) // 2]
            small = [r["ratio_decision"] for r, d in zip(keep, ds) if d["changed_lines"] <= med]
            big = [r["ratio_decision"] for r, d in zip(keep, ds) if d["changed_lines"] > med]
            o23["bin_by_median_changed_lines"] = dict(
                median_lines=med, small=summ(small), big=summ(big),
                mw_p=round(mannwhitney_p(small, big), 4) if small and big else None)
            print(f"  按改动行数中位({med} 行)分箱:小 {summ(small)['median'] if small else None}× "
                  f"vs 大 {summ(big)['median'] if big else None}× "
                  f"(Mann-Whitney p={o23['bin_by_median_changed_lines']['mw_p']})", flush=True)
            res[f"section23_{bench}"] = o23

            # ---- §1.3(3) 按 meta 相关度分组 ----
            mt = [bool(re.search(r"meta", d["diff_text"], re.I)) for d in ds]
            gm = [r["ratio_decision"] for r, m in zip(keep, mt) if m]
            gn = [r["ratio_decision"] for r, m in zip(keep, mt) if not m]
            res[f"section13_3_{bench}"] = dict(
                n_meta=len(gm), n_nonmeta=len(gn), meta=summ(gm), nonmeta=summ(gn),
                mw_p=round(mannwhitney_p(gm, gn), 4) if gm and gn else None)
            print(f"=== §1.3(3) {name}:diff 提到 meta 的 {len(gm)} 个 vs 没提的 {len(gn)} 个 → "
                  f"决策层比值中位 {summ(gm)['median'] if gm else None} vs "
                  f"{summ(gn)['median'] if gn else None} "
                  f"(p={res[f'section13_3_{bench}']['mw_p']})", flush=True)

    json.dump(res, open(f"{OUT}/extras.json", "w"), ensure_ascii=False, indent=1)
    print(f"\nsaved {OUT}/extras.json\nEXTRAS_DONE", flush=True)


if __name__ == "__main__":
    main()
