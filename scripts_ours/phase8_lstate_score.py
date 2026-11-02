#!/usr/bin/env python3
"""phase8 §2–§5:把盲取的行为断言变成数字,并跑四个对照(零新 rollout)。

Δ行为率(e) = rate_cand(e) − rate_parent(e),在既有 rerun 的轨迹上测,
分母含全部 trajectory(通过的与失败的都算)——这正是行为层比结果层信息多的地方。

**主会话新增的必做对照(directives 未写,理由见 phase8_results §1.2)**:
  行为率与 held-out 通过率**来自同一批 rollout**。若某个 state 的抽样偏运气,
  通过率与行为率会被同一份噪声同时推动(该特征与成败在题内相关),从而凭空
  造出 Δ行为率 与 Δ通过率 的相关。这正是本项目栽过三次的"共用样本"家族。
  → **split-half**:用 k1–k4 算行为率、k5–k8 算通过率,两侧样本不重叠;
     并同时报"同批"口径,两者之差即该伪影的幅度。

聚合规则(开跑前写死):主口径 = editor 自己排第一的那条有效断言;
次口径 = 全部有效断言按方向加权求和(direction up 记 +1、down 记 −1)。
不许事后挑哪条相关性高。
"""
from __future__ import annotations
import argparse, collections, glob, json, math, os, random, re

ST = "/remote-home/ziyesong/SkillTriage"
rng = random.Random(8080)
N_PERM = 10000
DIRTY = {'1563','191-40','24-23','269-44','280-17','302-1','34210','37229','38703','38823',
         '42216','42515','47842','50521','50952','52575','53449','567-21','57590','59794','7665','82-38'}
INFRA = ("task-timeout", "llm-call-failed", "Connection reset", "Broken pipe", "chat call failed")

BENCH = {
    "lm": dict(edits=[(r, n) for r in ("r1", "r2", "r3") for n in range(1, 13)], excl=set()),
    "ssb": dict(edits=[("ssb", n) for n in (1, 3, 4, 5, 6)] + [("ssb2", n) for n in range(1, 12)],
                excl=DIRTY),
}


def parent_tag(bench, run, n):
    """该 edit 的 parent 对应的 rerun tag"""
    if bench == "ssb": return "ssb_init"
    cur = "init"
    for f in sorted(glob.glob(f"{ST}/runs/evolve_{run}/steps/step_*/step_record.json")):
        rec = json.load(open(f))
        if rec["step"] == n: return cur
        if rec["action"].startswith("accept"):
            cur = (f"cand_{rec['step']:04d}" if run == "r1" else f"{run}_{rec['step']:04d}")
    return cur


def cand_tag(bench, run, n):
    return f"cand_{n:04d}" if run == "r1" else f"{run}_{n:04d}"


_ART_CACHE = {}
def artefacts(tag, bench, kdirs=None):
    key = (tag, bench, None if kdirs is None else tuple(sorted(kdirs)))
    if key in _ART_CACHE: return _ART_CACHE[key]
    _ART_CACHE[key] = _artefacts_impl(tag, bench, kdirs)
    return _ART_CACHE[key]


def _artefacts_impl(tag, bench, kdirs=None):
    """→ {task: [artefact_text, ...]} ;SSB 用 code.py,LiveMath 用 response+predicted_text"""
    out = collections.defaultdict(list)
    ks = sorted(glob.glob(f"{ST}/runs/rerun/{tag}/k*/results.jsonl"),
                key=lambda p: int(re.search(r"/k(\d+)/", p).group(1)))
    if kdirs is not None:
        ks = [p for p in ks if int(re.search(r"/k(\d+)/", p).group(1)) in kdirs]
    for f in ks:
        kd = os.path.dirname(f)
        for l in open(f):
            r = json.loads(l); t = str(r["id"])
            if any(m in str(r.get("fail_reason", "")) for m in INFRA): continue
            if bench == "ssb":
                cp = f"{kd}/predictions/{t}/code.py"
                out[t].append(open(cp, errors="ignore").read() if os.path.exists(cp) else "")
            else:
                out[t].append(str(r.get("response", "")) + "\n" + str(r.get("predicted_text", "")))
    return out


def pass_counts(tag, kdirs=None):
    c = collections.defaultdict(lambda: [0, 0])
    ks = sorted(glob.glob(f"{ST}/runs/rerun/{tag}/k*/results.jsonl"),
                key=lambda p: int(re.search(r"/k(\d+)/", p).group(1)))
    if kdirs is not None:
        ks = [p for p in ks if int(re.search(r"/k(\d+)/", p).group(1)) in kdirs]
    for f in ks:
        for l in open(f):
            r = json.loads(l); t = str(r["id"])
            if any(m in str(r.get("fail_reason", "")) for m in INFRA): continue
            c[t][1] += 1; c[t][0] += (str(r.get("hard")) in ("1", "1.0"))
    return {t: (a, b) for t, (a, b) in c.items() if b}


_FLAT_CACHE = {}
def _flat(arts, excl, tagkey):
    """把 {task:[text]} 压成一个 list[str],按 excl 过滤,缓存复用"""
    if tagkey in _FLAT_CACHE: return _FLAT_CACHE[tagkey]
    out = [x for t, texts in arts.items() if t not in excl for x in texts]
    _FLAT_CACHE[tagkey] = out
    return out


def behav_rate(arts, pat, excl, tagkey=None):
    """匹配率 = 命中的 trajectory 数 / 全部 trajectory 数(含失败的)"""
    texts = _flat(arts, excl, tagkey) if tagkey else [x for t, v in arts.items() if t not in excl for x in v]
    if not texts: return None
    hit = sum(1 for x in texts if pat.search(x))
    return hit / len(texts)


def spearman(x, y):
    def rk(v):
        s = sorted(range(len(v)), key=lambda i: v[i]); r = [0.0] * len(v); i = 0
        while i < len(s):
            j = i
            while j < len(s) and v[s[j]] == v[s[i]]: j += 1
            for k in range(i, j): r[s[k]] = (i + j + 1) / 2
            i = j
        return r
    rx, ry = rk(x), rk(y); n = len(x); mx, my = sum(rx) / n, sum(ry) / n
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = math.sqrt(sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry))
    return num / den if den else 0.0


def perm_p(x, y, obs):
    yy = list(y); hits = 0
    for _ in range(N_PERM):
        rng.shuffle(yy)
        if abs(spearman(x, yy)) >= abs(obs): hits += 1
    return (hits + 1) / (N_PERM + 1)


def within_parent(bench, edits, xs, ys):
    """parent 组内去均值(§三 对照 4)"""
    if bench == "ssb": return None
    import hashlib
    def bh(run, n):
        s = f"{n:04d}"
        p = f"{ST}/runs/labels/edit_{s}.json" if run == "r1" else f"{ST}/runs/labels/{run}_edit_{s}.json"
        ts = json.load(open(p))["tasks"]
        return hashlib.md5("|".join(f"{t['id']}:{t['pass_before']}" for t in sorted(ts, key=lambda z: str(z["id"]))).encode()).hexdigest()[:8]
    g = collections.defaultdict(list)
    for i, e in enumerate(edits): g[bh(*e)].append(i)
    ax, ay = [], []
    for _, idx in g.items():
        if len(idx) < 2: continue
        mx = sum(xs[i] for i in idx) / len(idx); my = sum(ys[i] for i in idx) / len(idx)
        for i in idx: ax.append(xs[i] - mx); ay.append(ys[i] - my)
    if len(ax) < 4: return None
    o = spearman(ax, ay)
    return dict(n_used=len(ax), rho=round(o, 3), p_perm=round(perm_p(ax, ay, o), 4))


def load_assertions(bench, suffix):
    """→ {(run,n): [ (regex, dirsign, rank) ]} ,主口径只取 rank0"""
    out = {}
    for f in glob.glob(f"{ST}/runs/manifests/lstate{suffix}/{bench}_*.json"):
        d = json.load(open(f)); key = (d["run"], d["step"])
        lst = []
        for s in d["samples"]:
            for i, x in enumerate(s["assertions"]):
                if x["valid"]:
                    lst.append((x["regex"], 1 if x["direction"] == "up" else -1, i))
        out[key] = lst
    return out


def run_bench(bench, suffix, out):
    C = BENCH[bench]; E = C["edits"]; excl = C["excl"]
    asser = load_assertions(bench, suffix)
    fr = json.load(open(f"{ST}/runs/analysis/phase3/false_rejection_{'livemath' if bench=='lm' else 'ssb'}.json"))["rows"]
    truth = {r["edit"]: r["mean_delta_pp"] for r in fr}
    rows = []
    for run, n in E:
        key = (run, n)
        A = asser.get(key, [])
        if not A: rows.append(dict(edit=f"{run}#{n}", skip="无有效断言")); continue
        pt, ct = parent_tag(bench, run, n), cand_tag(bench, run, n)
        rec = dict(edit=f"{run}#{n}", parent=pt, cand=ct, n_assertions=len(A),
                   heldout=truth.get(f"{run}#{n}"))
        for scheme, kb, kp in (("same_batch", None, None), ("split_half", {1,2,3,4}, {5,6,7,8})):
            # split_half:通过率只用另一半 k 目录,与行为侧样本不重叠(这是该对照的全部意义)
            if kp is not None:
                pcp, pcc = pass_counts(pt, kp), pass_counts(ct, kp)
                common = [t for t in pcp if t in pcc and t not in excl]
                rec["split_half_heldout"] = (round(sum(pcc[t][0]/pcc[t][1] - pcp[t][0]/pcp[t][1]
                                                       for t in common)/len(common)*100, 3)
                                             if common else None)
            ap_, ac_ = artefacts(pt, bench, kb), artefacts(ct, bench, kb)
            # 主口径:rank0 的断言(按采样多数取第一条)
            top = [a for a in A if a[2] == 0] or A
            pat, sign = re.compile(top[0][0], re.I), top[0][1]
            rp, rc = behav_rate(ap_, pat, excl, (pt,scheme)), behav_rate(ac_, pat, excl, (ct,scheme))
            primary = None if (rp is None or rc is None) else sign * (rc - rp)
            # 次口径:全部有效断言的方向加权和
            tot = 0.0; cnt = 0
            for rx, sg, _ in A:
                try: p2 = re.compile(rx, re.I)
                except Exception: continue
                a1, a2 = behav_rate(ap_, p2, excl, (pt,scheme)), behav_rate(ac_, p2, excl, (ct,scheme))
                if a1 is None or a2 is None: continue
                tot += sg * (a2 - a1); cnt += 1
            rec[f"{scheme}_primary"] = None if primary is None else round(primary, 5)
            rec[f"{scheme}_weighted"] = round(tot / cnt, 5) if cnt else None
        rows.append(rec)
    valid = [r for r in rows if r.get("same_batch_primary") is not None and r.get("heldout") is not None]
    res = dict(n_edits=len(E), n_valid=len(valid),
               n_no_assertion=sum(1 for r in rows if "skip" in r), rows=rows)
    for scheme in ("same_batch", "split_half"):
        for agg in ("primary", "weighted"):
            ykey = "split_half_heldout" if scheme == "split_half" else "heldout"
            ok = [r for r in valid if r.get(f"{scheme}_{agg}") is not None and r.get(ykey) is not None]
            xs = [r[f"{scheme}_{agg}"] for r in ok]
            ys = [r[ykey] for r in ok]
            if len(xs) < 5: continue
            o = spearman(xs, ys)
            res[f"{scheme}_{agg}"] = dict(n=len(xs), rho=round(o, 3), p_perm=round(perm_p(xs, ys, o), 4))
            wp = within_parent(bench, [(r["edit"].split("#")[0], int(r["edit"].split("#")[1])) for r in ok], xs, ys) \
                if bench == "lm" else None
            if wp: res[f"{scheme}_{agg}_within_parent"] = wp
    # 对照 1:gate 分数判据
    gx, gy = [], []
    for r in valid:
        run, n = r["edit"].split("#"); n = int(n)
        rec = json.load(open(f"{ST}/runs/evolve_{run}/steps/step_{n:04d}/step_record.json"))
        cg = rec.get("candidate_gate_score")
        if cg is None: continue
        gx.append(cg - rec["best_score"]); gy.append(r["heldout"])
    if len(gx) >= 5:
        o = spearman(gx, gy)
        res["control_gate_score"] = dict(n=len(gx), rho=round(o, 3), p_perm=round(perm_p(gx, gy, o), 4))
    out[bench] = res
    print(f"\n=== {bench}{suffix or '(9B)'} ===")
    print(f"  有效 edit {len(valid)}/{len(E)};无有效断言 {res['n_no_assertion']}")
    for k in ("same_batch_primary", "split_half_primary", "same_batch_weighted", "split_half_weighted"):
        if k in res: print(f"  {k:24s} ρ={res[k]['rho']:+.3f} p={res[k]['p_perm']:.4f} (n={res[k]['n']})")
    for k in list(res):
        if k.endswith("_within_parent"): print(f"  {k:24s} ρ={res[k]['rho']:+.3f} p={res[k]['p_perm']:.4f} (n={res[k]['n_used']})")
    if "control_gate_score" in res:
        c = res["control_gate_score"]; print(f"  [对照1] gate 分数判据  ρ={c['rho']:+.3f} p={c['p_perm']:.4f}")


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--suffix", default=""); a = ap.parse_args()
    os.makedirs(f"{ST}/runs/analysis/phase8", exist_ok=True)
    out = {"power_thresholds": {"ssb_n16": 0.497, "lm_n36": 0.328, "lm_within_parent_n24": 0.407},
           "aggregation_rule": "主=editor 自排第一的有效断言;次=全部有效断言方向加权和(开跑前写死)"}
    for bench in ("ssb", "lm"):
        run_bench(bench, a.suffix, out)
    json.dump(out, open(f"{ST}/runs/analysis/phase8/lstate_score{a.suffix}.json", "w"),
              ensure_ascii=False, indent=1)
    print(f"\nsaved runs/analysis/phase8/lstate_score{a.suffix}.json")


if __name__ == "__main__":
    main()
