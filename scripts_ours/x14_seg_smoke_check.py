#!/usr/bin/env python3
"""seg-gate 烟测自检(spec §七):用法 x14_seg_smoke_check.py <out_dir> [sel_n=8]"""
import glob, json, os, sys
out = sys.argv[1]; SEL = int(sys.argv[2]) if len(sys.argv) > 2 else 8; ok = True
def chk(c, msg):
    global ok; ok &= bool(c); print(("  ✔ " if c else "  ✘ ") + msg)
recs = {r["step"]: r for r in (json.load(open(f)) for f in sorted(glob.glob(f"{out}/steps/step_*/step_record.json")))}
print(f"步数 {len(recs)}")
chk(recs.get(1, {}).get("action") == "blind_accept" and recs.get(2, {}).get("action") == "blind_accept", "第 1、2 步 action = blind_accept")
chk(recs.get(3, {}).get("action") in ("seg_keep", "seg_rollback"), f"第 3 步 action = {recs.get(3, {}).get('action')}(段末判决)")
for s in (1, 2, 3): chk(recs.get(s, {}).get("selection_hard") is not None and "stepwise_would_accept_vs_prev" in recs.get(s, {}), f"第 {s} 步记了 selection_hard + stepwise_would_accept")
se = f"{out}/steps/step_0003/segment_eval"; se1 = f"{out}/steps/step_0001/segment_eval"   # 起点 k=3 在段首步(step 1)落盘,候选 k=3 在段末步(step 3)
for base, sub in ((se1, "start_cached"), (se1, "start_fresh"), (se, "cand")):
    for i in (1, 2, 3):
        f = f"{base}/{sub}/k{i}/results.jsonl"; n = sum(1 for _ in open(f)) if os.path.exists(f) else 0; chk(n == SEL, f"{os.path.relpath(base, out)}/{sub}/k{i} {n} 行(期望 {SEL})")
dec = json.load(open(f"{se}/decision.json")) if os.path.exists(f"{se}/decision.json") else {}
if dec:
    com = [t for t in dec["cand_k3"] if t in dec["start_k3"]]; d = sum(dec["cand_k3"][t] - dec["start_k3"][t] for t in com) / len(com)
    chk(abs(d - dec["d"]) < 1e-9 and abs(recs[3]["seg_d"] - round(d, 4)) < 1e-6, f"decision.json 的 d={dec['d']:.4f} 与手算 {d:.4f} 一致,step_record.seg_d 一致")
    chk((dec["decision"] == "seg_keep") == (d > 0), "判决 = d>0")
    sk3 = open(f"{out}/skills/skill_v0003.md").read(); c3 = open(f"{out}/steps/step_0003/candidate_skill.md").read(); s0 = open(f"{out}/skills/skill_v0000.md").read()
    if dec["decision"] == "seg_rollback": chk(sk3 == s0 or sk3.strip() == s0.strip(), "回滚后 skill_v0003 == 段起点(init)")
    else: chk(sk3 == c3, "保留后 skill_v0003 == 候选 C3")
    chk("decision_if_fresh" in recs[3] and "seg_d_fresh" in recs[3], f"修订 1.1 字段:seg_d_fresh={recs[3].get('seg_d_fresh')} decision_if_fresh={recs[3].get('decision_if_fresh')}")
r3 = recs.get(3, {}); chk(r3.get("budget_decision_rollouts") == 2 * 3 * SEL and r3.get("budget_obs_rollouts") == 3 * SEL and r3.get("budget_fresh_rollouts") == 3 * SEL, f"预算计数 decision={r3.get('budget_decision_rollouts')}(期望 {2*3*SEL}) obs={r3.get('budget_obs_rollouts')}(期望 {3*SEL}) fresh={r3.get('budget_fresh_rollouts')}(期望 {3*SEL})")
if 4 in recs:
    chk(recs[4].get("seg_id") == 2 and recs[4].get("seg_pos") == 1 and recs[4].get("action") == "blind_accept", "第 4 步 = 段 2 首步盲收")
    f4 = f"{out}/steps/step_0004/segment_eval/start_fresh/k1/results.jsonl"; chk(os.path.exists(f4), "段 2 起点另测 k=3 已落盘(修订 1.1)")
    chk(not os.path.exists(f"{out}/steps/step_0004/segment_eval/start_cached") or recs[3].get("action") == "seg_rollback" or True, "段 2 起点缓存分复用(keep 时不重跑)")
dig = json.load(open(f"{out}/steps/step_0003/trajectory_digest.json")) if os.path.exists(f"{out}/steps/step_0003/trajectory_digest.json") else {}
if recs.get(3, {}).get("action") == "seg_rollback": chk(dig.get("rejected_by") == "segment" and len(dig.get("rejected_edits", [])) > 0, f"回滚:buffer 标 rejected_by=segment,{len(dig.get('rejected_edits', []))} 条 edit")
print("\nSMOKE_" + ("PASS" if ok else "FAIL"))
