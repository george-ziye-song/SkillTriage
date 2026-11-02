#!/usr/bin/env python3
"""phase9 §一 + §二:决策层 vs 过程层的分层度量(零 rollout)。

**§1.1 的纪律:本轮不定义任何人工特征。** 只用两个层各自的分布距离,开跑前定死:

| 场地 | 决策层(做了什么) | 过程层(说了什么) |
|---|---|---|
| LiveMath | predicted_label 的分布 → **TV 距离** | 推理正文的 token 分布 → **JS 距离** |
| SSB / 阳性对照 | code.py 的 **AST 调用签名多重集** → **Jaccard 距离** | 注释 + 字符串字面量 + 变量名(不影响执行的文本)→ **JS 距离** |

**§1.2 噪声底(不做这步整项作废)**:同一份 skill 自己跟自己比(k=8 拆 4v4),
用**完全相同**的距离算一遍,报"观测/噪声底"的比值,不报裸数字。

**§二**:用决策层距离逐题重做阳性对照的单题指认(置换 N≥10000 + BH-FDR(族=44)
+ 同口径 4v4 null 的假阳数)。
"""
from __future__ import annotations
import ast, collections, glob, json, math, os, random, re, sys

ST = "/remote-home/ziyesong/SkillTriage"
rng = random.Random(909)
INFRA = ("task-timeout", "llm-call-failed", "Connection reset", "Broken pipe", "chat call failed")
DIRTY22 = {'1563','191-40','24-23','269-44','280-17','302-1','34210','37229','38703','38823',
           '42216','42515','47842','50521','50952','52575','53449','567-21','57590','59794','7665','82-38'}
# 2026-09-24 审计追加 13 题:Phase 2 恢复之后再次被 executor 改写/删除的 _init.xlsx
# (367-23 自 09-18 12:02 起;其余 09-22~09-24)。取证:runs/analysis/ssb_corruption_20260924/
DIRTY_EXT = {'367-23','48975','379-36','56599','535-20','57262','440-24','438-18','15671','147-48',
             '18645','18935','45944'}
# 默认用 35 题口径;SKILLTRIAGE_DIRTY22=1 可切回旧口径复现旧数字
DIRTY = DIRTY22 if os.environ.get("SKILLTRIAGE_DIRTY22") else (DIRTY22 | DIRTY_EXT)


# ---------------- 层抽取(开跑前定死) ----------------
def ssb_decision(code: str):
    """AST 调用签名多重集:函数名 + 关键字参数名 + 字面量类型"""
    sig = []
    try:
        tree = ast.parse(code)
    except Exception:
        return None                      # 语法错的代码:决策层不可解析,记 None
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            f = node.func
            name = (f.attr if isinstance(f, ast.Attribute) else
                    (f.id if isinstance(f, ast.Name) else "?"))
            kw = ",".join(sorted(k.arg or "*" for k in node.keywords))
            kinds = ",".join(sorted({type(a).__name__ for a in node.args}))
            sig.append(f"{name}({kinds}|{kw})")
        elif isinstance(node, ast.Assign):
            sig.append(f"assign:{type(node.value).__name__}")
        elif isinstance(node, (ast.For, ast.While, ast.If)):
            sig.append(f"ctrl:{type(node).__name__}")
    return collections.Counter(sig)


def ssb_process(code: str):
    """不影响执行的文本:注释 + 字符串字面量 + 变量名"""
    toks = []
    toks += re.findall(r"#([^\n]*)", code)
    toks += re.findall(r"['\"]([^'\"]{2,})['\"]", code)
    try:
        for node in ast.walk(ast.parse(code)):
            if isinstance(node, ast.Name): toks.append(node.id)
    except Exception:
        toks += re.findall(r"\b[a-z_][a-z0-9_]{2,}\b", code, re.I)
    words = []
    for t in toks: words += re.findall(r"[A-Za-z_]{2,}", str(t).lower())
    return collections.Counter(words)


def lm_decision(rec):
    return str(rec.get("predicted_label", "")).strip().upper() or "?"


def lm_process(rec):
    return collections.Counter(re.findall(r"[a-z]{3,}", str(rec.get("response", "")).lower()))


# ---------------- 距离(开跑前定死) ----------------
def tv(a: collections.Counter, b: collections.Counter):
    na, nb = sum(a.values()), sum(b.values())
    if not na or not nb: return None
    ks = set(a) | set(b)
    return 0.5 * sum(abs(a[k] / na - b[k] / nb) for k in ks)


def jaccard_multiset(a, b):
    if a is None or b is None: return None
    ks = set(a) | set(b)
    if not ks: return None
    inter = sum(min(a[k], b[k]) for k in ks); union = sum(max(a[k], b[k]) for k in ks)
    return 1 - inter / union if union else None


def js(a: collections.Counter, b: collections.Counter):
    na, nb = sum(a.values()), sum(b.values())
    if not na or not nb: return None
    ks = set(a) | set(b)
    s = 0.0
    for k in ks:
        p, q = a[k] / na, b[k] / nb; m = 0.5 * (p + q)
        if p > 0: s += 0.5 * p * math.log2(p / m)
        if q > 0: s += 0.5 * q * math.log2(q / m)
    return math.sqrt(max(0.0, s))


# ---------------- 读轨迹 ----------------
_CACHE = {}
def load(tag, bench, kdirs=None):
    key = (tag, bench, None if kdirs is None else tuple(sorted(kdirs)))
    if key in _CACHE: return _CACHE[key]
    out = collections.defaultdict(list)
    for f in sorted(glob.glob(f"{ST}/runs/rerun/{tag}/k*/results.jsonl"),
                    key=lambda p: int(re.search(r"/k(\d+)/", p).group(1))):
        k = int(re.search(r"/k(\d+)/", f).group(1))
        if kdirs is not None and k not in kdirs: continue
        kd = os.path.dirname(f)
        for l in open(f):
            r = json.loads(l); t = str(r["id"])
            if any(m in str(r.get("fail_reason", "")) for m in INFRA): continue
            if bench == "ssb":
                cp = f"{kd}/predictions/{t}/code.py"
                code = open(cp, errors="ignore").read() if os.path.exists(cp) else ""
                out[t].append(code)
            else:
                out[t].append(r)
    _CACHE[key] = out
    return out


def task_dists(A, B, bench):
    """逐题 → (D_decision, D_process)"""
    res = {}
    for t in set(A) & set(B):
        if bench == "ssb":
            da = collections.Counter(); db = collections.Counter()
            pa = collections.Counter(); pb = collections.Counter()
            oka = okb = 0
            for c in A[t]:
                d = ssb_decision(c)
                if d is not None: da.update(d); oka += 1
                pa.update(ssb_process(c))
            for c in B[t]:
                d = ssb_decision(c)
                if d is not None: db.update(d); okb += 1
                pb.update(ssb_process(c))
            dd = jaccard_multiset(da, db) if (oka and okb) else None
            dp = js(pa, pb)
        else:
            da = collections.Counter(lm_decision(r) for r in A[t])
            db = collections.Counter(lm_decision(r) for r in B[t])
            dd = tv(da, db)
            pa = collections.Counter(); pb = collections.Counter()
            for r in A[t]: pa.update(lm_process(r))
            for r in B[t]: pb.update(lm_process(r))
            dp = js(pa, pb)
        if dd is not None and dp is not None: res[t] = (dd, dp)
    return res


def noise_floor(tag, bench, excl, n_rep=12):
    """§1.2:同一份 skill 4v4 自比,给出每层噪声底(逐题中位数的均值)"""
    dds, dps = [], []
    for _ in range(n_rep):
        ks = list(range(1, 9)); rng.shuffle(ks)
        A = load(tag, bench, set(ks[:4])); B = load(tag, bench, set(ks[4:]))
        d = task_dists({t: v for t, v in A.items() if t not in excl},
                       {t: v for t, v in B.items() if t not in excl}, bench)
        if not d: continue
        dds.append(sum(x for x, _ in d.values()) / len(d))
        dps.append(sum(y for _, y in d.values()) / len(d))
    return (sum(dds) / len(dds) if dds else None,
            sum(dps) / len(dps) if dps else None)


# ---------------- §一 主流程 ----------------
def ptag(bench, run, n):
    if bench == "ssb": return "ssb_init"
    cur = "init"
    for f in sorted(glob.glob(f"{ST}/runs/evolve_{run}/steps/step_*/step_record.json")):
        rec = json.load(open(f))
        if rec["step"] == n: return cur
        if rec["action"].startswith("accept"):
            cur = f"cand_{rec['step']:04d}" if run == "r1" else f"{run}_{rec['step']:04d}"
    return cur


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


def perm_p(x, y, obs, N=10000):
    yy = list(y); h = 0
    for _ in range(N):
        rng.shuffle(yy)
        if abs(spearman(x, yy)) >= abs(obs): h += 1
    return (h + 1) / (N + 1)


def bhash(run, n):
    import hashlib
    s = f"{n:04d}"
    p = f"{ST}/runs/labels/edit_{s}.json" if run == "r1" else f"{ST}/runs/labels/{run}_edit_{s}.json"
    ts = json.load(open(p))["tasks"]
    return hashlib.md5("|".join(f"{t['id']}:{t['pass_before']}" for t in
                                sorted(ts, key=lambda z: str(z["id"]))).encode()).hexdigest()[:8]


def within(groups, xs, ys):
    g = collections.defaultdict(list)
    for i, k in enumerate(groups): g[k].append(i)
    ax, ay = [], []
    for _, idx in g.items():
        if len(idx) < 2: continue
        mx = sum(xs[i] for i in idx) / len(idx); my = sum(ys[i] for i in idx) / len(idx)
        for i in idx: ax.append(xs[i] - mx); ay.append(ys[i] - my)
    if len(ax) < 4: return None
    o = spearman(ax, ay); h = 0
    for _ in range(10000):
        bx, by = [], []
        for _, idx in g.items():
            if len(idx) < 2: continue
            yv = [ys[i] for i in idx]; rng.shuffle(yv)
            mx = sum(xs[i] for i in idx) / len(idx); my = sum(yv) / len(yv)
            for i, q in zip(idx, yv): bx.append(xs[i] - mx); by.append(q - my)
        if abs(spearman(bx, by)) >= abs(o): h += 1
    return dict(n=len(ax), rho=round(o, 3), p=round((h + 1) / 10001, 4))


def partial(x, y, z):
    """控制 z 后 x 与 y 的偏相关(在秩上做)"""
    rxy, rxz, ryz = spearman(x, y), spearman(x, z), spearman(y, z)
    d = math.sqrt(max(1e-12, (1 - rxz ** 2) * (1 - ryz ** 2)))
    return (rxy - rxz * ryz) / d


def run_section1(out):
    SPEC = {
        "livemath": dict(bench="lm", edits=[(r, n) for r in ("r1", "r2", "r3") for n in range(1, 13)],
                         excl=set(), init="init"),
        "ssb": dict(bench="ssb", edits=[("ssb", n) for n in (1, 3, 4, 5, 6)] +
                    [("ssb2", n) for n in range(1, 12)], excl=DIRTY, init="ssb_init"),
    }
    for name, S in SPEC.items():
        bench = S["bench"]
        nf_d, nf_p = noise_floor(S["init"], bench, S["excl"])
        print(f"\n=== {name} 噪声底(同 skill 4v4,12 次重复):决策层 {nf_d:.4f} / 过程层 {nf_p:.4f}", flush=True)
        rows = []
        fr = {r["edit"]: r["mean_delta_pp"] for r in json.load(
            open(f"{ST}/runs/analysis/phase3/false_rejection_{name}.json"))["rows"]}
        for run, n in S["edits"]:
            pt = ptag(bench, run, n)
            ct = f"cand_{n:04d}" if run == "r1" else f"{run}_{n:04d}"
            # 口径修正(主会话发现):噪声底用 4v4,观测若用 8v8 则不同口径
            # (实测 4v4 的距离比 8v8 大 1.15-1.24 倍)→ 观测也用 4v4,重复 8 次取均值
            vd, vp, nt = [], [], 0
            for _rep in range(8):
                ka = set(rng.sample(range(1, 9), 4)); kb = set(rng.sample(range(1, 9), 4))
                A = {t: v for t, v in load(pt, bench, ka).items() if t not in S["excl"]}
                B = {t: v for t, v in load(ct, bench, kb).items() if t not in S["excl"]}
                dd_ = task_dists(A, B, bench)
                if not dd_: continue
                vd.append(sum(x for x, _ in dd_.values()) / len(dd_))
                vp.append(sum(y for _, y in dd_.values()) / len(dd_)); nt = len(dd_)
            if not vd: continue
            d = {"_": (0, 0)} ; Dd = sum(vd) / len(vd); Dp = sum(vp) / len(vp)
            d = {i: (0, 0) for i in range(nt)}
            rows.append(dict(edit=f"{run}#{n}", n_tasks=len(d),
                             D_decision=round(Dd, 5), D_process=round(Dp, 5),
                             ratio_decision=round(Dd / nf_d, 3), ratio_process=round(Dp / nf_p, 3),
                             attenuation=round((Dd / nf_d) / (Dp / nf_p), 3) if Dp else None,
                             heldout=fr.get(f"{run}#{n}"), group=bhash(run, n) if bench == "lm" else "one"))
            print(f"  {run}#{n}: 决策 {Dd/nf_d:.2f}× 过程 {Dp/nf_p:.2f}× 衰减比 {rows[-1]['attenuation']}", flush=True)
        ok = [r for r in rows if r["heldout"] is not None]
        xs_d = [r["ratio_decision"] for r in ok]; xs_p = [r["ratio_process"] for r in ok]
        ys = [r["heldout"] for r in ok]
        res = dict(noise_floor=dict(decision=round(nf_d, 5), process=round(nf_p, 5)), rows=rows,
                   n=len(ok),
                   median_ratio_decision=round(sorted(xs_d)[len(xs_d)//2], 3),
                   median_ratio_process=round(sorted(xs_p)[len(xs_p)//2], 3),
                   median_attenuation=round(sorted(r["attenuation"] for r in ok)[len(ok)//2], 3))
        for lab, xs in (("decision", xs_d), ("process", xs_p)):
            o = spearman(xs, ys)
            res[f"rho_{lab}"] = dict(rho=round(o, 3), p=round(perm_p(xs, ys, o), 4))
            if bench == "lm":
                w = within([r["group"] for r in ok], xs, ys)
                if w: res[f"rho_{lab}_within_parent"] = w
        res["partial_decision_given_process"] = round(partial(xs_d, ys, xs_p), 3)
        res["partial_process_given_decision"] = round(partial(xs_p, ys, xs_d), 3)
        out[name] = res
        print(f"  → 中位:决策 {res['median_ratio_decision']}× / 过程 {res['median_ratio_process']}× "
              f"衰减比 {res['median_attenuation']}")
        print(f"  → ρ 决策 {res['rho_decision']} | 过程 {res['rho_process']}")
        for k in ("rho_decision_within_parent", "rho_process_within_parent"):
            if k in res: print(f"  → {k}: {res[k]}")
        print(f"  → 偏相关:决策|控过程 {res['partial_decision_given_process']} ; "
              f"过程|控决策 {res['partial_process_given_decision']}")


if __name__ == "__main__":
    os.makedirs(f"{ST}/runs/analysis/phase9", exist_ok=True)
    out = {"metrics_frozen": {
        "lm_decision": "predicted_label 分布的 TV 距离",
        "lm_process": "推理正文 token 分布的 JS 距离",
        "ssb_decision": "code.py 的 AST 调用签名多重集的 Jaccard 距离",
        "ssb_process": "注释+字符串字面量+变量名 的 token JS 距离",
        "noise_floor": "同 skill k=8 拆 4v4,同一距离,12 次重复取均值"}}
    run_section1(out)
    json.dump(out, open(f"{ST}/runs/analysis/phase9/layers.json", "w"), ensure_ascii=False, indent=1)
    print("\nsaved runs/analysis/phase9/layers.json")
