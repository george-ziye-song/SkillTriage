#!/usr/bin/env python3
"""phase9 §三:断言方向正确率 + 边际平凡解释的排除检验(零推理)。
把逐条断言的 (说的方向, 实测Δ) 存盘,避免重复扫描全部轨迹。"""
import sys, glob, json, re, collections, os
from math import comb
sys.path.insert(0, "/remote-home/ziyesong/SkillTriage/scripts_ours")
import phase9_layers as P
from scipy.stats import fisher_exact
ST = P.ST; BE = {"lm": set(), "ssb": P.DIRTY}
_f = {}
def flat(tag, bench):
    if (tag, bench) in _f: return _f[(tag, bench)]
    d = P.load(tag, bench); out = []
    for t, v in d.items():
        if t in BE[bench]: continue
        for x in v:
            out.append(x if bench == "ssb" else (str(x.get("response","")) + "\n" + str(x.get("predicted_text",""))))
    _f[(tag, bench)] = out; return out

recs = []
for suf, mdl in (("", "9B"), ("_35b", "35B")):
    for bench in ("lm", "ssb"):
        for f in sorted(glob.glob(f"{ST}/runs/manifests/lstate{suf}/{bench}_*.json")):
            d = json.load(open(f)); run, n = d["run"], d["step"]
            A = flat(P.ptag(bench, run, n), bench)
            B = flat(f"cand_{n:04d}" if run == "r1" else f"{run}_{n:04d}", bench)
            if not A or not B: continue
            for s in d["samples"]:
                for x in s["assertions"]:
                    if not x["valid"]: continue
                    try: pat = re.compile(x["regex"], re.I)
                    except Exception: continue
                    dd = sum(1 for z in B if pat.search(z))/len(B) - sum(1 for z in A if pat.search(z))/len(A)
                    recs.append(dict(model=mdl, bench=bench, edit=f"{run}#{n}",
                                     said=x["direction"], delta=round(dd, 6)))
json.dump(recs, open(f"{ST}/runs/analysis/phase9/assertion_records.json", "w"), ensure_ascii=False)
print(f"逐条记录已存盘:{len(recs)} 条\n")
out = {}
print(f"{'模型/场地':16s}{'正确率':>9s}{'说up%':>8s}{'实up%':>8s}{'边际白送':>10s}{'超额':>8s}{'2x2 Fisher p':>14s}")
for mdl in ("9B", "35B"):
    for bench in ("lm", "ssb"):
        R = [r for r in recs if r["model"] == mdl and r["bench"] == bench and abs(r["delta"]) > 1e-9]
        zero = sum(1 for r in recs if r["model"] == mdl and r["bench"] == bench and abs(r["delta"]) <= 1e-9)
        tot = len(R)
        a = sum(1 for r in R if r["said"] == "up" and r["delta"] > 0)
        b = sum(1 for r in R if r["said"] == "up" and r["delta"] < 0)
        c = sum(1 for r in R if r["said"] == "down" and r["delta"] > 0)
        e = sum(1 for r in R if r["said"] == "down" and r["delta"] < 0)
        acc = (a + e) / tot
        psu = (a + b) / tot; pau = (a + c) / tot
        chance = psu * pau + (1 - psu) * (1 - pau)
        _, pf = fisher_exact([[a, b], [c, e]])
        lo = sum(comb(tot, i) * 0.5**tot for i in range(a + e, tot + 1))
        out[f"{mdl}_{bench}"] = dict(n=tot, correct=a+e, acc=round(acc, 4),
            said_up=round(psu, 4), actual_up=round(pau, 4), chance_from_marginals=round(chance, 4),
            excess=round(acc - chance, 4), fisher_p=float(f"{pf:.3e}"),
            binom_p_vs_50=float(f"{min(1,2*lo):.3e}"), excluded_zero=zero,
            table=dict(said_up_act_up=a, said_up_act_down=b, said_down_act_up=c, said_down_act_down=e))
        print(f"{mdl+'/'+bench:16s}{acc*100:8.1f}%{psu*100:7.0f}%{pau*100:7.0f}%{chance*100:9.1f}%"
              f"{(acc-chance)*100:+7.1f}pp{pf:14.2e}")
json.dump(out, open(f"{ST}/runs/analysis/phase9/direction_accuracy.json", "w"), ensure_ascii=False, indent=1)
print("\nsaved direction_accuracy.json + assertion_records.json")
