#!/usr/bin/env python3
"""Phase 0 汇总:12 个 edit 的 H0 分解 + gate 审计 + L0 blindness 评分。
输出 runs/analysis/phase0_results.json 并打印 markdown 摘要。"""
from __future__ import annotations
import glob, json, os

ST = "/remote-home/ziyesong/SkillTriage"
PARENT = {1: "init", 2: "cand_0001", 3: "cand_0002", 4: "cand_0002"}


def load(p):
    return json.load(open(p))


def main() -> None:
    edits = []
    for n in range(1, 13):
        s = f"{n:04d}"
        lab = load(f"{ST}/runs/labels/edit_{s}.json")
        rec = load(f"{ST}/runs/evolve_r1/steps/step_{s}/step_record.json")
        row = dict(step=n, parent=PARENT.get(n, "cand_0004"),
                   action=rec.get("action", "?"),
                   sel_before=rec.get("gate", {}).get("prev_best"), )
        su = lab["summary"]
        row.update(mean_before=su["mean_before"], mean_after=su["mean_after"],
                   delta_mean=round(su["mean_after"] - su["mean_before"], 4),
                   true_fix=su["true_fix"], true_break=su["true_break"],
                   noise_flip=su["noise_flip"],
                   ahe_k2_reg=su["ahe_k2_flips"]["regression"],
                   ahe_k2_fix=su["ahe_k2_flips"]["fix"])
        # BH 校正后仍显著的
        tb_bh = sum(1 for t in lab["tasks"] if t["label"] == "true_break" and t["significant_bh"])
        tf_bh = sum(1 for t in lab["tasks"] if t["label"] == "true_fix" and t["significant_bh"])
        row.update(true_break_bh=tb_bh, true_fix_bh=tf_bh)
        # L0 评分(manifest 若在)
        mp = f"{ST}/runs/manifests/step_{s}_L0.json"
        if os.path.exists(mp):
            m = load(mp)
            for key, suffix in [("union", ""), ("majority", "_majority")]:
                pred_b = set(m["predicted_impact"][f"at_risk_regressions{suffix}"])
                pred_f = set(m["predicted_impact"][f"expected_fixes{suffix}"])
                tb = {t["id"] for t in lab["tasks"] if t["label"] == "true_break"}
                tf = {t["id"] for t in lab["tasks"] if t["label"] == "true_fix"}
                k2r = {t["id"] for t in lab["tasks"] if t["ahe_flip_k2"] == "regression"}
                k2f = {t["id"] for t in lab["tasks"] if t["ahe_flip_k2"] == "fix"}
                row[f"L0_{key}"] = dict(
                    n_pred_break=len(pred_b), n_pred_fix=len(pred_f),
                    tp_break_true=len(pred_b & tb), tp_fix_true=len(pred_f & tf),
                    tp_break_k2=len(pred_b & k2r), tp_fix_k2=len(pred_f & k2f),
                    n_true_break=len(tb), n_true_fix=len(tf),
                    n_k2_reg=len(k2r), n_k2_fix=len(k2f))
        edits.append(row)

    # pooled
    def pool(rows, pk, tpk, npredk, ntruthk):
        tp = sum(r[pk][tpk] for r in rows if pk in r)
        npred = sum(r[pk][npredk] for r in rows if pk in r)
        ntruth = sum(r[pk][ntruthk] for r in rows if pk in r)
        return dict(tp=tp, n_pred=npred, n_truth=ntruth,
                    precision=round(tp / npred, 4) if npred else None,
                    recall=round(tp / ntruth, 4) if ntruth else None)

    pooled = dict(
        n_edits=len(edits),
        true_fix=sum(r["true_fix"] for r in edits),
        true_break=sum(r["true_break"] for r in edits),
        true_fix_bh=sum(r["true_fix_bh"] for r in edits),
        true_break_bh=sum(r["true_break_bh"] for r in edits),
        ahe_k2_reg=sum(r["ahe_k2_reg"] for r in edits),
        ahe_k2_fix=sum(r["ahe_k2_fix"] for r in edits),
        noise_flip=sum(r["noise_flip"] for r in edits),
    )
    pooled["h0_noise_share_of_k2_reg"] = round(
        1 - pooled["true_break"] / pooled["ahe_k2_reg"], 4) if pooled["ahe_k2_reg"] else None
    if any("L0_union" in r for r in edits):
        for key in ("union", "majority"):
            pooled[f"L0_{key}"] = dict(
                break_vs_true=pool(edits, f"L0_{key}", "tp_break_true", "n_pred_break", "n_true_break"),
                fix_vs_true=pool(edits, f"L0_{key}", "tp_fix_true", "n_pred_fix", "n_true_fix"),
                break_vs_k2=pool(edits, f"L0_{key}", "tp_break_k2", "n_pred_break", "n_k2_reg"),
                fix_vs_k2=pool(edits, f"L0_{key}", "tp_fix_k2", "n_pred_fix", "n_k2_fix"))

    os.makedirs(f"{ST}/runs/analysis", exist_ok=True)
    json.dump(dict(edits=edits, pooled=pooled),
              open(f"{ST}/runs/analysis/phase0_results.json", "w"), indent=1)

    print("| step | action | Δmean | tf | tb | tf_bh | tb_bh | aheK2 r/f | L0pred b/f | L0 tp_b(true/k2) |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for r in edits:
        l0 = r.get("L0_union", {})
        print(f"| {r['step']} | {r['action'].replace('accept_new_best','ACCEPT').replace('reject','rej')} "
              f"| {r['delta_mean']:+.3f} | {r['true_fix']} | {r['true_break']} "
              f"| {r['true_fix_bh']} | {r['true_break_bh']} "
              f"| {r['ahe_k2_reg']}/{r['ahe_k2_fix']} "
              f"| {l0.get('n_pred_break','-')}/{l0.get('n_pred_fix','-')} "
              f"| {l0.get('tp_break_true','-')}/{l0.get('tp_break_k2','-')} |")
    print()
    print(json.dumps(pooled, indent=1))


if __name__ == "__main__":
    main()
