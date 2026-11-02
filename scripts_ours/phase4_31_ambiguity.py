#!/usr/bin/env python3
"""phase4 §3.1:三个误杀(r2#9/r3#3/r3#5)在 selection split(17 题×1 rollout)上是
"模棱两可"还是"明确为负"。决定路径 1(顺序加深)的前提是否成立。

判据(预注册):
  模棱两可 = 候选与 parent 在 selection 上的差 d 满足 Wilson/精确配对区间跨 0
             (McNemar 精确检验 p>=0.05),或 d>=0 但被 gate 的 tie-lose 规则拒
  明确为负 = 配对检验 p<0.05 且 d<0
同时报告:①该 split 上 d 的符号与幅度;②配对 discordant 计数(b,c);
③二项精确区间;④与 held-out 真值(phase3_A)的对照;⑤17 题 k=1 的检出能力。
对全部 25 个 reject 做同一计算,给出"边界候选"占比(加深能覆盖多少)。
"""
from __future__ import annotations
import glob, json, math, os

ST = "/remote-home/ziyesong/SkillTriage"


def sel_rows(run, n):
    p = f"{ST}/runs/evolve_{run}/steps/step_{n:04d}/selection_eval/results.jsonl"
    if not os.path.exists(p): return None
    return {str(r["id"]): int(float(r["hard"])) for r in map(json.loads, open(p))}


def parent_step(run, n):
    """gate 比较的 parent = 当前 best 的来源 step(step_record.current_origin)"""
    rec = json.load(open(f"{ST}/runs/evolve_{run}/steps/step_{n:04d}/step_record.json"))
    return rec.get("current_origin"), rec


def binom_exact_two_sided(b, c):
    """McNemar 精确检验:discordant b(候选对/parent错) vs c(候选错/parent对)"""
    n = b + c
    if n == 0: return 1.0
    pmf = [math.comb(n, i) * 0.5 ** n for i in range(n + 1)]
    obs = pmf[b]
    return min(1.0, sum(p for p in pmf if p <= obs + 1e-12))


def wilson(k, n, z=1.96):
    if n == 0: return (0.0, 1.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def main():
    os.makedirs(f"{ST}/runs/analysis/phase4", exist_ok=True)
    truth = {}
    for bench in ("livemath",):
        for r in json.load(open(f"{ST}/runs/analysis/phase3/false_rejection_{bench}.json"))["rows"]:
            truth[r["edit"]] = r
    out = {"predefined_criteria": {
        "ambiguous": "McNemar 精确双侧 p>=0.05(区间跨 0),含 d>=0 被 tie-lose 拒的情形",
        "clearly_negative": "McNemar p<0.05 且 d<0",
        "note": "selection split = 17 题 × 1 rollout;gate 规则 = candidate_gate_score > best_score 才收(平局判拒)"}, "edits": []}
    for run in ("r1", "r2", "r3"):
        for n in range(1, 13):
            recp = f"{ST}/runs/evolve_{run}/steps/step_{n:04d}/step_record.json"
            if not os.path.exists(recp): continue
            cand = sel_rows(run, n)
            if cand is None: continue
            origin, rec = parent_step(run, n)
            # parent 的 selection 成绩:取 current_origin 那一步的 selection_eval(init 则无)
            par = None
            if origin and origin.startswith("step_"):
                par = sel_rows(run, int(origin.split("_")[1]))
            row = dict(edit=f"{run}#{n}", action=rec["action"],
                       cand_score=round(rec["candidate_gate_score"], 4),
                       best_score=round(rec["best_score"], 4), origin=origin)
            if par:
                common = sorted(set(cand) & set(par))
                b = sum(1 for t in common if cand[t] == 1 and par[t] == 0)
                c = sum(1 for t in common if cand[t] == 0 and par[t] == 1)
                d = (sum(cand[t] for t in common) - sum(par[t] for t in common)) / len(common)
                p = binom_exact_two_sided(b, c)
                lo, hi = wilson(b, b + c) if b + c else (0.0, 1.0)
                row.update(n_common=len(common), disc_b=b, disc_c=c,
                           d_selection_pp=round(d * 100, 1), mcnemar_p=round(p, 4),
                           wilson_b_frac=[round(lo, 3), round(hi, 3)],
                           verdict=("clearly_negative" if (p < 0.05 and d < 0) else "ambiguous"))
            else:
                row.update(n_common=None, verdict="parent=init(无 selection 记录)",
                           d_selection_pp=None)
            t = truth.get(f"{run}#{n}")
            if t: row.update(heldout_cls=t["cls"], heldout_mean_delta_pp=t["mean_delta_pp"])
            out["edits"].append(row)
    FR = ["r2#9", "r3#3", "r3#5"]
    out["false_rejections"] = [r for r in out["edits"] if r["edit"] in FR]
    rej = [r for r in out["edits"] if r["action"] == "reject" and r.get("n_common")]
    out["summary"] = dict(
        n_reject_with_parent_sel=len(rej),
        n_ambiguous=sum(1 for r in rej if r["verdict"] == "ambiguous"),
        n_clearly_negative=sum(1 for r in rej if r["verdict"] == "clearly_negative"),
        n_tie_lose=sum(1 for r in rej if abs(r["cand_score"] - r["best_score"]) < 1e-9),
        n_d_nonneg=sum(1 for r in rej if (r["d_selection_pp"] or 0) >= 0),
        detect_power_note="17 题 k=1 的配对检验:仅当 discordant 全部同向且 >=6 时才可能 p<0.05;"
                          "故绝大多数候选在该 split 上原理性不可判——这正是功效不足假说的直接体现")
    json.dump(out, open(f"{ST}/runs/analysis/phase4/selection_ambiguity.json", "w"),
              ensure_ascii=False, indent=1)
    print("== 三个误杀在 selection split 上:")
    for r in out["false_rejections"]:
        print(f"  {r['edit']}: cand={r['cand_score']} best={r['best_score']} "
              f"d={r.get('d_selection_pp')}pp (b={r.get('disc_b')},c={r.get('disc_c')}) "
              f"McNemar p={r.get('mcnemar_p')} → {r['verdict']} | held-out {r.get('heldout_mean_delta_pp')}pp")
    print("== 全部 reject 汇总:", json.dumps(out["summary"], ensure_ascii=False))


if __name__ == "__main__":
    main()
