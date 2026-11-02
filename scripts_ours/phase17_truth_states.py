#!/usr/bin/env python3
"""§二 V1/V2/V3/V5 的真值状态清单(SearchQA 六链):
段式链:每段 S0(段起点 = skills/skill_v{3j}.md)、C1/C2/C3(各步 candidate_skill.md);逐步链:每步 candidate + parent(skill_v{step-1})。按 md5 去重。
输出 runs/analysis/phase17_truth_states.json:[{tag, path, md5, roles:[(chain, step, role)]}]"""
import json, glob, os, hashlib, sys, collections
ST = "/remote-home/ziyesong/SkillTriage"
def md5(p): return hashlib.md5(open(p, "rb").read()).hexdigest()
states = {}   # md5 → dict
def add(path, chain, step, role):
    h = md5(path); s = states.setdefault(h, dict(tag=None, path=path, md5=h, roles=[])); s["roles"].append((chain, step, role))
for chain in sys.argv[1:]:
    run = f"{ST}/runs/x14/evolve_{chain}"; seg = chain.startswith("SQbseg")
    for d in sorted(glob.glob(f"{run}/steps/step_*")):
        r = json.load(open(f"{d}/step_record.json")); st = r["step"]; cand = f"{d}/candidate_skill.md"
        if not os.path.exists(cand): continue
        if seg:
            pos = r.get("seg_pos"); sid = r.get("seg_id"); s0 = f"{run}/skills/skill_v{st - pos:04d}.md"
            if pos == 1 and os.path.exists(s0): add(s0, chain, st, f"S0(seg{sid})")
            add(cand, chain, st, f"C{pos}(seg{sid})")
        else:
            parent = f"{run}/skills/skill_v{st - 1:04d}.md"
            if os.path.exists(parent): add(parent, chain, st, "parent"); add(cand, chain, st, "cand")
# 已有 test 真值的状态(Phase 15/16:runs/ksweep/sqho/<tag>/k1-8 或 rerun_sq/sq_*_full)跳过 → 这里只标 init
init = f"{ST}/runs/repo_sandbox/skillopt/envs/searchqa/skills/initial.md"; hi = md5(init)
for i, (h, s) in enumerate(states.items()): s["tag"] = "init" if h == hi else f"p17s_{i:03d}"
def prio(s):
    """优先级:V1 段式 S0/C3 → V3 C1 → V5 C2 → V2 逐步 cand/parent;init 最前"""
    rs = {r for _, _, r in s["roles"]}
    if s["tag"] == "init": return 0
    if any(r.startswith("S0") or r.startswith("C3") for r in rs): return 1
    if any(r.startswith("C1") for r in rs): return 2
    if any(r.startswith("C2") for r in rs): return 3
    return 4
lst = sorted(states.values(), key=lambda s: (prio(s), s["roles"][0][0], s["roles"][0][1]))
for s in lst: s["prio"] = prio(s)
json.dump(lst, open(f"{ST}/runs/analysis/phase17_truth_states.json", "w"), indent=1, ensure_ascii=False)
pc = collections.Counter(s["prio"] for s in lst); print(f"优先级计数 {{0:init,1:S0/C3,2:C1,3:C2,4:逐步}}: {dict(sorted(pc.items()))};按实测 24 min/状态(400×8):V1 {pc[1]*24/60:.1f} h,+V3 {pc[2]*24/60:.1f} h,+V5 {pc[3]*24/60:.1f} h,V2 {pc[4]*24/60:.1f} h")
byc = collections.Counter(c for s in lst for c, _, _ in s["roles"]); print(f"状态去重后 {len(lst)} 个(含 init {int(hi in states)});按链出现次数 {dict(byc)}")
print(f"test 400 × k=8 = 3200 次单轮/状态;实测 sqho 400×1 中位 177 s → 24 min/状态 → 全部 {len(lst) * 24 / 60:.1f} h 单卡 4B")
