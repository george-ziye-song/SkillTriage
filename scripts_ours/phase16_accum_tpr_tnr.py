"""§1.3 累积 vs 加 k:把判对率拆成 TPR(该收的收了多少)/ TNR(该拒的拒了多少),逐对列出。
口径问题:phase16_zero.py 里 gap1/gap2 是平衡准确率,gap3 因没有负对退化成 raw(=TPR),表里三行不是一个口径。"""
import collections, glob, hashlib, json, os, sys, numpy as np
ST = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
rng = np.random.default_rng(0); R = 2000
def draws_of(tag):
    per = collections.defaultdict(list)
    for f in sorted(glob.glob(f"{ST}/runs/ksweep/sq/{tag}/k*/results.jsonl")):
        for l in open(f): r = json.loads(l); per[str(r["id"])].append(1 if str(r.get("hard", "0")).strip() in ("1", "1.0", "True") else 0)
    return per
def ho_of(tag):
    per = collections.defaultdict(list)
    for f in glob.glob(f"{ST}/runs/ksweep/sqho/{tag}/k*/results.jsonl"):
        for l in open(f): r = json.loads(l); per[str(r["id"])].append(1 if str(r.get("hard", "0")).strip() in ("1", "1.0", "True") else 0)
    return {t: np.mean(v) for t, v in per.items()}
init_md5 = hashlib.md5(open(f"{ST}/runs/repo_sandbox/skillopt/envs/searchqa/skills/initial.md", "rb").read()).hexdigest()
pairs = []
for cn in ("SQ_A1", "SQ_B1"):
    md5_to_tag = {init_md5: "init"}; chain = [("init", 0)]
    for f in sorted(glob.glob(f"{ST}/runs/x16/evolve_{cn}/steps/step_*/step_record.json")):
        r = json.load(open(f)); cf = f"{ST}/runs/x16/evolve_{cn}/steps/step_{r['step']:04d}/candidate_skill.md"
        if os.path.exists(cf):
            h = hashlib.md5(open(cf, "rb").read()).hexdigest(); tag = md5_to_tag.setdefault(h, f"{cn}_{r['step']:04d}")
            if r["action"].startswith("accept"): chain.append((tag, r["step"]))
    for i in range(len(chain)):
        for j in range(i + 1, len(chain)):
            a, b = chain[i][0], chain[j][0]; ha, hb = ho_of(a), ho_of(b); com = [t for t in ha if t in hb]
            pairs.append(dict(chain=cn, a=a, b=b, gap=j - i, heldout=100 * np.mean([hb[t] - ha[t] for t in com]), da=draws_of(a), db=draws_of(b)))
def mat(per): return np.array([v for v in per.values()], dtype=np.int8)          # 题 × 32 次 draw
def scores(D, k, R):                                                           # 向量化:R 次重抽的 selection 分
    idx = rng.integers(0, D.shape[1], size=(R, D.shape[0], k)); return D[np.arange(D.shape[0])[None, :, None], idx].mean(axis=2).mean(axis=1)
KS = (1, 3, 8, 32); out = {"pairs": [], "rows": {}}
print("逐对:gate 判对率 P(sign(gate_k) == sign(held-out)),严格 >,重抽 2000 次")
print(f"{'gap':>3} {'pair':34s} {'heldout':>8} " + " ".join(f"k={k:<3d}" for k in KS))
for p in sorted(pairs, key=lambda p: (p["gap"], p["chain"], p["a"])):
    if p["gap"] > 3: continue
    pos = p["heldout"] > 0; Da, Db = mat(p["da"]), mat(p["db"]); acc = {k: float(np.mean((scores(Db, k, R) > scores(Da, k, R)) == pos)) for k in KS}
    p["acc"] = acc; out["pairs"].append(dict(chain=p["chain"], a=p["a"], b=p["b"], gap=p["gap"], heldout=round(float(p["heldout"]), 2), pos=bool(pos), acc={str(k): round(v, 3) for k, v in acc.items()}))
    print(f"{p['gap']:>3} {p['a']+'->'+p['b']:34s} {p['heldout']:+7.2f}pp " + " ".join(f"{acc[k]:.3f}" for k in KS) + ("" if pos else "   ← 负对"))
print("\n分口径(每格 = 该类对的判对率均值):")
print(f"{'gap':>3} {'口径':10s} {'n':>2} " + " ".join(f"k={k:<3d}" for k in KS))
for g in (1, 2, 3):
    ps = [p for p in pairs if p["gap"] == g and "acc" in p]; P = [p for p in ps if p["heldout"] > 0]; N = [p for p in ps if p["heldout"] < 0]
    rows = {"TPR(正对)": P, "TNR(负对)": N, "raw(全部)": ps}
    for name, sub in rows.items():
        if not sub: print(f"{g:>3} {name:10s} {0:>2} " + " ".join("  —  " for _ in KS)); out["rows"][f"gap{g}_{name}"] = None; continue
        m = {k: float(np.mean([p["acc"][k] for p in sub])) for k in KS}; out["rows"][f"gap{g}_{name}"] = dict(n=len(sub), **{str(k): round(v, 3) for k, v in m.items()})
        print(f"{g:>3} {name:10s} {len(sub):>2} " + " ".join(f"{m[k]:.3f}" for k in KS))
    if P and N: print(f"{g:>3} {'平衡':10s} {len(ps):>2} " + " ".join(f"{(np.mean([p['acc'][k] for p in P])+np.mean([p['acc'][k] for p in N]))/2:.3f}" for k in KS))
json.dump(out, open(f"{ST}/runs/analysis/phase16/accum_tpr_tnr.json", "w"), indent=1, ensure_ascii=False); print("\n→ runs/analysis/phase16/accum_tpr_tnr.json")
