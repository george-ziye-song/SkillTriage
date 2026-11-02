#!/usr/bin/env python3
"""r2/r3 收尾处理器:python phase1_process_run.py <run_tag>
从 step_records 自动建 parent 链 → M4 parent 状态 → M5 全部 edit 标签 → M3 全部 L0 manifest。
前提:该 run 的全部候选 k=8 重跑已完成(runs/rerun/<run>_NNNN/)。"""
import glob, json, os, subprocess, sys

ST = "/remote-home/ziyesong/SkillTriage"
PY = f"{ST}/venv/bin/python"
run = sys.argv[1]  # r2 / r3


def sh(cmd: list[str]) -> None:
    print("+", " ".join(cmd[:6]), "...", flush=True)
    subprocess.run(cmd, check=True)


steps = sorted(glob.glob(f"{ST}/runs/evolve_{run}/steps/step_*/step_record.json"))
chain, cur = {}, "init"          # step -> parent state tag
for f in steps:
    r = json.load(open(f))
    n = r["step"]
    chain[n] = cur
    if r["action"].startswith("accept"):
        cur = f"{run}_{n:04d}"
print(f"[{run}] parent chain: {chain}")

parents = sorted(set(chain.values()))
for p in parents:
    out = f"{ST}/runs/labels/status_{p}.json"
    if not os.path.exists(out):
        sh([PY, f"{ST}/scripts_ours/m4_status.py", "--side", f"{ST}/runs/rerun/{p}", "--out", out])

for f in steps:
    n = json.load(open(f))["step"]
    s = f"{n:04d}"
    lab = f"{ST}/runs/labels/{run}_edit_{s}.json"
    if not os.path.exists(lab):
        sh([PY, f"{ST}/scripts_ours/m5_label.py",
            "--before", f"{ST}/runs/rerun/{chain[n]}",
            "--after", f"{ST}/runs/rerun/{run}_{s}", "--out", lab])
    man = f"{ST}/runs/manifests/{run}_step_{s}_L0.json"
    if not os.path.exists(man):
        pv = f"{n-1:04d}"
        sh([PY, f"{ST}/scripts_ours/m3_elicit.py",
            "--step-dir", f"{ST}/runs/evolve_{run}/steps/step_{s}",
            "--parent-skill", f"{ST}/runs/evolve_{run}/skills/skill_v{pv}.md",
            "--candidate-skill", f"{ST}/runs/evolve_{run}/steps/step_{s}/candidate_skill.md",
            "--heldout", f"{ST}/runs/livemath_split_official/test/items.json",
            "--parent-status", f"{ST}/runs/labels/status_{chain[n]}.json",
            "--out", man])
print(f"[{run}] ALL PROCESSED")
