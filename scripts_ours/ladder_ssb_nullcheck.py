#!/usr/bin/env python3
"""SSB ladder L1/L2 break 信号的 confound 三件套(零算力)。

① 抄名分解:L2 预测 = (历史名单命中 copied) ∪ (novel);各自 vs 补集的分层 contrast。
② 跨温 null:同一预测集,Δ 换成 (ssb_init_t05 − ssb_init)/8(无 edit 存在);
   分层 permutation 同主分析。若依旧显著 → 信号是题级不稳定/RTM,不是 edit 因果。
③ 重合率:|pred ∩ 自家 L2 history 名单| / |pred|;L1 同理(∩ L1 依赖名单)。
"""
from __future__ import annotations
import glob, json, os, random, re

ST = "/remote-home/ziyesong/SkillTriage"
N_PERM = 10000
rng = random.Random(7)
EDITS = [("ssb", n) for n in (1, 3, 4, 5, 6)] + [("ssb2", n) for n in range(1, 12)]


def labels(run, n):
    return json.load(open(f"{ST}/runs/labels/{run}_edit_{n:04d}.json"))["tasks"]


def man(run, n, cond):
    p = f"{ST}/runs/manifests/ladder_ssb/{run}_{n:04d}_{cond}.json"
    return json.load(open(p)) if os.path.exists(p) else None


def union(m, side="break"):
    key = "at_risk_regressions" if side == "break" else "expected_fixes"
    return set(map(str, m["predicted_impact"][key]))


def evid_names(run, n):
    ev = json.load(open(f"{ST}/runs/ladder_ssb/evidence_{run}_{n:04d}.json"))
    l2names = set(re.findall(r"([0-9]+(?:-[0-9]+)?)\(-\d+\)", ev["L2"]))
    l1names = set(re.findall(r"^\s+([0-9]+(?:-[0-9]+)?) \(hits=", ev["L1"], re.M))
    return l1names, l2names


def rate_counts(tag):
    cnt = {}
    for f in sorted(glob.glob(f"{ST}/runs/rerun/{tag}/k*/results.jsonl")):
        for l in open(f):
            r = json.loads(l)
            tid = str(r["id"])
            a, b = cnt.get(tid, (0, 0))
            cnt[tid] = (a + (1 if str(r.get("hard")) in ("1", "1.0") else 0), b + 1)
    return cnt


def strat_test(rows, groups, direction=-1):
    """rows: per edit list of (id, before_count, delta); groups: per edit set"""
    es = []
    for tasks, grp in zip(rows, groups):
        ids = {t[0] for t in tasks}
        g = grp & ids
        if not g or len(g) == len(ids): continue
        st = {}
        for tid, b, d in tasks:
            st.setdefault(b, []).append((d, tid in g))
        es.append(st)
    def contr(e):
        P = [d for st in e for prs in st.values() for d, g in prs if g]
        C = [d for st in e for prs in st.values() for d, g in prs if not g]
        return (sum(P) / len(P) - sum(C) / len(C)) if P and C else None
    obs = contr(es)
    if obs is None: return None, None, 0
    hits = 0
    for _ in range(N_PERM):
        sh = []
        for st in es:
            st2 = {}
            for k, prs in st.items():
                ds = [d for d, _ in prs]; fl = [g for _, g in prs]
                rng.shuffle(ds); st2[k] = list(zip(ds, fl))
            sh.append(st2)
        c = contr(sh)
        if direction < 0 and c <= obs: hits += 1
        elif direction > 0 and c >= obs: hits += 1
    return round(obs, 4), round((hits + 1) / (N_PERM + 1), 5), len(es)


def main():
    real_rows, null_rows = [], []
    t07 = rate_counts("ssb_init"); t05 = rate_counts("ssb_init_t05")
    for run, n in EDITS:
        real_rows.append([(str(t["id"]), int(t["pass_before"].split("/")[0]), t["delta"]) for t in labels(run, n)])
        nr = []
        for t in labels(run, n):
            tid = str(t["id"])
            if tid in t07 and tid in t05:
                b = t07[tid][0]
                nr.append((tid, b, t05[tid][0] / max(t05[tid][1], 1) - t07[tid][0] / max(t07[tid][1], 1)))
        null_rows.append(nr)
    out = {}
    for cond in ("L1", "L2"):
        preds, copied, novel, l1cp = [], [], [], []
        ov_hist, ov_dep = [], []
        for run, n in EDITS:
            m = man(run, n, cond)
            u = union(m) if m else set()
            l1n, l2n = evid_names(run, n)
            preds.append(u)
            copied.append(u & l2n); novel.append(u - l2n)
            l1cp.append(u & l1n)
            if u:
                ov_hist.append(len(u & l2n) / len(u)); ov_dep.append(len(u & l1n) / len(u))
        c, p, ne = strat_test(real_rows, preds)
        out[f"{cond}_break_real"] = dict(contrast=c, p=p, n=ne)
        c, p, ne = strat_test(null_rows, preds)
        out[f"{cond}_break_crossTnull"] = dict(contrast=c, p=p, n=ne)
        c, p, ne = strat_test(real_rows, copied)
        out[f"{cond}_break_copiedL2names"] = dict(contrast=c, p=p, n=ne)
        c, p, ne = strat_test(real_rows, novel)
        out[f"{cond}_break_novel"] = dict(contrast=c, p=p, n=ne)
        c, p, ne = strat_test(real_rows, l1cp)
        out[f"{cond}_break_fromL1deplist"] = dict(contrast=c, p=p, n=ne)
        out[f"{cond}_overlap"] = dict(mean_frac_from_history=round(sum(ov_hist) / len(ov_hist), 3),
                                      mean_frac_from_deplist=round(sum(ov_dep) / len(ov_dep), 3))
        for k in (f"{cond}_break_real", f"{cond}_break_crossTnull", f"{cond}_break_copiedL2names",
                  f"{cond}_break_novel", f"{cond}_break_fromL1deplist", f"{cond}_overlap"):
            print(k, out[k], flush=True)
    json.dump(out, open(f"{ST}/runs/analysis/addendum2/ladder_ssb_nullcheck.json", "w"), indent=1)
    print("saved")


if __name__ == "__main__":
    main()
