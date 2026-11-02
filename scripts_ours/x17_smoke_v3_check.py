#!/usr/bin/env python3
"""v3 烟测自检(SearchQA smoke split,4 步 = 2 epoch,段式 m=3):
① 记忆不清空:第 3、4 步(epoch 2)的 prompt 账本应含第 1–2 步(epoch 1)的条目 —— 用 digest 按 trainer 的 _format_verifier_memory 重生成,数条目;
② 标签:步 1–2 的 digest 在段末前是 blind-accepted,段末后被改标(accepted / rolled-back / attributed-harmful / undecidable);
③ 段末 decision.json:有 d_fresh;若 rollback 且 attr_race=1 → 有 attribution_race(per/k_final/rollouts);
④ rejected_edits 原文不再进 buffer(digest 里只有 rejected_edits_count);⑤ budget 计数与 racing rollouts 一致。用法:x17_smoke_v3_check.py <out_dir>"""
import json, glob, os, sys
out = sys.argv[1]; sys.path.insert(0, "/remote-home/ziyesong/SkillTriage/runs/x17/repo_v3"); import skillopt.engine.trainer as T
ok = True
def chk(c, msg):
    global ok; print(("  ✓ " if c else "  ✗ ") + msg); ok = ok and bool(c)
steps = sorted(glob.glob(f"{out}/steps/step_*")); recs = [json.load(open(f"{d}/step_record.json")) for d in steps]; digs = [json.load(open(f"{d}/trajectory_digest.json")) for d in steps]
print(f"步数 {len(recs)};actions {[r['action'] for r in recs]};epochs {[r.get('epoch') for r in recs]}")
chk(len(recs) >= 3, "至少跑完 3 步(含段末)")
chk(all("ops" in d for d in digs), "每步 digest 都有 ops(账本条目)")
chk(all("seg_id" in d for d in digs), "每步 digest 都有 seg_id")
labels = {d["step"]: sorted({o["label"] for o in d.get("ops", [])}) for d in digs}; print("  各步标签:", labels)
dec = sorted(glob.glob(f"{out}/steps/step_*/segment_eval/decision.json"))
if dec:
    D = json.load(open(dec[0])); print("  段末 decision:", {k: D.get(k) for k in ("decision", "d_fresh", "rollback_to")})
    chk("d_fresh" in D, "decision.json 有 d_fresh")
    if D.get("decision") == "seg_rollback":
        chk("attribution_race" in D, "rollback 走了 racing 归因(attribution_race)")
        if "attribution_race" in D:
            R = D["attribution_race"]; print("  racing:", {n: (v["d"], v["se"], v["k"], v["undecidable"]) for n, v in R["per"].items()}, "k_final", R["k_final"], "rollouts", R["rollouts"])
            chk(all(v["k"] in (2, 4) for v in R["per"].values()), "racing 的 k 在 {2,4}(烟测 k_start=2,k_max=4)")
            s3 = next(r for r in recs if r["action"] == "seg_rollback"); chk(s3.get("budget_attr_rollouts", 0) >= R["rollouts"], f"budget_attr_rollouts({s3.get('budget_attr_rollouts')}) ≥ racing rollouts({R['rollouts']})")
        labs_after = {o["label"] for d in digs[:3] for o in d.get("ops", [])}; chk(not ({"blind-accepted"} & labs_after) or len(recs) < 3, f"段末后步 1–3 的标签不再是 blind-accepted:{sorted(labs_after)}")
    else:
        labs_after = {o["label"] for d in digs[:3] for o in d.get("ops", [])}; chk(labs_after <= {"accepted"}, f"keep 后步 1–3 全标 accepted:{sorted(labs_after)}")
else: chk(False, "没有段末 decision.json")
# ① 记忆跨 epoch:按 trainer 的格式化函数用前 3 步 digest 生成第 4 步看到的账本
if len(digs) >= 3:
    ctx = T._format_verifier_memory(digs[:3], 10, recs[0].get("steps_per_epoch", 2) if "steps_per_epoch" in recs[0] else 2, 4)
    n_lines = sum(1 for l in ctx.splitlines() if l.startswith("[step")); print(f"  第 4 步账本 {n_lines} 条 / {len(ctx)} 字符:"); print("    " + "\n    ".join(l for l in ctx.splitlines() if l.startswith("[step")))
    chk(any(l.startswith("[step 1") for l in ctx.splitlines()), "第 4 步(epoch 2)能看到第 1 步(epoch 1)的条目 → 记忆没被 epoch 清空")
chk(not any("rejected_edits" in d and d["rejected_edits"] for d in digs), "digest 不再带 rejected_edits 原文")
print("\n总体:", "通过" if ok else "**有失败项**")
