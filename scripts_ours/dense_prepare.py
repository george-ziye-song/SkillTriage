#!/usr/bin/env python3
"""定向 k 加密准备:为 Phase0 的 true_break/true_fix 任务生成 per-state mini split。

输出:runs/dense/minisplit_<state>/test/items.json(只含该 state 需要加密的任务)
     runs/dense/plan.json(state -> tasks -> 来自哪些 edit)
"""
import json, os

ST = "/remote-home/ziyesong/SkillTriage"
PARENT = {1: "init", 2: "cand_0001", 3: "cand_0002", 4: "cand_0002"}

need: dict[str, set] = {}   # state_tag -> task ids
prov = []
for n in range(1, 13):
    s = f"{n:04d}"
    lab = json.load(open(f"{ST}/runs/labels/edit_{s}.json"))
    tasks = [t["id"] for t in lab["tasks"] if t["label"] in ("true_break", "true_fix")]
    if not tasks:
        continue
    par = PARENT.get(n, "cand_0004")
    cand = f"cand_{s}"
    for st in (par, cand):
        need.setdefault(st, set()).update(tasks)
    prov.append(dict(edit=n, parent=par, cand=cand, tasks=tasks))

items = {it["id"]: it for it in json.load(open(f"{ST}/runs/livemath_split_official/test/items.json"))}
plan = {}
for st, ids in sorted(need.items()):
    d = f"{ST}/runs/dense/minisplit_{st}/test"
    os.makedirs(d, exist_ok=True)
    json.dump([items[i] for i in sorted(ids)], open(f"{d}/items.json", "w"), ensure_ascii=False, indent=1)
    plan[st] = sorted(ids)
    print(f"{st}: {len(ids)} tasks")
json.dump(dict(provenance=prov, per_state=plan), open(f"{ST}/runs/dense/plan.json", "w"), indent=1)
print("total states:", len(plan), " total (state,task) pairs:", sum(len(v) for v in plan.values()))
