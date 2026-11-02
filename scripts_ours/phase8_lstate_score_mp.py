#!/usr/bin/env python3
"""phase8/§9-4 Lstate 评分的并行版(256 核机器上把正则扫描铺开)。
与 phase8_lstate_score.py 同口径、同聚合规则、同四个对照,只把
「(正则 × 轨迹集) 的扫描」这一步改成多进程;统计部分仍在父进程单线程做。
文本在父进程加载一次,子进程靠 fork 写时复制共享。"""
import argparse, collections, glob, json, math, os, random, re, sys
from multiprocessing import Pool
sys.path.insert(0, "/remote-home/ziyesong/SkillTriage/scripts_ours")
import phase9_layers as P
import phase8_lstate_score as S

ST = P.ST
rng = random.Random(8080)
BE = {"lm": set(), "ssb": P.DIRTY}
TEXTS = {}          # (tag,bench,scheme) -> list[str]

def flat(tag, bench, scheme):
    key = (tag, bench, scheme)
    if key in TEXTS: return TEXTS[key]
    kd = None if scheme == "same_batch" else {1, 2, 3, 4}
    d = P.load(tag, bench, kd)
    out = []
    for t, v in d.items():
        if t in BE[bench]: continue
        for x in v:
            out.append(x if bench == "ssb" else (str(x.get("response","")) + "\n" + str(x.get("predicted_text",""))))
    TEXTS[key] = out
    return out

def job(item):
    i, rx, pk, ck = item
    try: pat = re.compile(rx, re.I)
    except Exception: return i, None
    A, B = TEXTS[pk], TEXTS[ck]
    if not A or not B: return i, None
    return i, sum(1 for z in B if pat.search(z))/len(B) - sum(1 for z in A if pat.search(z))/len(A)

def build(bench, suffix):
    C = S.BENCH[bench]
    asser = S.load_assertions(bench, suffix)
    fr = json.load(open(f"{ST}/runs/analysis/phase3/false_rejection_{'livemath' if bench=='lm' else 'ssb'}.json"))["rows"]
    truth = {r["edit"]: r["mean_delta_pp"] for r in fr}
    rows, work, idx = [], [], 0
    for run, n in C["edits"]:
        A = asser.get((run, n), [])
        if not A: continue
        pt, ct = S.parent_tag(bench, run, n), S.cand_tag(bench, run, n)
        rec = dict(edit=f"{run}#{n}", heldout=truth.get(f"{run}#{n}"), slots={})
        for scheme in ("same_batch", "split_half"):
            flat(pt, bench, scheme); flat(ct, bench, scheme)
            top = [x for x in A if x[2] == 0] or A
            rec["slots"][(scheme, "primary")] = [(idx, top[0][1])]
            work.append((idx, top[0][0], (pt, bench, scheme), (ct, bench, scheme))); idx += 1
            ws = []
            for rx, sg, _ in A:
                ws.append((idx, sg)); work.append((idx, rx, (pt, bench, scheme), (ct, bench, scheme))); idx += 1
            rec["slots"][(scheme, "weighted")] = ws
            if scheme == "split_half":
                pcp, pcc = S.pass_counts(pt, {5,6,7,8}), S.pass_counts(ct, {5,6,7,8})
                com = [t for t in pcp if t in pcc and t not in C["excl"]]
                rec["split_half_heldout"] = (round(sum(pcc[t][0]/pcc[t][1]-pcp[t][0]/pcp[t][1] for t in com)/len(com)*100, 3)
                                             if com else None)
        rows.append(rec)
    return rows, work

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--suffix", default=""); ap.add_argument("--workers", type=int, default=64)
    a = ap.parse_args()
    out = {"power_thresholds": {"ssb_n16": 0.497, "lm_n36": 0.328, "lm_within_parent_n24": 0.407},
           "aggregation_rule": "主=editor 自排第一的有效断言;次=全部有效断言方向加权和(开跑前写死)"}
    for bench in ("ssb", "lm"):
        rows, work = build(bench, a.suffix)
        print(f"[{bench}] {len(rows)} 个 edit,{len(work)} 次扫描,{a.workers} 进程并行", flush=True)
        vals = {}
        with Pool(a.workers) as pool:
            for i, d in pool.imap_unordered(job, work, chunksize=4):
                vals[i] = d
        valid = []
        for r in rows:
            for (scheme, agg), slots in r["slots"].items():
                if agg == "primary":
                    i, sg = slots[0]; v = vals.get(i)
                    r[f"{scheme}_primary"] = None if v is None else round(sg * v, 6)
                else:
                    tot = cnt = 0
                    for i, sg in slots:
                        v = vals.get(i)
                        if v is not None: tot += sg * v; cnt += 1
                    r[f"{scheme}_weighted"] = round(tot / cnt, 6) if cnt else None
            r.pop("slots")
            if r.get("same_batch_primary") is not None and r.get("heldout") is not None: valid.append(r)
        res = dict(n_valid=len(valid), rows=rows)
        for scheme in ("same_batch", "split_half"):
            for agg in ("primary", "weighted"):
                yk = "split_half_heldout" if scheme == "split_half" else "heldout"
                ok = [r for r in valid if r.get(f"{scheme}_{agg}") is not None and r.get(yk) is not None]
                if len(ok) < 5: continue
                xs = [r[f"{scheme}_{agg}"] for r in ok]; ys = [r[yk] for r in ok]
                o = S.spearman(xs, ys)
                res[f"{scheme}_{agg}"] = dict(n=len(xs), rho=round(o,3), p_perm=round(S.perm_p(xs,ys,o),4))
                if bench == "lm":
                    w = S.within_parent(bench, [(r["edit"].split("#")[0], int(r["edit"].split("#")[1])) for r in ok], xs, ys)
                    if w: res[f"{scheme}_{agg}_within_parent"] = w
        gx, gy = [], []
        for r in valid:
            run, n = r["edit"].split("#")
            rec = json.load(open(f"{ST}/runs/evolve_{run}/steps/step_{int(n):04d}/step_record.json"))
            cg = rec.get("candidate_gate_score")
            if cg is not None: gx.append(cg - rec["best_score"]); gy.append(r["heldout"])
        if len(gx) >= 5:
            o = S.spearman(gx, gy)
            res["control_gate_score"] = dict(n=len(gx), rho=round(o,3), p_perm=round(S.perm_p(gx,gy,o),4))
        out[bench] = res
        print(f"=== {bench}{a.suffix} (有效 {len(valid)})")
        for k in ("same_batch_primary","split_half_primary","same_batch_weighted","split_half_weighted"):
            if k in res: print(f"  {k:24s} ρ={res[k]['rho']:+.3f} p={res[k]['p_perm']:.4f} (n={res[k]['n']})")
        for k in list(res):
            if k.endswith("_within_parent"):
                print(f"  {k:24s} rho={res[k]['rho']:+.3f} p={res[k]['p_perm']:.4f} (n={res[k]['n_used']})")
        if "control_gate_score" in res:
            c = res["control_gate_score"]; print(f"  [对照1] gate 分数判据 ρ={c['rho']:+.3f} p={c['p_perm']:.4f}", flush=True)
        TEXTS.clear(); P._CACHE.clear()
    json.dump(out, open(f"{ST}/runs/analysis/phase8/lstate_score{a.suffix}.json","w"), ensure_ascii=False, indent=1)
    print(f"\nsaved lstate_score{a.suffix}.json")

if __name__ == "__main__":
    main()
