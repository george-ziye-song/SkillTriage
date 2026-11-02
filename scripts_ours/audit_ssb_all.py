#!/usr/bin/env python3
"""SSB 全盘结构审计:找"程序做到一半崩溃"留下的损坏签名。

对每个 k 目录检查:
  1 results.jsonl 每行可解析、行数 = 该 split 题数、**无重复 id**(并发写坏的签名)、id 集合与 split 一致
  2 eval_summary.json 存在且可解析;用 jsonl 重算 hard 与它比对
  3 predictions/ 子目录数 = 题数;ok=True 的题必须有 code.py 与输出 xlsx
  4 fail_reason 异常聚集:任一**非 infra** 错误占比 >30% 视为系统性 bug
  5 目录内文件时间戳最大间隔 >2h(崩溃后重启的签名)
  6 ok / hard / phase 三个字段互相矛盾(ok=False 但 hard=1 等)
对每条进化链检查:
  7 每步 step_record.json 可解析、含必需字段;rollout results.jsonl 行数 = batch_size(40)
  8 selection_eval 行数 = 40;action 与 candidate_gate_score/best_score 的关系自洽
"""
from __future__ import annotations
import glob, json, os, sys, collections
ST = "/remote-home/ziyesong/SkillTriage"
INFRA = ("task-timeout", "llm-call-failed", "Connection reset", "Broken pipe", "chat call failed")

def split_ids(kind):
    p = {"280": f"{ST}/runs/ssb_split_official/test/items.json",
         "44": f"{ST}/runs/pc/minisplit/test/items.json"}[kind]
    return set(str(x["id"]) for x in json.load(open(p)))

IDS = {"280": split_ids("280"), "44": split_ids("44")}
problems = []          # (severity, tag, k, msg)
stats = collections.Counter()

def audit_kdir(tag, kd, expect_ids):
    k = os.path.basename(kd)
    rj = f"{kd}/results.jsonl"; es = f"{kd}/eval_summary.json"
    if not os.path.exists(rj):
        problems.append(("FATAL", tag, k, "results.jsonl 不存在")); return
    rows, bad_lines = [], 0
    for i, l in enumerate(open(rj)):
        try: rows.append(json.loads(l))
        except Exception: bad_lines += 1
    if bad_lines: problems.append(("FATAL", tag, k, f"{bad_lines} 行 JSON 解析失败(截断/并发写)"))
    ids = [str(r["id"]) for r in rows]
    dup = [i for i, c in collections.Counter(ids).items() if c > 1]
    if dup: problems.append(("FATAL", tag, k, f"重复 id {len(dup)} 个(并发写坏): {dup[:3]}"))
    if expect_ids is not None:
        if len(rows) != len(expect_ids):
            problems.append(("FATAL", tag, k, f"行数 {len(rows)} ≠ 期望 {len(expect_ids)}"))
        miss = expect_ids - set(ids); extra = set(ids) - expect_ids
        if miss: problems.append(("FATAL", tag, k, f"缺 {len(miss)} 题: {sorted(miss)[:3]}"))
        if extra: problems.append(("WARN", tag, k, f"多出 {len(extra)} 个非 split 的 id: {sorted(extra)[:3]}"))
    # 2 eval_summary
    if not os.path.exists(es):
        problems.append(("FATAL", tag, k, "eval_summary.json 不存在(评测阶段崩溃)"))
    else:
        try:
            summ = json.load(open(es)); sh = summ.get("hard")
            hv = [1 if str(r.get("hard", "0")).strip() in ("1", "1.0", "True") else 0 for r in rows]
            rec = sum(hv) / len(hv) if hv else None
            if sh is not None and rec is not None and abs(sh - rec) > 1e-6:
                problems.append(("FATAL", tag, k, f"eval_summary.hard={sh:.4f} ≠ jsonl 重算 {rec:.4f}"))
        except Exception as e:
            problems.append(("FATAL", tag, k, f"eval_summary.json 解析失败: {e}"))
    # 3 predictions
    pd = f"{kd}/predictions"
    pdirs = set(os.listdir(pd)) if os.path.isdir(pd) else set()
    if len(pdirs) != len(rows):
        problems.append(("WARN", tag, k, f"predictions 子目录 {len(pdirs)} ≠ 题数 {len(rows)}"))
    n_ok_nocode = n_hard_nopred = 0
    for r in rows:
        t = str(r["id"]); d = f"{pd}/{t}"
        ok = str(r.get("ok", "")).lower() == "true"
        hard = str(r.get("hard", "0")).strip() in ("1", "1.0", "True")
        infra = any(m in str(r.get("fail_reason", "")) for m in INFRA)
        if ok and not os.path.exists(f"{d}/code.py"): n_ok_nocode += 1
        if hard and not glob.glob(f"{d}/*_pred.xlsx"): n_hard_nopred += 1
        # 6 字段矛盾
        if hard and not ok: problems.append(("FATAL", tag, k, f"题 {t}: hard=1 但 ok=False"))
        if infra and hard: problems.append(("FATAL", tag, k, f"题 {t}: infra 失败但 hard=1"))
    if n_ok_nocode: problems.append(("WARN", tag, k, f"{n_ok_nocode} 题 ok=True 但无 code.py"))
    if n_hard_nopred: problems.append(("FATAL", tag, k, f"{n_hard_nopred} 题 hard=1 但无 *_pred.xlsx"))
    # 4 非 infra 错误聚集
    fr = collections.Counter()
    for r in rows:
        f = str(r.get("fail_reason", "")).strip()
        if f and not any(m in f for m in INFRA): fr[f[:60]] += 1
    for f, c in fr.most_common(1):
        if c > 0.3 * len(rows):
            problems.append(("WARN", tag, k, f"非 infra 错误 '{f}' 占 {c}/{len(rows)}={100*c/len(rows):.0f}%(系统性?)"))
    # 5 时间戳断裂
    ts = sorted(os.path.getmtime(f) for f in glob.glob(f"{pd}/*/*") if os.path.isfile(f))
    if len(ts) > 10:
        gaps = [(ts[i+1]-ts[i]) for i in range(len(ts)-1)]
        mg = max(gaps)
        if mg > 7200: problems.append(("WARN", tag, k, f"目录内最大时间断裂 {mg/3600:.1f}h(崩溃重启?)"))
    stats["kdirs"] += 1; stats["rows"] += len(rows)

def audit_tag(tag, root):
    kds = sorted(glob.glob(f"{root}/k*"), key=lambda p: int(os.path.basename(p)[1:]))
    if not kds: problems.append(("FATAL", tag, "-", "无 k 目录")); return
    n0 = sum(1 for _ in open(f"{kds[0]}/results.jsonl")) if os.path.exists(f"{kds[0]}/results.jsonl") else 0
    exp = IDS.get(str(n0))       # 280/44 才核对 split;13/5/4/2 题的定案子集不核对 id
    for kd in kds: audit_kdir(tag, kd, exp)
    stats["tags"] += 1

def audit_evolve(root):
    tag = os.path.basename(root)
    for f in sorted(glob.glob(f"{root}/steps/step_*/step_record.json")):
        sd = os.path.dirname(f); st = os.path.basename(sd)
        try: d = json.load(open(f))
        except Exception as e: problems.append(("FATAL", tag, st, f"step_record 解析失败 {e}")); continue
        for key in ("step", "action", "rollout_hard", "candidate_gate_score", "best_score"):
            if key not in d and not (key == "candidate_gate_score" and d.get("action") == "skip_no_patches"):
                problems.append(("WARN", tag, st, f"step_record 缺字段 {key}"))
        # 7 rollout 行数
        for rj in glob.glob(f"{sd}/rollout*/results.jsonl") + glob.glob(f"{sd}/**/rollout/results.jsonl", recursive=True):
            n = sum(1 for _ in open(rj))
            if n != 40: problems.append(("WARN", tag, st, f"rollout results.jsonl {n} 行 ≠ 40"))
        # 8 判决自洽
        a, g, b = d.get("action", ""), d.get("candidate_gate_score"), d.get("best_score")
        if g is not None and b is not None:
            if a.startswith("accept") and g < b - 1e-9: problems.append(("FATAL", tag, st, f"accept 但 gate {g} < best {b}"))
            if a.startswith("reject") and g > b + 1e-9: problems.append(("FATAL", tag, st, f"reject 但 gate {g} > best {b}"))
        stats["steps"] += 1

for d in sorted(glob.glob(f"{ST}/runs/rerun/*/")):
    tag = os.path.basename(d.rstrip("/"))
    n = sum(1 for _ in open(f"{d}/k1/results.jsonl")) if os.path.exists(f"{d}/k1/results.jsonl") else 0
    if n in (280, 44, 257, 258): audit_tag(tag, d.rstrip("/"))
for d in glob.glob(f"{ST}/runs/pcfinal/*/") + glob.glob(f"{ST}/runs/pc32/rerun/*/") + glob.glob(f"{ST}/runs/pc64/rerun/*/"):
    audit_tag(d.replace(ST + "/runs/", "").rstrip("/"), d.rstrip("/"))
for r in ("evolve_ssb", "evolve_ssb2", "evolve_x3a", "evolve_x3b"): audit_evolve(f"{ST}/runs/{r}")

print(f"扫描:{stats['tags']} 个 tag,{stats['kdirs']} 个 k 目录,{stats['rows']} 行结果,{stats['steps']} 个进化步")
fatal = [p for p in problems if p[0] == "FATAL"]; warn = [p for p in problems if p[0] == "WARN"]
print(f"**FATAL {len(fatal)} 条,WARN {len(warn)} 条**\n")
for sev, tag, k, msg in fatal: print(f"  [FATAL] {tag}/{k}: {msg}")
if warn:
    print()
    byt = collections.defaultdict(list)
    for _, tag, k, msg in warn: byt[tag].append((k, msg))
    for tag, ms in byt.items():
        print(f"  [WARN] {tag}: {len(ms)} 条"); [print(f"      {k}: {m}") for k, m in ms[:4]]
        if len(ms) > 4: print(f"      … 还有 {len(ms)-4} 条")
json.dump({"stats": dict(stats), "problems": problems}, open(f"{ST}/runs/analysis/ssb_audit.json", "w"), ensure_ascii=False, indent=1)
print(f"\nsaved runs/analysis/ssb_audit.json")
