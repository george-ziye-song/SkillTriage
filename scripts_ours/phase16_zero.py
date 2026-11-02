#!/usr/bin/env python3
"""Phase 16 §一 零成本三项:1 Bseg43 两种参照下的段判决;2 早停规则回放(T=4/6/8)+ 经验虚警率;3 SearchQA 链状态的累积 vs 加 k(LiveMath 按 meta/非 meta 一行)。"""
import glob, json, math, sys, collections, os, hashlib
import numpy as np
sys.path.insert(0, "/remote-home/ziyesong/SkillTriage/scripts_ours"); import phase9_layers as P, phase11_granularity as G
ST = P.ST; rng = np.random.default_rng(1616); out = {}
# ---------- 1 两种参照 ----------
recs = [json.load(open(f)) for f in sorted(glob.glob(f"{ST}/runs/x14/evolve_Bseg43/steps/step_*/step_record.json"))]
segs = [r for r in recs if "seg_d" in r]
print("=== 1 Bseg43 段判决:缓存起点 vs 新鲜起点")
flips = 0
for r in segs:
    dec_c = "keep" if r["seg_d"] > 0 else "rollback"; dec_f = "keep" if r["seg_d_fresh"] > 0 else "rollback"; flips += dec_c != dec_f
    print(f"  段{r['seg_id']}(步{r['step']}):cand k3 {r['seg_cand_k3']:.3f} | 起点缓存 {r['seg_start_k3']:.3f} d={r['seg_d']:+.4f}→{dec_c} | 起点新鲜 {r['seg_start_k3_fresh']:.3f} d_fresh={r['seg_d_fresh']:+.4f}→{dec_f}" + ("  ← 翻转" if dec_c != dec_f else ""))
print(f"  翻转 {flips}/{len(segs)}"); out["ref_flips"] = dict(n=len(segs), flips=flips, segs=[{k: r[k] for k in ("seg_id", "step", "seg_d", "seg_d_fresh", "seg_cand_k3", "seg_start_k3", "seg_start_k3_fresh", "action")} for r in segs])
# ---------- 2 早停回放 ----------
print("\n=== 2 早停回放(k=1 分比段起点 k=1 分掉 ≥T 题 → 回滚到上一步)")
base = np.mean([float(json.loads(l)["hard"]) for l in open(f"{ST}/runs/x14/evolve_Bseg43/selection_eval_baseline/results.jsonl")])
start_k1 = base; rows = []
for r in recs:
    if r.get("seg_pos") == 1: start_k1 = start_k1_next if r["step"] > 1 else base
    drop_tasks = round((start_k1 - r["selection_hard"]) * 40)
    rows.append(dict(step=r["step"], seg=r["seg_id"], pos=r["seg_pos"], sel=r["selection_hard"], start_k1=start_k1, drop=drop_tasks, action=r["action"], seg_d=r.get("seg_d"), cand_k3=r.get("seg_cand_k3")))
    if r.get("seg_pos") == 3: start_k1_next = r["selection_hard"] if r["action"] == "seg_keep" else start_k1
for x in rows: print(f"  步{x['step']:2d} 段{x['seg']}/{x['pos']} k1={x['sel']:.3f} 起点k1={x['start_k1']:.3f} 掉 {x['drop']:+d} 题 {x['action']}")
# 经验虚警率:同一 skill 两次 40×1 测量之差(SSB init 的 32 次 k-sweep draw)
per = collections.defaultdict(list)
for f in sorted(glob.glob(f"{ST}/runs/ksweep/ssb/init/k*/results.jsonl")):
    for l in open(f): r = json.loads(l); per[str(r["id"])].append(1 if str(r.get("hard", "0")).strip() in ("1", "1.0", "True") else 0)
M = np.array([v[:32] for v in per.values() if len(v) >= 32]); draws = M.sum(axis=0)   # 32 次 40 题的通过数
diffs = np.array([a - b for i, a in enumerate(draws) for j, b in enumerate(draws) if i != j])
print(f"  null(同 skill 两次 40×1 之差,SSB init 32 次 draw):SD {draws.std(ddof=1)*math.sqrt(2):.2f} 题")
out["early_stop"] = {"rows": rows}
for T in (4, 6, 8):
    fa = float(np.mean(diffs >= T)); trig = [x for x in rows if x["drop"] >= T]
    judged = []
    for x in trig:
        if x["pos"] == 3: judged.append("真坏" if x["seg_d"] < 0 else "误触发(段末 d>0)")
        else:
            seg_end = next((y for y in rows if y["seg"] == x["seg"] and y["pos"] == 3), None); judged.append("该段后来 keep(盲收步非灾难)" if seg_end and seg_end["action"] == "seg_keep" else "该段后来 rollback(可能真坏)")
    print(f"  T={T}:经验虚警率 {fa:.3f}/步(一段 3 步 {1-(1-fa)**3:.2f});回放触发 {len(trig)} 次:" + "; ".join(f"步{x['step']}掉{x['drop']}→{j}" for x, j in zip(trig, judged)))
    out["early_stop"][f"T{T}"] = dict(false_alarm_per_step=round(fa, 4), triggers=[dict(step=x["step"], drop=x["drop"], judged=j) for x, j in zip(trig, judged)])
# ---------- 3 SearchQA 累积 vs 加 k ----------
print("\n=== 3 SearchQA 链状态:累积间隔 vs 加 k")
def draws_of(tag, bench="sq"):
    per = collections.defaultdict(list)
    for f in sorted(glob.glob(f"{ST}/runs/ksweep/{bench}/{tag}/k*/results.jsonl")):
        for l in open(f): r = json.loads(l); per[str(r["id"])].append(1 if str(r.get("hard", "0")).strip() in ("1", "1.0", "True") else 0)
    return per
def ho_of(tag):
    per = collections.defaultdict(list)
    for f in glob.glob(f"{ST}/runs/ksweep/sqho/{tag}/k*/results.jsonl"):
        for l in open(f): r = json.loads(l); per[str(r["id"])].append(1 if str(r.get("hard", "0")).strip() in ("1", "1.0", "True") else 0)
    return {t: np.mean(v) for t, v in per.items()}
init_md5 = hashlib.md5(open(f"{ST}/runs/repo_sandbox/skillopt/envs/searchqa/skills/initial.md", "rb").read()).hexdigest()
states = {}
for cn in ("SQ_A1", "SQ_B1"):
    md5_to_tag = {init_md5: "init"}; chain = [("init", 0)]
    for f in sorted(glob.glob(f"{ST}/runs/x16/evolve_{cn}/steps/step_*/step_record.json")):
        r = json.load(open(f)); cf = f"{ST}/runs/x16/evolve_{cn}/steps/step_{r['step']:04d}/candidate_skill.md"
        if os.path.exists(cf):
            h = hashlib.md5(open(cf, "rb").read()).hexdigest(); tag = md5_to_tag.setdefault(h, f"{cn}_{r['step']:04d}")
            if r["action"].startswith("accept"): chain.append((tag, r["step"]))
    states[cn] = chain; print(f"  {cn} 链状态:{[t for t, _ in chain]}")
pairs = []
for cn, chain in states.items():
    for i in range(len(chain)):
        for j in range(i + 1, len(chain)):
            a, b = chain[i][0], chain[j][0]; ha, hb = ho_of(a), ho_of(b); com = [t for t in ha if t in hb]
            d = 100 * np.mean([hb[t] - ha[t] for t in com]); pairs.append(dict(chain=cn, a=a, b=b, gap=j - i, heldout=d, da=draws_of(a), db=draws_of(b)))
for g in (1, 2, 3):
    ps = [p for p in pairs if p["gap"] == g]; print(f"  间隔 {g} 个接受步:{len(ps)} 对,held-out |Δ| 中位 {np.median([abs(p['heldout']) for p in ps]):.2f}pp,Δ 中位 {np.median([p['heldout'] for p in ps]):+.2f}pp")
r3 = np.median([abs(p["heldout"]) for p in pairs if p["gap"] == 3]); r1 = np.median([abs(p["heldout"]) for p in pairs if p["gap"] == 1]); print(f"  **相隔 3 步 |Δ| 中位 ÷ 相隔 1 步 = {r3/r1 if r1 else float('nan'):.2f}**")
out["sq_accum"] = {"ratio_gap3_over_gap1": r3 / r1 if r1 else None, "pairs": [{k: v for k, v in p.items() if k not in ("da", "db")} for p in pairs], "curve": {}}
R = 2000
def score(per, k): return float(np.mean([rng.choice(v, k, replace=True).mean() for v in per.values()]))
print("  gate 判对率(严格 >,重抽 2000):")
for g in (1, 2, 3):
    ps = [p for p in pairs if p["gap"] == g and abs(p["heldout"]) > 1e-9]; line = []
    for k in (1, 3, 8, 32):
        accs = []
        for p in ps:
            pos = p["heldout"] > 0; n = sum(((score(p["db"], k) > score(p["da"], k)) == pos) for _ in range(R)); accs.append((n / R, pos))
        P_ = [a for a, pos in accs if pos]; N_ = [a for a, pos in accs if not pos]; bal = (np.mean(P_) + np.mean(N_)) / 2 if P_ and N_ else np.mean([a for a, _ in accs])
        out["sq_accum"]["curve"][f"gap{g}_k{k}"] = dict(n=len(ps), n_pos=len(P_), acc=round(float(bal), 3), raw=round(float(np.mean([a for a, _ in accs])), 3)); line.append(f"k={k}: {bal:.3f}(raw {np.mean([a for a,_ in accs]):.3f})")
    print(f"    间隔 {g}(n={len(ps)},正 {len(P_)}): " + " | ".join(line))
# ---------- LiveMath 一行:按 meta / 非 meta ----------
print("\n=== LiveMath 链状态累积(meta / 非 meta 各算)")
CANON = "One of the remaining options is correct, but a stronger result can be proven"
META_HO = set(map(str, json.load(open(f"{ST}/runs/analysis/phase5/meta_subsets.json"))["meta_determination"]["meta_ids"]))
META_SEL = {str(it["id"]) for it in json.load(open(f"{ST}/runs/livemath_split_official/val/items.json")) if any(CANON in ch["text"] for ch in it["choices"])}
lm_tasks = sorted(str(json.loads(l)["id"]) for l in open(f"{ST}/runs/rerun/init/k1/results.jsonl"))
lm_states = {}
for run in ("r1", "r2", "r3"):
    acc = [json.load(open(f))["step"] for f in sorted(glob.glob(f"{ST}/runs/evolve_{run}/steps/step_*/step_record.json")) if json.load(open(f))["action"].startswith("accept")]
    lm_states[run] = [("init", "init")] + [((f"cand_{n:04d}" if run == "r1" else f"{run}_{n:04d}"), f"{run}_{n:04d}") for n in acc]   # (held-out tag, k-sweep tag)
lm_pairs = []
for run, ch in lm_states.items():
    for i in range(len(ch)):
        for j in range(i + 1, len(ch)):
            va, vb = G.pass_vec(ch[i][0], lm_tasks), G.pass_vec(ch[j][0], lm_tasks)
            if va is None or vb is None: continue
            mm = np.array([t in META_HO for t in lm_tasks]); lm_pairs.append(dict(gap=j - i, d_meta=100 * float((vb - va)[mm].mean()), d_non=100 * float((vb - va)[~mm].mean()), da=draws_of(ch[i][1], "lm"), db=draws_of(ch[j][1], "lm")))
for part, key, filt in (("meta", "d_meta", lambda t: t in META_SEL), ("非 meta", "d_non", lambda t: t not in META_SEL)):
    line = []
    for g in (1, 2, 3):
        ps = [p for p in lm_pairs if p["gap"] == g and abs(p[key]) > 1e-9]
        if not ps: line.append(f"间隔{g}: n=0"); continue
        accs = []
        for p in ps:
            da = {t: v for t, v in p["da"].items() if filt(t)}; db = {t: v for t, v in p["db"].items() if filt(t)}; pos = p[key] > 0
            n = sum(((score(db, 8) > score(da, 8)) == pos) for _ in range(500)); accs.append(n / 500)
        line.append(f"间隔{g}: n={len(ps)} |Δ|中位 {np.median([abs(p[key]) for p in ps]):.1f}pp k=8 判对 {np.mean(accs):.2f}")
    print(f"  {part} 题:" + "; ".join(line)); out[f"lm_accum_{key}"] = line
json.dump(out, open(f"{ST}/runs/analysis/phase16/zero.json", "w"), ensure_ascii=False, indent=1, default=float); print("\nsaved runs/analysis/phase16/zero.json")
