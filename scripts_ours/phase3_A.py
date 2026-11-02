#!/usr/bin/env python3
"""Phase 3 主实验 A:gate 误杀率(phase3_directives §1)。

每个经 gate 判决的 edit:held-out meanΔ + 逐任务 sign-flip 置换(N=10000,双侧,
任务内翻转天然按题分层;held-out 无选择故交换性成立)→ 分类(阈值预注册:
p<0.05 & meanΔ>0 = 误杀;p<0.05 & meanΔ<0 = 正确拒绝/误收;p≥0.05 = 未定)。
校准:(a) 0.025×N 的方向性假阳性期望;(b) null 臂实测(lm: init_A vs init_B 4v4 +
init k8 的 30 次随机 4v4 split;ssb: t05 vs t07 8v8 + ssb_init 30 次 4v4 split)。
输出 runs/analysis/phase3/false_rejection_{livemath,ssb}.json
"""
from __future__ import annotations
import glob, json, os, random

ST = "/remote-home/ziyesong/SkillTriage"
N_PERM = 10000
rng = random.Random(31)


def labels(run, n):
    s = f"{n:04d}"
    p = f"{ST}/runs/labels/edit_{s}.json" if run == "r1" else f"{ST}/runs/labels/{run}_edit_{s}.json"
    return json.load(open(p))["tasks"]


def signflip_p(deltas):
    obs = sum(deltas) / len(deltas)
    hits = 0
    for _ in range(N_PERM):
        m = sum(d * (1 if rng.random() < 0.5 else -1) for d in deltas) / len(deltas)
        if abs(m) >= abs(obs) - 1e-12: hits += 1
    return obs, (hits + 1) / (N_PERM + 1)


def rate_counts(tag):
    c = {}
    for f in sorted(glob.glob(f"{ST}/runs/rerun/{tag}/k*/results.jsonl")):
        for l in open(f):
            r = json.loads(l); tid = str(r["id"])
            a, b = c.get(tid, (0, 0))
            c[tid] = (a + (1 if str(r.get("hard")) in ("1", "1.0") else 0), b + 1)
    return c


def classify(action, obs, p):
    accepted = action.startswith("accept")
    if p >= 0.05: return "undetermined"
    if obs > 0: return "correct_accept" if accepted else "false_rejection"
    return "false_acceptance" if accepted else "correct_rejection"


def per_task_kdir_flags(tag):
    """tag -> {tid: [0/1 per k-dir]}(用于随机 split null)"""
    out = {}
    for f in sorted(glob.glob(f"{ST}/runs/rerun/{tag}/k*/results.jsonl")):
        for l in open(f):
            r = json.loads(l); tid = str(r["id"])
            out.setdefault(tid, []).append(1 if str(r.get("hard")) in ("1", "1.0") else 0)
    return out


def null_split_fp(tag, n_iter=30):
    """init k=8 随机 4v4 拆分:方向性假阳性率(p<0.05 且 meanΔ>0)"""
    flags = per_task_kdir_flags(tag)
    flags = {t: v for t, v in flags.items() if len(v) == 8}
    fp = 0; recs = []
    for _ in range(n_iter):
        idx = list(range(8)); rng.shuffle(idx)
        a_idx, b_idx = idx[:4], idx[4:]
        ds = [sum(v[i] for i in b_idx) / 4 - sum(v[i] for i in a_idx) / 4 for v in flags.values()]
        obs, p = signflip_p(ds)
        recs.append((round(obs, 4), round(p, 4)))
        if p < 0.05 and obs > 0: fp += 1
    return fp, n_iter, recs


def main():
    os.makedirs(f"{ST}/runs/analysis/phase3", exist_ok=True)
    out_all = {}
    CHAINS = {
        "livemath": dict(runs=[("r1", range(1, 13)), ("r2", range(1, 13)), ("r3", range(1, 13))],
                         final=dict(r1=("cand_0004", "init"), r2=("r2_0008", "init"), r3=("r3_0006", "init")),
                         null_pair=("init_A", "init_B"), null_split_tag="init"),
        "ssb": dict(runs=[("ssb", [1, 3, 4, 5, 6]), ("ssb2", range(1, 12))],
                    final={}, null_pair=("ssb_init_t05", "ssb_init"), null_split_tag="ssb_init"),
    }
    for bench, C in CHAINS.items():
        rows = []
        for run, steps in C["runs"]:
            for n in steps:
                s = f"{n:04d}"
                recp = f"{ST}/runs/evolve_{run}/steps/step_{s}/step_record.json"
                if not os.path.exists(recp): continue
                action = json.load(open(recp))["action"]
                if action.startswith("skip"): continue
                ds = [t["delta"] for t in labels(run, n)]
                obs, p = signflip_p(ds)
                rows.append(dict(edit=f"{run}#{n}", gate=("accept" if action.startswith("accept") else "reject"),
                                 mean_delta_pp=round(obs * 100, 2), p_signflip=round(p, 5),
                                 cls=classify(action, obs, p), n_tasks=len(ds)))
        # 混淆矩阵
        cm = {}
        for r in rows: cm[r["cls"]] = cm.get(r["cls"], 0) + 1
        fr = [r for r in rows if r["cls"] == "false_rejection"]
        lost = sum(r["mean_delta_pp"] for r in fr)
        # 实得量
        gains = {}
        for chain, (ftag, itag) in C["final"].items():
            fc, ic = rate_counts(ftag), rate_counts(itag)
            common = set(fc) & set(ic)
            gains[chain] = round(sum(fc[t][0] / fc[t][1] - ic[t][0] / ic[t][1] for t in common) / len(common) * 100, 2)
        # 校准 (a)
        n_rej = sum(1 for r in rows if r["gate"] == "reject")
        n_acc = len(rows) - n_rej
        # 校准 (b):null 对
        a_tag, b_tag = C["null_pair"]
        ca, cb = rate_counts(a_tag), rate_counts(b_tag)
        common = set(ca) & set(cb)
        nds = [ca[t][0] / ca[t][1] - cb[t][0] / cb[t][1] for t in common]
        nobs, np_ = signflip_p(nds)
        fp, ni, recs = null_split_fp(C["null_split_tag"])
        out = dict(rows=rows, confusion=cm,
                   n_gated=len(rows), n_reject=n_rej, n_accept=n_acc,
                   false_rejections=[(r["edit"], r["mean_delta_pp"], r["p_signflip"]) for r in fr],
                   lost_gain_pp=round(lost, 2), realized_gain_pp=gains,
                   calib_expected_directional_fp=dict(reject=round(0.025 * n_rej, 2), accept=round(0.025 * n_acc, 2)),
                   calib_null_pair=dict(pair=f"{a_tag} vs {b_tag}", mean_delta_pp=round(nobs * 100, 2), p=round(np_, 4)),
                   calib_null_splits=dict(tag=C["null_split_tag"], fp_positive=fp, n=ni, details=recs))
        out_all[bench] = out
        json.dump(out, open(f"{ST}/runs/analysis/phase3/false_rejection_{bench}.json", "w"),
                  ensure_ascii=False, indent=1)
        print(f"== {bench}: gated={len(rows)} ({n_acc}A/{n_rej}R) confusion={cm}")
        print(f"   误杀: {[(r['edit'], r['mean_delta_pp'], r['p_signflip']) for r in fr]}")
        print(f"   lost={lost:+.2f}pp realized={gains} | 期望方向假阳性(reject侧)={0.025*n_rej:.2f}")
        print(f"   null对 meanΔ={nobs*100:+.2f}pp p={np_:.4f} | null-split 假阳率 {fp}/{ni}", flush=True)


if __name__ == "__main__":
    main()
