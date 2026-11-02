#!/usr/bin/env python3
"""把 Phase 16 §三 终判(k1–8)的数字登记进台账。所有 value 从 runs/analysis/phase16/audit_k8.json 读。"""
import json, os
ST = "/remote-home/ziyesong/SkillTriage"; LEDGER = f"{ST}/runs/analysis/canonical_numbers.json"; TODAY = "2026-10-13"; DOC = "phase16_results.md"
A = json.load(open(f"{ST}/runs/analysis/phase16/audit_k8.json")); SCRIPT = "scripts_ours/phase16_audit_analyze.py"; DATA = "runs/analysis/phase16/audit_k8.json"
led = json.load(open(LEDGER)); nums = led["numbers"]; new = {}
def add(key, value, definition, script, data, note=None, supersedes=None):
    new[key] = dict(value=value, definition=definition, source_script=script, source_data=data, computed=TODAY, cited_by=[DOC], supersedes=supersedes or [], note=note, status="current", superseded_by=None)
    for s in (supersedes or []):
        if s in nums: nums[s]["status"] = "superseded"; nums[s]["superseded_by"] = key
base = "SSB test 280 题 × k=8,剔 DIRTY35(n=245),同日 init = x16_init_d12,配对 sign-flip N=20000"
for n in ("Bseg43", "Bseg44v2", "Bseg45v2", "B12", "B2", "B3"):
    for m, lab in (("excl", "剔超时"), ("zero", "含超时")):
        v = A["vs_init"][n][m]; add(f"phase16_{n}_vs_init_{m}", v["delta_pp"], f"{n} 终点 − 同日 init 的配对 Δ(pp),{lab}口径;p={v['p']};{base}", SCRIPT, DATA, note=f"infra 率 {A['meta'][n]['infra_pct']}%,skill 见 phase16_results.md §三.1")
    add(f"phase16_{n}_infra_pct", A["meta"][n]["infra_pct"], f"{n} 终点 held-out 的 infra 行(task-timeout 等)占比(%),k1–8 共 2240 行", SCRIPT, DATA)
for sd in ("44", "45"):
    for m, lab in (("excl", "剔超时"), ("zero", "含超时")):
        v = A["seg_minus_step"][f"seed_{sd}"][m]; add(f"phase16_seg_minus_step_seed{sd}_{m}", v["delta_pp"], f"seed {sd}:段式终点 − 逐步终点 的配对 Δ(pp),{lab}口径;p={v['p']};{base}", SCRIPT, DATA, note="主判据(directive §四):1 正 1 负 1 平 → 不定")
d43 = A["seg_minus_step"]["seed_43_vs_init_diff"]; add("phase16_seg_minus_step_seed43_ref", d43["diff"], "seed 43:Bseg43 − init(剔超时,同日)减去 B1 新环境重测 − init(Phase 13,别日 +3.98)的差(pp);非同日配对,只作参考", SCRIPT, DATA)
for m, lab in (("excl", "剔超时"), ("zero", "含超时")):
    v = A["b12"][m]; add(f"phase16_B12_minus_Bseg44v2_{m}", v["delta_pp"], f"B12(参照重测 + edit_budget 12,污染臂)− Bseg44v2 的配对 Δ(pp),{lab}口径;p={v['p']};{base}", SCRIPT, DATA, note="不作 edit_budget 的证据;干净 B12 见 Phase 17 §3.3")
for k, v in new.items():
    if k in nums: v["cited_by"] = sorted(set(nums[k].get("cited_by", []) + v["cited_by"]))
    nums[k] = v
led["tally"] = {"total": len(nums), "current": sum(1 for v in nums.values() if v.get("status") == "current"), "superseded": sum(1 for v in nums.values() if v.get("status") == "superseded")}; led["meta"]["date"] = TODAY
json.dump(led, open(LEDGER + ".tmp", "w"), ensure_ascii=False, indent=1); os.replace(LEDGER + ".tmp", LEDGER)
print(f"登记 {len(new)} 条;台账 tally = {led['tally']}")
