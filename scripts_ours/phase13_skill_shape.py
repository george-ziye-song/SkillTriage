#!/usr/bin/env python3
"""phase13 §1.3:两臂终点 skill 的长度 / 代码围栏 / 模板段 统计(零成本)。"""
import re, json, os
ST = "/remote-home/ziyesong/SkillTriage"
F = {"initial": f"{ST}/downloads/repos/SkillOpt/skillopt/envs/spreadsheetbench/skills/initial.md",
     # held-out 实际评测的是 skills/skill_v000N.md(phase11_x3{a,b}_heldout.py STATES),A 的 v0004 含 slow update 追加的 2.1KB
     "A(9B) s1": f"{ST}/runs/evolve_x3a/skills/skill_v0001.md",
     "A(9B) s2": f"{ST}/runs/evolve_x3a/skills/skill_v0002.md",
     "A(9B) s4 终点": f"{ST}/runs/evolve_x3a/skills/skill_v0004.md",
     "A s4 候选(无slow)": f"{ST}/runs/evolve_x3a/steps/step_0004/candidate_skill.md",
     "B(35B) s1": f"{ST}/runs/evolve_x3b/skills/skill_v0001.md",
     "B(35B) s5 终点": f"{ST}/runs/evolve_x3b/skills/skill_v0005.md"}
out = {}
print(f"{'skill':16s} {'字节':>6s} {'行':>4s} {'围栏数':>5s} {'围栏内字节':>8s} {'围栏占比':>6s} {'标题数':>5s} {'列表条目':>6s} {'表格行':>5s} pandas openpyxl")
for k, f in F.items():
    s = open(f, encoding="utf-8", errors="ignore").read()
    fences = re.findall(r"```[\w]*\n(.*?)```", s, re.S)
    fb = sum(len(x) for x in fences)
    o = dict(bytes=len(s.encode()), lines=s.count("\n") + 1, n_fences=len(fences), fence_bytes=fb, fence_frac=round(fb / max(1, len(s)), 3),
             n_headers=len(re.findall(r"^#{1,6} ", s, re.M)), n_bullets=len(re.findall(r"^\s*[-*] ", s, re.M)), n_table_rows=len(re.findall(r"^\|", s, re.M)),
             pandas_lines=len(re.findall(r"pandas", s, re.I)), openpyxl_lines=len(re.findall(r"openpyxl", s, re.I)))
    out[k] = o
    print(f"{k:16s} {o['bytes']:6d} {o['lines']:4d} {o['n_fences']:5d} {o['fence_bytes']:8d} {o['fence_frac']:6.2f} {o['n_headers']:5d} {o['n_bullets']:6d} {o['n_table_rows']:5d} {o['pandas_lines']:6d} {o['openpyxl_lines']:8d}")
a, b = out["A(9B) s4 终点"], out["B(35B) s5 终点"]
print(f"\nB−A:字节 {b['bytes']-a['bytes']:+d},其中围栏内 {b['fence_bytes']-a['fence_bytes']:+d}(占差额 {100*(b['fence_bytes']-a['fence_bytes'])/max(1,b['bytes']-a['bytes']):.0f}%),围栏外 {(b['bytes']-b['fence_bytes'])-(a['bytes']-a['fence_bytes']):+d}")
json.dump(out, open(f"{ST}/runs/analysis/phase13/skill_shape.json", "w"), ensure_ascii=False, indent=1)
