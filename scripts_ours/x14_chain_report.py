#!/usr/bin/env python3
"""一条进化链跑完的报告:每步 action/selection 分/用时、infra 率(train rollout + selection eval)、slow update 触发、analyst 崩溃、seg 字段(tie 等)。用法:x14_chain_report.py <out_dir>"""
import glob, json, os, sys, collections
out = sys.argv[1]; INFRA = ("task-timeout", "llm-call-failed", "Connection reset", "Broken pipe", "chat call failed")
recs = [json.load(open(f)) for f in sorted(glob.glob(f"{out}/steps/step_*/step_record.json"))]
print(f"# {out}\n步数 {len(recs)};总用时 {sum(r.get('wall_time_s', 0) for r in recs)/3600:.1f} h")
print(f"{'step':>4s} {'action':16s} {'sel':>6s} {'cur':>6s} {'best':>6s} {'len':>6s} {'min':>5s}  seg")
for r in recs:
    seg = " ".join(f"{k}={r[k]}" for k in ("seg_id", "seg_pos", "seg_d", "seg_d_fresh", "stepwise_would_accept_vs_prev") if k in r)
    print(f"{r['step']:4d} {r['action']:16s} {r.get('selection_hard', float('nan')):6.3f} {r.get('current_score', float('nan')):6.3f} {r.get('best_score', float('nan')):6.3f} {r.get('skill_len', 0):6d} {r.get('wall_time_s', 0)/60:5.0f}  {seg}")
def infra(pattern):
    n = b = 0
    for f in glob.glob(pattern, recursive=True):
        for l in open(f): n += 1; b += any(m in l for m in INFRA)
    return n, b
n1, b1 = infra(f"{out}/steps/step_*/rollout/results.jsonl"); n2, b2 = infra(f"{out}/steps/step_*/selection_eval/results.jsonl"); n3, b3 = infra(f"{out}/steps/step_*/segment_eval/*/results.jsonl")
print(f"\ninfra:train rollout {b1}/{n1}({100*b1/max(1,n1):.2f}%),selection eval {b2}/{n2}({100*b2/max(1,n2):.2f}%),segment eval {b3}/{n3}")
su = [json.load(open(f)) for f in sorted(glob.glob(f"{out}/slow_update/*/slow_result.json"))]
print(f"slow update:{len(su)} 次触发,action 分布 {collections.Counter(s.get('action') for s in su)}")
sul = f"{out}/slow_update_log.jsonl"
if os.path.exists(sul): print("  逐次留痕:", open(sul).read().count("\n"), "条(seg 臂)")
cr = f"{out}/analyst_crash.jsonl"; print(f"analyst 崩溃:{sum(1 for _ in open(cr)) if os.path.exists(cr) else 0} 次")
segs = [r for r in recs if "seg_d" in r]
if segs:
    alt = "decision_if_cached" if any("decision_if_cached" in r for r in segs) else "decision_if_fresh"
    print(f"seg:段末 {len(segs)} 次,tie {sum(1 for r in segs if r.get('seg_tie'))} 次,keep {sum(1 for r in segs if r['action']=='seg_keep')} / rollback {sum(1 for r in segs if r['action']=='seg_rollback')}(归因→{[r.get('seg_rollback_to') for r in segs if r['action']=='seg_rollback']});另一种参照口径({alt})与实际不同 {sum(1 for r in segs if r.get(alt) not in (None, r['action']))} 次")
    es = [r for r in recs if r.get("action") == "early_stop_rollback"]; print(f"早停触发 {len(es)} 次;参照重测:{sum(1 for r in recs if 'ref_fresh_hard' in r)}/{len(recs)} 步有新鲜参照分")
acc = [r['step'] for r in recs if r['action'].startswith('accept') or r['action'] == 'seg_keep']; print(f"接受步:{acc};终点 skill 字节 {recs[-1].get('skill_len') if recs else None}")
