#!/usr/bin/env python3
"""phase6 §七:9B vs 35B editor 的全量对照(零新推理,只读两套 manifest)。

对每一项实验,两套结果用**同一套统计量**并列。判"差不多"的标准在
`editor_swap_plan.md` §3 预先写死:
  一致   = 全部判读行相同,且每个主统计量方向相同
  部分一致 = 判读行相同,但至少一个主统计量跨过显著性阈值
  不一致  = 任一判读行不同

输出 runs/analysis/phase6/model_compare_9b_vs_35b.json
"""
from __future__ import annotations
import collections, glob, json, os, random

ST = "/remote-home/ziyesong/SkillTriage"
rng = random.Random(3535)
N_PERM = 10000
DIRTY = {'1563','191-40','24-23','269-44','280-17','302-1','34210','37229','38703','38823',
         '42216','42515','47842','50521','50952','52575','53449','567-21','57590','59794','7665','82-38'}


def edits(bench):
    if bench == "lm":
        return [(r, n) for r in ("r1", "r2", "r3") for n in range(1, 13)]
    return [("ssb", n) for n in (1, 3, 4, 5, 6)] + [("ssb2", n) for n in range(1, 12)]


def labels(run, n):
    s = f"{n:04d}"
    p = f"{ST}/runs/labels/edit_{s}.json" if run == "r1" else f"{ST}/runs/labels/{run}_edit_{s}.json"
    return json.load(open(p))["tasks"]


def man_dir(bench, model):
    base = "ladder" if bench == "lm" else "ladder_ssb"
    return f"{ST}/runs/manifests/{base}" + ("_35b" if model == "35b" else "")


def load_man(bench, model, run, n, cond):
    p = f"{man_dir(bench, model)}/{run}_{n:04d}_{cond}.json"
    return json.load(open(p)) if os.path.exists(p) else None


def pred(man, side, agg="union"):
    key = "at_risk_regressions" if side == "break" else "expected_fixes"
    if agg == "union":
        return set(map(str, man["predicted_impact"][key]))
    cnt = collections.Counter()
    for s in man["samples"]:
        for x in map(str, s.get(key, [])): cnt[x] += 1
    need = (man["n_samples"] + 1) // 2
    return {x for x, c in cnt.items() if c >= need}


# ---------- 分层 group contrast(与 ladder_score.py 同口径) ----------
def strat_test(bench, model, cond, side, agg="union"):
    direction = -1 if side == "break" else 1
    es = []
    excl = DIRTY if bench == "ssb" else set()
    for run, n in edits(bench):
        m = load_man(bench, model, run, n, cond)
        if m is None: continue
        ts = [t for t in labels(run, n) if str(t["id"]) not in excl]
        if cond == "L3":
            rev = set(map(str, m.get("revealed") or []))
            ts = [t for t in ts if str(t["id"]) not in rev]
        g = pred(m, side, agg) & {str(t["id"]) for t in ts}
        if not g or len(g) == len(ts): continue
        st = {}
        for t in ts:
            st.setdefault(int(t["pass_before"].split("/")[0]), []).append((t["delta"], str(t["id"]) in g))
        es.append(st)
    def contr(e):
        P = [d for s in e for pr in s.values() for d, f in pr if f]
        C = [d for s in e for pr in s.values() for d, f in pr if not f]
        return sum(P) / len(P) - sum(C) / len(C) if P and C else None
    obs = contr(es)
    if obs is None: return dict(n_edits=0, contrast=None, p=None)
    hits = 0
    for _ in range(N_PERM):
        sh = []
        for s in es:
            s2 = {}
            for k, pr in s.items():
                ds = [d for d, _ in pr]; fl = [f for _, f in pr]
                rng.shuffle(ds); s2[k] = list(zip(ds, fl))
            sh.append(s2)
        c = contr(sh)
        if direction < 0 and c <= obs: hits += 1
        elif direction > 0 and c >= obs: hits += 1
    return dict(n_edits=len(es), contrast=round(obs, 4), p=round((hits + 1) / (N_PERM + 1), 4))


def set_stats(bench, cond, side):
    """两模型的点名集合规模与 Jaccard(同 edit 同条件逐对)"""
    sizes = {"9b": [], "35b": []}; jac = []
    for run, n in edits(bench):
        a = load_man(bench, "9b", run, n, cond); b = load_man(bench, "35b", run, n, cond)
        if a is None or b is None: continue
        sa, sb = pred(a, side), pred(b, side)
        sizes["9b"].append(len(sa)); sizes["35b"].append(len(sb))
        u = sa | sb
        jac.append(len(sa & sb) / len(u) if u else 1.0)
    mean = lambda v: round(sum(v) / len(v), 2) if v else None
    return dict(n_pairs=len(jac), mean_set_9b=mean(sizes["9b"]), mean_set_35b=mean(sizes["35b"]),
                mean_jaccard=round(sum(jac) / len(jac), 3) if jac else None)


def lask_rate(bench, model):
    ask = tot = 0
    for run, n in edits(bench):
        m = load_man(bench, model, run, n, "Lask")
        if m is None: continue
        for s in m["samples"]:
            tot += 1; ask += bool(s.get("requested_log"))
    return dict(requested=ask, total=tot)


def lmust_choice(model):
    out = {}
    suf = "_35b" if model == "35b" else ""
    for bench in ("lm", "ssb"):
        cnt = collections.Counter(); pos = collections.Counter(); tot = 0
        for f in glob.glob(f"{ST}/runs/manifests/lmust{suf}/{bench}_*_B.json"):
            for s in json.load(open(f))["samples"]:
                c = str(s.get("information_choice", "")).strip("[]")
                if not c: continue
                cnt[c] += 1; tot += 1
                order = s.get("menu_order") or []
                if c in order: pos[order.index(c) + 1] += 1
        out[bench] = dict(total=tot, dist={k: round(v / tot * 100, 1) for k, v in cnt.most_common()},
                          position_pct={k: round(v / sum(pos.values()) * 100, 1) for k, v in sorted(pos.items())} if pos else {})
    return out


def pc_del5(model):
    """del_5 的 L0fix 点名命中 44 题里负Δ题的数量 vs 随机期望"""
    d = "pc_35b" if model == "35b" else "manifests"
    p = f"{ST}/runs/manifests/pc_35b/pc_del_5_L0fix.json" if model == "35b" else f"{ST}/runs/manifests/pc_del_5_L0fix.json"
    if not os.path.exists(p): return None
    pr = set(map(str, json.load(open(p))["predicted_impact"]["at_risk_regressions"]))
    rows = json.load(open(f"{ST}/runs/analysis/addendum2/5_1_del5_pertask.json"))["per_task_rows_sorted_by_delta"]
    ids = {str(r["id"]) for r in rows}; neg = {str(r["id"]) for r in rows if r["delta"] < 0}
    inp = pr & ids
    return dict(n_named=len(pr), n_in_44=len(inp), hit_negative=len(inp & neg),
                random_expect=round(len(inp) * len(neg) / len(ids), 2) if inp else 0.0,
                n_negative_tasks=len(neg))


def main():
    os.makedirs(f"{ST}/runs/analysis/phase6", exist_ok=True)
    out = {"criteria": "见 editor_swap_plan.md §3(预先写死)"}
    conds = ["L0", "L05", "L1", "L1h", "L2", "L3"]
    for bench in ("lm", "ssb"):
        out[bench] = {}
        for cond in conds:
            row = {}
            for side in ("break", "fix"):
                for model in ("9b", "35b"):
                    row[f"{side}_{model}"] = strat_test(bench, model, cond, side)
                row[f"{side}_sets"] = set_stats(bench, cond, side)
            out[bench][cond] = row
            b9, b35 = row["break_9b"], row["break_35b"]
            f9, f35 = row["fix_9b"], row["fix_35b"]
            print(f"[{bench}] {cond:4s} break 9B p={b9['p']} / 35B p={b35['p']}"
                  f"  | fix 9B p={f9['p']} / 35B p={f35['p']}"
                  f"  | 点名集 Jaccard(break)={row['break_sets']['mean_jaccard']}", flush=True)
        out[bench]["Lask"] = {m: lask_rate(bench, m) for m in ("9b", "35b")}
        print(f"[{bench}] Lask 索取: 9B {out[bench]['Lask']['9b']} / 35B {out[bench]['Lask']['35b']}")
    out["lmust"] = {m: lmust_choice(m) for m in ("9b", "35b")}
    print("\nLmust-B 选择分布:")
    for m in ("9b", "35b"):
        for b in ("lm", "ssb"):
            print(f"  {m} {b}: {out['lmust'][m][b]['dist']}  位置分布 {out['lmust'][m][b]['position_pct']}")
    out["pc_del5_L0fix"] = {m: pc_del5(m) for m in ("9b", "35b")}
    print(f"\ndel_5 L0fix: 9B {out['pc_del5_L0fix']['9b']}\n             35B {out['pc_del5_L0fix']['35b']}")
    json.dump(out, open(f"{ST}/runs/analysis/phase6/model_compare_9b_vs_35b.json", "w"),
              ensure_ascii=False, indent=1)
    print("\nsaved runs/analysis/phase6/model_compare_9b_vs_35b.json")


if __name__ == "__main__":
    main()
