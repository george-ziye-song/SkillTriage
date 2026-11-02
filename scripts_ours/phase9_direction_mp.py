#!/usr/bin/env python3
"""phase9 §三 并行版:256 核机器上把单线程的正则扫描铺开。
GPU 对正则匹配没用;真正的瓶颈是 ~1.76M 次多 KB 文本的 re.search,属纯 CPU 任务。
文本在父进程加载一次,子进程靠 fork 的写时复制共享,无需 pickle 大对象。"""
import sys, glob, json, re, os, collections
from math import comb
from multiprocessing import Pool
sys.path.insert(0, "/remote-home/ziyesong/SkillTriage/scripts_ours")
import phase9_layers as P
from scipy.stats import fisher_exact
ST = P.ST; BE = {"lm": set(), "ssb": P.DIRTY}

TEXTS = {}                      # (tag,bench) -> list[str],父进程填好后 fork 共享
def flat(tag, bench):
    if (tag, bench) in TEXTS: return TEXTS[(tag, bench)]
    d = P.load(tag, bench); out = []
    for t, v in d.items():
        if t in BE[bench]: continue
        for x in v:
            out.append(x if bench == "ssb" else (str(x.get("response","")) + "\n" + str(x.get("predicted_text",""))))
    TEXTS[(tag, bench)] = out
    P._CACHE.clear()            # 文本已提取,释放原始结构
    return out

def job(item):
    i, rx, pt, ct, bench = item
    try: pat = re.compile(rx, re.I)
    except Exception: return i, None
    A = TEXTS[(pt, bench)]; B = TEXTS[(ct, bench)]
    ra = sum(1 for z in A if pat.search(z)) / len(A)
    rb = sum(1 for z in B if pat.search(z)) / len(B)
    return i, rb - ra

if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--suffixes", nargs="+", default=["", "_35b"])
    ap.add_argument("--labels", nargs="+", default=["9B", "35B"])
    ap.add_argument("--out", default="direction_accuracy")
    ap.add_argument("--workers", type=int, default=64)
    a = ap.parse_args()
    meta, work = [], []
    for suf, mdl in zip(a.suffixes, a.labels):
        for bench in ("lm", "ssb"):
            for f in sorted(glob.glob(f"{ST}/runs/manifests/lstate{suf}/{bench}_*.json")):
                d = json.load(open(f)); run, n = d["run"], d["step"]
                pt = P.ptag(bench, run, n); ct = f"cand_{n:04d}" if run == "r1" else f"{run}_{n:04d}"
                flat(pt, bench); flat(ct, bench)
                for s in d["samples"]:
                    for x in s["assertions"]:
                        if not x["valid"]: continue
                        meta.append(dict(model=mdl, bench=bench, edit=f"{run}#{n}", said=x["direction"]))
                        work.append((len(meta) - 1, x["regex"], pt, ct, bench))
    print(f"文本已加载:{len(TEXTS)} 个 tag,合计 {sum(len(v) for v in TEXTS.values())} 条轨迹")
    print(f"待扫断言 {len(work)} 条,用 {a.workers} 个进程并行", flush=True)
    with Pool(a.workers) as pool:
        for i, dd in pool.imap_unordered(job, work, chunksize=4):
            meta[i]["delta"] = None if dd is None else round(dd, 6)
    recs = [m for m in meta if m.get("delta") is not None]
    json.dump(recs, open(f"{ST}/runs/analysis/phase9/{a.out}_records.json", "w"), ensure_ascii=False)
    out = {}
    print(f"\n{'模型/场地':16s}{'正确率':>9s}{'说up%':>8s}{'实up%':>8s}{'边际白送':>10s}{'超额':>9s}{'2x2 Fisher p':>14s}")
    for mdl in a.labels:
        for bench in ("lm", "ssb"):
            R = [r for r in recs if r["model"] == mdl and r["bench"] == bench and abs(r["delta"]) > 1e-9]
            zero = sum(1 for r in recs if r["model"] == mdl and r["bench"] == bench and abs(r["delta"]) <= 1e-9)
            if not R: continue
            tot = len(R)
            A_ = sum(1 for r in R if r["said"] == "up" and r["delta"] > 0)
            B_ = sum(1 for r in R if r["said"] == "up" and r["delta"] < 0)
            C_ = sum(1 for r in R if r["said"] == "down" and r["delta"] > 0)
            D_ = sum(1 for r in R if r["said"] == "down" and r["delta"] < 0)
            acc = (A_ + D_) / tot; psu = (A_ + B_) / tot; pau = (A_ + C_) / tot
            chance = psu * pau + (1 - psu) * (1 - pau)
            _, pf = fisher_exact([[A_, B_], [C_, D_]])
            lo = sum(comb(tot, i) * 0.5 ** tot for i in range(A_ + D_, tot + 1))
            out[f"{mdl}_{bench}"] = dict(n=tot, correct=A_+D_, acc=round(acc,4), said_up=round(psu,4),
                actual_up=round(pau,4), chance_from_marginals=round(chance,4), excess=round(acc-chance,4),
                fisher_p=float(f"{pf:.3e}"), binom_p_vs_50=float(f"{min(1,2*lo):.3e}"),
                excluded_zero=zero, exclusion_rate=round(zero/(zero+tot)*100,1),
                table=dict(su_au=A_, su_ad=B_, sd_au=C_, sd_ad=D_))
            print(f"{mdl+'/'+bench:16s}{acc*100:8.1f}%{psu*100:7.0f}%{pau*100:7.0f}%{chance*100:9.1f}%"
                  f"{(acc-chance)*100:+8.1f}pp{pf:14.2e}")
    json.dump(out, open(f"{ST}/runs/analysis/phase9/{a.out}.json", "w"), ensure_ascii=False, indent=1)
    print(f"\nsaved {a.out}.json")
