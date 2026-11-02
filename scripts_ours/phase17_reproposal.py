#!/usr/bin/env python3
"""§1.1 问 4 重提率:被回滚(段式)/被拒(逐步)的 op,之后各步有没有被重提(同 op+target 标题,或归一化 token Jaccard ≥0.6)。
op 来源:每步 ranked_edits.json 的 edits(提出的 op);被拒/被回滚的 op 来自 trajectory_digest.json 的 rejected_edits。"""
import json, glob, os, re, sys, collections
ST = "/remote-home/ziyesong/SkillTriage"
def toks(s): return set(re.findall(r"[a-z0-9_]+", (s or "").lower()))
def title(e):
    """replace/delete:被改的那节标题;insert_after/append:新内容里的第一个 markdown 标题(没有则 None)。anchor 不算标题。"""
    if e.get("op") in ("replace", "delete"): return (e.get("target") or "").strip().lower().split("\n")[0] or None
    m = re.search(r"^\s*#{1,6}\s*(.+?)\s*$", e.get("content") or "", re.M); return m.group(1).strip().lower() if m else None
def key(e): return (e.get("op"), title(e))
def sim(a, b): A, B = toks(a.get("content")), toks(b.get("content")); return len(A & B) / len(A | B) if A | B else 0.0
def chain(run):
    steps = []
    for d in sorted(glob.glob(f"{run}/steps/step_*")):
        r = json.load(open(f"{d}/step_record.json")); re_ = f"{d}/ranked_edits.json"; dg = f"{d}/trajectory_digest.json"
        steps.append(dict(step=r["step"], action=r["action"], edits=(json.load(open(re_))["edits"] if os.path.exists(re_) else []), digest=(json.load(open(dg)) if os.path.exists(dg) else {})))
    return steps
out = {}
for name in sys.argv[1:]:
    run = f"{ST}/runs/x14/evolve_{name}"; steps = chain(run); rej = []   # (step, edit)
    for s in steps:
        for e in s["digest"].get("rejected_edits", []): rej.append((s["step"], s["digest"].get("rejected_by"), e))
    hits = []
    for st, by, e in rej:
        later = [(s2["step"], e2) for s2 in steps if s2["step"] > st for e2 in s2["edits"]]
        m = [(s2, ("same-title" if (title(e2) == title(e) and title(e)) else f"jaccard {sim(e, e2):.2f}")) for s2, e2 in later if (title(e2) == title(e) and title(e)) or sim(e, e2) >= 0.6]
        if m: hits.append(dict(rej_step=st, by=by, op=e.get("op"), title=(title(e) or "")[:60], first_re=m[0][0], gap=m[0][0] - st, how=m[0][1], n_later=len(m), strict=any(sim(e, e2) >= 0.6 for _, e2 in later)))
    n_edit_total = sum(len(s["edits"]) for s in steps)
    ns = sum(h["strict"] for h in hits)
    out[name] = dict(n_rejected=len(rej), n_reproposed=len(hits), n_reproposed_strict=ns, gaps=[h["gap"] for h in hits], hits=hits, n_edits_total=n_edit_total)
    print(f"{name:9s} 被拒/回滚 op {len(rej):2d},后来被重提 {len(hits):2d}(其中内容 Jaccard≥0.6 的 {ns})" + (f",间隔步数 {[h['gap'] for h in hits]}" if hits else "") + f";全链提出 op {n_edit_total}")
    for h in hits: print(f"    step{h['rej_step']}({h['by']}) [{h['op']}] {h['title']!r} → 重提于 step{h['first_re']}(+{h['gap']},{h['how']},后续 {h['n_later']} 次)")
json.dump(out, open(f"{ST}/runs/analysis/phase17_reproposal.json", "w"), indent=1, ensure_ascii=False)
