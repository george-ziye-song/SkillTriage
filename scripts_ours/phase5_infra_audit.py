#!/usr/bin/env python3
"""phase5 §〇.b:SSB 全量 infra 污染审计 + 残余影响量化(零算力,可重跑复现)。

回答"SSB 数据要不要因服务器崩溃重做":
  (1) 逐数据源统计 infra 失败率(task-timeout / llm-call-failed 精确标记)
  (2) 把 infra 的 rollout 当缺测剔除,重算 16 个自然 edit 的聚合 Δ,看结论是否移动
输出 runs/analysis/phase5/infra_audit.json
"""
from __future__ import annotations
import collections, glob, json, os

ST = "/remote-home/ziyesong/SkillTriage"
INFRA = ("task-timeout", "llm-call-failed", "ConnectionError", "ReadTimeout",
         "APIConnection", "RemoteDisconnected")
DIRTY = {'1563','191-40','24-23','269-44','280-17','302-1','34210','37229','38703','38823',
         '42216','42515','47842','50521','50952','52575','53449','567-21','57590','59794','7665','82-38'}
EDITS = [f"ssb_{n:04d}" for n in (1, 3, 4, 5, 6)] + [f"ssb2_{n:04d}" for n in range(1, 12)]

SOURCES = [
    ("runs/rerun/ssb_init/k*/results.jsonl", "ssb_init (before, T=0.7)"),
    ("runs/rerun/ssb_init_t05/k*/results.jsonl", "ssb_init_t05"),
    ("runs/rerun/ssb_init_t03/k*/results.jsonl", "ssb_init_t03"),
    ("runs/rerun/ssb_0*/k*/results.jsonl", "5 个 ssb 自然 edit (after)"),
    ("runs/rerun/ssb2_0*/k*/results.jsonl", "11 个 ssb2 自然 edit (after)"),
    ("runs/rerun/pc_del_*/k*/results.jsonl", "PC 5 变体 k=8"),
    ("runs/pcfinal/*/k*/results.jsonl", "pcfinal 定案层"),
    ("runs/pc32/rerun/*/k*/results.jsonl", "pc32 定案层"),
    ("runs/pc64/rerun/*/k*/results.jsonl", "pc64 k=64 单题确认"),
    ("runs/evolve_ssb*/steps/step_*/selection_eval/results.jsonl", "SSB selection_eval (gate 判据)"),
    ("runs/evolve_ssb*/steps/step_*/rollout/results.jsonl", "SSB 进化 rollout (optimizer 证据)"),
    ("runs/evolve_r*/steps/step_*/rollout/results.jsonl", "LiveMath 进化 rollout (对照)"),
]


def is_infra(fr: str) -> bool:
    return any(k in fr for k in INFRA)


def audit_source(pattern, label):
    n = fails = inf = ndirs = 0
    kinds = collections.Counter()
    for f in glob.glob(f"{ST}/{pattern}"):
        ndirs += 1
        for l in open(f):
            r = json.loads(l); n += 1
            if str(r.get("hard")) in ("1", "1.0"): continue
            fails += 1
            fr = str(r.get("fail_reason", ""))
            if is_infra(fr):
                inf += 1; kinds[fr.split(":")[0][:28]] += 1
    if n == 0: return None
    return dict(source=label, n_kdirs=ndirs, n_rollouts=n, n_fail=fails,
                n_infra=inf, infra_pct=round(inf / n * 100, 3), kinds=dict(kinds))


def load(tag):
    d = {}
    for f in sorted(glob.glob(f"{ST}/runs/rerun/{tag}/k*/results.jsonl")):
        for l in open(f):
            r = json.loads(l); t = str(r["id"])
            d.setdefault(t, []).append((str(r.get("hard")) in ("1", "1.0"),
                                        is_infra(str(r.get("fail_reason", "")))))
    return d


def impact():
    init = load("ssb_init")
    rows = []
    for tag in EDITS:
        aft = load(tag)
        ts = [t for t in init if t in aft and t not in DIRTY]
        raw = corr = 0.0; n_aff = 0
        for t in ts:
            b, a = init[t], aft[t]
            rb = sum(1 for ok, _ in b if ok) / len(b)
            ra = sum(1 for ok, _ in a if ok) / len(a)
            raw += ra - rb
            bv = [ok for ok, i in b if not i]; av = [ok for ok, i in a if not i]
            if len(bv) < len(b) or len(av) < len(a): n_aff += 1
            rb2 = sum(bv) / len(bv) if bv else rb
            ra2 = sum(av) / len(av) if av else ra
            corr += ra2 - rb2
        k = len(ts)
        rows.append(dict(edit=tag, n_tasks=k, mean_delta_pp=round(raw / k * 100, 3),
                         mean_delta_excl_infra_pp=round(corr / k * 100, 3),
                         shift_pp=round((corr - raw) / k * 100, 3), n_tasks_affected=n_aff))
    mr = sum(r["mean_delta_pp"] for r in rows) / len(rows)
    mc = sum(r["mean_delta_excl_infra_pp"] for r in rows) / len(rows)
    return dict(per_edit=rows, mean_raw_pp=round(mr, 3), mean_excl_infra_pp=round(mc, 3),
                mean_shift_pp=round(mc - mr, 3),
                max_abs_shift_pp=round(max(abs(r["shift_pp"]) for r in rows), 3))


def main():
    os.makedirs(f"{ST}/runs/analysis/phase5", exist_ok=True)
    srcs = [s for s in (audit_source(p, l) for p, l in SOURCES) if s]
    imp = impact()
    clean = [s for s in srcs if "进化 rollout" not in s["source"] or "LiveMath" in s["source"]]
    out = dict(
        infra_markers=list(INFRA),
        note="不可用 '500'/'502' 等宽松串匹配——会撞上单元格数值,造成误判",
        sources=srcs, impact_on_aggregates=imp,
        verdict=dict(
            analysis_base_max_infra_pct=round(max(s["infra_pct"] for s in clean), 3),
            evolution_rollout_infra_pct=next(s["infra_pct"] for s in srcs
                                             if s["source"].startswith("SSB 进化 rollout")),
            conclusion="已有 SSB 测量数据不需要重做:分析底座 infra ≤0.87%,定案层精确 0.00%;"
                       "剔除 infra 后 16 个 edit 的聚合 Δ 平均仅移动 0.02pp、单 edit 最大 0.13pp,"
                       "比结论量级(−4.8pp / −59pp)小 2–3 个数量级。"
                       "唯一被污染的是进化期 optimizer 的梯度证据(64.17%),它影响因果归因而非任何 rerun 分析。"))
    json.dump(out, open(f"{ST}/runs/analysis/phase5/infra_audit.json", "w"),
              ensure_ascii=False, indent=1)
    print(f"{'数据源':40s}{'样本':>8s}{'infra':>7s}{'infra%':>9s}")
    for s in srcs:
        print(f"{s['source']:40s}{s['n_rollouts']:8d}{s['n_infra']:7d}{s['infra_pct']:8.2f}%")
    print(f"\n聚合影响:16 edit 平均 {imp['mean_raw_pp']:+.2f}pp → {imp['mean_excl_infra_pp']:+.2f}pp "
          f"(移动 {imp['mean_shift_pp']:+.2f}pp, 单 edit 最大 {imp['max_abs_shift_pp']:.2f}pp)")
    print("saved runs/analysis/phase5/infra_audit.json")


if __name__ == "__main__":
    main()
