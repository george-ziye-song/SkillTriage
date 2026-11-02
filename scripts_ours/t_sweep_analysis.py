#!/usr/bin/env python3
"""【0.5】SSB flakiness 底况 + 温度扫描分析(phase1_revised §4.3)。
读 ssb_init(T=0.7)/ssb_init_t03/ssb_init_t05 的 k=8,输出三指标+选 T 决策。"""
import glob, json, os

ST = "/remote-home/ziyesong/SkillTriage"
ARMS = {"0.7": "ssb_init", "0.3": "ssb_init_t03", "0.5": "ssb_init_t05"}


def load(tag):
    acc, turns = {}, {}
    for f in sorted(glob.glob(f"{ST}/runs/rerun/{tag}/k*/results.jsonl")):
        for l in open(f):
            r = json.loads(l)
            acc.setdefault(str(r["id"]), []).append(int(float(r["hard"])))
            turns.setdefault(str(r["id"]), []).append(int(float(r.get("n_turns", 0) or 0)))
    return acc, turns


out = {}
for T, tag in ARMS.items():
    if len(glob.glob(f"{ST}/runs/rerun/{tag}/k*/eval_summary.json")) < 8:
        out[T] = {"status": "incomplete"}
        continue
    acc, turns = load(tag)
    rates = {t: sum(v) / len(v) for t, v in acc.items()}
    n = len(rates)
    mid = [t for t, r in rates.items() if 0 < r < 1]
    ge7 = [t for t, v in acc.items() if sum(v) >= 7]
    ge5 = [t for t, v in acc.items() if sum(v) >= 5]
    # 退化检查:hard 全同的题占比(采样是否失去多样性的粗代理)
    allsame = sum(1 for v in acc.values() if len(set(v)) == 1) / n
    # 步数-稳定性:按平均 n_turns 三分位分组的中间带占比
    mt = {t: sum(v) / len(v) for t, v in turns.items()}
    st = sorted(mt, key=mt.get)
    tert = [st[:n // 3], st[n // 3:2 * n // 3], st[2 * n // 3:]]
    turn_flak = [round(sum(1 for t in g if 0 < rates[t] < 1) / len(g), 3) for g in tert]
    out[T] = dict(status="ok", n=n, mean=round(sum(rates.values()) / n, 4),
                  middle_share=round(len(mid) / n, 4), n_ge7=len(ge7), n_ge5=len(ge5),
                  allsame_share=round(allsame, 3),
                  turns_tertile_mean=[round(sum(mt[t] for t in g) / len(g), 1) for g in tert],
                  turns_tertile_middle_share=turn_flak)

# 决策(§4.3):可用 = middle<0.30 且 n_ge7≥50;若无满足者,选 n_ge7 最大且非退化(middle_share>0.02)的 T
ok = {T: v for T, v in out.items() if v.get("status") == "ok"}
qualified = [T for T, v in ok.items() if v["middle_share"] < 0.30 and v["n_ge7"] >= 50]
if qualified:
    chosen = ("0.7" if "0.7" in qualified else sorted(qualified, key=lambda T: -ok[T]["n_ge7"])[0])
    verdict = "qualified"
else:
    cand = [T for T, v in ok.items() if v["middle_share"] > 0.02] or list(ok)
    chosen = sorted(cand, key=lambda T: (-ok[T]["n_ge7"], ok[T]["middle_share"]))[0]
    verdict = "none_qualified_pick_best"
dec = dict(metrics=out, chosen_T=chosen, verdict=verdict,
           note="判据:middle<30% 且 ge7≥50(§4.3);T=0.7 满足则优先(协议保真);"
                "全不满足则取 ge7 最大且非退化者,SSB 可用性存疑记录在案")
json.dump(dec, open(f"{ST}/runs/analysis/t_sweep_decision.json", "w"), indent=1)
print(json.dumps(dec, indent=1, ensure_ascii=False))
