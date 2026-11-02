#!/usr/bin/env python3
"""把 DIRTY22 口径的旧产物(*.dirty22.json)与 DIRTY35 口径的新产物逐叶比较,只打印数值有变化的叶子。
list-of-str 的叶子(BH 幸存名单)打印长度变化与被剔除的题。"""
import json, sys
ST = "/remote-home/ziyesong/SkillTriage"
FILES = ["phase10/definitive", "phase10/k64", "phase10/pertask", "phase10/poscontrol",
         "phase11/section2", "phase11/section2_pertask", "phase11/section3_ssb29", "phase12/noskill_2x2"]
def leaves(o, p=""):
    if isinstance(o, dict):
        for k, v in o.items(): yield from leaves(v, f"{p}/{k}")
    elif isinstance(o, list) and o and all(isinstance(x, str) for x in o):
        yield p, o
    elif isinstance(o, list):
        if o and all(isinstance(x, dict) and "task" in x for x in o):   # 逐题行:按 task 键,不按位置
            for v in o: yield from leaves(v, f"{p}[task={v['task']}]")
        else:
            for i, v in enumerate(o): yield from leaves(v, f"{p}[{i}]")
    else:
        yield p, o
for f in FILES:
    try:
        A = dict(leaves(json.load(open(f"{ST}/runs/analysis/{f}.dirty22.json"))))
        B = dict(leaves(json.load(open(f"{ST}/runs/analysis/{f}.json"))))
    except FileNotFoundError as e:
        print(f"=== {f}: 缺文件 {e.filename}(重算未完成?)"); continue
    ch = []
    for k in A:
        if k not in B: ch.append((k, A[k], "<删>")); continue
        a, b = A[k], B[k]
        if isinstance(a, list) or isinstance(b, list):
            if set(a) != set(b): ch.append((k, f"{len(a)} 题", f"{len(b)} 题(剔 {sorted(set(a)-set(b))[:4]}{'…' if len(set(a)-set(b))>4 else ''}{' 新增 '+str(sorted(set(b)-set(a))[:3]) if set(b)-set(a) else ''})"))
        elif isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
            if abs(a - b) > 1e-9: ch.append((k, a, b))
        elif a != b: ch.append((k, a, b))
    for k in B:
        if k not in A: ch.append((k, "<无>", B[k]))
    skip = ("tasks", "n_tasks", "task_list")
    ch = [c for c in ch if not (c[0].endswith("/tasks") or "/tasks[" in c[0])]
    ch = [c for c in ch if not ("[task=" in c[0] and not c[0].endswith("bh_sig"))]   # 逐题行只报 bh_sig 翻转
    ch = [c for c in ch if not ("[task=" in c[0] and c[2] == "<删>")]                   # 被剔的题不逐条列
    print(f"=== {f}: {len(ch)} 处变化")
    for k, a, b in ch[:60]:
        fa = f"{a:.4g}" if isinstance(a, float) else str(a); fb = f"{b:.4g}" if isinstance(b, float) else str(b)
        print(f"   {k:70s} {fa[:28]:>28s} → {fb[:60]}")
    if len(ch) > 60: print(f"   … 还有 {len(ch)-60} 处")
