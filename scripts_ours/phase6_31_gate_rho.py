#!/usr/bin/env python3
"""phase6 §3.1:gate 判据相关性 ρ=0.67 里有多少来自 parent 侧的共享项(零算力)。

问题(方法论侧提出):
    x = sel(cand) − sel(parent)      y = heldout(cand) − heldout(parent)
两端都含 parent。若不同 parent 的真实质量有差异,即使候选与 parent 完全一样,
x 与 y 也会同向变化 → 这不是"gate 检测出候选质量",是"parent 质量在变"。
而 SSB 只有 1 个 parent(无此诱导)、LiveMath 有 12 个(有)——正好与 ρ 的高低同向。

三件事:
 1. parent 组内 Spearman(组内去均值/组内秩后合并),与朴素 0.67 对比
 2. 置换 null 改为**只在 parent 组内置换候选**
 3. parent 之间的质量离散度:各 parent 的 sel 分数与 held-out 分数的方差,及两者相关
parent 分组用**逐字节口径**(pass_before 向量 md5),与 phase5 §2.x 一致(LiveMath 12 组)。
"""
from __future__ import annotations
import glob, hashlib, json, math, os, random

ST = "/remote-home/ziyesong/SkillTriage"
rng = random.Random(606)
N_PERM = 10000


def before_vec_hash(run, n):
    s = f"{n:04d}"
    p = f"{ST}/runs/labels/edit_{s}.json" if run == "r1" else f"{ST}/runs/labels/{run}_edit_{s}.json"
    ts = json.load(open(p))["tasks"]
    key = "|".join(f"{t['id']}:{t['pass_before']}" for t in sorted(ts, key=lambda x: str(x["id"])))
    return hashlib.md5(key.encode()).hexdigest()[:10]


def spearman(x, y):
    def rk(v):
        s = sorted(range(len(v)), key=lambda i: v[i]); r = [0.0] * len(v); i = 0
        while i < len(s):
            j = i
            while j < len(s) and v[s[j]] == v[s[i]]: j += 1
            for k in range(i, j): r[s[k]] = (i + j + 1) / 2
            i = j
        return r
    rx, ry = rk(x), rk(y); n = len(x)
    mx, my = sum(rx) / n, sum(ry) / n
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = math.sqrt(sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry))
    return num / den if den else 0.0


def pearson(x, y):
    n = len(x); mx, my = sum(x) / n, sum(y) / n
    num = sum((a - mx) * (b - my) for a, b in zip(x, y))
    den = math.sqrt(sum((a - mx) ** 2 for a in x) * sum((b - my) ** 2 for b in y))
    return num / den if den else 0.0


def load(bench):
    fr = json.load(open(f"{ST}/runs/analysis/phase3/false_rejection_{bench}.json"))["rows"]
    rows = []
    for r in fr:
        run, n = r["edit"].split("#"); n = int(n)
        rec = json.load(open(f"{ST}/runs/evolve_{run}/steps/step_{n:04d}/step_record.json"))
        cg = rec.get("candidate_gate_score")
        if cg is None: continue
        rows.append(dict(edit=r["edit"], run=run, step=n,
                         x=cg - rec["best_score"], y=r["mean_delta_pp"],
                         sel_cand=cg, sel_parent=rec["best_score"],
                         block=(before_vec_hash(run, n) if bench == "livemath" else "single")))
    return rows


def within_block(rows, key_x="x", key_y="y"):
    """组内去均值(块大小 ≥2 才有贡献)"""
    blocks = {}
    for r in rows: blocks.setdefault(r["block"], []).append(r)
    xs, ys, used = [], [], 0
    for b, rs in blocks.items():
        if len(rs) < 2: continue
        used += len(rs)
        mx = sum(r[key_x] for r in rs) / len(rs); my = sum(r[key_y] for r in rs) / len(rs)
        for r in rs:
            xs.append(r[key_x] - mx); ys.append(r[key_y] - my)
    return xs, ys, used, {b: len(rs) for b, rs in blocks.items()}


def perm_p_within(rows, obs, key_x="x", key_y="y"):
    """只在 parent 组内置换候选(块内打乱 y)"""
    blocks = {}
    for r in rows: blocks.setdefault(r["block"], []).append(r)
    usable = {b: rs for b, rs in blocks.items() if len(rs) >= 2}
    hits = 0
    for _ in range(N_PERM):
        xs, ys = [], []
        for b, rs in usable.items():
            yv = [r[key_y] for r in rs]; rng.shuffle(yv)
            mx = sum(r[key_x] for r in rs) / len(rs); my = sum(yv) / len(yv)
            for r, y2 in zip(rs, yv):
                xs.append(r[key_x] - mx); ys.append(y2 - my)
        if abs(spearman(xs, ys)) >= abs(obs): hits += 1
    return (hits + 1) / (N_PERM + 1)


def main():
    os.makedirs(f"{ST}/runs/analysis/phase6", exist_ok=True)
    out = {}
    for bench in ("livemath", "ssb"):
        rows = load(bench)
        naive_s = spearman([r["x"] for r in rows], [r["y"] for r in rows])
        # 朴素置换(全局打乱)
        yv = [r["y"] for r in rows]; hits = 0
        for _ in range(N_PERM):
            rng.shuffle(yv)
            if abs(spearman([r["x"] for r in rows], yv)) >= abs(naive_s): hits += 1
        naive_p = (hits + 1) / (N_PERM + 1)
        xs, ys, used, sizes = within_block(rows)
        res = dict(n=len(rows), naive_spearman=round(naive_s, 3), naive_p=round(naive_p, 4),
                   block_sizes=sizes, n_blocks=len(sizes),
                   n_used_in_within=used)
        if len(xs) >= 4:
            w = spearman(xs, ys)
            res["within_block_spearman"] = round(w, 3)
            res["within_block_pearson"] = round(pearson(xs, ys), 3)
            res["within_block_p_perm"] = round(perm_p_within(rows, w), 4)
            res["drop_vs_naive"] = round(naive_s - w, 3)
        else:
            res["within_block_spearman"] = None
            res["note"] = "可用块(size>=2)样本不足"
        # parent 质量离散度
        blocks = {}
        for r in rows: blocks.setdefault(r["block"], []).append(r)
        psel = [rs[0]["sel_parent"] for rs in blocks.values()]
        # parent 的 held-out 质量:用该块所有候选 y 的均值的相反数做代理不合适,
        # 改用块内 before 均值(逐题 pass_before 的均值)作为 parent 的 held-out 分数
        pheld = []
        for b, rs in blocks.items():
            run, n = rs[0]["run"], rs[0]["step"]
            s = f"{n:04d}"
            p = f"{ST}/runs/labels/edit_{s}.json" if run == "r1" else f"{ST}/runs/labels/{run}_edit_{s}.json"
            ts = json.load(open(p))["tasks"]
            pheld.append(sum(int(t["pass_before"].split("/")[0]) for t in ts) / (8 * len(ts)))
        def var(v): m = sum(v) / len(v); return sum((a - m) ** 2 for a in v) / len(v)
        res["parent_dispersion"] = dict(
            n_parents=len(psel),
            sel_parent_values=[round(v, 4) for v in psel],
            sel_parent_var=round(var(psel), 5),
            heldout_parent_values=[round(v, 4) for v in pheld],
            heldout_parent_var=round(var(pheld), 5),
            corr_sel_vs_heldout=round(pearson(psel, pheld), 3) if len(psel) > 2 else None)
        out[bench] = res
        print(f"\n=== {bench} (n={len(rows)}, {len(sizes)} 个 parent 块) ===")
        print(f"  朴素 Spearman = {naive_s:+.3f} (p={naive_p:.4f})")
        if res["within_block_spearman"] is not None:
            print(f"  **组内 Spearman = {res['within_block_spearman']:+.3f}** "
                  f"(组内置换 p={res['within_block_p_perm']:.4f}, 用到 {used}/{len(rows)} 个 edit)")
            print(f"  下降 = {res['drop_vs_naive']:+.3f}")
        else:
            print(f"  组内:{res.get('note')}")
        pd = res["parent_dispersion"]
        print(f"  parent 离散度:sel 方差={pd['sel_parent_var']}, held-out 方差={pd['heldout_parent_var']}, "
              f"两者相关={pd['corr_sel_vs_heldout']}")
    json.dump(out, open(f"{ST}/runs/analysis/phase6/gate_rho_parent_confound.json", "w"),
              ensure_ascii=False, indent=1)
    print("\nsaved runs/analysis/phase6/gate_rho_parent_confound.json")


if __name__ == "__main__":
    main()
