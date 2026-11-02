#!/usr/bin/env python3
"""分片扫描:每个进程独立加载自己那几个 edit 的文本,互不共享、不 fork 大内存。
用法:phase9_shard_scan.py --suffix _v2_35b --bench lm --shard 0 --nshard 6"""
import argparse, glob, json, os, re, signal, sys
sys.path.insert(0, "/remote-home/ziyesong/SkillTriage/scripts_ours")
import phase9_layers as P
import phase8_lstate_score as S
ST = P.ST; BE = {"lm": set(), "ssb": P.DIRTY}
TIMED_OUT = []   # 因回溯超时被丢弃的正则,照实报排除率

def flat(tag, bench, scheme, cache):
    key = (tag, scheme)
    if key in cache: return cache[key]
    d = P.load(tag, bench, None if scheme == "same_batch" else {1,2,3,4})
    out = []
    for t, v in d.items():
        if t in BE[bench]: continue
        for x in v:
            out.append(x if bench == "ssb" else (str(x.get("response","")) + "\n" + str(x.get("predicted_text",""))))
    cache[key] = out
    P._CACHE.clear()
    return out

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    for k in ("suffix","bench"): ap.add_argument(f"--{k}", required=True)
    ap.add_argument("--shard", type=int, required=True); ap.add_argument("--nshard", type=int, required=True)
    a = ap.parse_args()
    C = S.BENCH[a.bench]; asser = S.load_assertions(a.bench, a.suffix)
    edits = [e for i, e in enumerate(C["edits"]) if i % a.nshard == a.shard]
    res = {}
    for run, n in edits:
        A = asser.get((run, n), [])
        if not A: continue
        cache = {}
        pt, ct = S.parent_tag(a.bench, run, n), S.cand_tag(a.bench, run, n)
        rec = {}
        for scheme in ("same_batch", "split_half"):
            Ax = flat(pt, a.bench, scheme, cache); Bx = flat(ct, a.bench, scheme, cache)
            def rate(rx):
                # 灾难性回溯保护:单个正则在一侧文本上的扫描限时 90s(分片是单线程,SIGALRM 可用)
                try: pat = re.compile(rx, re.I)
                except Exception: return None
                if not Ax or not Bx: return None
                def _to(sig, frm): raise TimeoutError()
                old = signal.signal(signal.SIGALRM, _to)
                try:
                    signal.alarm(90)
                    ra = sum(1 for z in Ax if pat.search(z))/len(Ax)
                    rb = sum(1 for z in Bx if pat.search(z))/len(Bx)
                    signal.alarm(0)
                    return rb - ra
                except TimeoutError:
                    TIMED_OUT.append(rx[:80]); return None
                finally:
                    signal.alarm(0); signal.signal(signal.SIGALRM, old)
            top = [x for x in A if x[2] == 0] or A
            v = rate(top[0][0])
            rec[f"{scheme}_primary"] = None if v is None else round(top[0][1]*v, 6)
            tot = cnt = 0
            for rx, sg, _ in A:
                v2 = rate(rx)
                if v2 is not None: tot += sg*v2; cnt += 1
            rec[f"{scheme}_weighted"] = round(tot/cnt, 6) if cnt else None
            if scheme == "split_half":
                pcp, pcc = S.pass_counts(pt, {5,6,7,8}), S.pass_counts(ct, {5,6,7,8})
                com = [t for t in pcp if t in pcc and t not in C["excl"]]
                rec["split_half_heldout"] = (round(sum(pcc[t][0]/pcc[t][1]-pcp[t][0]/pcp[t][1] for t in com)/len(com)*100, 3) if com else None)
        res[f"{run}#{n}"] = rec
        print(f"  shard{a.shard}: {run}#{n} 完成", flush=True)
        cache.clear()
    os.makedirs(f"{ST}/runs/analysis/phase9/shards", exist_ok=True)
    json.dump(dict(rows=res, timed_out_regexes=TIMED_OUT, n_timed_out=len(TIMED_OUT)),
              open(f"{ST}/runs/analysis/phase9/shards/{a.bench}{a.suffix}_{a.shard}.json","w"))
    print(f"SHARD_{a.shard}_DONE", flush=True)
