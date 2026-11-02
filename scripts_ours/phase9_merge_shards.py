#!/usr/bin/env python3
"""合并分片结果 → 算 ρ、parent 组内 ρ、四个对照。与 phase8_lstate_score 同口径。"""
import glob, json, sys, os
sys.path.insert(0, "/remote-home/ziyesong/SkillTriage/scripts_ours")
import phase8_lstate_score as S
ST = S.ST

def run(bench, suffix):
    rows_raw, timed = {}, []
    for f in sorted(glob.glob(f"{ST}/runs/analysis/phase9/shards/{bench}{suffix}_*.json")):
        d = json.load(open(f))
        if isinstance(d, dict) and "rows" in d:
            rows_raw.update(d["rows"]); timed += d.get("timed_out_regexes", [])
        else: rows_raw.update(d)
    fr = json.load(open(f"{ST}/runs/analysis/phase3/false_rejection_{'livemath' if bench=='lm' else 'ssb'}.json"))["rows"]
    truth = {r["edit"]: r["mean_delta_pp"] for r in fr}
    rows = []
    for e, rec in rows_raw.items():
        r = dict(rec); r["edit"] = e; r["heldout"] = truth.get(e); rows.append(r)
    res = dict(n_edits=len(rows), n_timed_out_regexes=len(timed), timed_out_sample=timed[:5])
    for scheme in ("same_batch", "split_half"):
        for agg in ("primary", "weighted"):
            yk = "split_half_heldout" if scheme == "split_half" else "heldout"
            ok = [r for r in rows if r.get(f"{scheme}_{agg}") is not None and r.get(yk) is not None]
            if len(ok) < 5: continue
            xs = [r[f"{scheme}_{agg}"] for r in ok]; ys = [r[yk] for r in ok]
            o = S.spearman(xs, ys)
            res[f"{scheme}_{agg}"] = dict(n=len(xs), rho=round(o,3), p_perm=round(S.perm_p(xs,ys,o),4))
            if bench == "lm":
                w = S.within_parent(bench, [(r["edit"].split("#")[0], int(r["edit"].split("#")[1])) for r in ok], xs, ys)
                if w: res[f"{scheme}_{agg}_within_parent"] = w
    res["rows"] = rows
    print(f"=== {bench}{suffix} (edit {len(rows)},超时丢弃正则 {len(timed)} 条)")
    for k in ("same_batch_primary","split_half_primary","same_batch_weighted","split_half_weighted"):
        if k in res: print(f"  {k:24s} rho={res[k]['rho']:+.3f} p={res[k]['p_perm']:.4f} (n={res[k]['n']})")
    for k in list(res):
        if k.endswith("_within_parent"):
            print(f"  {k:24s} rho={res[k]['rho']:+.3f} p={res[k]['p_perm']:.4f} (n={res[k]['n_used']})  [门槛 0.407]")
    return res

if __name__ == "__main__":
    out = {"power_thresholds": {"ssb_n16": 0.497, "lm_n36": 0.328, "lm_within_parent": 0.407}}
    out["lm"] = run("lm", "_v2_35b")
    json.dump(out, open(f"{ST}/runs/analysis/phase9/lstate_v2_35b_merged.json","w"), ensure_ascii=False, indent=1)
    print("\nsaved lstate_v2_35b_merged.json")
