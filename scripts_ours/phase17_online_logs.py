#!/usr/bin/env python3
"""§二 V4/V8/V9 的线上量(日志已落盘):
V4 成本:每步 tokens.{analyst,merge,ranking}=学习;rollout 桶按调用数拆:train(SSB 40×?/SearchQA 40)、gate(budget_obs+decision+fresh)、归因(budget_attr)。报每臂中位 gate token ÷ 学习+train token。
V8 段失败率:段式链 keep / rollback;V9 长度:每步 skill_len 对累计接受步数的斜率(KB/步)。"""
import json, glob, os, sys, collections, numpy as np
ST = "/remote-home/ziyesong/SkillTriage"
def recs(run): return [json.load(open(f)) for f in sorted(glob.glob(f"{ST}/runs/x14/evolve_{run}/steps/step_*/step_record.json"))]
out = {}
for run in sys.argv[1:]:
    R = recs(run)
    if not R: continue
    bench = "sq" if run.startswith("SQ") else "ssb"; n_train = 40 if bench == "sq" else 40 * 2   # SSB train 40 题 × minibatch 2? 用 rollout_n
    rows = []; prev = collections.Counter()
    cfg = json.load(open(f"{ST}/runs/x14/evolve_{run}/config.json")); ref_retest = int(cfg.get("ref_retest") or 0); n_sel = 200 if bench == "sq" else 40
    for r in R:
        t = r["tokens"]; learn = sum(t[k]["prompt_tokens"] + t[k]["completion_tokens"] for k in ("analyst", "merge", "ranking") if k in t)
        ro = t["rollout"]; calls = ro["calls"]; tok = ro["prompt_tokens"] + ro["completion_tokens"]; n_tr = r.get("rollout_n") or n_train
        if "budget_obs_rollouts" in r:   # v2 补丁臂:budget_* 是累计值,取差;参照重测(每步 n_sel 次)不在 budget 里,按配置加
            cur = {k: r.get(k) or 0 for k in ("budget_obs_rollouts", "budget_decision_rollouts", "budget_fresh_rollouts", "budget_attr_rollouts")}; d = {k: cur[k] - prev[k] for k in cur}; prev = collections.Counter(cur)
            gate_ro = d["budget_obs_rollouts"] + d["budget_decision_rollouts"] + d["budget_fresh_rollouts"] + ref_retest * n_sel; attr_ro = d["budget_attr_rollouts"]
        else: gate_ro = n_sel * (1 + ref_retest) * int(r.get("gate_k") or 1); attr_ro = 0   # 无 budget 字段的臂(x14 原版 / 逐步臂):selection k(+ 参照重测同 k);v3.1 gate_k
        tot = n_tr + gate_ro + attr_ro; per = tok / tot   # 按 rollout 数比例拆 rollout token(假设每次 rollout token 相近)
        rows.append(dict(step=r["step"], action=r["action"], learn=learn, train=per * n_tr, gate=per * gate_ro, attr=per * attr_ro, gate_calls=gate_ro, attr_calls=attr_ro, skill_len=r.get("skill_len") or r.get("candidate_skill_len"), ebud=r.get("edit_budget")))
    L = np.array([x["learn"] for x in rows]); T = np.array([x["train"] for x in rows]); G = np.array([x["gate"] for x in rows]); A = np.array([x["attr"] for x in rows])
    base = L + T   # "原版一步"的学习 + train rollout
    sel1 = np.array([x["gate"] / x["gate_calls"] * n_sel if x["gate_calls"] else 0 for x in rows])   # 原版 gate(k=1 单侧 n_sel 次)的 token,作第二分母
    v4 = dict(step_base_M=round(float(np.median(base)) / 1e6, 2), gate_share_vs_orig_step=round(float(G.sum() / (base + sel1).sum()), 3), gate_share_median=round(float(np.median(G / base)), 3), gate_share_mean=round(float((G.sum()) / base.sum()), 3), attr_share_mean=round(float(A.sum() / base.sum()), 3), gate_calls_median=int(np.median([x["gate_calls"] for x in rows])), attr_calls_total=int(sum(x["attr_calls"] for x in rows)))
    acts = collections.Counter(x["action"] for x in rows); segend = [x for x in rows if x["action"] in ("seg_keep", "seg_rollback")]
    v8 = dict(keep=acts.get("seg_keep", 0), rollback=acts.get("seg_rollback", 0), fail_rate=round(acts.get("seg_rollback", 0) / len(segend), 3) if segend else None, accept=sum(v for k, v in acts.items() if k.startswith("accept")), reject=acts.get("reject", 0))
    # V9:终点 skill 字节 vs 累计接受(接受 = accept*/seg_keep;段式一次 keep 算 3 步接受);斜率 = 回归
    acc_cum, lens = [], []; c = 0
    for x in rows:
        if x["action"].startswith("accept"): c += 1
        elif x["action"] == "seg_keep": c += 3
        acc_cum.append(c); lens.append((x["skill_len"] or 0) / 1024)
    slope = float(np.polyfit(acc_cum, lens, 1)[0]) if len(set(acc_cum)) > 1 else None
    v9 = dict(end_kb=round(lens[-1], 1), accepted_steps=acc_cum[-1], kb_per_accept=round(slope, 2) if slope is not None else None, kb_per_accept_simple=round((lens[-1] - lens[0]) / acc_cum[-1], 2) if acc_cum[-1] else None)
    out[run] = dict(V4=v4, V8=v8, V9=v9, edit_budget_by_step=[x["ebud"] for x in rows])
    print(f"{run:10s} V4: 一步基线 {v4['step_base_M']}M tok, gate 均摊 {v4['gate_share_mean']:.2f}×[分母 学习+train](÷原版一步 {v4['gate_share_vs_orig_step']:.2f}×),归因 {v4['attr_share_mean']:.2f}×,gate 调用中位 {v4['gate_calls_median']} | V8: keep {v8['keep']} / rollback {v8['rollback']}(失败率 {v8['fail_rate']}),accept {v8['accept']} / reject {v8['reject']} | V9: 终点 {v9['end_kb']}KB,接受 {v9['accepted_steps']} 步,{v9['kb_per_accept']} KB/接受步(简单 {v9['kb_per_accept_simple']})")
json.dump(out, open(f"{ST}/runs/analysis/phase17_online_logs.json", "w"), indent=1, ensure_ascii=False)
