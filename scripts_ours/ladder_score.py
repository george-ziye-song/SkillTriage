#!/usr/bin/env python3
"""Ladder 主分析(phase2_directives §1):L0/L1/L2/L3 四条件的分层 group contrast。

统计量与 ladder_build.power_sim 预验证的一致:
  pooled contrast = meanΔ(被点名) − meanΔ(未点名),全 edit 合并;
  null = edit 内、before-count 层内重排 Δ(控制均值回归),N=10000,单侧。
另:L1/L2 相对 L0 的配对差检验(edit 级 condition 互换 sign-flip);
   RAND 对照(与 L0 同尺寸的随机点名);coverage 统计。
L3 只在未揭示半上评(点名与 universe 都取未揭示半)。
"""
from __future__ import annotations
import glob, json, os, random

ST = "/remote-home/ziyesong/SkillTriage"
N_PERM = 10000
rng = random.Random(2026)
import argparse
_ap = argparse.ArgumentParser(); _ap.add_argument("--bench", choices=("lm", "ssb"), default="lm")
BENCH = _ap.parse_args().bench
MAN_DIR = f"{ST}/runs/manifests/" + ("ladder" if BENCH == "lm" else "ladder_ssb")
OUT_JSON = f"{ST}/runs/analysis/addendum2/" + ("ladder_results.json" if BENCH == "lm" else "ladder_ssb_results.json")


def edit_iter():
    if BENCH == "lm":
        for run in ("r1", "r2", "r3"):
            for f in sorted(glob.glob(f"{ST}/runs/evolve_{run}/steps/step_*/step_record.json")):
                yield run, json.load(open(f))["step"]
    else:
        yield from [("ssb", n) for n in (1, 3, 4, 5, 6)] + [("ssb2", n) for n in range(1, 12)]


def labels(run, n):
    s = f"{n:04d}"
    p = f"{ST}/runs/labels/edit_{s}.json" if run == "r1" else f"{ST}/runs/labels/{run}_edit_{s}.json"
    return json.load(open(p))["tasks"]


def manifest(run, n, cond):
    p = f"{MAN_DIR}/{run}_{n:04d}_{cond}.json"
    return json.load(open(p)) if os.path.exists(p) else None


def pred_set(man, side, agg):
    key = "at_risk_regressions" if side == "break" else "expected_fixes"
    if agg == "union":
        return set(man["predicted_impact"][key])
    ids = {}
    for s in man["samples"]:
        for x in s.get(key, []):
            ids[x] = ids.get(x, 0) + 1
    need = (man["n_samples"] + 1) // 2
    return {x for x, c in ids.items() if c >= need}


def build_strata(cond, side, agg, override_groups=None):
    """→ list of (strata dict before_count -> [(delta, in_group)]), plus coverage rows"""
    out, cov = [], []
    for run, n in edit_iter():
        man = manifest(run, n, cond if override_groups is None else "L0")
        if man is None: continue
        tasks = labels(run, n)
        if cond == "L3":
            man3 = manifest(run, n, "L3")
            if man3 is None: continue
            rev = set(map(str, man3["revealed"]))
            tasks = [t for t in tasks if str(t["id"]) not in rev]
            man = man3
        grp = pred_set(man, side, agg) if override_groups is None else override_groups[(run, n)]
        ids = {str(t["id"]) for t in tasks}
        grp = grp & ids
        cov.append(dict(run=run, step=n, n_pred=len(grp), n_universe=len(ids)))
        if not grp or len(grp) == len(ids): continue
        st = {}
        for t in tasks:
            b = int(t["pass_before"].split("/")[0])
            st.setdefault(b, []).append((t["delta"], str(t["id"]) in grp))
        out.append(st)
    return out, cov


def contr(es):
    P = [d for st in es for prs in st.values() for d, g in prs if g]
    C = [d for st in es for prs in st.values() for d, g in prs if not g]
    if not P or not C: return None
    return sum(P) / len(P) - sum(C) / len(C)


def shuffled(es):
    sh = []
    for st in es:
        st2 = {}
        for k, prs in st.items():
            ds = [d for d, _ in prs]; fl = [g for _, g in prs]
            rng.shuffle(ds)
            st2[k] = list(zip(ds, fl))
        sh.append(st2)
    return sh


def pooled_test(es, direction):
    obs = contr(es)
    if obs is None: return None, None
    hits = 0
    for _ in range(N_PERM):
        c = contr(shuffled(es))
        if direction < 0 and c <= obs: hits += 1
        elif direction > 0 and c >= obs: hits += 1
    return obs, (hits + 1) / (N_PERM + 1)


def paired_diff(cond_a, cond_b, side, agg, direction):
    """H0:两条件同等信息量。统计量 = contrast(a) − contrast(b);
    null:每个 edit 独立以 0.5 概率互换两条件的点名集合。方向:a 比 b 更好。"""
    pairs = []
    for run, n in edit_iter():
        ma, mb = manifest(run, n, cond_a), manifest(run, n, cond_b)
        if ma is None or mb is None: continue
        tasks = labels(run, n)
        ga = pred_set(ma, side, agg) & {str(t["id"]) for t in tasks}
        gb = pred_set(mb, side, agg) & {str(t["id"]) for t in tasks}
        if not ga or not gb or len(ga) == len(tasks) or len(gb) == len(tasks): continue
        st = lambda grp: {b: [(t["delta"], str(t["id"]) in grp) for t in tasks
                              if int(t["pass_before"].split("/")[0]) == b]
                          for b in {int(t["pass_before"].split("/")[0]) for t in tasks}}
        pairs.append((st(ga), st(gb)))
    if not pairs: return None
    stat = lambda ps: contr([a for a, _ in ps]) - contr([b for _, b in ps])
    obs = stat(pairs)
    hits = 0
    for _ in range(N_PERM):
        fl = [(b, a) if rng.random() < 0.5 else (a, b) for a, b in pairs]
        s = stat(fl)
        if direction < 0 and s <= obs: hits += 1
        elif direction > 0 and s >= obs: hits += 1
    return dict(n_pairs=len(pairs), diff=round(obs, 4), p=round((hits + 1) / (N_PERM + 1), 5))


def main():
    res = {"n_perm": N_PERM, "conditions": {}, "diffs": {}, "rand_control": {}}
    for cond in ("L0", "L05", "L1h", "L1", "L2", "L3"):
        for side, direction in (("break", -1), ("fix", 1)):
            for agg in ("union", "majority"):
                es, cov = build_strata(cond, side, agg)
                obs, p = pooled_test(es, direction)
                sizes = [c["n_pred"] for c in cov]
                res["conditions"][f"{cond}_{side}_{agg}"] = dict(
                    n_edits=len(es), contrast=None if obs is None else round(obs, 4),
                    p=None if p is None else round(p, 5),
                    mean_set=round(sum(sizes) / max(len(sizes), 1), 1),
                    mean_universe=round(sum(c["n_universe"] for c in cov) / max(len(cov), 1), 1))
                print(f"{cond} {side} {agg}: n={len(es)} contrast={obs if obs is None else round(obs,4)} p={p} set~{res['conditions'][f'{cond}_{side}_{agg}']['mean_set']}", flush=True)
    # RAND 对照:与 L0 union 同尺寸的随机集合(break 侧)
    sizes = {}
    for run, n in edit_iter():
        m = manifest(run, n, "L0")
        if m: sizes[(run, n)] = len(pred_set(m, "break", "union"))
    groups = {}
    for run, n in edit_iter():
        if (run, n) not in sizes: continue
        ids = [str(t["id"]) for t in labels(run, n)]
        rng.shuffle(ids)
        groups[(run, n)] = set(ids[:sizes[(run, n)]])
    es, _ = build_strata("L0", "break", "union", override_groups=groups)
    obs, p = pooled_test(es, -1)
    res["rand_control"] = dict(contrast=None if obs is None else round(obs, 4), p=p)
    print(f"RAND break: contrast={obs} p={p}", flush=True)
    # 条件间配对差(同 universe 的 L1/L2 vs L0;L3 universe 不同不做)
    for a, b in (("L05", "L0"), ("L1h", "L05"), ("L1h", "L0"), ("L1", "L0"), ("L2", "L0"), ("L2", "L1")):
        for side, direction in (("break", -1), ("fix", 1)):
            d = paired_diff(a, b, side, "union", direction)
            res["diffs"][f"{a}_vs_{b}_{side}"] = d
            print(f"{a}-{b} {side}: {d}", flush=True)
    os.makedirs(f"{ST}/runs/analysis/addendum2", exist_ok=True)
    json.dump(res, open(OUT_JSON, "w"), indent=1)
    print("saved", OUT_JSON)


if __name__ == "__main__":
    main()
