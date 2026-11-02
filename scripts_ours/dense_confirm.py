#!/usr/bin/env python3
"""dense 确认分析:对 Phase0 raw 层的 true_fix/true_break,用 16 次 fresh rollout
(runs/dense/rerun/)做独立确认检验——16v16 Fisher,只用新样本,规避两阶段选择偏差。

输出 runs/analysis/dense_confirm.json + 打印摘要。"""
import glob, json, os
from scipy.stats import fisher_exact

ST = "/remote-home/ziyesong/SkillTriage"


def fresh_counts(state: str) -> dict[str, tuple[int, int]]:
    """state 的 dense fresh 结果:task_id -> (n_pass, n)。"""
    acc: dict[str, list[int]] = {}
    for f in sorted(glob.glob(f"{ST}/runs/dense/rerun/{state}/k*/results.jsonl")):
        for line in open(f):
            r = json.loads(line)
            acc.setdefault(str(r["id"]), []).append(int(float(r["hard"])))
    return {t: (sum(v), len(v)) for t, v in acc.items()}


def main() -> None:
    plan = json.load(open(f"{ST}/runs/dense/plan.json"))
    cache: dict[str, dict] = {}
    rows, confirmed, refuted = [], 0, 0
    for pv in plan["provenance"]:
        n, par, cand = pv["edit"], pv["parent"], pv["cand"]
        lab = {t["id"]: t for t in json.load(open(f"{ST}/runs/labels/edit_{n:04d}.json"))["tasks"]}
        for st in (par, cand):
            if st not in cache:
                cache[st] = fresh_counts(st)
        for tid in pv["tasks"]:
            if tid not in cache[par] or tid not in cache[cand]:
                continue
            pb, kb = cache[par][tid]
            pa, ka = cache[cand][tid]
            _, p = fisher_exact([[pb, kb - pb], [pa, ka - pa]])
            delta = pa / ka - pb / kb
            orig = lab[tid]["label"]
            ok = bool(p < 0.05) and ((delta < 0) == (orig == "true_break")) and abs(delta) >= 0.2
            rows.append(dict(edit=n, task=tid, orig_label=orig,
                             screen=f"{lab[tid]['pass_before']}→{lab[tid]['pass_after']}",
                             fresh=f"{pb}/{kb}→{pa}/{ka}", fresh_delta=round(float(delta), 3),
                             fresh_p=round(float(p), 5), confirmed=bool(ok)))
            confirmed += ok
            refuted += (not ok)
    out = dict(n_flagged=len(rows), confirmed=confirmed, not_confirmed=refuted,
               note="confirmed = fresh 16v16 Fisher p<0.05 且方向一致且 |Δ|≥0.2;"
                    "fresh 样本与 screening(k=8)完全独立", rows=rows)
    os.makedirs(f"{ST}/runs/analysis", exist_ok=True)
    json.dump(out, open(f"{ST}/runs/analysis/dense_confirm.json", "w"), indent=1)
    print(f"flagged={len(rows)} confirmed={confirmed} not_confirmed={refuted}")
    for r in rows:
        print(f"  edit{r['edit']:>2} {r['task']:<10} {r['orig_label']:<10} "
              f"screen {r['screen']:<12} fresh {r['fresh']:<14} p={r['fresh_p']} "
              f"{'✓' if r['confirmed'] else '✗'}")


if __name__ == "__main__":
    main()
