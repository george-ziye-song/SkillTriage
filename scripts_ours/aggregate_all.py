#!/usr/bin/env python3
"""全量汇总:r1/r2/r3 共 36 个 edit 的 H0 + L0 pooled(动态 parent 链)。"""
import glob, json, os
ST = "/remote-home/ziyesong/SkillTriage"

def paths(run, n):
    s = f"{n:04d}"
    lab = f"{ST}/runs/labels/edit_{s}.json" if run == "r1" else f"{ST}/runs/labels/{run}_edit_{s}.json"
    man = f"{ST}/runs/manifests/step_{s}_L0.json" if run == "r1" else f"{ST}/runs/manifests/{run}_step_{s}_L0.json"
    return lab, man

edits = []
for run in ("r1", "r2", "r3"):
    for f in sorted(glob.glob(f"{ST}/runs/evolve_{run}/steps/step_*/step_record.json")):
        rec = json.load(open(f)); n = rec["step"]
        lab_p, man_p = paths(run, n)
        if not os.path.exists(lab_p): continue
        lab = json.load(open(lab_p)); su = lab["summary"]
        row = dict(run=run, step=n, action=rec["action"],
                   d=round(su["mean_after"]-su["mean_before"],3),
                   tf=su["true_fix"], tb=su["true_break"],
                   k2r=su["ahe_k2_flips"]["regression"], k2f=su["ahe_k2_flips"]["fix"])
        if os.path.exists(man_p):
            m = json.load(open(man_p))["predicted_impact"]
            tb_ids = {t["id"] for t in lab["tasks"] if t["label"]=="true_break"}
            tf_ids = {t["id"] for t in lab["tasks"] if t["label"]=="true_fix"}
            k2r_ids = {t["id"] for t in lab["tasks"] if t["ahe_flip_k2"]=="regression"}
            pb, pf = set(m["at_risk_regressions"]), set(m["expected_fixes"])
            row.update(pb=len(pb), pf=len(pf), tpb=len(pb & tb_ids), tpf=len(pf & tf_ids), tpb_k2=len(pb & k2r_ids))
        edits.append(row)

P = dict(n=len(edits),
         tf=sum(e["tf"] for e in edits), tb=sum(e["tb"] for e in edits),
         k2r=sum(e["k2r"] for e in edits), k2f=sum(e["k2f"] for e in edits),
         pb=sum(e.get("pb",0) for e in edits), pf=sum(e.get("pf",0) for e in edits),
         tpb=sum(e.get("tpb",0) for e in edits), tpf=sum(e.get("tpf",0) for e in edits),
         tpb_k2=sum(e.get("tpb_k2",0) for e in edits))
P["noise_share_k2reg"] = round(1 - P["tb"]/P["k2r"], 4)
P["L0_break_prec_vs_raw"] = round(P["tpb"]/P["pb"], 4) if P["pb"] else None
P["L0_break_rec_vs_raw"] = round(P["tpb"]/P["tb"], 4) if P["tb"] else None
P["L0_fix_prec_vs_raw"] = round(P["tpf"]/P["pf"], 4) if P["pf"] else None
P["L0_fix_rec_vs_raw"] = round(P["tpf"]/P["tf"], 4) if P["tf"] else None
P["L0_break_prec_vs_k2"] = round(P["tpb_k2"]/P["pb"], 4) if P["pb"] else None
json.dump(dict(edits=edits, pooled=P), open(f"{ST}/runs/analysis/all_runs_results.json","w"), indent=1)
acc = [e for e in edits if e["action"].startswith("accept")]
print(f"edits={P['n']} (accepts={len(acc)})  raw-tier: tf={P['tf']} tb={P['tb']}  AHE-k2: reg={P['k2r']} fix={P['k2f']}")
print(f"H0: k2-regression 噪声占比 = {P['noise_share_k2reg']:.1%} (vs raw 层;confirmed 层更高)")
print(f"L0 vs raw: break P/R = {P['L0_break_prec_vs_raw']}/{P['L0_break_rec_vs_raw']}  fix P/R = {P['L0_fix_prec_vs_raw']}/{P['L0_fix_rec_vs_raw']}")
print(f"L0 break-pred vs k2-flip precision = {P['L0_break_prec_vs_k2']}")
print("accepted edits held-out delta:", [(e['run'],e['step'],e['d']) for e in acc])
