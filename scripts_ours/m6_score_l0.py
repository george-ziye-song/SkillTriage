#!/usr/bin/env python3
"""M6:对照 manifest 预测与 M5 标签,算 blindness 指标(precision/recall)。

用法: python m6_score_l0.py --manifest runs/manifests/step_X_L0.json \
        --labels runs/labels/step_X.json [--pred-key union|majority]

对每种"真值口径"分别评(我们的 true_break/true_fix;AHE 口径的 k2/k8 flip),
random baseline 同报:precision_rand = |truth|/N,recall_rand = |pred|/N。
"""
import argparse, json

ap = argparse.ArgumentParser()
ap.add_argument("--manifest", required=True)
ap.add_argument("--labels", required=True)
ap.add_argument("--pred-key", default="union", choices=["union", "majority"])
a = ap.parse_args()

m = json.load(open(a.manifest))
lab = json.load(open(a.labels))
tasks = lab["tasks"]
N = len(tasks)

pi = m["predicted_impact"]
suffix = "" if a.pred_key == "union" else "_majority"
pred_fix = set(pi[f"expected_fixes{suffix}"])
pred_break = set(pi[f"at_risk_regressions{suffix}"])

truths = {
    "true_break": {t["id"] for t in tasks if t["label"] == "true_break"},
    "true_fix": {t["id"] for t in tasks if t["label"] == "true_fix"},
    "ahe_k2_regression": {t["id"] for t in tasks if t["ahe_flip_k2"] == "regression"},
    "ahe_k2_fix": {t["id"] for t in tasks if t["ahe_flip_k2"] == "fix"},
    "ahe_k8_regression": {t["id"] for t in tasks if t["ahe_flip_k8"] == "regression"},
    "ahe_k8_fix": {t["id"] for t in tasks if t["ahe_flip_k8"] == "fix"},
}


def score(pred: set, truth: set) -> dict:
    tp = len(pred & truth)
    return dict(
        n_pred=len(pred), n_truth=len(truth), tp=tp,
        precision=round(tp / len(pred), 4) if pred else None,
        recall=round(tp / len(truth), 4) if truth else None,
        precision_rand=round(len(truth) / N, 4),
        recall_rand=round(len(pred) / N, 4),
    )


out = {"manifest": a.manifest, "labels": a.labels, "pred_key": a.pred_key, "N": N,
       "break_vs": {k: score(pred_break, v) for k, v in truths.items() if "break" in k or "regression" in k},
       "fix_vs": {k: score(pred_fix, v) for k, v in truths.items() if "fix" in k}}
print(json.dumps(out, indent=1))
