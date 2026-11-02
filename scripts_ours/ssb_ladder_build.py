#!/usr/bin/env python3
"""SSB ladder 证据构建:16 个自然 edit(全 reject,parent=init)的 L1/L2/L3。

L1 = 判别性 token 依赖:diff 触及行提取代码 token(在 init 通过解语料出现、
     文档频率 1%~60%,排除泛滥 token),统计每题通过解 code.py 的命中 rollout 数。
L2 = 共享 token 的其他 edit 的 screening 掉分名单(Δ≤−2,k=8 口径)。
L3 = 随机半数任务的观测 Δ 揭示(seed=edit 名)。
产出 runs/ladder_ssb/evidence_<edit>.json
"""
from __future__ import annotations
import difflib, glob, json, os, random, re

ST = "/remote-home/ziyesong/SkillTriage"
EDITS = ([("ssb", n) for n in (1, 3, 4, 5, 6)] + [("ssb2", n) for n in range(1, 12)])
STOP = set("""the and for with this that from not are was were will would should must can may
could into your when then than only all any each also just more most some such very them they
these those there here have has had been being does doing done makes made using use used ensure
ensures always never before after first last next step steps task tasks file files data value
values row rows column columns cell cells sheet sheets result results correct correctly write
writing read reading input output path save saving load loading check checking verify example
formula formulas need needs needed exact exactly string strings number numbers text item items
list lists code solution spreadsheet excel workbook worksheet""".split())


def diff_touched(run, n):
    a = open(f"{ST}/runs/evolve_{run}/skills/skill_v0000.md").read()
    b = open(f"{ST}/runs/evolve_{run}/steps/step_{n:04d}/candidate_skill.md").read()
    lines = [l[1:] for l in difflib.unified_diff(a.splitlines(), b.splitlines(), n=0)
             if l[:1] in "+-" and l[:3] not in ("+++", "---")]
    return "\n".join(lines)


def load_corpus():
    """init 通过解:task -> [code texts];全语料 token 文档频率"""
    passing = {}
    for kd in sorted(glob.glob(f"{ST}/runs/rerun/ssb_init/k*/results.jsonl")):
        kdir = os.path.dirname(kd)
        for l in open(kd):
            r = json.loads(l)
            if str(r.get("hard")) in ("1", "1.0"):
                cp = f"{kdir}/predictions/{r['id']}/code.py"
                if os.path.exists(cp):
                    passing.setdefault(str(r["id"]), []).append(open(cp, errors="ignore").read())
    df = {}
    docs = [(tid, "\n".join(txts)) for tid, txts in passing.items()]
    for tid, txt in docs:
        for tok in set(re.findall(r"[A-Za-z_][A-Za-z0-9_]{2,}", txt)):
            df[tok] = df.get(tok, 0) + 1
    n = len(docs)
    return passing, {t: c / n for t, c in df.items()}


def main():
    os.makedirs(f"{ST}/runs/ladder_ssb", exist_ok=True)
    passing, df = load_corpus()
    print(f"corpus: {len(passing)} tasks with passing solutions")
    tok_map, drops_map = {}, {}
    for run, n in EDITS:
        touched = diff_touched(run, n)
        toks = {t for t in re.findall(r"[A-Za-z_][A-Za-z0-9_]{2,}", touched)
                if t.lower() not in STOP and 0.01 <= df.get(t, 0) <= 0.60}
        tok_map[(run, n)] = toks
        lab = json.load(open(f"{ST}/runs/labels/{run}_edit_{n:04d}.json"))["tasks"]
        drops_map[(run, n)] = [(str(t["id"]), int(t["pass_before"].split("/")[0]) - int(t["pass_after"].split("/")[0]))
                               for t in lab
                               if int(t["pass_before"].split("/")[0]) - int(t["pass_after"].split("/")[0]) >= 2]
    for run, n in EDITS:
        toks = tok_map[(run, n)]
        dep = []
        for tid, texts in passing.items():
            hits = sum(1 for txt in texts if any(re.search(rf"\b{re.escape(t)}\b", txt) for t in toks))
            if hits: dep.append((tid, hits, len(texts)))
        dep.sort(key=lambda x: (-x[1], x[2]))
        l1 = ("以下当前通过的 held-out 任务,其通过解代码使用了本次改动触及的元素"
              f"(判别 token: {', '.join(sorted(toks)[:12]) or '无'};hits=命中数/该题通过 rollout 总数):\n"
              + "\n".join(f"  {t} (hits={h}/{n_})" for t, h, n_ in dep[:40])) if dep else \
             "(依赖检索:本次改动触及的元素在通过解代码中无命中)"
        hist = []
        for (r2, n2) in EDITS:
            if (r2, n2) == (run, n): continue
            shared = tok_map[(r2, n2)] & toks
            if not shared: continue
            dr = drops_map[(r2, n2)]
            if dr:
                hist.append(f"  过去改动 {r2}#step{n2}(共享元素 {','.join(sorted(shared)[:5])}) 的 screening 掉分任务: "
                            + ", ".join(f"{t}(-{d})" for t, d in sorted(dr, key=lambda x: -x[1])[:8]))
        l2 = ("历史案例(注意:掉分名单来自 k=8 screening,本身含噪):\n" + "\n".join(hist[:6])) if hist else "(无共享元素的历史改动)"
        lab = json.load(open(f"{ST}/runs/labels/{run}_edit_{n:04d}.json"))["tasks"]
        rng = random.Random(f"{run}-{n}")
        ids = sorted(str(t["id"]) for t in lab)
        revealed = set(rng.sample(ids, len(ids) // 2))
        rev = [f"  {t['id']}: Δ通过次数 {int(t['pass_after'].split('/')[0])-int(t['pass_before'].split('/')[0]):+d} (of 8)"
               for t in lab if str(t["id"]) in revealed]
        l3 = ("以下随机半数任务的**实测结果**已揭示(k=8 观测;请据此推断规律,只预测未揭示的另一半任务):\n"
              + "\n".join(rev))
        json.dump(dict(run=run, step=n, parent="ssb_init", tokens=sorted(toks),
                       L1=l1, L2=l2, L3=l3, revealed=sorted(revealed)),
                  open(f"{ST}/runs/ladder_ssb/evidence_{run}_{n:04d}.json", "w"), ensure_ascii=False, indent=1)
        print(f"{run}#{n}: toks={len(toks)} dep={len(dep)} hist={len(hist)}")


if __name__ == "__main__":
    main()
