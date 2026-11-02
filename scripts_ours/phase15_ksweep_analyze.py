#!/usr/bin/env python3
"""Phase 15 §二 分析:gate 判决准确率 × k 曲线(从 32 次里重抽 k=1,2,4,8,16,32,各 2000 次),三种口径(严格 > / ≥ / 参照用旧缓存分),按 |Δ| 分箱;理论上限 Φ(Δ/SE);成本四项。
用法:phase15_ksweep_analyze.py --bench ssb|lm"""
import argparse, glob, json, math, sys, collections, os
import numpy as np
sys.path.insert(0, "/remote-home/ziyesong/SkillTriage/scripts_ours"); import phase9_layers as P, phase11_granularity as G
ST = P.ST; rng = np.random.default_rng(1515); Phi = lambda z: 0.5 * (1 + math.erf(z / math.sqrt(2)))
def draws(bench, tag):
    """-> {task: [0/1 ×≤32]}(剔 infra 行)"""
    per = collections.defaultdict(list)
    for f in sorted(glob.glob(f"{ST}/runs/ksweep/{bench}/{tag}/k*/results.jsonl")):
        for l in open(f):
            r = json.loads(l)
            if any(m in str(r.get("fail_reason", "")) for m in P.INFRA): continue
            per[str(r["id"])].append(1 if str(r.get("hard", "0")).strip() in ("1", "1.0", "True") else 0)
    return per
import hashlib
_SQ = {}
def _sq_index():
    """SearchQA 链:每个 step 的候选 md5 → 实际被 sweep 的 tag(去重后首次出现者);每个 step 的 parent tag 与判决前 current_score"""
    if _SQ: return _SQ
    init_md5 = hashlib.md5(open(f"{ST}/runs/repo_sandbox/skillopt/envs/searchqa/skills/initial.md", "rb").read()).hexdigest()
    md5_to_tag = {init_md5: "init"}; step_info = {}
    for chain in sorted(glob.glob(f"{ST}/runs/x16/evolve_SQ_*")):
        cn = os.path.basename(chain).replace("evolve_", ""); cur_tag = "init"
        base = [json.loads(l) for l in open(f"{chain}/selection_eval_baseline/results.jsonl")]; prev_cur = float(np.mean([float(r["hard"]) for r in base]))
        for f in sorted(glob.glob(f"{chain}/steps/step_*/step_record.json")):
            r = json.load(open(f)); n = r["step"]; cf = f"{chain}/steps/step_{n:04d}/candidate_skill.md"
            if not os.path.exists(cf): prev_cur = r["current_score"]; continue
            h = hashlib.md5(open(cf, "rb").read()).hexdigest(); tag = md5_to_tag.setdefault(h, f"{cn}_{n:04d}")
            step_info[f"{cn}_{n:04d}"] = dict(tag=tag, parent=cur_tag, cached_ref=prev_cur, action=r["action"])
            if r["action"].startswith("accept"): cur_tag = tag
            prev_cur = r["current_score"]
    _SQ.update(dict(md5_to_tag=md5_to_tag, step_info=step_info)); return _SQ
def _sq_ho(tag):
    per = collections.defaultdict(list)
    for f in glob.glob(f"{ST}/runs/ksweep/sqho/{tag}/k*/results.jsonl"):
        for l in open(f): r = json.loads(l); per[str(r["id"])].append(1 if str(r.get("hard", "0")).strip() in ("1", "1.0", "True") else 0)
    return per
def _vec_se(vc, vp):
    """held-out 真值 Δ 的标准误:逐题差(k=8 均值之差)的 std / sqrt(n)"""
    d = np.asarray(vc) - np.asarray(vp); return 100 * float(d.std(ddof=1) / np.sqrt(len(d)))
def truth(bench, tag):
    if bench == "sq":
        info = _sq_index()["step_info"].get(tag)
        if info is None or info["tag"] != tag: return None, None, None          # 重复文本的 step 不单独算
        hc, hp = _sq_ho(tag), _sq_ho(info["parent"])
        if len(hc) < 400 or len(hp) < 400: return None, None, None
        com = [t for t in hc if t in hp]; vc = [np.mean(hc[t]) for t in com]; vp = [np.mean(hp[t]) for t in com]
        return 100 * float(np.mean(vc) - np.mean(vp)), float(np.mean(vp)), _vec_se(vc, vp)
    if bench == "ssb":
        tasks = sorted(t for t in {str(json.loads(l)["id"]) for l in open(f"{ST}/runs/rerun/ssb_init/k1/results.jsonl")} if t not in P.DIRTY)
        init = "x14_init_d27" if tag.startswith("x14_") else "ssb_init"
        vc, vp = G.pass_vec(tag, tasks), G.pass_vec(init, tasks)
    else:
        tasks = sorted(str(json.loads(l)["id"]) for l in open(f"{ST}/runs/rerun/init/k1/results.jsonl"))
        run, n = tag.split("_"); n = int(n); ctag = f"cand_{n:04d}" if run == "r1" else f"{run}_{n:04d}"
        vc, vp = G.pass_vec(ctag, tasks), G.pass_vec(P.ptag("lm", run, n), tasks)
    if vc is None or vp is None: return None, None, None
    return 100 * float(vc.mean() - vp.mean()), float(vp.mean()), _vec_se(vc, vp)
def parent_of(bench, tag):
    if bench == "sq": return _sq_index()["step_info"][tag]["parent"]
    if bench == "ssb": return "init"
    run, n = tag.split("_"); pt = P.ptag("lm", run, int(n))
    return "init" if pt == "init" else f"{run}_{int(pt.split('_')[1]):04d}"
def cached_ref(bench, tag):
    """判决时实际用的参照分(k=1 缓存):旧候选 = 判决前的 current_score"""
    if bench == "sq": return _sq_index()["step_info"][tag]["cached_ref"]
    if bench == "ssb":
        if tag.startswith("x14_"): return None
        run, n = tag.split("_"); recs = {r["step"]: r for r in (json.load(open(f)) for f in glob.glob(f"{ST}/runs/evolve_{run}/steps/step_*/step_record.json"))}
        prev = [recs[s]["current_score"] for s in sorted(recs) if s < int(n)]
        base = np.mean([float(json.loads(l)["hard"]) for l in open(f"{ST}/runs/evolve_{run}/selection_eval_baseline/results.jsonl")])
        return prev[-1] if prev else base
    run, n = tag.split("_"); n = int(n); recs = {r["step"]: r for r in (json.load(open(f)) for f in glob.glob(f"{ST}/runs/evolve_{run}/steps/step_*/step_record.json"))}
    prev = [recs[s]["current_score"] for s in sorted(recs) if s < n]
    base = np.mean([float(json.loads(l)["hard"]) for l in open(f"{ST}/runs/evolve_{run}/selection_eval_baseline/results.jsonl")])
    return prev[-1] if prev else base
def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--bench", required=True); ap.add_argument("--n-resample", type=int, default=2000); a = ap.parse_args()
    bench = a.bench; KS = [1, 2, 4, 8, 16, 32]; R = a.n_resample
    tags = sorted(t for t in os.listdir(f"{ST}/runs/ksweep/{bench}") if t != "init" and not t.endswith(".jsonl"))
    D = {t: draws(bench, t) for t in tags + ["init"]}
    cands = []
    for t in tags:
        d, p, se_t = truth(bench, t)
        if d is None: print(f"  跳过 {t}(无 held-out)"); continue
        par = parent_of(bench, t)
        if par not in D or len(D[par]) == 0: print(f"  跳过 {t}(parent {par} 无 k-sweep)"); continue
        cands.append(dict(tag=t, parent=par, heldout=d, p_parent=p, se_truth=se_t, z_truth=abs(d) / se_t if se_t else None, cached_ref=cached_ref(bench, t), n_sel=len(D[t])))
    nz = [c for c in cands if c["z_truth"] is not None]
    print(f"{bench}:{len(cands)} 个候选(真 Δ>0 {sum(c['heldout']>0 for c in cands)},<0 {sum(c['heldout']<0 for c in cands)},=0 {sum(c['heldout']==0 for c in cands)});selection 题数 {cands[0]['n_sel']};"
          f"真值 SE 中位 {np.median([c['se_truth'] for c in nz]):.2f}pp,|Δ|/SE_truth ≥2 的 {sum(c['z_truth']>=2 for c in nz)} 个、<1 的 {sum(c['z_truth']<1 for c in nz)} 个")
    out = dict(bench=bench, n_cands=len(cands), cands=cands, curve={})
    def sample_score(per, k):
        """每题从可用 draw 里不放回抽 k 个取均值,再对题取均值"""
        # 有放回(bootstrap):模拟"独立新采 k 次";无放回在 k 接近 32 时会把方差压到 0
        vals = []
        for t, v in per.items():
            v = np.asarray(v); vals.append(rng.choice(v, k, replace=True).mean())
        return float(np.mean(vals))
    def point_score(per): return float(np.mean([np.mean(v) for v in per.values()]))
    for k in KS:
        rows = []
        for c in cands:
            dc, dp = D[c["tag"]], D[c["parent"]]
            acc_gt = acc_ge = acc_cached = 0.0; pos = c["heldout"] > 0
            if c["heldout"] == 0: continue
            n_gt = n_ge = n_cached = 0
            for _ in range(R):
                sc = sample_score(dc, k); sp = sample_score(dp, k)
                n_gt += (sc > sp) == pos; n_ge += (sc >= sp) == pos
                if c["cached_ref"] is not None: n_cached += (sc > c["cached_ref"]) == pos
            se = math.sqrt(2 * c["p_parent"] * (1 - c["p_parent"]) / (c["n_sel"] * k)) * 100
            pg = Phi(abs(c["heldout"]) / se) if se > 0 else None; pt = Phi(abs(c["heldout"]) / c["se_truth"]) if c.get("se_truth") else None
            rows.append(dict(tag=c["tag"], heldout=round(c["heldout"], 2), pos=bool(pos), acc_gt=n_gt / R, acc_ge=n_ge / R, acc_cached=(n_cached / R) if c["cached_ref"] is not None else None, se_pp=round(se, 2), theory=pg,
                             theory2=(pg * pt + (1 - pg) * (1 - pt)) if (pg is not None and pt is not None) else None, z_truth=c.get("z_truth"), reliable=bool(c.get("z_truth") is not None and c["z_truth"] >= 2)))
        def bal(key):
            P_ = [r[key] for r in rows if r["pos"] and r[key] is not None]; N_ = [r[key] for r in rows if not r["pos"] and r[key] is not None]
            return dict(sens=round(float(np.mean(P_)), 3) if P_ else None, spec=round(float(np.mean(N_)), 3) if N_ else None, balanced=round(float((np.mean(P_) + np.mean(N_)) / 2), 3) if P_ and N_ else None, raw=round(float(np.mean([r[key] for r in rows if r[key] is not None])), 3))
        th = [r["theory"] for r in rows if r["theory"] is not None]; th2 = [r["theory2"] for r in rows if r["theory2"] is not None]
        rel = [r for r in rows if r["reliable"]]; relP = [r["acc_gt"] for r in rel if r["pos"]]; relN = [r["acc_gt"] for r in rel if not r["pos"]]
        rel_bal = round(float((np.mean(relP) + np.mean(relN)) / 2), 3) if relP and relN else (round(float(np.mean(relP + relN)), 3) if rel else None)
        bins = collections.defaultdict(list)
        bw = 1.0 if bench == "sq" else 1.47
        for r in rows: bins[min(int(abs(r["heldout"]) // bw), 6)].append(r["acc_gt"])
        out["curve"][k] = dict(strict=bal("acc_gt"), ge=bal("acc_ge"), cached=bal("acc_cached"), theory_mean=round(float(np.mean(th)), 3), theory2_mean=round(float(np.mean(th2)), 3) if th2 else None,
                               reliable_truth=dict(n=len(rel), n_pos=len(relP), balanced=rel_bal, raw=round(float(np.mean([r["acc_gt"] for r in rel])), 3) if rel else None), se_median=round(float(np.median([r["se_pp"] for r in rows])), 2),
                               by_abs_delta_bin={f"{b*bw:.2f}-{(b+1)*bw:.2f}pp" if b < 6 else f">{6*bw:.1f}pp": dict(n=len(v), acc=round(float(np.mean(v)), 3)) for b, v in sorted(bins.items())}, rows=rows)
        s, g, c = out["curve"][k]["strict"], out["curve"][k]["ge"], out["curve"][k]["cached"]
        rt = out["curve"][k]["reliable_truth"]
        print(f"  k={k:2d}: 严格> 平衡 {s['balanced']} (sens {s['sens']} spec {s['spec']}, raw {s['raw']}) | ≥ {g['balanced']} | 参照缓存分 {c['balanced']} | 理论 Φ {out['curve'][k]['theory_mean']} | **理论(含真值噪声) {out['curve'][k]['theory2_mean']}** | 真值可靠子集(|Δ|/SE≥2,n={rt['n']},正 {rt['n_pos']}) 平衡 {rt['balanced']} raw {rt['raw']} | SE 中位 {out['curve'][k]['se_median']}pp")
    pt = [((point_score(D[c["tag"]]) > point_score(D[c["parent"]])) == (c["heldout"] > 0)) for c in cands if c["heldout"] != 0]
    out["point32"] = dict(sign_agree=round(float(np.mean(pt)), 3), n=len(pt)); print(f"  k=32 点估计(全部 32 次均值的符号 vs held-out 符号):{np.mean(pt):.3f}(n={len(pt)})")
    print("  按 |Δ| 分箱(严格 >,raw acc):")
    for k in (1, 8, 32): print(f"    k={k}: " + "  ".join(f"{b}: n={v['n']} acc={v['acc']}" for b, v in out["curve"][k]["by_abs_delta_bin"].items()))
    # 成本
    cost = [json.loads(l) for l in open(f"{ST}/runs/ksweep/{bench}/cost.jsonl")]
    per_unit = dict(wall=np.median([c["wall_s"] for c in cost]), prompt=np.median([c["prompt_tokens"] for c in cost if c["prompt_tokens"]]), gen=np.median([c["gen_tokens"] for c in cost if c["gen_tokens"]]), items=cost[0]["n_items"])
    step_tok = None
    try:
        src = {"ssb": f"{ST}/runs/evolve_x3b", "lm": f"{ST}/runs/evolve_r2", "sq": f"{ST}/runs/x16/evolve_SQ_A1"}[bench]
        recs = [json.load(open(f)) for f in glob.glob(f"{src}/steps/step_*/step_record.json")]
        step_tok = float(np.median([sum(v.get("prompt_tokens", 0) + v.get("completion_tokens", 0) for v in r.get("tokens", {}).values()) for r in recs if r.get("tokens")]))
    except Exception: pass
    out["cost"] = {}
    print(f"  成本(每侧 k 次,两侧;单元中位:墙钟 {per_unit['wall']:.0f}s,prompt {per_unit['prompt']/1e3:.0f}k,gen {per_unit['gen']/1e3:.0f}k;一步总 token 中位 {step_tok/1e6 if step_tok else float('nan'):.2f}M)")
    for k in KS:
        tok = (per_unit["prompt"] + per_unit["gen"]) * k * 2; out["cost"][k] = dict(rollouts=per_unit["items"] * k * 2, wall_h=round(per_unit["wall"] * k * 2 / 3600, 2), tokens_M=round(tok / 1e6, 2), share_of_step=round(tok / step_tok, 3) if step_tok else None)
        c = out["cost"][k]; print(f"    k={k:2d}: rollout {c['rollouts']:5d} | 墙钟 {c['wall_h']:5.2f} h(单卡串行)| token {c['tokens_M']:6.2f}M | 占一步 {c['share_of_step']}")
    json.dump(out, open(f"{ST}/runs/analysis/phase15_{bench}_ksweep.json", "w"), ensure_ascii=False, indent=1, default=float); print(f"saved runs/analysis/phase15_{bench}_ksweep.json")
if __name__ == "__main__": main()
