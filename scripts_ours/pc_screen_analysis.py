#!/usr/bin/env python3
"""阳性对照 k=8 screening 分析。
对每个 pc_del 变体 vs 同温度 init:per-task Δ、expected 名单命中、嫌疑名单(Δ≤−3 次)、
分层 group contrast(expected 组 vs 其余,before 计数层内 permutation)。"""
import glob, json, os, random, re, sys

ST = "/remote-home/ziyesong/SkillTriage"
random.seed(7); NPERM = 5000
chosen = json.load(open(f"{ST}/runs/analysis/t_sweep_decision.json"))["chosen_T"]
INIT = {"0.7": "ssb_init", "0.3": "ssb_init_t03", "0.5": "ssb_init_t05"}[chosen]
MINI = {str(it["id"]) for it in json.load(open(f"{ST}/runs/pc/minisplit/test/items.json"))}


def counts(tag, subset=None):
    acc = {}
    for f in sorted(glob.glob(f"{ST}/runs/rerun/{tag}/k*/results.jsonl")):
        for l in open(f):
            r = json.loads(l); tid = str(r["id"])
            if subset and tid not in subset: continue
            acc.setdefault(tid, []).append(int(float(r["hard"])))
    return {t: (sum(v), len(v)) for t, v in acc.items()}


# 从设计文档抓 expected 名单(≥7/8 主层)
design = open(f"{ST}/runs/analysis/positive_control_design.md").read()
EXPECT = {}
for v in range(1, 6):
    m = re.search(rf"### pc_del_{v}.*?\*\*≥7/8(?:\(主[^)]*\))?\*\*[::]?\s*([^\n]*)", design, re.S)
    ids = re.findall(r"[0-9]+-[0-9]+|\b[0-9]{4,6}\b", m.group(1)) if m else []
    EXPECT[f"pc_del_{v}"] = [i for i in ids if i in MINI]

before = counts(INIT, MINI)
report = {"chosen_T": chosen, "init_tag": INIT, "variants": {}}
for v in range(1, 6):
    tag = f"pc_del_{v}"
    if len(glob.glob(f"{ST}/runs/rerun/{tag}/k*/eval_summary.json")) < 8:
        report["variants"][tag] = {"status": "incomplete"}; continue
    after = counts(tag)
    rows = []
    for tid in sorted(MINI & set(after) & set(before)):
        b, kb = before[tid]; a, ka = after[tid]
        rows.append(dict(id=tid, before=f"{b}/{kb}", after=f"{a}/{ka}",
                         d=a / ka - b / kb, dcnt=round(a * 8 / ka - b * 8 / kb, 1)))
    mean_d = sum(r["d"] for r in rows) / len(rows)
    suspects = [r for r in rows if r["dcnt"] <= -3]
    exp = set(EXPECT[tag])
    hit = [r for r in suspects if r["id"] in exp]
    # 分层 permutation:expected 组 vs 其余(before 计数层)
    strata = {}
    for r in rows:
        strata.setdefault(r["before"], []).append((r["d"], r["id"] in exp))
    def contr(ss):
        P = [d for s in ss.values() for d, ing in s if ing]
        C = [d for s in ss.values() for d, ing in s if not ing]
        return (sum(P) / len(P) - sum(C) / len(C)) if P and C else None
    obs = contr(strata)
    p = None
    if obs is not None:
        hits = 0
        for _ in range(NPERM):
            ss = {}
            for k, pairs in strata.items():
                ds = [d for d, _ in pairs]; fl = [f for _, f in pairs]
                random.shuffle(ds); ss[k] = list(zip(ds, fl))
            c = contr(ss)
            if c is not None and c <= obs: hits += 1
        p = round((hits + 1) / (NPERM + 1), 4)
    report["variants"][tag] = dict(
        status="ok", n_tasks=len(rows), mean_delta=round(mean_d, 4),
        n_expected=len(exp), suspects=[dict(id=r["id"], before=r["before"], after=r["after"]) for r in suspects],
        n_suspects=len(suspects), n_suspects_in_expected=len(hit),
        stratified_contrast=None if obs is None else round(obs, 4), stratified_p=p)

json.dump(report, open(f"{ST}/runs/analysis/pc_screen.json", "w"), indent=1)
print(json.dumps(report, indent=1, ensure_ascii=False))
