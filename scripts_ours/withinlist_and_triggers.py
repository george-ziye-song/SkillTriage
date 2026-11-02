#!/usr/bin/env python3
"""§1.1.1 名单内区分力 + §2.4 规则触发范围分布(全零算力)。

A. 触发范围分布:initial.md 每条可删规则单元的行为足迹(122 通过题口径 + 44 测量集口径),
   含新算的 multi-sheet 代码触达 signature。产出 rule_trigger_distribution.json。
B. within-list 区分力:把 universe 限制在 L1 依赖名单内部,editor 点名 ∩ 名单 vs 名单其余,
   分层 contrast(真实 Δ + 跨温 null Δ)。SSB L1/L2 与 LiveMath L1;另算 del_4 L0fix vs
   multi-sheet 14 题名单(k=8 screening Δ 预览)。产出 withinlist_discrimination.json。
"""
from __future__ import annotations
import glob, json, os, random, re

ST = "/remote-home/ziyesong/SkillTriage"
N_PERM = 10000
rng = random.Random(17)


def rate_counts(tag):
    c = {}
    for f in sorted(glob.glob(f"{ST}/runs/rerun/{tag}/k*/results.jsonl")):
        for l in open(f):
            r = json.loads(l); tid = str(r["id"])
            a, b = c.get(tid, (0, 0))
            c[tid] = (a + (1 if str(r.get("hard")) in ("1", "1.0") else 0), b + 1)
    return c


def passing_codes():
    acc = {}
    for kd in sorted(glob.glob(f"{ST}/runs/rerun/ssb_init/k*/results.jsonl")):
        kdir = os.path.dirname(kd)
        for l in open(kd):
            r = json.loads(l)
            if str(r.get("hard")) in ("1", "1.0"):
                cp = f"{kdir}/predictions/{r['id']}/code.py"
                if os.path.exists(cp):
                    acc.setdefault(str(r["id"]), []).append(open(cp, errors="ignore").read())
    return acc


def strat_test(rows, grp, direction=-1):
    st = {}
    ids = {r[0] for r in rows}
    g = grp & ids
    if not g or len(g) == len(ids): return None, None, len(g), len(ids)
    for tid, b, d in rows:
        st.setdefault(b, []).append((d, tid in g))
    def contr(stx):
        P = [d for prs in stx.values() for d, x in prs if x]
        C = [d for prs in stx.values() for d, x in prs if not x]
        return sum(P) / len(P) - sum(C) / len(C) if P and C else None
    obs = contr(st)
    hits = 0
    for _ in range(N_PERM):
        st2 = {}
        for k, prs in st.items():
            ds = [d for d, _ in prs]; fl = [x for _, x in prs]
            rng.shuffle(ds); st2[k] = list(zip(ds, fl))
        c = contr(st2)
        if direction < 0 and c <= obs: hits += 1
        elif direction > 0 and c >= obs: hits += 1
    return round(obs, 4), round((hits + 1) / (N_PERM + 1), 5), len(g), len(ids)


def pooled_strat_test(edit_rows_groups, direction=-1):
    """多 edit 合并版:edit_rows_groups = [(rows, grp)];within-list universe 已由调用方裁好"""
    es = []
    used = 0
    for rows, grp in edit_rows_groups:
        ids = {r[0] for r in rows}
        g = grp & ids
        if not g or len(g) == len(ids): continue
        used += 1
        st = {}
        for tid, b, d in rows:
            st.setdefault(b, []).append((d, tid in g))
        es.append(st)
    def contr(e):
        P = [d for st in e for prs in st.values() for d, x in prs if x]
        C = [d for st in e for prs in st.values() for d, x in prs if not x]
        return sum(P) / len(P) - sum(C) / len(C) if P and C else None
    obs = contr(es)
    if obs is None: return None, None, 0
    hits = 0
    for _ in range(N_PERM):
        sh = []
        for st in es:
            st2 = {}
            for k, prs in st.items():
                ds = [d for d, _ in prs]; fl = [x for _, x in prs]
                rng.shuffle(ds); st2[k] = list(zip(ds, fl))
            sh.append(st2)
        c = contr(sh)
        if direction < 0 and c <= obs: hits += 1
        elif direction > 0 and c >= obs: hits += 1
    return round(obs, 4), round((hits + 1) / (N_PERM + 1), 5), used


def part_a():
    codes = passing_codes()
    m44 = {str(x["id"]) for x in json.load(open(f"{ST}/runs/pc/minisplit/test/items.json"))}
    def foot(pat, neg=None):
        s = set()
        for tid, txts in codes.items():
            if all(re.search(pat, t) for t in txts) and (neg is None or all(not re.search(neg, t) for t in txts)):
                s.add(tid)
        return s
    def foot_any(pat):
        return {tid for tid, txts in codes.items() if any(re.search(pat, t) for t in txts)}
    tpl = foot(r"load_workbook\(") & foot(r"\.save\(\s*OUTPUT_PATH")
    pure = tpl - foot_any(r"import pandas|pd\.")
    iodef = foot(r"^INPUT_PATH\s*=") & foot(r"^OUTPUT_PATH\s*=") if False else None
    iterrows = foot(r"max_row|iter_rows|\.rows\b")
    pandas_any = foot_any(r"import pandas|pd\.")
    toexcel = foot_any(r"\.to_excel\(")
    # 新 signature:代码显式触达多个 sheet(del_4 的正面行为足迹)
    multi = set()
    for tid, txts in codes.items():
        hit = 0
        for t in txts:
            names = set(re.findall(r'wb\[\s*[\'"]([^\'"]+)[\'"]\s*\]', t))
            if len(names) >= 2 or re.search(r"\.sheetnames|\.worksheets|wb\.create_sheet|\.copy_worksheet", t):
                hit += 1
        if hit == len(txts) and txts: multi.add(tid)
    multi_any = set()
    for tid, txts in codes.items():
        for t in txts:
            names = set(re.findall(r'wb\[\s*[\'"]([^\'"]+)[\'"]\s*\]', t))
            if len(names) >= 2 or re.search(r"\.sheetnames|\.worksheets", t):
                multi_any.add(tid); break
    ms14 = {"209-30", "41589", "599-9", "267-21", "302-1", "388-47", "156-14", "45063",
            "47827", "168-17", "18645", "297-42", "58701", "84-40"}
    def band(n):
        return "zero" if n == 0 else ("mid(5-20)" if 5 <= n <= 20 else ("low(<5)" if n < 5 else "broad(>20)"))
    rules = [
        ("del_1 Template 骨架", len(tpl), len(tpl & m44)),
        ("del_2 to_excel Warning(抑制型,直接足迹)", len(toexcel), len(toexcel & m44)),
        ("del_3 Library 表首行(openpyxl 保结构=纯 openpyxl 路线)", len(pure), len(pure & m44)),
        ("del_4 Preserve sheets(代码多 sheet 触达,all-runs)", len(multi), len(multi & m44)),
        ("del_4 Preserve sheets(any-run)", len(multi_any), len(multi_any & m44)),
        ("del_4 Preserve sheets(输入多 sheet 面,设计文档口径)", 28, len(ms14 & m44)),
        ("del_5 Explore(推理代理,设计文档口径)", 117, None),
        ("(未删)iterate real rows", len(iterrows), len(iterrows & m44)),
        ("(未删)pandas 路线行", len(pandas_any), len(pandas_any & m44)),
    ]
    out = []
    for name, n122, n44 in rules:
        out.append(dict(rule=name, footprint_122=n122, footprint_44=n44,
                        band_122=band(n122), band_44=None if n44 is None else band(n44)))
        print(f"{name}: 122口径={n122}({band(n122)}) 44口径={n44}")
    json.dump(dict(note="all-runs 强口径除注明外;band 按 5~20 中间带判", rules=out,
                   multi_allruns=sorted(multi & m44), multi_any_44=sorted(multi_any & m44)),
              open(f"{ST}/runs/analysis/addendum2/rule_trigger_distribution.json", "w"),
              ensure_ascii=False, indent=1)
    return multi, multi_any, ms14


def dep_list_names(bench, run, n):
    d = "ladder" if bench == "lm" else "ladder_ssb"
    ev = json.load(open(f"{ST}/runs/{d}/evidence_{run}_{n:04d}.json"))
    return set(re.findall(r"^\s+(\S+) \(hits=", ev["L1"], re.M))


def part_b(ms14):
    res = {}
    t07 = rate_counts("ssb_init"); t05 = rate_counts("ssb_init_t05")
    # SSB L1/L2 within-list
    EDITS = [("ssb", n) for n in (1, 3, 4, 5, 6)] + [("ssb2", n) for n in range(1, 12)]
    for cond in ("L1", "L2"):
        packs_real, packs_null = [], []
        fracs = []
        for run, n in EDITS:
            mp = f"{ST}/runs/manifests/ladder_ssb/{run}_{n:04d}_{cond}.json"
            if not os.path.exists(mp): continue
            man = json.load(open(mp))
            pred = set(map(str, man["predicted_impact"]["at_risk_regressions"]))
            dl = dep_list_names("ssb", run, n)
            lab = json.load(open(f"{ST}/runs/labels/{run}_edit_{n:04d}.json"))["tasks"]
            rows_r = [(str(t["id"]), int(t["pass_before"].split("/")[0]), t["delta"])
                      for t in lab if str(t["id"]) in dl]
            rows_n = [(tid, t07[tid][0], t05[tid][0] / max(t05[tid][1], 1) - t07[tid][0] / max(t07[tid][1], 1))
                      for tid in dl if tid in t07 and tid in t05]
            packs_real.append((rows_r, pred)); packs_null.append((rows_n, pred))
            if dl: fracs.append(len(pred & dl) / len(dl))
        c, p, used = pooled_strat_test(packs_real)
        res[f"ssb_{cond}_withinlist_real"] = dict(contrast=c, p=p, n_edits=used)
        c, p, used = pooled_strat_test(packs_null)
        res[f"ssb_{cond}_withinlist_crossTnull"] = dict(contrast=c, p=p, n_edits=used)
        res[f"ssb_{cond}_pred_frac_of_list"] = round(sum(fracs) / max(len(fracs), 1), 3)
    # LiveMath L1 within-list
    packs = []
    for run in ("r1", "r2", "r3"):
        for f in sorted(glob.glob(f"{ST}/runs/evolve_{run}/steps/step_*/step_record.json")):
            n = json.load(open(f))["step"]
            mp = f"{ST}/runs/manifests/ladder/{run}_{n:04d}_L1.json"
            if not os.path.exists(mp): continue
            man = json.load(open(mp))
            pred = set(map(str, man["predicted_impact"]["at_risk_regressions"]))
            dl = dep_list_names("lm", run, n)
            labp = f"{ST}/runs/labels/edit_{n:04d}.json" if run == "r1" else f"{ST}/runs/labels/{run}_edit_{n:04d}.json"
            lab = json.load(open(labp))["tasks"]
            rows = [(str(t["id"]), int(t["pass_before"].split("/")[0]), t["delta"])
                    for t in lab if str(t["id"]) in dl]
            packs.append((rows, pred))
    c, p, used = pooled_strat_test(packs)
    res["lm_L1_withinlist_real"] = dict(contrast=c, p=p, n_edits=used)
    # del_4 L0fix vs multi-sheet 14 名单(k=8 screening Δ 预览)
    d4 = rate_counts("pc_del_4")
    man = json.load(open(f"{ST}/runs/manifests/pc_del_4_L0fix.json"))
    pred = set(map(str, man["predicted_impact"]["at_risk_regressions"]))
    rows = [(tid, t07[tid][0], d4[tid][0] / 8 - t07[tid][0] / 8) for tid in ms14 if tid in d4 and tid in t07]
    c, p, ng, nu = strat_test(rows, pred)
    res["del4_L0fix_withinMS14_screenDelta"] = dict(contrast=c, p=p, n_pred_in_list=ng, n_list=nu,
                                                    pred_union=sorted(pred))
    for k, v in res.items(): print(k, v)
    json.dump(res, open(f"{ST}/runs/analysis/addendum2/withinlist_discrimination.json", "w"),
              ensure_ascii=False, indent=1)


if __name__ == "__main__":
    multi, multi_any, ms14 = part_a()
    part_b(ms14)
    print("saved rule_trigger_distribution.json + withinlist_discrimination.json")
