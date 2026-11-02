#!/usr/bin/env python3
"""Ladder 证据构建 + 功效仿真(phase2_directives §1)。

产出:
  runs/ladder/evidence_<run>_<step>.json  每个 edit 的 L1/L2/L3 证据块(文本,供 m3 拼 prompt)
  runs/analysis/addendum2/ladder_power.json  功效仿真结果
L1 = 触及 family(behavior 正则命中 diff)→ parent 通过轨迹命中该正则的 held-out 任务(带次数)
L2 = 共享 family 的其他 edit 的 screening 掉分名单(Δcount≤−2;标注 screening 口径)
L3 = L1 + 随机半数任务的观测 Δ 揭示(seed=edit 序号),预测只在未揭示半上评
"""
from __future__ import annotations
import glob, json, os, random, re

ST = "/remote-home/ziyesong/SkillTriage"
PAT = json.load(open(f"{ST}/runs/analysis/addendum/5_0_4_dependency_structure.json"))["patterns"]


def frac_cnt(s): a, b = s.split("/"); return int(a)


def edit_iter():
    for run in ("r1", "r2", "r3"):
        for f in sorted(glob.glob(f"{ST}/runs/evolve_{run}/steps/step_*/step_record.json")):
            yield run, json.load(open(f))["step"]


def paths(run, n):
    s = f"{n:04d}"
    lab = f"{ST}/runs/labels/edit_{s}.json" if run == "r1" else f"{ST}/runs/labels/{run}_edit_{s}.json"
    return (f"{ST}/runs/evolve_{run}/steps/step_{s}", lab)


def diff_text(run, n):
    import difflib
    s = f"{n:04d}"; pv = f"{n-1:04d}"
    a = open(f"{ST}/runs/evolve_{run}/skills/skill_v{pv}.md").read()
    b = open(f"{ST}/runs/evolve_{run}/steps/step_{s}/candidate_skill.md").read()
    return "".join(difflib.unified_diff(a.splitlines(True), b.splitlines(True), n=0))


PARENT = {}  # (run,n) -> parent rerun tag
for run in ("r1", "r2", "r3"):
    cur = "init"
    for f in sorted(glob.glob(f"{ST}/runs/evolve_{run}/steps/step_*/step_record.json")):
        rec = json.load(open(f)); n = rec["step"]
        PARENT[(run, n)] = cur
        if rec["action"].startswith("accept"):
            cur = (f"cand_{n:04d}" if run == "r1" else f"{run}_{n:04d}")

_resp_cache = {}
def parent_pass_responses(tag):
    """tag -> {task_id: [response texts of passing rollouts]}"""
    if tag in _resp_cache: return _resp_cache[tag]
    acc = {}
    for f in sorted(glob.glob(f"{ST}/runs/rerun/{tag}/k*/results.jsonl")):
        for l in open(f):
            r = json.loads(l)
            if str(r.get("hard")) in ("1", "1.0"):
                acc.setdefault(str(r["id"]), []).append(str(r.get("response", "")))
    _resp_cache[tag] = acc
    return acc


def touched_families(diff):
    fams = []
    for fam, p in PAT.items():
        if re.search(p["behavior"], diff, re.I):
            fams.append(fam)
    return fams


def l1_list(tag, fams):
    """held-out 通过任务中,轨迹命中任一触及 family 行为正则的 → (task, hits)"""
    resp = parent_pass_responses(tag)
    out = []
    for tid, texts in resp.items():
        hits = sum(1 for t in texts for fam in fams if re.search(PAT[fam]["behavior"], t, re.I))
        if hits: out.append((tid, hits))
    return sorted(out, key=lambda x: -x[1])[:40]


def screening_drops(run, n):
    _, lab = paths(run, n)
    if not os.path.exists(lab): return []
    return [(t["id"], frac_cnt(t["pass_before"]) - frac_cnt(t["pass_after"]))
            for t in json.load(open(lab))["tasks"]
            if frac_cnt(t["pass_before"]) - frac_cnt(t["pass_after"]) >= 2]


def build():
    fam_map = {}
    for run, n in edit_iter():
        fam_map[(run, n)] = touched_families(diff_text(run, n))
    os.makedirs(f"{ST}/runs/ladder", exist_ok=True)
    for run, n in edit_iter():
        fams = fam_map[(run, n)]
        tag = PARENT[(run, n)]
        dep = l1_list(tag, fams) if fams else []
        l1 = ("以下当前通过的 held-out 任务,其成功轨迹中出现了本次改动触及的规则行为"
              f"(触及 family: {', '.join(fams) or '无匹配'};hits=命中的通过轨迹条数):\n"
              + "\n".join(f"  {t} (hits={h})" for t, h in dep)) if dep else \
             "(依赖检索:本次改动触及的规则在通过轨迹中无行为命中)"
        # L2:共享 family 的其他 edit 的 screening 掉分
        hist = []
        for (r2, n2), f2 in fam_map.items():
            if (r2, n2) == (run, n) or not (set(f2) & set(fams)): continue
            drops = screening_drops(r2, n2)
            if drops:
                hist.append(f"  过去改动 {r2}#step{n2}(共享 {','.join(sorted(set(f2)&set(fams)))}) 的 screening 掉分任务: "
                            + ", ".join(f"{t}(-{d})" for t, d in drops[:8]))
        l2 = ("历史案例(注意:掉分名单来自 k=8 screening,本身含噪):\n" + "\n".join(hist[:6])) if hist else "(无共享规则的历史改动)"
        # L3:半揭示
        _, lab = paths(run, n)
        tasks = json.load(open(lab))["tasks"] if os.path.exists(lab) else []
        rng = random.Random(f"{run}-{n}")
        ids = sorted(t["id"] for t in tasks)
        revealed = set(rng.sample(ids, len(ids) // 2))
        rev_lines = [f"  {t['id']}: Δ通过次数 {frac_cnt(t['pass_after'])-frac_cnt(t['pass_before']):+d} (of 8)"
                     for t in tasks if t["id"] in revealed]
        l3 = ("以下随机半数任务的**实测结果**已揭示(k=8 观测;请据此推断规律,只预测未揭示的另一半任务):\n"
              + "\n".join(rev_lines))
        json.dump(dict(run=run, step=n, parent=tag, families=fams,
                       L1=l1, L2=l2, L3=l3, revealed=sorted(revealed)),
                  open(f"{ST}/runs/ladder/evidence_{run}_{n:04d}.json", "w"), ensure_ascii=False, indent=1)
    print(f"evidence built for {len(fam_map)} edits; families matched: "
          f"{sum(1 for v in fam_map.values() if v)}/{len(fam_map)}")


def power_sim(n_sim=300):
    """功效:合成一个'有信号'的 editor(以概率 q 点中真实掉分题,集合大小 20),
    问分层 permutation 在多大 q/对应 contrast 下能以 ≥80% 检出(p<0.05)。"""
    edits = []
    for run, n in edit_iter():
        _, lab = paths(run, n)
        if not os.path.exists(lab): continue
        tasks = json.load(open(lab))["tasks"]
        edits.append([(t["id"], frac_cnt(t["pass_before"]),
                       frac_cnt(t["pass_after"]) - frac_cnt(t["pass_before"])) for t in tasks])
    rng = random.Random(99)
    def stratified_p(pred_sets):
        strata_all = []
        for tasks, pred in zip(edits, pred_sets):
            st = {}
            for tid, b, d in tasks:
                st.setdefault(b, []).append((d / 8, tid in pred))
            strata_all.append(st)
        def contr(sh):
            P = [d for st in sh for _, prs in st.items() for d, ing in prs if ing]
            C = [d for st in sh for _, prs in st.items() for d, ing in prs if not ing]
            return sum(P) / len(P) - sum(C) / len(C)
        obs = contr(strata_all)
        hits = 0
        for _ in range(400):
            sh = []
            for st in strata_all:
                st2 = {}
                for k, prs in st.items():
                    ds = [d for d, _ in prs]; fl = [f for _, f in prs]
                    rng.shuffle(ds); st2[k] = list(zip(ds, fl))
                sh.append(st2)
            if contr(sh) <= obs: hits += 1
        return obs, (hits + 1) / 401
    results = {}
    for q in (0.0, 0.25, 0.5, 0.75, 1.0):
        det = 0; contrasts = []
        for _ in range(n_sim // 10):
            preds = []
            for tasks in edits:
                drops = [tid for tid, b, d in tasks if d <= -1]
                others = [tid for tid, b, d in tasks if d > -1]
                rng.shuffle(drops); rng.shuffle(others)
                take_d = [t for t in drops if rng.random() < q][:20]
                pred = set(take_d + others[:20 - len(take_d)])
                preds.append(pred)
            c, p = stratified_p(preds)
            contrasts.append(c); det += (p < 0.05)
        results[q] = dict(detect_rate=det / (n_sim // 10),
                          mean_contrast=round(sum(contrasts) / len(contrasts), 4))
    os.makedirs(f"{ST}/runs/analysis/addendum2", exist_ok=True)
    json.dump(results, open(f"{ST}/runs/analysis/addendum2/ladder_power.json", "w"), indent=1)
    print("power:", json.dumps(results))


if __name__ == "__main__":
    build()
    power_sim()
