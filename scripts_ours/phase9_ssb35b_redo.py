#!/usr/bin/env python3
"""phase9 §四:单独补跑 35B/SSB 的 v2 评分并落盘。

背景:`phase8_lstate_score_mp.py` 的主循环是「先 ssb 后 lm、最后一次性 json.dump」。
35B 那次跑到 lm 段被 OOM killed(Pool fork 大文本),于是 **ssb 的结果只印在日志里、
没有存成文件**。日志行不是可引用的出处,所以这里用完全相同的代码路径把 ssb 单独跑一遍存盘。

不修改原脚本,只作为 driver 调用它的 build/job/统计逻辑;因为 ssb 在原脚本里本来就是
第一个跑的,模块级 RNG 状态相同,结果应当与日志逐位一致(脚本会自动核对并报告)。
"""
from __future__ import annotations
import json, sys
from multiprocessing import Pool

sys.path.insert(0, "/remote-home/ziyesong/SkillTriage/scripts_ours")
import phase8_lstate_score as S
import phase8_lstate_score_mp as M

ST = M.ST
SUFFIX = "_v2_35b"
BENCH = "ssb"
# 日志里印出的那四个数,用来核对本次复算是否一致
FROM_LOG = {"same_batch_primary": -0.356, "split_half_primary": -0.355,
            "same_batch_weighted": -0.032, "split_half_weighted": 0.121}


def main():
    rows, work = M.build(BENCH, SUFFIX)
    print(f"[{BENCH}] {len(rows)} 个 edit,{len(work)} 次扫描", flush=True)
    vals = {}
    with Pool(32) as pool:
        for i, d in pool.imap_unordered(M.job, work, chunksize=4):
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
        if r.get("same_batch_primary") is not None and r.get("heldout") is not None:
            valid.append(r)

    res = dict(n_valid=len(valid), rows=rows)
    for scheme in ("same_batch", "split_half"):
        for agg in ("primary", "weighted"):
            yk = "split_half_heldout" if scheme == "split_half" else "heldout"
            ok = [r for r in valid if r.get(f"{scheme}_{agg}") is not None and r.get(yk) is not None]
            if len(ok) < 5: continue
            xs = [r[f"{scheme}_{agg}"] for r in ok]; ys = [r[yk] for r in ok]
            o = S.spearman(xs, ys)
            res[f"{scheme}_{agg}"] = dict(n=len(xs), rho=round(o, 3), p_perm=round(S.perm_p(xs, ys, o), 4))

    gx, gy = [], []
    for r in valid:
        run, n = r["edit"].split("#")
        rec = json.load(open(f"{ST}/runs/evolve_{run}/steps/step_{int(n):04d}/step_record.json"))
        cg = rec.get("candidate_gate_score")
        if cg is not None: gx.append(cg - rec["best_score"]); gy.append(r["heldout"])
    if len(gx) >= 5:
        o = S.spearman(gx, gy)
        res["control_gate_score"] = dict(n=len(gx), rho=round(o, 3), p_perm=round(S.perm_p(gx, gy, o), 4))

    res["power_threshold_ssb_n16"] = 0.497
    res["provenance"] = ("原 mp 跑在 lm 段被 OOM killed,ssb 结果只进了 "
                         "runs/logs/v2_score_35b.log;本文件是用同一代码路径的补算落盘")

    mism = {k: (FROM_LOG[k], res[k]["rho"]) for k in FROM_LOG
            if k in res and abs(res[k]["rho"] - FROM_LOG[k]) > 1e-9}
    res["matches_log"] = not mism
    res["mismatch_vs_log"] = mism

    out = f"{ST}/runs/analysis/phase9/lstate_v2_35b_ssb.json"
    json.dump(res, open(out, "w"), ensure_ascii=False, indent=1)
    for k in ("same_batch_primary", "split_half_primary", "same_batch_weighted", "split_half_weighted"):
        if k in res: print(f"  {k:24s} ρ={res[k]['rho']:+.3f} p={res[k]['p_perm']:.4f} (n={res[k]['n']})")
    print(f"与日志一致: {res['matches_log']}" + (f" 不一致项 {mism}" if mism else ""))
    print(f"saved {out}\nSSB35B_REDO_DONE", flush=True)


if __name__ == "__main__":
    main()
