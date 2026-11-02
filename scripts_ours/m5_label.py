#!/usr/bin/env python3
"""M5 Labeler:把 before/after 两侧的 k=8 重跑结果打成 per-task 标签。

用法:
    python m5_label.py --before runs/rerun/<tagA> --after runs/rerun/<tagB> \
        --out runs/labels/<edit_id>.json

输入:每侧目录下 k1..k8/results.jsonl(SkillOpt eval_only 的 per-task 输出,
      字段用 id / hard)。
标签规则(phase0_setup.md §5.3):
  - pass rate = n_pass/k(k=8)
  - regression 候选:下降 ≥2/8 且 Fisher exact p<0.05(实现"binomial test"意图,
    8v8 小样本用 Fisher 精确检验);fix 对称。
  - 全表 BH-FDR 校正,raw / corrected 双报。
  - 同时报 AHE 口径:state = "k 全 pass 才算 pass",flip = 状态翻转
    (AHE evolve.py compute_stats 的规则);另模拟 AHE 的 k=2(取每侧前 2 个 rollout)。
分类:
  true_fix   : delta>0, |delta|>=2/8, p<0.05(BH 后仍显著则 corrected 亦真)
  true_break : delta<0, 同上
  noise_flip : AHE 口径判 flip,但未过显著性门(真实变化在采样噪声内)
  stable     : 其余
"""
from __future__ import annotations
import argparse, glob, json, os, sys
from scipy.stats import fisher_exact, false_discovery_control


def load_side(root: str) -> tuple[dict[str, list[int]], int]:
    """返回 {task_id: [各次 hard]}, k。"""
    runs = sorted(glob.glob(os.path.join(root, "k*", "results.jsonl")))
    if not runs:
        sys.exit(f"no k*/results.jsonl under {root}")
    acc: dict[str, list[int]] = {}
    for f in runs:
        for line in open(f):
            r = json.loads(line)
            acc.setdefault(str(r["id"]), []).append(int(float(r["hard"])))
    ks = {len(v) for v in acc.values()}
    if len(ks) != 1:
        print(f"[warn] uneven k per task: {sorted(ks)}", file=sys.stderr)
    return acc, max(ks)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--before", required=True)
    ap.add_argument("--after", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--alpha", type=float, default=0.05)
    ap.add_argument("--min-delta", type=float, default=2 / 8, help="效应量门槛(pass rate 差)")
    a = ap.parse_args()

    before, kb = load_side(a.before)
    after, ka = load_side(a.after)
    ids = sorted(set(before) & set(after))
    if set(before) != set(after):
        print(f"[warn] id sets differ: only-before={len(set(before)-set(after))} "
              f"only-after={len(set(after)-set(before))}", file=sys.stderr)

    rows, pvals = [], []
    for tid in ids:
        b, f = before[tid], after[tid]
        nb, na = sum(b), sum(f)
        kb_i, ka_i = len(b), len(f)
        # Fisher exact:2x2 表 [[pass_b, fail_b], [pass_a, fail_a]]
        _, p = fisher_exact([[nb, kb_i - nb], [na, ka_i - na]])
        delta = na / ka_i - nb / kb_i
        # AHE 口径:全 pass 才算 pass(k=2 时即他们的规则;k=8 同规则更严)
        st_b, st_a = int(nb == kb_i), int(na == ka_i)
        ahe_flip = ("regression" if (st_b == 1 and st_a == 0)
                    else "fix" if (st_b == 0 and st_a == 1) else "none")
        # AHE k=2 模拟:每侧前 2 个 rollout
        st_b2, st_a2 = int(sum(b[:2]) == 2), int(sum(f[:2]) == 2)
        ahe_flip_k2 = ("regression" if (st_b2 == 1 and st_a2 == 0)
                       else "fix" if (st_b2 == 0 and st_a2 == 1) else "none")
        rows.append(dict(id=tid, pass_before=f"{nb}/{kb_i}", pass_after=f"{na}/{ka_i}",
                         delta=round(delta, 4), p_fisher=p,
                         ahe_flip_k8=ahe_flip, ahe_flip_k2=ahe_flip_k2))
        pvals.append(p)

    p_bh = false_discovery_control(pvals, method="bh") if pvals else []
    n_true_fix = n_true_break = n_noise = 0
    for r, pb in zip(rows, p_bh):
        r["p_bh"] = float(pb)
        sig_raw = r["p_fisher"] < a.alpha and abs(r["delta"]) >= a.min_delta
        sig_bh = pb < a.alpha and abs(r["delta"]) >= a.min_delta
        if sig_raw and r["delta"] > 0:
            r["label"] = "true_fix"; n_true_fix += 1
        elif sig_raw and r["delta"] < 0:
            r["label"] = "true_break"; n_true_break += 1
        elif r["ahe_flip_k2"] != "none" or r["ahe_flip_k8"] != "none":
            r["label"] = "noise_flip"; n_noise += 1
        else:
            r["label"] = "stable"
        r["significant_bh"] = bool(sig_bh)

    summary = dict(
        n_tasks=len(rows), k_before=kb, k_after=ka,
        mean_before=round(sum(sum(before[t]) for t in ids) / (len(ids) * kb), 4),
        mean_after=round(sum(sum(after[t]) for t in ids) / (len(ids) * ka), 4),
        true_fix=n_true_fix, true_break=n_true_break, noise_flip=n_noise,
        ahe_k2_flips=dict(
            regression=sum(1 for r in rows if r["ahe_flip_k2"] == "regression"),
            fix=sum(1 for r in rows if r["ahe_flip_k2"] == "fix")),
        ahe_k8_flips=dict(
            regression=sum(1 for r in rows if r["ahe_flip_k8"] == "regression"),
            fix=sum(1 for r in rows if r["ahe_flip_k8"] == "fix")),
        alpha=a.alpha, min_delta=a.min_delta,
    )
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    json.dump(dict(summary=summary, tasks=rows), open(a.out, "w"), indent=1, ensure_ascii=False)
    print(json.dumps(summary, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
