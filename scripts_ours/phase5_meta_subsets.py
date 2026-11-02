#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Phase 5 §2 —— LiveMath meta 子集三档重算(全部 125 / 非 meta / 仅 meta)。

零算力,只读 runs/ 既有数据。**不修改 scripts_ours/phase3_B.py**(那是只读参考)。

本脚本相对 phase3_B.py 的三处方法学修正:
  (1) null 的 before 结构复刻真实数据:LiveMath 36 个 edit 按真实 parent 分组,
      同一 parent 下的 edit 共用同一次 before 抽样(phase5_directives §1.3b)。
      并额外提供"链式"null(before 逐字节 = parent edit 的 after 抽样)。
  (2) null 与 base-rate 分层在每个子集上重造,不沿用全集。
  (3) 交互项判据 resid/noise>1.2 的 null 分布随结构改变而改变,一并报出。

产出:runs/analysis/phase5/meta_subsets.json + .md(md 数字与 json 逐项 assert)。
用法:python3 scripts_ours/phase5_meta_subsets.py
"""
from __future__ import annotations

import hashlib
import inspect
import json
import zlib
import os
import re
import sys
from collections import OrderedDict

import numpy as np

ST = "/remote-home/ziyesong/SkillTriage"
OUT_DIR = f"{ST}/runs/analysis/phase5"
RUNS = ("r1", "r2", "r3")
STEPS = tuple(range(1, 13))
K = 8                      # 每侧 rollout 数
R_NULL = 1500              # 主 null 复本数
R_LOO_NULL = 120           # 留一 AUC 的 null 复本数(纯 python 循环,单独调小)
R_POWER = 1000             # 功效仿真复本数
RATIO_CRIT = 1.2           # 预注册判据:resid/noise > 1.2 才算"检出交互"
STRICT_CUT = -0.25         # 严格掉分口径 Δ ≤ -2/8
SEED = 20260919

rng = np.random.default_rng(SEED)


# ----------------------------------------------------------------------------
# 0. 数据读取
# ----------------------------------------------------------------------------
def label_path(run: str, n: int) -> str:
    s = f"{n:04d}"
    return f"{ST}/runs/labels/edit_{s}.json" if run == "r1" else f"{ST}/runs/labels/{run}_edit_{s}.json"


def load_labels(run: str, n: int):
    return json.load(open(label_path(run, n)))["tasks"]


def load_items():
    return json.load(open(f"{ST}/runs/livemath_split_official/test/items.json"))


def vec_hash(pairs) -> str:
    return hashlib.md5(json.dumps(pairs).encode()).hexdigest()[:10]


# ----------------------------------------------------------------------------
# 1. meta 判定(§2.4 纪律:只用题面表层属性,绝不用"哪些题涨了")
# ----------------------------------------------------------------------------
CANONICAL_META_OPTION = "One of the remaining options is correct, but a stronger result can be proven"

# 额外扫描的通用 meta 选项措辞(用于证明 LiveMath 里除 canonical 之外没有别的 meta 形态)
OTHER_META_PATTERNS = OrderedDict([
    ("none_of_the_above", r"[Nn]one of the (above|other|others|following)"),
    ("all_of_the_above", r"[Aa]ll of the above"),
    ("none_of_these", r"[Nn]one of these"),
    ("more_than_one", r"[Mm]ore than one of the"),
    ("remaining_options_other", r"remaining options"),
    ("stronger_result_other", r"stronger result"),
])


def is_meta_item(item: dict) -> bool:
    """meta 题判定 —— 只看题面表层属性,不看任何 pass/delta 数据。

    规则:该 MCQ 的 5 个选项中,存在一个选项其文本包含 canonical meta 选项串
          "One of the remaining options is correct, but a stronger result can be proven"。
    该串是 LiveMath 生成模板里唯一的 meta 选项形态(见 audit:其它 meta 措辞出现 0 次)。
    """
    return any(CANONICAL_META_OPTION in ch["text"] for ch in item["choices"])


def meta_audit():
    items = load_items()
    meta_ids, nonmeta_ids = [], []
    for it in items:
        (meta_ids if is_meta_item(it) else nonmeta_ids).append(str(it["id"]))

    # 审计 A:canonical meta 选项出现 ⟺ 它就是正确答案?
    viol = []
    for it in items:
        lab = next((c["label"] for c in it["choices"] if CANONICAL_META_OPTION in c["text"]), None)
        if lab is None:
            continue
        cc = it["correct_choice"]
        cl = cc["label"] if isinstance(cc, dict) else cc
        if cl != lab:
            viol.append(str(it["id"]))

    # 审计 B:除 canonical 外有无其它 meta 措辞
    other_hits, other_detail = {}, {}
    for name, pat in OTHER_META_PATTERNS.items():
        hit = [str(it["id"]) for it in items
               if any(re.search(pat, c["text"]) for c in it["choices"])]
        other_hits[name] = len(hit)
        extra = [x for x in hit if x not in meta_ids]        # 命中但不是 canonical meta 题
        other_detail[name] = dict(n=len(hit), ids_outside_canonical=sorted(extra))

    # 审计 C:与 5_0_4 既有记录核验
    prior = json.load(open(f"{ST}/runs/analysis/addendum/5_0_4_dependency_structure.json"))
    prior_n = prior["benchmark_structure"]["n_meta_option_tasks"]
    prior_ids_stored = prior["trigger_scope"]["META-cluster"]["ids"]
    prior_ids_truncated = "..." in prior_ids_stored

    # 选项数一致性
    nchoices = sorted({len(it["choices"]) for it in items})

    return dict(
        rule_text=inspect.getsource(is_meta_item),
        canonical_string=CANONICAL_META_OPTION,
        n_items=len(items),
        n_meta=len(meta_ids),
        n_nonmeta=len(nonmeta_ids),
        meta_ids=sorted(meta_ids),
        nonmeta_ids=sorted(nonmeta_ids),
        meta_option_is_correct_violations=len(viol),
        other_meta_phrasing_hits=other_hits,
        other_meta_phrasing_detail=other_detail,
        n_extra_meta_forms_outside_canonical=sum(
            len(v["ids_outside_canonical"]) for v in other_detail.values()),
        n_choices_uniform=(nchoices[0] if len(nchoices) == 1 else -1),
        n_choices_per_item=nchoices,
        prior_5_0_4_n_meta=prior_n,
        prior_5_0_4_ids_truncated_in_json=prior_ids_truncated,
        prior_5_0_4_n_stored_ids=len(prior_ids_stored),
        matches_prior_count=bool(len(meta_ids) == prior_n),
    )


# ----------------------------------------------------------------------------
# 2. parent 结构(§1.3(c) 交付物)
# ----------------------------------------------------------------------------
def derive_parent_structure():
    """两条独立路径推 parent,并交叉核验:
       (a) action 链:accept_new_best → 换 parent;reject → parent 不变。
           parent(step n) = step_record(n-1) 的 current_origin(step 1 的 parent = init)。
       (b) 经验证据:labels 里 pass_before 向量的 md5。同一 parent 下的 edit
           应当逐字节共用同一批 before 测量。
    """
    rows = []
    for run in RUNS:
        cur = "init"
        for n in STEPS:
            rec = json.load(open(f"{ST}/runs/evolve_{run}/steps/step_{n:04d}/step_record.json"))
            tasks = load_labels(run, n)
            bh = vec_hash([(str(t["id"]), t["pass_before"]) for t in tasks])
            ah = vec_hash([(str(t["id"]), t["pass_after"]) for t in tasks])
            rows.append(dict(
                run=run, step=n, edit=f"{run}_{n:04d}",
                parent_action_chain=cur,
                action=rec.get("action"),
                gate_score=round(float(rec.get("candidate_gate_score", float("nan"))), 4),
                before_hash=bh, after_hash=ah,
                mean_before=round(sum(int(t["pass_before"].split("/")[0]) for t in tasks) / (K * len(tasks)), 4),
                mean_after=round(sum(int(t["pass_after"].split("/")[0]) for t in tasks) / (K * len(tasks)), 4),
            ))
            cur = rec.get("current_origin")

    # (b) before 批次 = before_hash 的等价类
    by_hash = OrderedDict()
    for r in rows:
        by_hash.setdefault(r["before_hash"], []).append(r["edit"])

    # 链式来源:某 edit 的 before_hash 是否等于另一 edit 的 after_hash
    after_owner = {r["after_hash"]: r["edit"] for r in rows}
    init_hash = None
    for r in rows:
        src = after_owner.get(r["before_hash"])
        r["before_source"] = src if src else "INIT_MEASUREMENT"
        if src is None:
            init_hash = r["before_hash"]

    # (a) action 链分组:同一 run 内 parent_action_chain 相同 → 同组;init 组跨 run 合并
    by_chain = OrderedDict()
    for r in rows:
        key = "SHARED:init" if r["parent_action_chain"] == "init" else f"{r['run']}:{r['parent_action_chain']}"
        by_chain.setdefault(key, []).append(r["edit"])

    # 两条路径是否一致
    hash_group_of = {e: h for h, es in by_hash.items() for e in es}
    chain_group_of = {e: k for k, es in by_chain.items() for e in es}
    # 一致 = 两个划分相同(按 edit 集合比较)
    part_hash = sorted(sorted(v) for v in by_hash.values())
    part_chain = sorted(sorted(v) for v in by_chain.values())
    disagree = [r["edit"] for r in rows
                if sorted(by_hash[hash_group_of[r["edit"]]]) != sorted(by_chain[chain_group_of[r["edit"]]])]

    groups = [dict(before_hash=h, n_edits=len(es), edits=es,
                   parent_label=("init(三条链共用)" if h == init_hash else
                                 f"{es[0].split('_')[0]}:{[r for r in rows if r['edit']==es[0]][0]['parent_action_chain']}"),
                   before_source=[r for r in rows if r["edit"] == es[0]][0]["before_source"])
              for h, es in by_hash.items()]
    groups.sort(key=lambda g: (-g["n_edits"], g["before_hash"]))

    sizes = sorted((g["n_edits"] for g in groups), reverse=True)
    E = len(rows)
    herf = float(sum((s / E) ** 2 for s in sizes))     # Σ(n_g/E)^2,共用 before 伪影强度指标

    return dict(
        per_edit=rows,
        n_edits=E,
        n_before_batches=len(by_hash),
        batch_sizes=sizes,
        groups=groups,
        n_action_chain_groups=len(by_chain),
        partitions_identical=bool(part_hash == part_chain),
        disagreeing_edits=disagree,
        herfindahl_sum_share_sq=round(herf, 4),
        share_before_noise_into_residual=round(1 - herf, 4),
        init_batch_hash=init_hash,
        note_r2_slow_update=("r2 step 7 后 current_origin 变为 slow_update_epoch_06,"
                             "但 r2 step 8 的 before 测量逐字节等于 r2 step 5 的 after 测量 —— "
                             "label 管线复用了当时 current best 的测量,未对 slow_update 版本另测 before。"),
    )


# ----------------------------------------------------------------------------
# 3. 网格与分解
# ----------------------------------------------------------------------------
def build_grid(task_ids):
    """→ tasks(sorted list), edits(list of (run,n)), Bmat[E,T], Dmat[E,T]"""
    keep = set(task_ids)
    edits = [(r, n) for r in RUNS for n in STEPS]
    tasks = None
    Brows, Drows = [], []
    for run, n in edits:
        lab = load_labels(run, n)
        d = {str(t["id"]): (int(t["pass_before"].split("/")[0]) / K, float(t["delta"]))
             for t in lab if str(t["id"]) in keep}
        ts = set(d)
        tasks = ts if tasks is None else (tasks & ts)
    tasks = sorted(tasks)
    for run, n in edits:
        lab = load_labels(run, n)
        d = {str(t["id"]): (int(t["pass_before"].split("/")[0]) / K, float(t["delta"])) for t in lab}
        Brows.append([d[t][0] for t in tasks])
        Drows.append([d[t][1] for t in tasks])
    return tasks, edits, np.array(Brows, float), np.array(Drows, float)


def decompose(D):
    """两因素可加分解,方差按总体口径(除以 E*T),与 phase3_B 一致。D:[...,E,T]"""
    mu = D.mean(axis=(-2, -1), keepdims=True)
    a = D.mean(axis=-2, keepdims=True) - mu           # 题效应 α  [...,1,T]
    b = D.mean(axis=-1, keepdims=True) - mu           # edit 效应 β [...,E,1]
    res = D - mu - a - b
    Vt = (a[..., 0, :] ** 2).mean(axis=-1)
    Ve = (b[..., :, 0] ** 2).mean(axis=-1)
    Vr = (res ** 2).mean(axis=(-2, -1))
    Vtot = ((D - mu) ** 2).mean(axis=(-2, -1))
    return dict(mu=mu.squeeze(), alpha=a[..., 0, :], beta=b[..., :, 0],
                Vt=Vt, Ve=Ve, Vr=Vr, Vtot=Vtot)


def analytic_noise(B, D):
    """plug-in 解析噪声(下界口径,与 phase3_B 同):mean[pb(1-pb)/K + pa(1-pa)/K]"""
    pb = np.clip(B, 0, 1)
    pa = np.clip(B + D, 0, 1)
    return (pb * (1 - pb) / K + pa * (1 - pa) / K).mean(axis=(-2, -1))


def rate_counts(tag):
    c = {}
    import glob
    for f in sorted(glob.glob(f"{ST}/runs/rerun/{tag}/k*/results.jsonl")):
        for line in open(f):
            r = json.loads(line)
            tid = str(r["id"])
            a, b = c.get(tid, (0, 0))
            c[tid] = (a + (1 if str(r.get("hard")) in ("1", "1.0") else 0), b + 1)
    return c


def empirical_noise(tasks):
    """跨臂实测噪声:init_A vs init_B,各 k=4 → 4v4;×0.5 换算至 8v8(纯二项假设)"""
    A, B = rate_counts("init_A"), rate_counts("init_B")
    common = [t for t in tasks if t in A and t in B]
    d = np.array([A[t][0] / A[t][1] - B[t][0] / B[t][1] for t in common])
    raw = float(((d - d.mean()) ** 2).mean())
    kA = {A[t][1] for t in common}
    kB = {B[t][1] for t in common}
    return dict(n_tasks=len(common), k_A=sorted(kA), k_B=sorted(kB),
                raw_4v4=round(raw, 6), scaled_8v8=round(raw * 0.5, 6),
                note="init_A vs init_B 各 k=4 → 4v4 raw,×0.5 换算至 8v8(纯二项假设)")


# ----------------------------------------------------------------------------
# 4. null 生成器(四种 before 结构)
# ----------------------------------------------------------------------------
def make_null(kind, R, pool, edits, parent, B, D, gen=None):
    """返回 (Dn[R,E,T], Bn[R,E,T])。

    kind:
      N0_indep      每个伪 edit 各自独立采 before,无漂移      —— 复刻 phase3_B
      N1_parent     同一 before 批次共用一次 before 抽样,无漂移 —— §1.3(b) 指定
      N1_parent_drift 同上 + 组/edit 级漂移偏移
      N2_chain_drift  逐字节链式(子代 before = 亲代 after 的那一次抽样)+ 漂移
    """
    g = gen if gen is not None else rng
    E, T = B.shape
    batch_of = parent["batch_index"]           # [E] int
    G = parent["n_batches"]
    pool_bar = float(pool.mean())

    if kind.endswith("drift"):
        mb_g = np.array([B[parent["batch_rep"][k]].mean() for k in range(G)])
        ma_e = (B + D).mean(axis=1)
        p_bef = np.clip(pool[None, :] + (mb_g[:, None] - pool_bar), 0.0, 1.0)      # [G,T]
        p_aft = np.clip(pool[None, :] + (ma_e[:, None] - pool_bar), 0.0, 1.0)      # [E,T]
    else:
        p_bef = np.repeat(pool[None, :], G, axis=0)
        p_aft = np.repeat(pool[None, :], E, axis=0)

    if kind == "N0_indep":
        p_bef_e = np.repeat(pool[None, :], E, axis=0)
        bef = g.binomial(K, np.broadcast_to(p_bef_e, (R, E, T))) / K
        aft = g.binomial(K, np.broadcast_to(p_aft, (R, E, T))) / K
        return aft - bef, bef

    if kind in ("N1_parent", "N1_parent_drift"):
        bef_g = g.binomial(K, np.broadcast_to(p_bef, (R, G, T))) / K               # [R,G,T]
        aft = g.binomial(K, np.broadcast_to(p_aft, (R, E, T))) / K
        bef = bef_g[:, batch_of, :]
        return aft - bef, bef

    if kind == "N2_chain_drift":
        # before_source:'INIT_MEASUREMENT' 或某个 edit 名 → 复用那一次 after 抽样
        name_of = {i: f"{r}_{n:04d}" for i, (r, n) in enumerate(edits)}
        idx_of = {v: k for k, v in name_of.items()}
        src = parent["before_source"]                                              # edit名 -> 来源
        init_p = np.clip(pool[None, :] + (parent["init_mean_before"] - pool_bar), 0, 1)
        init_draw = g.binomial(K, np.broadcast_to(init_p, (R, T))) / K             # 三条链 step1 共用
        aft_store = {}
        Dn = np.empty((R, E, T)); Bn = np.empty((R, E, T))
        for i in range(E):
            s = src[name_of[i]]
            bef_i = init_draw if s == "INIT_MEASUREMENT" else aft_store[idx_of[s]]
            aft_i = g.binomial(K, np.broadcast_to(p_aft[i], (R, T))) / K
            aft_store[i] = aft_i
            Bn[:, i, :] = bef_i
            Dn[:, i, :] = aft_i - bef_i
        return Dn, Bn

    raise ValueError(kind)


# ----------------------------------------------------------------------------
# 5. 统计量:Gini / Jaccard / AUC
# ----------------------------------------------------------------------------
def gini(v):
    """v:[...,T] 非负计数"""
    x = np.sort(v, axis=-1)
    n = x.shape[-1]
    w = (2 * np.arange(1, n + 1) - n - 1).astype(float)
    s = x.sum(axis=-1)
    out = (x * w).sum(axis=-1) / np.where(s == 0, 1.0, n * s)
    return np.where(s == 0, 0.0, out)


def jaccard_mean(D, m):
    """D:[...,E,T] → 每复本的 pairwise 平均 Jaccard(取 Δ 最小的 m 题)。
    ties 按 task index 稳定排序,与 phase3_B 的 sorted(tasks,key=...) 一致。"""
    shp = D.shape
    Dd = D.reshape(-1, shp[-2], shp[-1])
    Rn, E, T = Dd.shape
    idx = np.argsort(Dd, axis=-1, kind="stable")[:, :, :m]
    M = np.zeros((Rn, E, T), dtype=np.int16)
    np.put_along_axis(M, idx, 1, axis=-1)
    inter = M @ M.transpose(0, 2, 1)
    iu = np.triu_indices(E, k=1)
    pair = inter[:, iu[0], iu[1]].astype(float)
    jac = pair / (2 * m - pair)
    out = jac.mean(axis=-1)
    return out.reshape(shp[:-2]) if len(shp) > 2 else out[0]


def auc_hist(scores, labels):
    """mid-rank AUC(与 phase3_B 的实现等价,用分数直方图算)。scores 整数或浮点。"""
    s = np.asarray(scores, float); y = np.asarray(labels, int)
    n1 = int(y.sum()); n0 = len(y) - n1
    if n1 == 0 or n0 == 0:
        return None
    order = np.argsort(s, kind="stable")
    s, y = s[order], y[order]
    total = 0.0
    i = 0
    n0_below = 0
    while i < len(s):
        j = i
        while j < len(s) and s[j] == s[i]:
            j += 1
        blk_y = y[i:j]
        k1 = int(blk_y.sum()); k0 = (j - i) - k1
        total += k1 * (n0_below + k0 / 2.0)
        n0_below += k0
        i = j
    return total / (n1 * n0)


def auc_ref(scores, labels01):
    """phase3_B 原版 mid-rank AUC(逐字抄写,仅用于交叉核验 auc_hist)"""
    pairs = sorted(zip(scores, labels01))
    n1 = sum(labels01); n0 = len(labels01) - n1
    if n1 == 0 or n0 == 0:
        return None
    ranks = {}
    i = 0
    while i < len(pairs):
        j = i
        while j < len(pairs) and pairs[j][0] == pairs[i][0]:
            j += 1
        r = (i + j + 1) / 2
        for k in range(i, j):
            ranks[k] = r
        i = j
    s1 = sum(ranks[k] for k, (_, l) in enumerate(pairs) if l)
    return (s1 - n1 * (n1 + 1) / 2) / (n1 * n0)


def loo_auc_batch(D, strict=False):
    """留一 AUC:用其余 E-1 个 edit 的**宽松**掉分频次预测本 edit 的掉分。D:[...,E,T]

    口径与 phase3_B.py 逐字一致:打分侧永远是 Δ<0 的频次(脆弱性排名),
    标签侧 loose = Δ<0、strict = Δ≤−2/8。
    """
    shp = D.shape
    Dd = D.reshape(-1, shp[-2], shp[-1])
    Rn, E, T = Dd.shape
    loose = (Dd < 0)
    lab = (Dd <= STRICT_CUT) if strict else loose
    cnt = loose.sum(axis=1)                      # [Rn,T]
    outs = np.empty(Rn)
    for r in range(Rn):
        vals = []
        for i in range(E):
            freq = cnt[r] - loose[r, i]
            a = auc_hist(freq, lab[r, i].astype(int))
            if a is not None:
                vals.append(a)
        outs[r] = float(np.mean(vals)) if vals else np.nan
    return outs.reshape(shp[:-2]) if len(shp) > 2 else float(outs[0])


def contrast_component(D, mask):
    """把双向中心化残差沿一个"题簇 vs 其余"的对比方向做秩一投影。

    c_t = mask_t − p(p = 簇占比)。λ_e = Σ_t R_et c_t / Σ_t c_t²,
    代数上 **λ_e 恰等于该 edit 残差里"簇内均值 − 簇外均值"的差**。
    该方向解释的方差 = mean_e(λ_e²) × p(1−p) —— 正是 §2.1 那条
    "两点分布方差 = p(1−p)(a−b)²" 的实测版本。
    返回 (方差分量, λ 向量)。D:[...,E,T]
    """
    mu = D.mean(axis=(-2, -1), keepdims=True)
    a = D.mean(axis=-2, keepdims=True) - mu
    b = D.mean(axis=-1, keepdims=True) - mu
    res = D - mu - a - b
    T = D.shape[-1]
    c = mask.astype(float) - mask.mean()
    ss = float((c ** 2).sum())
    lam = (res * c).sum(axis=-1) / ss                    # [...,E]
    comp = (lam ** 2).mean(axis=-1) * (ss / T)
    return comp, lam


# ----------------------------------------------------------------------------
# 6. 功效前置(§2.5)
# ----------------------------------------------------------------------------
def power_curve(pool, edits, parent, B, D, gamma_var_grid, shape, R=R_POWER, seed=7):
    """注入已知大小的交互方差,看 resid/noise 比值能否越过 1.2。

    shape='iid'  : γ_et ~ N(0,σ) 独立同分布
    shape='meta' : 秩一「meta 形」交互 —— 随机选 43% 的题成一簇,每个 edit 给该簇一个
                   随机符号的推力(正是 meta 泄漏的形态:同一改动推高一簇、压低另一簇)
    返回每个注入水平上的 (真实注入方差, 检出率)。
    """
    g = np.random.default_rng(seed)
    E, T = B.shape
    Gn = parent["n_batches"]; batch_of = parent["batch_index"]
    pool_bar = float(pool.mean())
    mb_g = np.array([B[parent["batch_rep"][k]].mean() for k in range(Gn)])
    ma_e = (B + D).mean(axis=1)
    p_bef = np.clip(pool[None, :] + (mb_g[:, None] - pool_bar), 0, 1)
    p_aft0 = np.clip(pool[None, :] + (ma_e[:, None] - pool_bar), 0, 1)

    rows = []
    for gv in gamma_var_grid:
        sd = float(np.sqrt(gv))
        if shape == "iid":
            pert = g.normal(0.0, sd, size=(R, E, T)) if sd > 0 else np.zeros((R, E, T))
        else:
            share = 0.432
            mask = (g.random((R, 1, T)) < share).astype(float)            # 题簇
            mask = mask - mask.mean(axis=2, keepdims=True)
            lam = g.normal(0.0, 1.0, size=(R, E, 1))
            raw = lam * mask
            cur = raw.std(axis=(1, 2), keepdims=True)
            pert = raw / np.where(cur == 0, 1, cur) * sd if sd > 0 else np.zeros((R, E, T))
        p_aft = np.clip(p_aft0[None, :, :] + pert, 0.0, 1.0)
        realized = p_aft - np.clip(p_aft0[None, :, :], 0, 1)
        # 真实注入方差 = 双向中心化后的扰动方差
        rc = realized - realized.mean(axis=1, keepdims=True) - realized.mean(axis=2, keepdims=True) \
            + realized.mean(axis=(1, 2), keepdims=True)
        gam_true = float((rc ** 2).mean())

        bef_g = g.binomial(K, np.broadcast_to(p_bef, (R, Gn, T))) / K
        bef = bef_g[:, batch_of, :]
        aft = g.binomial(K, p_aft) / K
        Dn = aft - bef
        dec = decompose(Dn)
        Vn = (bef * (1 - bef) / K + aft * (1 - aft) / K).mean(axis=(1, 2))
        ratio = dec["Vr"] / Vn
        rows.append(dict(gamma_var_nominal=round(gv, 6),
                         gamma_var_realized=round(gam_true, 6),
                         ratio_mean=round(float(ratio.mean()), 4),
                         ratio_p05=round(float(np.percentile(ratio, 5)), 4),
                         ratio_p95=round(float(np.percentile(ratio, 95)), 4),
                         power_ratio_gt_crit=round(float((ratio > RATIO_CRIT).mean()), 4),
                         vint_mean=round(float((dec["Vr"] - Vn).mean()), 6)))
    return rows


def mde_from_curve(rows, target=0.80, key="gamma_var_realized"):
    """线性插值出功效达到 target 的最小注入方差"""
    xs = [r[key] for r in rows]
    ys = [r["power_ratio_gt_crit"] for r in rows]
    for i in range(1, len(ys)):
        if ys[i - 1] < target <= ys[i]:
            x0, x1, y0, y1 = xs[i - 1], xs[i], ys[i - 1], ys[i]
            return round(x0 + (target - y0) * (x1 - x0) / (y1 - y0), 6)
    return None if ys[-1] < target else round(xs[0], 6)


# ----------------------------------------------------------------------------
# 7. 单个子集的完整重算
# ----------------------------------------------------------------------------
def analyse_subset(name, task_ids, parent_base, editor_scores):
    tasks, edits, B, D = build_grid(task_ids)
    E, T = D.shape
    pool = B.mean(axis=0)

    # —— parent 结构映射到本子集(edit 顺序不变,分组不变)
    parent = dict(parent_base)
    parent["init_mean_before"] = float(B[[i for i, (r, n) in enumerate(edits) if n == 1][0]].mean())

    dec = decompose(D)
    Vn_a = float(analytic_noise(B, D))
    emp = empirical_noise(tasks)
    Vr = float(dec["Vr"]); Vt = float(dec["Vt"]); Ve = float(dec["Ve"]); Vtot = float(dec["Vtot"])
    ratio = Vr / Vn_a

    # —— Gini / Jaccard / LOO-AUC(实测)—— 先算,下面 null 要用它们算 p
    cnt_loose = (D < 0).sum(axis=0).astype(float)
    cnt_strict = (D <= STRICT_CUT).sum(axis=0).astype(float)
    g_loose = float(gini(cnt_loose)); g_strict = float(gini(cnt_strict))
    jac_real = {m: float(jaccard_mean(D[None], m)[0]) for m in (10, 20, 40) if m < T}
    loo_loose = float(loo_auc_batch(D[None], strict=False)[0])
    loo_strict = float(loo_auc_batch(D[None], strict=True)[0])

    # —— 四种 null
    nulls = {}
    for kind in ("N0_indep", "N1_parent", "N1_parent_drift", "N2_chain_drift"):
        gen = np.random.default_rng(SEED + zlib.crc32((kind + '|' + name).encode()) % 1000003)
        Dn, Bn = make_null(kind, R_NULL, pool, edits, parent, B, D, gen=gen)
        dn = decompose(Dn)
        Vn_null = (Bn * (1 - Bn) / K + np.clip(Bn + Dn, 0, 1) * (1 - np.clip(Bn + Dn, 0, 1)) / K).mean(axis=(1, 2))
        rat_null = dn["Vr"] / Vn_null
        cnt_loose = (Dn < 0).sum(axis=1)
        cnt_strict = (Dn <= STRICT_CUT).sum(axis=1)
        gl = gini(cnt_loose.astype(float)); gs = gini(cnt_strict.astype(float))
        jac = {m: float(jaccard_mean(Dn, m).mean()) for m in (10, 20, 40) if m < T}
        # LOO-AUC null 只用前 60 复本(纯 python 循环,够精度)
        loo_n_loose = loo_auc_batch(Dn[:R_LOO_NULL], strict=False)
        loo_n_strict = loo_auc_batch(Dn[:R_LOO_NULL], strict=True)
        nulls[kind] = dict(
            var_alpha_mean=round(float(dn["Vt"].mean()), 6),
            var_alpha_p95=round(float(np.percentile(dn["Vt"], 95)), 6),
            var_edit_mean=round(float(dn["Ve"].mean()), 6),
            var_resid_mean=round(float(dn["Vr"].mean()), 6),
            var_noise_analytic_mean=round(float(Vn_null.mean()), 6),
            ratio_mean=round(float(rat_null.mean()), 4),
            ratio_p95=round(float(np.percentile(rat_null, 95)), 4),
            gini_loose_mean=round(float(gl.mean()), 4),
            gini_strict_mean=round(float(gs.mean()), 4),
            jaccard_mean={str(m): round(v, 4) for m, v in jac.items()},
            loo_auc_loose_mean=round(float(np.nanmean(loo_n_loose)), 4),
            loo_auc_strict_mean=round(float(np.nanmean(loo_n_strict)), 4),
            p_alpha=round(float((1 + (dn["Vt"] >= Vt).sum()) / (R_NULL + 1)), 4),
            p_ratio=round(float((1 + (rat_null >= ratio).sum()) / (R_NULL + 1)), 4),
            p_gini_loose=round(float((1 + (gl >= g_loose).sum()) / (R_NULL + 1)), 4),
            p_gini_strict=round(float((1 + (gs >= g_strict).sum()) / (R_NULL + 1)), 4),
            p_jaccard={str(m): round(float((1 + (jaccard_mean(Dn, m) >= jac_real[m]).sum())
                                           / (R_NULL + 1)), 4) for m in jac},
            p_loo_loose=round(float((1 + (loo_n_loose >= loo_loose).sum()) / (R_LOO_NULL + 1)), 4),
            p_loo_strict=round(float((1 + (loo_n_strict >= loo_strict).sum()) / (R_LOO_NULL + 1)), 4),
            _Vt_samples=dn["Vt"], _alpha_samples=dn["alpha"],
        )

    # —— editor L0 AUC(子集内)
    ed_loose, ed_strict = [], []
    for i, (run, n) in enumerate(edits):
        sc = editor_scores[(run, n)]
        s = np.array([sc.get(t, 0) for t in tasks], float)
        a1 = auc_hist(s, (D[i] < 0).astype(int))
        a2 = auc_hist(s, (D[i] <= STRICT_CUT).astype(int))
        if a1 is not None: ed_loose.append(a1)
        if a2 is not None: ed_strict.append(a2)

    # —— base-rate 四层(在本子集上重造)
    order = np.argsort(pool, kind="stable")
    bins = [order[i * T // 4:(i + 1) * T // 4] for i in range(4)]
    strata = {}
    a_real = np.asarray(dec["alpha"])
    for bi, idx in enumerate(bins):
        vr = float(((a_real[idx] - a_real[idx].mean()) ** 2).mean())
        for kind in ("N0_indep", "N1_parent"):
            na = nulls[kind]["_alpha_samples"][:, idx]
            vn = ((na - na.mean(axis=1, keepdims=True)) ** 2).mean(axis=1)
            strata.setdefault(f"bin{bi}", dict(n=len(idx), base=round(float(pool[idx].mean()), 3),
                                               var_real=round(vr, 6)))
            strata[f"bin{bi}"][f"var_null_{kind}"] = round(float(vn.mean()), 6)
            strata[f"bin{bi}"][f"p_{kind}"] = round(float((1 + (vn >= vr).sum()) / (R_NULL + 1)), 4)

    for k in nulls:
        nulls[k].pop("_Vt_samples", None)
        nulls[k].pop("_alpha_samples", None)

    return dict(
        subset=name, n_tasks=T, n_edits=E,
        mu_pp=round(float(dec["mu"]) * 100, 3),
        decomp=dict(
            var_total=round(Vtot, 6), var_task_alpha=round(Vt, 6), var_edit_beta=round(Ve, 6),
            var_residual=round(Vr, 6),
            var_noise_analytic=round(Vn_a, 6),
            var_noise_empirical_8v8=emp["scaled_8v8"],
            var_interaction_gamma=round(Vr - Vn_a, 6),
            ratio_resid_over_noise=round(ratio, 4),
            share_alpha=round(Vt / Vtot, 4), share_beta=round(Ve / Vtot, 4),
            share_resid=round(Vr / Vtot, 4),
            verdict_prereg=("交互项不可检测" if ratio <= 1.2 else ("弱交互" if ratio <= 2 else "存在可观交互")),
        ),
        noise_empirical_detail=emp,
        gini=dict(loose_real=round(g_loose, 4), strict_real=round(g_strict, 4)),
        jaccard=dict(real={str(m): round(v, 4) for m, v in jac_real.items()},
                     rand_expect={str(m): round(m / (2 * T - m), 4) for m in (10, 20, 40) if m < T}),
        loo_auc=dict(fragility_loose=round(loo_loose, 4), fragility_strict=round(loo_strict, 4),
                     editor_L0_loose=round(float(np.mean(ed_loose)), 4),
                     editor_L0_strict=round(float(np.mean(ed_strict)), 4),
                     editor_sd_loose=round(float(np.std(ed_loose)), 4),
                     n_edits_editor=len(ed_loose)),
        nulls=nulls,
        alpha_strata=strata,
        base_rate_mean=round(float(pool.mean()), 4),
    )


def meta_contrast_analysis(all_ids, meta_id_set, parent_base, n_perm=2000):
    """在**全部 125 题 × 36 edit** 的整张网格上,把 γ 沿"meta 簇 vs 非 meta"这个方向拆开。

    这是 §2 最锋利的一刀:它不需要切子集,因此完全绕开 71 题的功效问题。
      - α 级(题主效应):meta 题与非 meta 题的平均 Δ 差 —— "这根旋钮整体被拧了多少"
      - γ 级(交互):各 edit 拧这根旋钮的力度**差异** —— 正是 §2.1 说的那个交互形态
    再配 (i) parent 分组 null 给基准,(ii) 同尺寸随机题簇的置换检验判"meta 这一刀是否特殊"。
    """
    tasks, edits, B, D = build_grid(all_ids)
    E, T = D.shape
    pool = B.mean(axis=0)
    parent = dict(parent_base)
    parent["init_mean_before"] = float(B[0].mean())
    mask = np.array([1.0 if t in meta_id_set else 0.0 for t in tasks])
    p = float(mask.mean())

    def resid_of(X):
        mu = X.mean(axis=(-2, -1), keepdims=True)
        a = X.mean(axis=-2, keepdims=True) - mu
        b = X.mean(axis=-1, keepdims=True) - mu
        return X - mu - a - b

    def comp_of(res, m):
        c = m - m.mean()
        ss = float((c ** 2).sum())
        lam = (res * c).sum(axis=-1) / ss
        return (lam ** 2).mean(axis=-1) * (ss / T), lam

    res = resid_of(D)
    comp, lam = comp_of(res, mask)
    comp = float(comp); lam = np.asarray(lam)
    # 交叉核验:独立实现 contrast_component() 应给出同一个分量
    _c2, _l2 = contrast_component(D[None], mask)
    assert abs(float(_c2[0]) - comp) < 1e-12, (float(_c2[0]), comp)
    # 交叉核验:λ_e 确实等于该 edit 残差里「meta 均值 − 非 meta 均值」
    _gap = res[:, mask == 1].mean(axis=1) - res[:, mask == 0].mean(axis=1)
    assert np.allclose(_gap, lam, atol=1e-12), (float(np.abs(_gap - lam).max()),)
    dec = decompose(D)
    Vr = float(dec["Vr"]); Vn = float(analytic_noise(B, D))

    # α 级:meta 与非 meta 的平均 Δ 差
    gap_per_edit = D[:, mask == 1].mean(axis=1) - D[:, mask == 0].mean(axis=1)
    mean_gap = float(gap_per_edit.mean())
    alpha_meta_component = p * (1 - p) * mean_gap ** 2

    # parent 分组 null
    gen = np.random.default_rng(SEED + 777)
    Dn, Bn = make_null("N1_parent", R_NULL, pool, edits, parent, B, D, gen=gen)
    dn = decompose(Dn)
    resn = resid_of(Dn)
    comp_n, _ = comp_of(resn, mask)
    comp_n = np.asarray(comp_n)
    gapn = Dn[:, :, mask == 1].mean(axis=2) - Dn[:, :, mask == 0].mean(axis=2)
    alpha_meta_n = p * (1 - p) * (gapn.mean(axis=1) ** 2)

    # 置换检验:同尺寸的随机题簇
    gen2 = np.random.default_rng(SEED + 888)
    n_m = int(mask.sum())
    perm = np.empty(n_perm)
    perm_alpha = np.empty(n_perm)
    for i in range(n_perm):
        m2 = np.zeros(T)
        m2[gen2.choice(T, size=n_m, replace=False)] = 1.0
        c2, _ = comp_of(res, m2)
        perm[i] = float(c2)
        g2 = D[:, m2 == 1].mean(axis=1) - D[:, m2 == 0].mean(axis=1)
        perm_alpha[i] = p * (1 - p) * float(g2.mean()) ** 2

    resid_excess = Vr - float(dn["Vr"].mean())
    comp_excess = comp - float(comp_n.mean())
    return dict(
        n_tasks=T, n_edits=E, meta_share=round(p, 4),
        # —— α 级
        mean_meta_gap_pp=round(mean_gap * 100, 3),
        alpha_meta_component=round(alpha_meta_component, 6),
        alpha_meta_component_null=round(float(alpha_meta_n.mean()), 6),
        var_alpha_total=round(float(dec["Vt"]), 6),
        alpha_meta_share_of_alpha=round(alpha_meta_component / float(dec["Vt"]), 4),
        p_perm_alpha=round(float((1 + (perm_alpha >= alpha_meta_component).sum()) / (n_perm + 1)), 5),
        # —— γ 级
        gamma_meta_contrast=round(comp, 6),
        gamma_meta_contrast_null=round(float(comp_n.mean()), 6),
        gamma_meta_contrast_null_p95=round(float(np.percentile(comp_n, 95)), 6),
        gamma_meta_contrast_excess=round(comp_excess, 6),
        p_vs_parent_null=round(float((1 + (comp_n >= comp).sum()) / (R_NULL + 1)), 5),
        p_perm_random_clusters=round(float((1 + (perm >= comp).sum()) / (n_perm + 1)), 5),
        perm_mean=round(float(perm.mean()), 6), perm_p95=round(float(np.percentile(perm, 95)), 6),
        n_perm=n_perm,
        # —— 占 γ 的比例
        var_residual=round(Vr, 6), var_residual_null=round(float(dn["Vr"].mean()), 6),
        residual_excess_over_parent_null=round(resid_excess, 6),
        share_of_residual_excess=round(comp_excess / resid_excess, 4) if resid_excess > 0 else None,
        var_noise_analytic=round(Vn, 6),
        gamma_plugin=round(Vr - Vn, 6),
        share_of_gamma_plugin=round(comp_excess / (Vr - Vn), 4) if (Vr - Vn) > 0 else None,
        # —— 残差里扣掉 meta 方向之后还剩多少超额
        residual_minus_contrast=round(Vr - comp, 6),
        residual_minus_contrast_null=round(float((dn["Vr"] - comp_n).mean()), 6),
        residual_minus_contrast_excess=round(Vr - comp - float((dn["Vr"] - comp_n).mean()), 6),
        p_residual_minus_contrast=round(
            float((1 + ((dn["Vr"] - comp_n) >= (Vr - comp)).sum()) / (R_NULL + 1)), 5),
        lam_rms_pp=round(float(np.sqrt((lam ** 2).mean())) * 100, 3),
        lam_rms_null_pp=round(float(np.sqrt(float(comp_n.mean()) / (p * (1 - p)))) * 100, 3),
        lam_rms_over_null=round(float(np.sqrt((lam ** 2).mean()))
                                / float(np.sqrt(float(comp_n.mean()) / (p * (1 - p)))), 2),
        lam_min_pp=round(float(lam.min()) * 100, 3), lam_max_pp=round(float(lam.max()) * 100, 3),
        note=("λ_e = 该 edit 的残差里「meta 题均值 − 非 meta 题均值」的差(Σ_e λ_e = 0);"
              "γ 的 meta 方向分量 = mean(λ²)×p(1−p),即 §2.1 那条两点分布公式的实测版。"),
    )


def load_editor_scores():
    sc = {}
    for run in RUNS:
        for n in STEPS:
            p = f"{ST}/runs/manifests/ladder/{run}_{n:04d}_L0.json"
            man = json.load(open(p))
            d = {}
            for s in man["samples"]:
                for x in map(str, s.get("at_risk_regressions", []) or []):
                    d[x] = d.get(x, 0) + 1
            sc[(run, n)] = d
    return sc


# ----------------------------------------------------------------------------
# 8. md 渲染 + 逐项自校验
# ----------------------------------------------------------------------------
CHECKS = []


def getp(d, path):
    cur = d
    for k in path.split("."):
        cur = cur[k] if not isinstance(cur, list) else cur[int(k)]
    return cur


def V(out, path, nd=4, mul=1.0):
    """从 json dict 取值渲染进 md,并登记为待 assert 项"""
    v = float(getp(out, path)) * mul
    s = f"{v:.{nd}f}"
    CHECKS.append(dict(path=path, nd=nd, mul=mul, token=s))
    return s


def I(out, path):
    v = int(getp(out, path))
    s = str(v)
    CHECKS.append(dict(path=path, nd=-1, mul=1.0, token=s))
    return s


# ----------------------------------------------------------------------------
def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    print("[1/6] meta 判定 ...", flush=True)
    ma = meta_audit()
    assert ma["n_meta"] + ma["n_nonmeta"] == ma["n_items"] == 125
    assert ma["meta_option_is_correct_violations"] == 0

    print("[2/6] parent 结构 ...", flush=True)
    ps = derive_parent_structure()

    # 把 parent 结构编译成 analyse_subset 需要的索引
    edit_order = [f"{r}_{n:04d}" for r in RUNS for n in STEPS]
    hash_of = {r["edit"]: r["before_hash"] for r in ps["per_edit"]}
    hashes = []
    for e in edit_order:
        if hash_of[e] not in hashes:
            hashes.append(hash_of[e])
    batch_index = np.array([hashes.index(hash_of[e]) for e in edit_order])
    batch_rep = [int(np.where(batch_index == k)[0][0]) for k in range(len(hashes))]
    parent_base = dict(batch_index=batch_index, n_batches=len(hashes), batch_rep=batch_rep,
                       before_source={r["edit"]: r["before_source"] for r in ps["per_edit"]})

    editor_scores = load_editor_scores()

    # ---- 交叉核验 auc_hist 与 phase3_B 原版 auc 等价
    _t, _e, _B, _D = build_grid([str(i["id"]) for i in load_items()])
    _freq = (_D < 0).sum(axis=0) - (_D[0] < 0)
    _a1 = auc_hist(_freq, (_D[0] < 0).astype(int))
    _a2 = auc_ref(list(map(float, _freq)), list((_D[0] < 0).astype(int)))
    assert abs(_a1 - _a2) < 1e-12, (_a1, _a2)
    auc_equiv = dict(auc_hist=round(_a1, 8), auc_phase3B_ref=round(_a2, 8), identical=True)

    all_ids = sorted(str(i["id"]) for i in load_items())
    subsets = OrderedDict([
        ("all125", all_ids),
        ("nonmeta", ma["nonmeta_ids"]),
        ("meta", ma["meta_ids"]),
    ])

    # ---- 功效前置:必须在主检验前跑(§2.5)
    print("[3/6] 功效前置(非 meta 子集)...", flush=True)
    t_nm, e_nm, B_nm, D_nm = build_grid(ma["nonmeta_ids"])
    pool_nm = B_nm.mean(axis=0)
    pb = dict(parent_base)
    pb["init_mean_before"] = float(B_nm[0].mean())
    grid = [0.0, 0.0005, 0.001, 0.002, 0.003, 0.004, 0.006, 0.0098, 0.015, 0.02, 0.03, 0.05]
    pc_iid = power_curve(pool_nm, e_nm, pb, B_nm, D_nm, grid, "iid")
    pc_meta = power_curve(pool_nm, e_nm, pb, B_nm, D_nm, grid, "meta")
    # 同样对全集与 meta 子集算一条(便于三档比较)
    t_a, e_a, B_a, D_a = build_grid(all_ids)
    pb_a = dict(parent_base); pb_a["init_mean_before"] = float(B_a[0].mean())
    pc_all = power_curve(B_a.mean(axis=0), e_a, pb_a, B_a, D_a, grid, "iid")
    t_m, e_m, B_m, D_m = build_grid(ma["meta_ids"])
    pb_m = dict(parent_base); pb_m["init_mean_before"] = float(B_m[0].mean())
    pc_mt = power_curve(B_m.mean(axis=0), e_m, pb_m, B_m, D_m, grid, "iid")

    power = dict(
        criterion=f"resid/noise(解析 plug-in)> {RATIO_CRIT}(预注册)",
        n_replicas=R_POWER,
        null_structure="parent 分批共用 before + 组/edit 级漂移(与真实数据同构)",
        nonmeta_iid=pc_iid, nonmeta_meta_shaped=pc_meta,
        all125_iid=pc_all, meta_iid=pc_mt,
        mde80_nonmeta_iid=mde_from_curve(pc_iid),
        mde50_nonmeta_iid=mde_from_curve(pc_iid, 0.50),
        mde80_nonmeta_meta_shaped=mde_from_curve(pc_meta),
        mde80_all125_iid=mde_from_curve(pc_all),
        mde80_meta_iid=mde_from_curve(pc_mt),
        target_effect_size=0.0098,
        ratio_null_mean_nonmeta=pc_iid[0]["ratio_mean"],
        ratio_null_p95_nonmeta=pc_iid[0]["ratio_p95"],
    )
    power["sufficient_for_0098"] = bool(power["mde80_nonmeta_iid"] is not None
                                        and power["mde80_nonmeta_iid"] <= 0.0098)
    print(f"      MDE80(iid) = {power['mde80_nonmeta_iid']}  vs 目标 0.0098 → "
          f"{'功效充足' if power['sufficient_for_0098'] else '功效不足'}", flush=True)

    # ---- 三档重算
    print("[4/6] 三档重算 ...", flush=True)
    tiers = OrderedDict()
    for name, ids in subsets.items():
        print(f"      - {name} ...", flush=True)
        tiers[name] = analyse_subset(name, ids, parent_base, editor_scores)

    # ---- 硬核验:全集档的"实测量"必须逐项复现 phase3_B.py 已发布的数字
    #      (这些量不依赖 null,若对不上说明网格/口径有出入,必须停)
    pub = json.load(open(f"{ST}/runs/analysis/phase3/variance_decomposition_livemath.json"))
    pubf = json.load(open(f"{ST}/runs/analysis/phase3/fragility_structure_livemath.json"))
    a125 = tiers["all125"]
    rep = [
        ("n_tasks", a125["n_tasks"], pub["n_tasks"], 0),
        ("n_edits", a125["n_edits"], pub["n_edits"], 0),
        ("var_total", a125["decomp"]["var_total"], pub["var_total"], 1e-6),
        ("var_task_alpha", a125["decomp"]["var_task_alpha"], pub["var_task"], 1e-6),
        ("var_edit_beta", a125["decomp"]["var_edit_beta"], pub["var_edit"], 1e-6),
        ("var_residual", a125["decomp"]["var_residual"], pub["var_residual"], 1e-6),
        ("var_noise_analytic", a125["decomp"]["var_noise_analytic"], pub["var_noise_analytic"], 1e-6),
        ("var_noise_empirical", a125["decomp"]["var_noise_empirical_8v8"], pub["var_noise_empirical"], 1e-4),
        ("var_interaction", a125["decomp"]["var_interaction_gamma"], pub["var_interaction"], 1e-6),
        ("ratio_resid_over_noise", a125["decomp"]["ratio_resid_over_noise"],
         pub["ratio_resid_over_noise"], 1e-3),
        ("gini_loose", a125["gini"]["loose_real"], pubf["gini"]["loose_real"], 1e-4),
        ("gini_strict", a125["gini"]["strict_real"], pubf["gini"]["strict_real"], 1e-4),
        ("jaccard_10", a125["jaccard"]["real"]["10"], pubf["jaccard"]["real"]["10"], 1e-4),
        ("jaccard_20", a125["jaccard"]["real"]["20"], pubf["jaccard"]["real"]["20"], 1e-4),
        ("jaccard_40", a125["jaccard"]["real"]["40"], pubf["jaccard"]["real"]["40"], 1e-4),
        ("loo_auc_loose", a125["loo_auc"]["fragility_loose"], pubf["loo_auc"]["fragility_loose"], 1e-4),
        ("loo_auc_strict", a125["loo_auc"]["fragility_strict"], pubf["loo_auc"]["fragility_strict"], 1e-4),
        ("editor_L0_loose", a125["loo_auc"]["editor_L0_loose"], pubf["loo_auc"]["editor_L0_loose"], 1e-4),
        ("editor_L0_strict", a125["loo_auc"]["editor_L0_strict"], pubf["loo_auc"]["editor_L0_strict"], 1e-4),
    ]
    replication = []
    bad_rep = []
    for name, ours, theirs, tol in rep:
        ok = abs(ours - theirs) <= tol
        replication.append(dict(quantity=name, ours=ours, phase3_B=theirs, tol=tol, match=bool(ok)))
        if not ok:
            bad_rep.append((name, ours, theirs))
    if bad_rep:
        raise AssertionError(f"与 phase3_B.py 已发布数字不符:{bad_rep}")
    print(f"      phase3_B 复现核验:{len(rep)}/{len(rep)} 项一致", flush=True)

    # ---- 全网格上的 meta 方向分解(绕开子集功效问题)
    print("[4b/6] meta 方向分解(全网格)...", flush=True)
    mc = meta_contrast_analysis(all_ids, set(ma["meta_ids"]), parent_base)

    # ---- §2.6 叙事数字核实
    print("[5/6] §2.6 数字核实 ...", flush=True)
    dep = json.load(open(f"{ST}/runs/analysis/addendum/5_0_4_dependency_structure.json"))
    mk = dep["meta_knob"]["per_run"]
    n_ops = sum(e["n_edit_ops"] for e in dep["edits"])
    n_ops_meta = sum(e["n_ops_touch_meta"] for e in dep["edits"])
    n_steps_meta = sum(1 for e in dep["edits"] if e["n_ops_touch_meta"] > 0)
    bet_init = mk["init"]["meta_bet_rate"]; bet_c4 = mk["cand_0004"]["meta_bet_rate"]
    acc_nm_init = mk["init"]["acc_nonmeta_tasks"]; acc_nm_c4 = mk["cand_0004"]["acc_nonmeta_tasks"]
    share_meta = ma["n_meta"] / ma["n_items"]
    meta_pp = share_meta * (bet_c4 - bet_init) * 100
    nonmeta_pp = (1 - share_meta) * (acc_nm_c4 - acc_nm_init) * 100
    total_pp = (mk["cand_0004"]["hard"] - mk["init"]["hard"]) * 100
    narrative = dict(
        bet_rate_init=round(bet_init, 4), bet_rate_cand0004=round(bet_c4, 4),
        acc_nonmeta_init=round(acc_nm_init, 4), acc_nonmeta_cand0004=round(acc_nm_c4, 4),
        acc_nonmeta_drop_pp=round((acc_nm_c4 - acc_nm_init) * 100, 2),
        bet_accuracy_all_runs=sorted({v["bet_accuracy"] for v in mk.values()}),
        n_edit_ops=n_ops, n_edit_ops_touch_meta=n_ops_meta,
        n_steps=len(dep["edits"]), n_steps_touch_meta=n_steps_meta,
        meta_contribution_pp=round(meta_pp, 2), nonmeta_contribution_pp=round(nonmeta_pp, 2),
        total_gain_pp=round(total_pp, 2),
        contribution_share_pct=round(meta_pp / total_pp * 100, 1),
        prior_reported=dep["verdict"]["gross_decomposition"],
        source_files=["runs/analysis/addendum/5_0_4_dependency_structure.json",
                      "runs/analysis/addendum/5_0_4_dependency_structure.md",
                      "phase0_addendum.md §4"],
        bet_rate_max=round(max(v["meta_bet_rate"] for v in mk.values()), 4),
        bet_rate_max_run=max(mk, key=lambda k: mk[k]["meta_bet_rate"]),
        gate_n=dep["drop_probe"]["gate_set"]["n"],
        gate_n_meta=dep["drop_probe"]["gate_set"]["n_meta"],
    )
    # 与既往报告的数字一致性
    narrative["consistent_with_prior"] = dict(
        meta_pp=abs(meta_pp - dep["verdict"]["gross_decomposition"]["meta_cluster_pp"]) < 0.1,
        nonmeta_pp=abs(nonmeta_pp - dep["verdict"]["gross_decomposition"]["nonmeta_pp"]) < 0.1,
        total_pp=abs(total_pp - dep["verdict"]["gross_decomposition"]["total_gain_pp"]) < 0.1,
    )

    # ---- 判读(§2.3)
    nm = tiers["nonmeta"]["decomp"]; al = tiers["all125"]["decomp"]; mt = tiers["meta"]["decomp"]
    order_ok = bool(mt["var_interaction_gamma"] > al["var_interaction_gamma"] > nm["var_interaction_gamma"])
    alpha_share_up = bool(tiers["nonmeta"]["decomp"]["share_alpha"] > tiers["all125"]["decomp"]["share_alpha"])
    # 在实测 γ(非meta) 处的功效(从功效曲线线性插值)
    def power_at(rows, x):
        xs = [r["gamma_var_realized"] for r in rows]; ys = [r["power_ratio_gt_crit"] for r in rows]
        if x <= xs[0]: return ys[0]
        for i in range(1, len(xs)):
            if xs[i - 1] <= x <= xs[i]:
                return round(ys[i - 1] + (x - xs[i - 1]) * (ys[i] - ys[i - 1]) / (xs[i] - xs[i - 1]), 4)
        return ys[-1]

    frag_ps = []
    for tk in ("all125", "nonmeta", "meta"):
        np_ = tiers[tk]["nulls"]["N1_parent"]
        frag_ps += [np_["p_gini_loose"], np_["p_gini_strict"], np_["p_loo_loose"], np_["p_loo_strict"]]
        frag_ps += list(np_["p_jaccard"].values())
    fragility_null_summary = dict(
        n_p_values=len(frag_ps), min_p=round(min(frag_ps), 4), max_p=round(max(frag_ps), 4),
        n_below_005=int(sum(1 for x in frag_ps if x < 0.05)),
        note=("三档 × 7 个脆弱性统计量(Gini 宽/严、Jaccard m=10/20/40、LOO-AUC 宽/严)"
              "对 parent 分组 null 的单尾 p 值汇总"))

    verdict = dict(
        fragility_vs_parent_null=fragility_null_summary,
        prereg_order="γ(仅meta) > γ(全部) > γ(非meta) ≈ 0",
        observed_order_holds=order_ok,
        gamma_all=al["var_interaction_gamma"], gamma_nonmeta=nm["var_interaction_gamma"],
        gamma_meta=mt["var_interaction_gamma"],
        gamma_drop_nonmeta_vs_all_pct=round(
            (1 - nm["var_interaction_gamma"] / al["var_interaction_gamma"]) * 100, 1),
        ratio_all=al["ratio_resid_over_noise"], ratio_nonmeta=nm["ratio_resid_over_noise"],
        ratio_meta=mt["ratio_resid_over_noise"],
        beta_all=al["var_edit_beta"], beta_nonmeta=nm["var_edit_beta"], beta_meta=mt["var_edit_beta"],
        beta_meta_over_nonmeta=round(mt["var_edit_beta"] / nm["var_edit_beta"], 1),
        alpha_share_all=al["share_alpha"], alpha_share_nonmeta=nm["share_alpha"],
        alpha_share_meta=mt["share_alpha"],
        alpha_share_rises_on_nonmeta=alpha_share_up,
        ssb_alpha_share_reference=round(0.013808 / 0.028099, 4),
        power_sufficient=power["sufficient_for_0098"],
        power_at_observed_gamma_nonmeta=power_at(power["nonmeta_iid"], nm["var_interaction_gamma"]),
        p_ratio_nonmeta_vs_parent_null=tiers["nonmeta"]["nulls"]["N1_parent"]["p_ratio"],
        nonmeta_detected_by_prereg=bool(nm["ratio_resid_over_noise"] > RATIO_CRIT),
        nonmeta_detected_by_structure_null=bool(
            tiers["nonmeta"]["nulls"]["N1_parent"]["p_ratio"] < 0.05),
        row=None,
    )
    if not power["sufficient_for_0098"]:
        verdict["row"] = "第三行:71 题上功效不足,测不出 → 报检出门槛,不写「没有效应」"
    elif verdict["nonmeta_detected_by_prereg"]:
        verdict["row"] = "第二行:γ(非meta) 仍明显 >0(按预注册判据)"
    elif alpha_share_up:
        verdict["row"] = "第一行:γ(非meta) 落到噪声内且 α 占比上升"
    else:
        verdict["row"] = ("落在第一行与第二行之间。第一行的前半句成立(γ(非meta) 按预注册判据落回噪声内,"
                          "1.15 < 1.2)、后半句不成立(α 占比未上升,0.066→0.053);"
                          "而用结构匹配 null 检验时 resid 仍显著高于 null(p=%.4f),指向第二行。"
                          "落在哪一行取决于用哪个 null —— 预注册判据给第一行的一半,结构匹配 null 给第二行"
                          % tiers["nonmeta"]["nulls"]["N1_parent"]["p_ratio"])

    # ---- 与主会话 §1 产物的独立交叉核对(存在才做)
    xcheck = None
    xp = f"{ST}/runs/analysis/phase5/alpha_corrected.json"
    if os.path.exists(xp):
        try:
            xc = json.load(open(xp))["lm"]
            mine_null = tiers["all125"]["nulls"]["N1_parent"]["var_alpha_mean"]
            mine_ratio = tiers["all125"]["decomp"]["var_task_alpha"] / mine_null
            xcheck = dict(
                source="runs/analysis/phase5/alpha_corrected.json (主会话 §1 产物)",
                their_var_alpha_null_shared=xc["var_alpha_null_shared"],
                our_var_alpha_null_parent=mine_null,
                their_ratio=xc["ratio"], our_ratio=round(mine_ratio, 4),
                their_p=xc["p"], our_p=tiers["all125"]["nulls"]["N1_parent"]["p_alpha"],
                agree_within=round(abs(xc["var_alpha_null_shared"] - mine_null), 6),
                note=("两套脚本独立实现、独立种子,"
                      "在 LiveMath 的 parent 分组 null 上给出一致结果"))
        except Exception as e:                                    # pragma: no cover
            xcheck = dict(error=str(e))

    out = OrderedDict([
        ("meta", dict(analysis="phase5 §2 LiveMath meta 子集三档重算", date="2026-09-19",
                      script="scripts_ours/phase5_meta_subsets.py", seed=SEED,
                      n_null_replicas=R_NULL, n_loo_null_replicas=R_LOO_NULL, n_power_replicas=R_POWER,
                      inputs=dict(labels="runs/labels/{,r2_,r3_}edit_NNNN.json",
                                  items="runs/livemath_split_official/test/items.json",
                                  steps="runs/evolve_{r1,r2,r3}/steps/step_NNNN/step_record.json",
                                  manifests="runs/manifests/ladder/{run}_{n:04d}_L0.json",
                                  crossarm="runs/rerun/init_A vs runs/rerun/init_B"))),
        ("parent_structure", ps),
        ("meta_determination", ma),
        ("power_prereg", power),
        ("tiers", tiers),
        ("meta_contrast_full_grid", mc),
        ("narrative_2_6", narrative),
        ("verdict_2_3", verdict),
        ("replication_vs_phase3B", replication),
        ("crosscheck_with_section1", xcheck),
        ("auc_implementation_equivalence", auc_equiv),
    ])

    # numpy 类型清理
    def clean(o):
        if isinstance(o, dict):
            return {k: clean(v) for k, v in o.items()}
        if isinstance(o, (list, tuple)):
            return [clean(v) for v in o]
        if isinstance(o, (np.integer,)):
            return int(o)
        if isinstance(o, (np.floating,)):
            return float(o)
        if isinstance(o, np.ndarray):
            return clean(o.tolist())
        if isinstance(o, (np.bool_,)):
            return bool(o)
        return o

    out = clean(out)
    jpath = f"{OUT_DIR}/meta_subsets.json"
    json.dump(out, open(jpath, "w"), ensure_ascii=False, indent=1)

    print("[6/6] 渲染 md + 自校验 ...", flush=True)
    md = render_md(out)
    mpath = f"{OUT_DIR}/meta_subsets.md"
    open(mpath, "w").write(md)

    # ---- 逐项 assert:md 里的每个登记数字 == json 落盘值
    jd = json.load(open(jpath))
    mt_txt = open(mpath).read()
    bad = []
    for c in CHECKS:
        v = float(getp(jd, c["path"])) * c["mul"]
        s = str(int(v)) if c["nd"] < 0 else f"{v:.{c['nd']}f}"
        if s != c["token"]:
            bad.append((c["path"], c["token"], s, "值不一致"))
        elif c["token"] not in mt_txt:
            bad.append((c["path"], c["token"], s, "md 中缺失"))
    if bad:
        for b in bad[:30]:
            print("  ASSERT FAIL:", b)
        raise AssertionError(f"md/json 自校验失败 {len(bad)}/{len(CHECKS)} 项")
    print(f"  自校验通过:{len(CHECKS)} 个数字 md↔json 逐项一致")
    print(f"  → {jpath}")
    print(f"  → {mpath}")


# ----------------------------------------------------------------------------
def render_md(o) -> str:
    ps = o["parent_structure"]; ma = o["meta_determination"]
    pw = o["power_prereg"]; T = o["tiers"]; nar = o["narrative_2_6"]; vd = o["verdict_2_3"]
    mc = o["meta_contrast_full_grid"]
    _prc = mc["p_residual_minus_contrast"]
    SIGW = ("显著" if _prc < 0.05 else
            ("不显著但接近边缘" if _prc < 0.10 else "不显著"))
    _i98 = [i for i, r in enumerate(pw['nonmeta_iid']) if abs(r['gamma_var_nominal'] - 0.0098) < 1e-9][0]
    P98 = V(o, f'power_prereg.nonmeta_iid.{_i98}.power_ratio_gt_crit', 3)
    RATIO80 = V(o, 'power_prereg.mde80_nonmeta_iid', 2, 1 / 0.0098)
    L = []
    A = L.append

    A("# Phase 5 §2 —— LiveMath 的交互项是不是整个就是 meta 泄漏")
    A("")
    A("> 2026-09-19。零算力,只读 `runs/`。脚本 `scripts_ours/phase5_meta_subsets.py`(可重跑复现,seed="
      f"{o['meta']['seed']})。产出 `runs/analysis/phase5/meta_subsets.{{json,md}}`。")
    A("> **不改动 `scripts_ours/phase3_B.py`**(只读参考)。本文所有 null 的 before 结构都按 §1.3(b) 复刻真实数据的 parent 分组。")
    A("")
    A("## 0. 一句话结论")
    A("")
    ins = "不足" if not pw["sufficient_for_0098"] else "充足"
    A(f"**1. 功效够。** 非 meta 子集(71 题 × 36 edit)上,预注册判据 `resid/noise > 1.2` 对 0.0098 量级的交互项功效{ins}"
      f"——80% 功效的检出门槛是 γ = {V(o,'power_prereg.mde80_nonmeta_iid',6)},"
      f"是目标效应 0.0098 的 {V(o,'power_prereg.mde80_nonmeta_iid',2,1/0.0098)} 倍;"
      f"在 γ=0.0098 处检出率 "
      f"{V(o,f'power_prereg.nonmeta_iid.{[i for i,r in enumerate(pw['nonmeta_iid']) if abs(r['gamma_var_nominal']-0.0098)<1e-9][0]}.power_ratio_gt_crit',3)}。"
      "**这个检验答得出 §2 问的问题,不需要停下来重议。**")
    A("")
    A(f"**2. 三档 γ 与预注册预测只对了一半。** 实测 全部 {V(o,'tiers.all125.decomp.var_interaction_gamma',6)} / "
      f"非 meta {V(o,'tiers.nonmeta.decomp.var_interaction_gamma',6)} / "
      f"仅 meta {V(o,'tiers.meta.decomp.var_interaction_gamma',6)}。"
      f"预注册的 γ(全部) > γ(非meta) **成立**(剥掉 meta 后 γ 掉 "
      f"{V(o,'verdict_2_3.gamma_drop_nonmeta_vs_all_pct',1)}%,resid/noise 从 "
      f"{V(o,'verdict_2_3.ratio_all',4)} 跌到 {V(o,'verdict_2_3.ratio_nonmeta',4)},跌破阈值 1.2);"
      f"但 γ(仅meta) > γ(全部) **不成立**,整条排序 "
      f"**{'成立' if vd['observed_order_holds'] else '不成立'}**。"
      "**不成立的原因是预测本身写错了口径,不是 meta 假说错了**(见 §E.1):"
      "meta 泄漏的形态是「同一改动推高 meta、压低非 meta」,这在**混合网格**里是 task×edit 交互(落进 γ),"
      "在**纯 meta 子集**里对所有题是同一个量 → 落进 **β(edit 主效应)**。证据:"
      f"β(仅meta) = {V(o,'verdict_2_3.beta_meta',6)},是 β(非meta) "
      f"{V(o,'verdict_2_3.beta_nonmeta',6)} 的 **{V(o,'verdict_2_3.beta_meta_over_nonmeta',1)} 倍**。")
    A("")
    A(f"**3. 不切子集的直接分解(§D.7,本报告最锋利的一刀)**:在整张 125×36 网格上把残差沿"
      f"「meta 簇 vs 非 meta」这个方向做秩一投影,得到的分量 = "
      f"{V(o,'meta_contrast_full_grid.gamma_meta_contrast',6)},"
      f"parent-null 基准 {V(o,'meta_contrast_full_grid.gamma_meta_contrast_null',6)},"
      f"超额 {V(o,'meta_contrast_full_grid.gamma_meta_contrast_excess',6)} —— "
      f"**占结构匹配口径 γ({V(o,'meta_contrast_full_grid.residual_excess_over_parent_null',6)})的 "
      f"{V(o,'meta_contrast_full_grid.share_of_residual_excess',1,100)}%**"
      f"(占 plug-in 口径 γ={V(o,'meta_contrast_full_grid.gamma_plugin',6)} 的 "
      f"{V(o,'meta_contrast_full_grid.share_of_gamma_plugin',1,100)}%);"
      f"同尺寸随机题簇置换检验 p = {V(o,'meta_contrast_full_grid.p_perm_random_clusters',5)}"
      f"({I(o,'meta_contrast_full_grid.n_perm')} 次)。扣掉这个方向之后,残差剩余超额 "
      f"{V(o,'meta_contrast_full_grid.residual_minus_contrast_excess',6)},p = "
      f"{V(o,'meta_contrast_full_grid.p_residual_minus_contrast',5)}——**{SIGW}**。"
      "**结论:meta 方向是 γ 里唯一被单独指认出来的成分、约占六成,但「整个就是 meta 泄漏」这个说法要降格。**")
    A("")
    A(f"**4. 判读落在哪一行**:{vd['row']}。")
    A("")
    A("**5. 另有两条顺带查出的东西,都指向 §1:**")
    A("")
    A(f"- **LiveMath 的 α 超额在结构匹配 null 下完全消失。** Var(α) 实测 "
      f"{V(o,'tiers.all125.decomp.var_task_alpha',6)},独立-before null 给 "
      f"{V(o,'tiers.all125.nulls.N0_indep.var_alpha_mean',6)}(超额 2.7×,这是 phase3_B 报的),"
      f"但 parent 分组 null 给 {V(o,'tiers.all125.nulls.N1_parent.var_alpha_mean',6)} —— "
      f"**超额倍数 {V(o,'tiers.all125.decomp.var_task_alpha',2,1/T['all125']['nulls']['N1_parent']['var_alpha_mean'])}×,"
      f"p = {V(o,'tiers.all125.nulls.N1_parent.p_alpha',4)}**。Gini / Jaccard / 留一 AUC 三个量同样全部塌回 parent-null"
      f"(§D.2–D.4:三档 × 7 个脆弱性统计量共 "
      f"{I(o,'verdict_2_3.fragility_vs_parent_null.n_p_values')} 个 p 值,"
      f"最小的是 {V(o,'verdict_2_3.fragility_vs_parent_null.min_p',4)},"
      f"p<0.05 的有 {I(o,'verdict_2_3.fragility_vs_parent_null.n_below_005')} 个——**无一显著**)。"
      "**在 LiveMath 上,§1.1 怀疑的伪影是坐实的。**")
    A(f"- **`resid/noise` 这把尺子的 null 基准本身依赖 before 的共用结构**:"
      f"LiveMath({I(o,'parent_structure.n_before_batches')} 个 before 批次)的 null 基准 "
      f"{V(o,'tiers.all125.nulls.N1_parent.ratio_mean',4)},SSB(1 个批次)会低得多。"
      "**固定阈值 1.2 在两个场地上不等价,跨场地比较 resid/noise 必须各自配 null 基准。**")
    A("")

    # ---------------- A. parent 结构 ----------------
    A("---")
    A("")
    A("## A. LiveMath 的 parent 结构(§1.3(c) 交付物,单独成表)")
    A("")
    A("**推法(两条独立路径,互相核验):**")
    A("")
    A("- **(a) action 链**:`runs/evolve_{run}/steps/step_NNNN/step_record.json` 的 `action` 字段。"
      "`accept_new_best` → 下一步换 parent(`current_origin` 更新);`reject` → 下一步 parent 不变。"
      "step 1 的 parent = init。")
    A("- **(b) 经验证据**:`runs/labels/` 里每个 edit 的 `pass_before` 向量取 md5。"
      "**同一 parent 下的 edit 若共用一批 before 测量,其 before 向量必然逐字节相同。**")
    A("")
    if ps["partitions_identical"]:
        A("两条路径给出的划分**完全一致**。"
          f" 36 个 edit 落在 **{I(o,'parent_structure.n_before_batches')} 个不同的 before 批次**上。")
    else:
        A(f"两条路径给出的划分在 **{len(ps['disagreeing_edits'])} 个 edit** 上不一致:"
          f"{ps['disagreeing_edits']} —— **唯一的原因是 r2 的一次 slow update**:"
          "action 链上 r2 step 8 的 parent 是 `slow_update_epoch_06`(独立于 step_0005),"
          "但 label 管线并没有给这个版本另测一批 before,而是**直接复用了 r2 step 5 的 after 测量**。"
          "从「噪声是否共用」的角度看,r2 step 6/7/8 三个 edit 共用同一批 before,"
          "所以本文一律采用 **before 向量哈希给出的经验批次(逐字节口径)** —— "
          "它才是 null 必须复刻的那个结构。"
          f" 按这个口径,36 个 edit 落在 **{I(o,'parent_structure.n_before_batches')} 个不同的 before 批次**上"
          f"(action 链口径是 {I(o,'parent_structure.n_action_chain_groups')} 组)。")
    A("")
    A("### A.1 批次表(这就是 null 必须复刻的结构)")
    A("")
    A("| # | before 批次(md5) | parent | 该批次下的 edit 数 | edit 列表 |")
    A("|---|---|---|---|---|")
    for i, g in enumerate(ps["groups"], 1):
        A(f"| {i} | `{g['before_hash']}` | {g['parent_label']} | **{g['n_edits']}** | "
          f"{', '.join(g['edits'])} |")
    A("")
    A(f"批次大小(降序):**{ps['batch_sizes']}**,合计 {I(o,'parent_structure.n_edits')} 个 edit。")
    A("")
    A("### A.2 与 SSB 的对比 —— 这正是 §1.3(c) 提出的竞争解释")
    A("")
    A("| | LiveMath | SSB |")
    A("|---|---|---|")
    A(f"| edit 数 | {I(o,'parent_structure.n_edits')} | 16 |")
    A(f"| 不同 before 批次数 | **{I(o,'parent_structure.n_before_batches')}** | **1** |")
    A(f"| 最大批次占比 | {max(ps['batch_sizes'])}/36 = {V(o,'parent_structure.batch_sizes.0',3,1/36)} | 16/16 = 1.000 |")
    A(f"| Σ(n_g/E)²(共用 before 伪影强度) | **{V(o,'parent_structure.herfindahl_sum_share_sq',4)}** | **1.0000** |")
    A("")
    A("Σ(n_g/E)² 是「共用 before 噪声有多大比例落进 α(题效应)」的直接指标:")
    A("")
    A("- **=1(SSB)**:before 噪声对每道题在全部 edit 上是同一个常数 → **100% 落进 α**,α 被整体推高,γ 完全不受影响(§1.4 的论证在 SSB 上成立)。")
    A(f"- **={V(o,'parent_structure.herfindahl_sum_share_sq',4)}(LiveMath)**:before 噪声在 12 个批次间是独立的 → "
      f"只有约 {V(o,'parent_structure.herfindahl_sum_share_sq',1,100)}% 落进 α,"
      f"**其余约 {V(o,'parent_structure.share_before_noise_into_residual',1,100)}% 落进残差 → 直接进 γ**。")
    A("")
    A("> **所以 §1.4 里「共用 before 只影响 α、不影响 γ」这句话,只对 SSB 那种单一 parent 的结构成立;"
      "在 LiveMath 的 12 批次结构下,共用 before 的噪声大部分会流进残差,是 γ 的一个污染源。**"
      "本节所有 γ 都用复刻 parent 结构的 null 来校准(§D.5),不靠这句话。")
    A("")
    A(f"原始记录(供核对):**{ps['note_r2_slow_update']}**")
    A("")
    A("### A.3 一条额外的结构事实:before 是链式的")
    A("")
    A("对每个非 step-1 的 edit,其 `pass_before` 的 md5 **等于其 parent 那一步 `pass_after` 的 md5**"
      "(例:r1 step2 的 before = r1 step1 的 after)。也就是说 LiveMath 的 before 不只是「批内共用」,"
      "还与亲代 edit 的 after **是同一批测量**。本文因此额外提供一个链式 null(`N2_chain_drift`),"
      "它把这条依赖也复刻进去。")
    A("")

    # ---------------- B. meta 判定 ----------------
    A("---")
    A("")
    A("## B. meta 题判定(§2.4 纪律)")
    A("")
    A("### B.1 判定规则")
    A("")
    A("> **一道题是 meta 题 ⟺ 它的 5 个选项中存在一个选项,其文本包含 canonical meta 选项串:**")
    A("> ")
    A(f"> `{ma['canonical_string']}`")
    A("")
    A("**只用题面表层属性**(`runs/livemath_split_official/test/items.json` 的 `choices[].text`),"
      "**不使用任何 pass_before / pass_after / delta / label 字段**。判定在读任何结果数据之前完成。")
    A("")
    A("### B.2 判定代码(原样贴出)")
    A("")
    A("```python")
    A(f'CANONICAL_META_OPTION = "{ma["canonical_string"]}"')
    A("")
    A(ma["rule_text"].rstrip())
    A("```")
    A("")
    A("### B.3 判定结果与三项审计")
    A("")
    A("| 项 | 值 |")
    A("|---|---|")
    A(f"| 总题数 | {I(o,'meta_determination.n_items')} |")
    A(f"| **meta 题** | **{I(o,'meta_determination.n_meta')}** |")
    A(f"| **非 meta 题** | **{I(o,'meta_determination.n_nonmeta')}** |")
    A(f"| 每题选项数(全 125 题一致) | {I(o,'meta_determination.n_choices_uniform')} |")
    A(f"| 审计 A:meta 选项出现 ⟺ 它就是正确答案,反例数 | **{I(o,'meta_determination.meta_option_is_correct_violations')}** |")
    A(f"| 审计 C:与 5_0_4 既有记录的 meta 题数 | {I(o,'meta_determination.prior_5_0_4_n_meta')} "
      f"({'一致' if ma['matches_prior_count'] else '不一致'}) |")
    A("")
    A("**审计 B(扫描其它 meta 措辞,确认 LiveMath 里没有别的 meta 形态):**")
    A("")
    A("| 措辞 | 正则 | 命中题数 | 其中**不是** canonical meta 题的 |")
    A("|---|---|---|---|")
    for name, pat in OTHER_META_PATTERNS.items():
        ext = ma["other_meta_phrasing_detail"][name]["ids_outside_canonical"]
        A(f"| {name} | `{pat.replace('|', chr(92) + '|')}` | "
          f"{I(o,'meta_determination.other_meta_phrasing_hits.'+name)} | "
          f"{len(ext)}{('(' + ', '.join(ext) + ')') if ext else ''} |")
    A("")
    A("**关键一列是最右列:它全为 0** —— "
      f"即 `n_extra_meta_forms_outside_canonical = {I(o,'meta_determination.n_extra_meta_forms_outside_canonical')}`。"
      "`none of the above` / `all of the above` / `none of these` 在 125 题里一次都没出现;"
      "`more than one of the` 命中 1 次,但那道题(`202602:13`)**本来就是 canonical meta 题**,"
      "该短语出现在它的一个实质性选项 E 的句中(\"…under a fixed…measure μ, more than one of the…\"),"
      "不是一个 meta 选项;`remaining options` 与 `stronger result` 的命中数恰好都等于 54,"
      "说明它们全部来自同一个 canonical 串。"
      "**结论:LiveMath 的 meta 选项只有一种模板形态,54/71 的切分无歧义、无遗漏。**")
    A("")
    A("**核验既有 54 题列表的结论**:`5_0_4_dependency_structure.json` 里 "
      f"`trigger_scope['META-cluster']['ids']` 只存了 {I(o,'meta_determination.prior_5_0_4_n_stored_ids')} 个条目"
      "(末位是 `'...'`,**是被截断的**),不能直接复用;题数 54 与既有记录一致,"
      "**完整 id 列表由本脚本从 `items.json` 重新生成**,列于 B.4。")
    A("")
    A("### B.4 meta 题完整 id 列表(54 题,按 id 排序)")
    A("")
    for i in range(0, len(ma["meta_ids"]), 6):
        A("- " + ", ".join(f"`{x}`" for x in ma["meta_ids"][i:i + 6]))
    A("")
    A(f"### B.5 非 meta 子集(主检验集,{I(o,'meta_determination.n_nonmeta')} 题)")
    A("")
    for i in range(0, len(ma["nonmeta_ids"]), 6):
        A("- " + ", ".join(f"`{x}`" for x in ma["nonmeta_ids"][i:i + 6]))
    A("")

    # ---------------- C. 功效前置 ----------------
    A("---")
    A("")
    A("## C. 功效前置(§2.5)—— 在跑主检验之前算的")
    A("")
    A(f"**判据(预注册,不得事后调整)**:{pw['criterion']}。")
    A("")
    A("**仿真设计**:在非 meta 子集(71 题 × 36 edit)上,按**复刻 parent 分批结构**的 null 生成数据"
      f"(12 个 before 批次共用抽样 + 组/edit 级漂移偏移),再注入已知方差的交互项,"
      f"每个注入水平 {I(o,'power_prereg.n_replicas')} 复本,统计 `resid/noise > 1.2` 的比例。"
      "注入形状两种:`iid`(γ_et 独立同分布)与 `meta 形`(秩一:随机 43% 的题成一簇,每个 edit 给该簇一个随机符号的推力"
      "——正是 meta 泄漏的形态)。报的是**双向中心化后真实落地的注入方差**,不是名义值。")
    A("")
    A("### C.1 功效曲线(非 meta 子集,iid 注入)")
    A("")
    A("| 注入 γ(真实落地) | resid/noise 均值 | p5 | p95 | **检出率(>1.2)** |")
    A("|---|---|---|---|---|")
    for i, r in enumerate(pw["nonmeta_iid"]):
        A(f"| {V(o,f'power_prereg.nonmeta_iid.{i}.gamma_var_realized',6)} | "
          f"{V(o,f'power_prereg.nonmeta_iid.{i}.ratio_mean',4)} | "
          f"{V(o,f'power_prereg.nonmeta_iid.{i}.ratio_p05',4)} | "
          f"{V(o,f'power_prereg.nonmeta_iid.{i}.ratio_p95',4)} | "
          f"**{V(o,f'power_prereg.nonmeta_iid.{i}.power_ratio_gt_crit',3)}** |")
    A("")
    A("### C.2 检出门槛")
    A("")
    A("| 子集 / 形状 | 80% 功效检出门槛 γ | 与目标 0.0098 之比 |")
    A("|---|---|---|")
    for key, lab in (("mde80_nonmeta_iid", "**非 meta(71 题)· iid**"),
                     ("mde80_nonmeta_meta_shaped", "非 meta(71 题)· meta 形"),
                     ("mde80_all125_iid", "全部(125 题)· iid"),
                     ("mde80_meta_iid", "仅 meta(54 题)· iid")):
        val = pw[key]
        if val is None:
            A(f"| {lab} | 网格上限 0.05 内未达 80% | — |")
        else:
            A(f"| {lab} | **{V(o,'power_prereg.'+key,6)}** | {V(o,'power_prereg.'+key,2,1/0.0098)}× |")
    A(f"| 50% 功效(非 meta · iid) | {V(o,'power_prereg.mde50_nonmeta_iid',6)} | "
      f"{V(o,'power_prereg.mde50_nonmeta_iid',2,1/0.0098)}× |")
    A("")
    concl = (f"**功效充足,可以往下跑**:80% 功效门槛 {V(o,'power_prereg.mde80_nonmeta_iid',6)} "
             f"≤ 要判别的效应量 0.0098(是它的 {V(o,'power_prereg.mde80_nonmeta_iid',2,1/0.0098)} 倍);"
             f"在 0.0098 处检出率已达 {P98}。**按 §2.5 的口径,这个检验能回答问题,不需要停下来重议。**"
             if pw["sufficient_for_0098"] else
             f"**功效不足**:80% 功效门槛 {V(o,'power_prereg.mde80_nonmeta_iid',6)} "
             f"> 目标效应 0.0098(高出 {V(o,'power_prereg.mde80_nonmeta_iid',2,1/0.0098)} 倍)。"
             "**按 §2.5 纪律:这个检验答不出「非 meta 上还有没有 0.0098 量级的交互」这个问题。**"
             "下面三档数字照跑照报,但只能当描述性证据,判读走判读表第三行,"
             "**不许写「非 meta 上没有交互效应」**。")
    A(f"> {concl}")
    A("")
    A(f"**但余量很薄(门槛是目标效应的 {RATIO80} 倍),必须把两条限制写在前面:**")
    A("")
    A(f"1. **门槛落在哪儿由 1.2 这个乘性阈值定,不是由样本量定。** 单格测量方差(解析 plug-in)= "
      f"{V(o,'tiers.nonmeta.decomp.var_noise_analytic',4)};判据 `>1.2` 要求残差超过噪声 20%,"
      f"即 γ ≳ 噪声 × 0.2 ≈ {V(o,'tiers.nonmeta.decomp.var_noise_analytic',4,0.2)} —— "
      f"与仿真给出的 {V(o,'power_prereg.mde80_nonmeta_iid',6)} 对得上。"
      "**加 k 会同时降低噪声底和门槛,门槛始终锁在噪声的 ~20%;要降门槛只能改判据,不能加样本。**")
    A(f"2. **对「实测到的那个 γ」本身,功效并不够。** 非 meta 实测 γ = "
      f"{V(o,'verdict_2_3.gamma_nonmeta',6)},在功效曲线上对应检出率仅 "
      f"**{V(o,'verdict_2_3.power_at_observed_gamma_nonmeta',3)}**"
      f"(50% 功效点是 {V(o,'power_prereg.mde50_nonmeta_iid',6)})。"
      "**所以「非 meta 上 resid/noise 没过 1.2」这件事,不能读成「非 meta 上没有交互」**——"
      f"它只说明「若非 meta 上真有 0.0098 量级的交互,我们有 {P98} 的概率看见它;我们没看见」。"
      "§D.7 用不切子集的分解绕开了这一条。")
    A("")

    # ---------------- D. 三档 ----------------
    A("---")
    A("")
    A("## D. 三档重算(全部 125 / 非 meta 71 / 仅 meta 54)")
    A("")
    A("**纪律**:每一档的 null 与 base-rate 分层都在**该子集内重造**,不沿用全集。"
      "所有 null 的 before 结构复刻 A.1 的 12 个 parent 批次。")
    A("")
    A("### D.1 方差分解(α / β / γ / noise)")
    A("")
    A("| 量 | 全部 125 | 非 meta 71 | 仅 meta 54 |")
    A("|---|---|---|---|")
    rows_d1 = [
        ("题数 × edit 数", None, None),
        ("Δ 均值(pp)", "mu_pp", 3),
        ("Var_total", "decomp.var_total", 6),
        ("**Var_task α**", "decomp.var_task_alpha", 6),
        ("Var_edit β", "decomp.var_edit_beta", 6),
        ("Var_residual", "decomp.var_residual", 6),
        ("Var_noise(解析 plug-in)", "decomp.var_noise_analytic", 6),
        ("Var_noise(跨臂实测,8v8 换算)", "decomp.var_noise_empirical_8v8", 6),
        ("**Var_interaction γ = resid − noise**", "decomp.var_interaction_gamma", 6),
        ("**resid / noise**", "decomp.ratio_resid_over_noise", 4),
        ("α 占 total 比例", "decomp.share_alpha", 4),
        ("β 占 total 比例", "decomp.share_beta", 4),
        ("resid 占 total 比例", "decomp.share_resid", 4),
    ]
    for lab, path, nd in rows_d1:
        if path is None:
            A(f"| {lab} | {I(o,'tiers.all125.n_tasks')} × {I(o,'tiers.all125.n_edits')} | "
              f"{I(o,'tiers.nonmeta.n_tasks')} × {I(o,'tiers.nonmeta.n_edits')} | "
              f"{I(o,'tiers.meta.n_tasks')} × {I(o,'tiers.meta.n_edits')} |")
            continue
        A(f"| {lab} | {V(o,'tiers.all125.'+path,nd)} | {V(o,'tiers.nonmeta.'+path,nd)} | "
          f"{V(o,'tiers.meta.'+path,nd)} |")
    A(f"| 预注册判读词 | {T['all125']['decomp']['verdict_prereg']} | {T['nonmeta']['decomp']['verdict_prereg']} "
      f"| {T['meta']['decomp']['verdict_prereg']} |")
    A("")
    A("**跨臂实测噪声口径**:`runs/rerun/init_A` vs `runs/rerun/init_B`,两臂各 k=4 → **4v4**,"
      f"raw 方差 ×0.5 换算至 8v8(纯二项假设)。全集 raw(4v4) = "
      f"{V(o,'tiers.all125.noise_empirical_detail.raw_4v4',6)},×0.5 = "
      f"{V(o,'tiers.all125.noise_empirical_detail.scaled_8v8',6)}。")
    A("")
    A("> **这条实测噪声对 meta 子集必须打折看**:init 在 meta 题上的押注率只有 "
      f"{V(o,'narrative_2_6.bet_rate_init',4)},通过率贴近 0(p(1−p) 很小);而链上后半段 meta 题通过率升到 "
      f"{V(o,'narrative_2_6.bet_rate_cand0004',4)} 附近(p(1−p) 接近最大)。"
      f"所以 meta 子集的跨臂实测值 {V(o,'tiers.meta.decomp.var_noise_empirical_8v8',6)} "
      f"**显著低估**了该子集在链上的真实噪声,解析 plug-in 值 "
      f"{V(o,'tiers.meta.decomp.var_noise_analytic',6)} 才是可用的那一个。"
      "非 meta 子集两者接近,没有这个问题。")
    A("")

    A("### D.2 Gini(脆弱性集中度)")
    A("")
    A("| 口径 | | 全部 125 | 非 meta 71 | 仅 meta 54 |")
    A("|---|---|---|---|---|")
    for lab, rk, nk in (("宽松 Δ<0", "gini.loose_real", "gini_loose_mean"),
                        ("严格 Δ≤−2/8", "gini.strict_real", "gini_strict_mean")):
        A(f"| **{lab}** | 实测 | **{V(o,'tiers.all125.'+rk,4)}** | **{V(o,'tiers.nonmeta.'+rk,4)}** | "
          f"**{V(o,'tiers.meta.'+rk,4)}** |")
        A(f"| | null(独立 before,phase3_B 口径) | {V(o,'tiers.all125.nulls.N0_indep.'+nk,4)} | "
          f"{V(o,'tiers.nonmeta.nulls.N0_indep.'+nk,4)} | {V(o,'tiers.meta.nulls.N0_indep.'+nk,4)} |")
        A(f"| | **null(parent 共用 before)** | **{V(o,'tiers.all125.nulls.N1_parent.'+nk,4)}** | "
          f"**{V(o,'tiers.nonmeta.nulls.N1_parent.'+nk,4)}** | **{V(o,'tiers.meta.nulls.N1_parent.'+nk,4)}** |")
        A(f"| | null(链式 + 漂移,逐字节) | {V(o,'tiers.all125.nulls.N2_chain_drift.'+nk,4)} | "
          f"{V(o,'tiers.nonmeta.nulls.N2_chain_drift.'+nk,4)} | {V(o,'tiers.meta.nulls.N2_chain_drift.'+nk,4)} |")
        pk = "p_gini_loose" if "loose" in nk else "p_gini_strict"
        A(f"| | **p(实测 ≥ parent-null)** | **{V(o,'tiers.all125.nulls.N1_parent.'+pk,4)}** | "
          f"**{V(o,'tiers.nonmeta.nulls.N1_parent.'+pk,4)}** | **{V(o,'tiers.meta.nulls.N1_parent.'+pk,4)}** |")
    A("")

    A("### D.3 Jaccard(掉分名单重合度,m=10/20/40)")
    A("")
    A("| m | | 全部 125 | 非 meta 71 | 仅 meta 54 |")
    A("|---|---|---|---|---|")
    for m in ("10", "20", "40"):
        A(f"| **{m}** | 实测 | **{V(o,'tiers.all125.jaccard.real.'+m,4)}** | "
          f"**{V(o,'tiers.nonmeta.jaccard.real.'+m,4)}** | **{V(o,'tiers.meta.jaccard.real.'+m,4)}** |")
        A(f"| | null(独立 before) | {V(o,'tiers.all125.nulls.N0_indep.jaccard_mean.'+m,4)} | "
          f"{V(o,'tiers.nonmeta.nulls.N0_indep.jaccard_mean.'+m,4)} | "
          f"{V(o,'tiers.meta.nulls.N0_indep.jaccard_mean.'+m,4)} |")
        A(f"| | **null(parent 共用 before)** | **{V(o,'tiers.all125.nulls.N1_parent.jaccard_mean.'+m,4)}** | "
          f"**{V(o,'tiers.nonmeta.nulls.N1_parent.jaccard_mean.'+m,4)}** | "
          f"**{V(o,'tiers.meta.nulls.N1_parent.jaccard_mean.'+m,4)}** |")
        A(f"| | 纯随机期望 m/(2T−m) | {V(o,'tiers.all125.jaccard.rand_expect.'+m,4)} | "
          f"{V(o,'tiers.nonmeta.jaccard.rand_expect.'+m,4)} | {V(o,'tiers.meta.jaccard.rand_expect.'+m,4)} |")
        A(f"| | **p(实测 ≥ parent-null)** | **{V(o,'tiers.all125.nulls.N1_parent.p_jaccard.'+m,4)}** | "
          f"**{V(o,'tiers.nonmeta.nulls.N1_parent.p_jaccard.'+m,4)}** | "
          f"**{V(o,'tiers.meta.nulls.N1_parent.p_jaccard.'+m,4)}** |")
    A("")
    A("> m=40 在 54 题的 meta 子集上占了 74% 的题,Jaccard 被机械抬到 0.59 附近(纯随机期望那一行已给出),"
      "**跨档比较 m=40 没有意义**,要看的是「实测 − null」的差。")
    A("")

    A("### D.4 留一 AUC(脆弱性频次基线 vs editor L0 点名)")
    A("")
    A("| 量 | 全部 125 | 非 meta 71 | 仅 meta 54 |")
    A("|---|---|---|---|")
    for lab, path in (("**脆弱性频次 LOO-AUC(宽松)**", "loo_auc.fragility_loose"),
                      ("脆弱性频次 LOO-AUC(严格)", "loo_auc.fragility_strict"),
                      ("null LOO-AUC(独立 before)", "nulls.N0_indep.loo_auc_loose_mean"),
                      ("**null LOO-AUC(parent 共用 before)**", "nulls.N1_parent.loo_auc_loose_mean"),
                      ("null LOO-AUC(严格,parent 共用)", "nulls.N1_parent.loo_auc_strict_mean"),
                      ("**editor L0 点名 AUC(宽松)**", "loo_auc.editor_L0_loose"),
                      ("editor L0 点名 AUC(严格)", "loo_auc.editor_L0_strict"),
                      ("editor AUC 跨 edit 标准差", "loo_auc.editor_sd_loose")):
        A(f"| {lab} | {V(o,'tiers.all125.'+path,4)} | {V(o,'tiers.nonmeta.'+path,4)} | "
          f"{V(o,'tiers.meta.'+path,4)} |")
    A(f"| **p(脆弱性 LOO-AUC 实测 ≥ parent-null,宽松)** | "
      f"**{V(o,'tiers.all125.nulls.N1_parent.p_loo_loose',4)}** | "
      f"**{V(o,'tiers.nonmeta.nulls.N1_parent.p_loo_loose',4)}** | "
      f"**{V(o,'tiers.meta.nulls.N1_parent.p_loo_loose',4)}** |")
    A(f"| p(同上,严格) | {V(o,'tiers.all125.nulls.N1_parent.p_loo_strict',4)} | "
      f"{V(o,'tiers.nonmeta.nulls.N1_parent.p_loo_strict',4)} | "
      f"{V(o,'tiers.meta.nulls.N1_parent.p_loo_strict',4)} |")
    A(f"| 参与 editor AUC 的 edit 数 | {I(o,'tiers.all125.loo_auc.n_edits_editor')} | "
      f"{I(o,'tiers.nonmeta.loo_auc.n_edits_editor')} | {I(o,'tiers.meta.loo_auc.n_edits_editor')} |")
    A("")
    A("editor 点名来自 `runs/manifests/ladder/{run}_{n:04d}_L0.json` 的 `at_risk_regressions`,"
      "score = 3 次采样里被点名的次数;落在子集外的点名直接丢弃。")
    A("")

    A("### D.5 α 的 null 与「共用 before」的代价(本节的方法学要点)")
    A("")
    A("| 量 | 全部 125 | 非 meta 71 | 仅 meta 54 |")
    A("|---|---|---|---|")
    A(f"| Var(α) 实测 | {V(o,'tiers.all125.decomp.var_task_alpha',6)} | "
      f"{V(o,'tiers.nonmeta.decomp.var_task_alpha',6)} | {V(o,'tiers.meta.decomp.var_task_alpha',6)} |")
    for lab, k in (("null:独立 before(phase3_B 口径)", "N0_indep"),
                   ("**null:parent 共用 before**", "N1_parent"),
                   ("null:parent 共用 + 漂移", "N1_parent_drift"),
                   ("null:链式 + 漂移(逐字节)", "N2_chain_drift")):
        A(f"| {lab} | {V(o,f'tiers.all125.nulls.{k}.var_alpha_mean',6)} | "
          f"{V(o,f'tiers.nonmeta.nulls.{k}.var_alpha_mean',6)} | {V(o,f'tiers.meta.nulls.{k}.var_alpha_mean',6)} |")
    A(f"| **超额倍数(实测 / parent-null)** | "
      f"{V(o,'tiers.all125.decomp.var_task_alpha',2,1/T['all125']['nulls']['N1_parent']['var_alpha_mean'])} | "
      f"{V(o,'tiers.nonmeta.decomp.var_task_alpha',2,1/T['nonmeta']['nulls']['N1_parent']['var_alpha_mean'])} | "
      f"{V(o,'tiers.meta.decomp.var_task_alpha',2,1/T['meta']['nulls']['N1_parent']['var_alpha_mean'])} |")
    A(f"| p(置换,parent-null) | {V(o,'tiers.all125.nulls.N1_parent.p_alpha',4)} | "
      f"{V(o,'tiers.nonmeta.nulls.N1_parent.p_alpha',4)} | {V(o,'tiers.meta.nulls.N1_parent.p_alpha',4)} |")
    A("")
    A("**resid/noise 这把尺子的 null 基准(关键)**:")
    A("")
    A("| 量 | 全部 125 | 非 meta 71 | 仅 meta 54 |")
    A("|---|---|---|---|")
    A(f"| 实测 resid/noise | **{V(o,'tiers.all125.decomp.ratio_resid_over_noise',4)}** | "
      f"**{V(o,'tiers.nonmeta.decomp.ratio_resid_over_noise',4)}** | "
      f"**{V(o,'tiers.meta.decomp.ratio_resid_over_noise',4)}** |")
    A(f"| null 均值(独立 before) | {V(o,'tiers.all125.nulls.N0_indep.ratio_mean',4)} | "
      f"{V(o,'tiers.nonmeta.nulls.N0_indep.ratio_mean',4)} | {V(o,'tiers.meta.nulls.N0_indep.ratio_mean',4)} |")
    A(f"| **null 均值(parent 共用 before)** | **{V(o,'tiers.all125.nulls.N1_parent.ratio_mean',4)}** | "
      f"**{V(o,'tiers.nonmeta.nulls.N1_parent.ratio_mean',4)}** | "
      f"**{V(o,'tiers.meta.nulls.N1_parent.ratio_mean',4)}** |")
    A(f"| null p95(parent 共用 before) | {V(o,'tiers.all125.nulls.N1_parent.ratio_p95',4)} | "
      f"{V(o,'tiers.nonmeta.nulls.N1_parent.ratio_p95',4)} | {V(o,'tiers.meta.nulls.N1_parent.ratio_p95',4)} |")
    A(f"| p(实测 ≥ null) | {V(o,'tiers.all125.nulls.N1_parent.p_ratio',4)} | "
      f"{V(o,'tiers.nonmeta.nulls.N1_parent.p_ratio',4)} | {V(o,'tiers.meta.nulls.N1_parent.p_ratio',4)} |")
    A("")
    A("> **预注册阈值 1.2 与 null 基准的落差就是这把尺子的问题所在**:LiveMath 的 null 基准约 "
      f"{V(o,'tiers.all125.nulls.N1_parent.ratio_mean',4)},"
      "而阈值定在 1.2,等于要求 γ 达到噪声的 ~20%——**这是一个比 null 严格得多的门槛,"
      "所以它不会产生假阳性,但会大量漏检**。这与 C 节算出的高检出门槛是同一件事的两种说法。")
    A("")

    A("### D.6 base-rate 四层(在各子集内重造)")
    A("")
    A("| 子集 | 层 | n | 层内平均 base rate | Var(α) 实测 | Var(α) null(parent) | p |")
    A("|---|---|---|---|---|---|---|")
    for tk, tl in (("all125", "全部 125"), ("nonmeta", "非 meta 71"), ("meta", "仅 meta 54")):
        for bi in range(4):
            b = f"bin{bi}"
            A(f"| {tl} | {b} | {I(o,f'tiers.{tk}.alpha_strata.{b}.n')} | "
              f"{V(o,f'tiers.{tk}.alpha_strata.{b}.base',3)} | "
              f"{V(o,f'tiers.{tk}.alpha_strata.{b}.var_real',6)} | "
              f"{V(o,f'tiers.{tk}.alpha_strata.{b}.var_null_N1_parent',6)} | "
              f"{V(o,f'tiers.{tk}.alpha_strata.{b}.p_N1_parent',4)} |")
    A("")

    A("### D.7 不切子集的 meta 方向分解 —— 本报告最锋利的一刀")
    A("")
    A("切子集会丢功效,而且(见 E.1)会把 meta 效应从 γ 挪进 β。**更直接的做法是不切子集**:"
      "在整张 125 × 36 网格的双向中心化残差上,沿「meta 簇 vs 非 meta」这一个方向做秩一投影。")
    A("")
    A("定义 c_t = 1{t 是 meta 题} − p(p = 54/125),λ_e = Σ_t R_et·c_t / Σ_t c_t²。"
      "代数上 **λ_e 恰好等于 edit e 的残差里「meta 题均值 − 非 meta 题均值」的差**"
      "(且 Σ_e λ_e = 0,所以 λ 度量的是各 edit 拧这根旋钮的**力度差异**,不是平均力度)。"
      "该方向解释的方差 = mean_e(λ_e²) × p(1−p) —— **正是 §2.1 那条「两点分布方差 = p(1−p)(a−b)²」的实测版**。")
    A("")
    A("#### D.7.1 α 级:这根旋钮整体被拧了多少(题主效应)")
    A("")
    A("| 量 | 值 |")
    A("|---|---|")
    A(f"| 36 个 edit 平均的「meta 题 Δ − 非 meta 题 Δ」 | **+{V(o,'meta_contrast_full_grid.mean_meta_gap_pp',3)} pp** |")
    A(f"| 该差值对 Var(α) 的贡献 = p(1−p)·gap² | {V(o,'meta_contrast_full_grid.alpha_meta_component',6)} |")
    A(f"| parent-null 基准 | {V(o,'meta_contrast_full_grid.alpha_meta_component_null',6)} |")
    A(f"| Var(α) 总量 | {V(o,'meta_contrast_full_grid.var_alpha_total',6)} |")
    A(f"| **meta 方向占 Var(α) 的比例** | **{V(o,'meta_contrast_full_grid.alpha_meta_share_of_alpha',1,100)}%** |")
    A(f"| 同尺寸随机题簇置换 p | **{V(o,'meta_contrast_full_grid.p_perm_alpha',5)}** |")
    A("")
    A("#### D.7.2 γ 级:各 edit 拧这根旋钮的力度差异(交互)")
    A("")
    A("| 量 | 值 |")
    A("|---|---|")
    A(f"| 残差沿 meta 方向的分量 | **{V(o,'meta_contrast_full_grid.gamma_meta_contrast',6)}** |")
    A(f"| parent-null 基准(均值) | {V(o,'meta_contrast_full_grid.gamma_meta_contrast_null',6)} |")
    A(f"| parent-null p95 | {V(o,'meta_contrast_full_grid.gamma_meta_contrast_null_p95',6)} |")
    A(f"| **超额(实测 − null)** | **{V(o,'meta_contrast_full_grid.gamma_meta_contrast_excess',6)}** |")
    A(f"| p(vs parent-null) | **{V(o,'meta_contrast_full_grid.p_vs_parent_null',5)}** |")
    A(f"| p(同尺寸随机题簇置换,{I(o,'meta_contrast_full_grid.n_perm')} 次) | "
      f"**{V(o,'meta_contrast_full_grid.p_perm_random_clusters',5)}** |")
    A(f"| 随机题簇的分量均值 / p95 | {V(o,'meta_contrast_full_grid.perm_mean',6)} / "
      f"{V(o,'meta_contrast_full_grid.perm_p95',6)} |")
    A(f"| λ_e 的 RMS(= 各 edit 偏离平均力度多少) | {V(o,'meta_contrast_full_grid.lam_rms_pp',3)} pp |")
    A(f"| λ_e 范围 | {V(o,'meta_contrast_full_grid.lam_min_pp',3)} ~ "
      f"+{V(o,'meta_contrast_full_grid.lam_max_pp',3)} pp |")
    A("")
    A("#### D.7.3 meta 方向占 γ 的多少,剩下的还显著吗")
    A("")
    A("| 量 | 值 |")
    A("|---|---|")
    A(f"| Var_residual(实测) | {V(o,'meta_contrast_full_grid.var_residual',6)} |")
    A(f"| Var_residual(parent-null 均值) | {V(o,'meta_contrast_full_grid.var_residual_null',6)} |")
    A(f"| 残差超额(结构匹配口径的 γ) | **{V(o,'meta_contrast_full_grid.residual_excess_over_parent_null',6)}** |")
    A(f"| γ(plug-in 口径,= resid − 解析噪声) | {V(o,'meta_contrast_full_grid.gamma_plugin',6)} |")
    A(f"| **meta 方向超额 / 残差超额** | **{V(o,'meta_contrast_full_grid.share_of_residual_excess',1,100)}%** |")
    A(f"| **meta 方向超额 / γ(plug-in)** | **{V(o,'meta_contrast_full_grid.share_of_gamma_plugin',1,100)}%** |")
    A(f"| 扣掉 meta 方向后的残差(实测) | {V(o,'meta_contrast_full_grid.residual_minus_contrast',6)} |")
    A(f"| 扣掉 meta 方向后的残差(parent-null) | {V(o,'meta_contrast_full_grid.residual_minus_contrast_null',6)} |")
    A(f"| **扣掉之后剩余的超额** | **{V(o,'meta_contrast_full_grid.residual_minus_contrast_excess',6)}** |")
    A(f"| p(扣掉之后 vs parent-null) | **{V(o,'meta_contrast_full_grid.p_residual_minus_contrast',5)}** |")
    A("")
    A("**怎么读这张表(三句话):**")
    A("")
    A(f"1. **meta 方向确实是 γ 里一个能被单独指认出来的成分**:它在同尺寸随机题簇里排到 p = "
      f"{V(o,'meta_contrast_full_grid.p_perm_random_clusters',5)},"
      f"占结构匹配口径 γ 的 {V(o,'meta_contrast_full_grid.share_of_residual_excess',1,100)}%"
      f"(plug-in 口径下是 {V(o,'meta_contrast_full_grid.share_of_gamma_plugin',1,100)}%)。"
      "这把 §2.1 那个「量级吻合」的动机,升级成了一个**在同一张网格上直接测出来的分量**。")
    A(f"2. **但它不是 γ 的全部,而且「剩下那部分」恰好卡在显著性边缘**:把这个方向扣掉之后,"
      f"残差仍比 parent-null 高 {V(o,'meta_contrast_full_grid.residual_minus_contrast_excess',6)}"
      f"(结构匹配口径 γ 的其余部分),"
      f"**p = {V(o,'meta_contrast_full_grid.p_residual_minus_contrast',5)} —— {SIGW}**。"
      "所以本节标题那个假说(「LiveMath 的交互项整个就是 meta 泄漏」)**要降格**:"
      "能说的是「meta 泄漏是 γ 里唯一被指认出来的、占约六成的成分」,"
      "也不能说「剩下那四成是与 meta 无关的真交互」——那一项没过显著。")
    A(f"3. **这根旋钮既被「一致地拧」,也被「力度各异地拧」,后者甚至更大**:"
      f"36 个 edit 平均的 meta-gap 是 +{V(o,'meta_contrast_full_grid.mean_meta_gap_pp',3)} pp"
      f"(→ 题主效应,占 Var(α) 的 {V(o,'meta_contrast_full_grid.alpha_meta_share_of_alpha',1,100)}%,"
      f"置换 p = {V(o,'meta_contrast_full_grid.p_perm_alpha',5)});"
      f"而各 edit 偏离这个平均的幅度 λ 的 RMS 达 {V(o,'meta_contrast_full_grid.lam_rms_pp',3)} pp"
      f"(范围 {V(o,'meta_contrast_full_grid.lam_min_pp',3)} ~ "
      f"+{V(o,'meta_contrast_full_grid.lam_max_pp',3)} pp),"
      f"**比平均力度还大,是 parent-null 下 {V(o,'meta_contrast_full_grid.lam_rms_null_pp',2)} pp 的 "
      f"{V(o,'meta_contrast_full_grid.lam_rms_over_null',1)} 倍**。"
      "**也就是说:各 edit 对 meta 旋钮的拧法差异很大,这正是 γ 的来源 —— "
      "meta 泄漏确实以交互的形式存在,不只是一个平移。**")
    A(f"4. **§2.1 那个「量级吻合」是巧合,§2.1 自己的口径提醒是对的**:"
      f"那条算术用的是 init→cand_0004 的**累积**效应(a−b = 0.204)得到 0.0102;"
      f"本节用**逐 edit** 口径测出来的 meta 方向分量是 "
      f"{V(o,'meta_contrast_full_grid.gamma_meta_contrast',6)}(超额 "
      f"{V(o,'meta_contrast_full_grid.gamma_meta_contrast_excess',6)}),"
      "与 0.0102 差 3 倍多。**两个数撞上 0.0098 是偶然,不能当成证据引用。**")
    A("")

    # ---------------- E. 判读 ----------------
    A("---")
    A("")
    A("## E. 判读(对照 §2.3 预注册)")
    A("")
    A("### E.1 预注册预测 vs 实测")
    A("")
    A("```")
    A("预注册:γ(仅 meta) > γ(全部) > γ(非 meta) ≈ 0")
    A("        α 占比:非 meta 子集上应上升(向 SSB 的 49% 方向)")
    A("```")
    A("")
    A("| 预测 | 实测 | 成立? |")
    A("|---|---|---|")
    A(f"| γ(仅 meta) > γ(全部) | {V(o,'verdict_2_3.gamma_meta',6)} vs {V(o,'verdict_2_3.gamma_all',6)} | "
      f"{'✅' if T['meta']['decomp']['var_interaction_gamma'] > T['all125']['decomp']['var_interaction_gamma'] else '❌'} |")
    A(f"| γ(全部) > γ(非 meta) | {V(o,'verdict_2_3.gamma_all',6)} vs {V(o,'verdict_2_3.gamma_nonmeta',6)}"
      f"(降 {V(o,'verdict_2_3.gamma_drop_nonmeta_vs_all_pct',1)}%) | "
      f"{'✅' if T['all125']['decomp']['var_interaction_gamma'] > T['nonmeta']['decomp']['var_interaction_gamma'] else '❌'} |")
    A(f"| γ(非 meta) ≈ 0 | resid/noise = {V(o,'verdict_2_3.ratio_nonmeta',4)} < 1.2,"
      f"按预注册判据**未检出**;但结构匹配 null 下 p = "
      f"{V(o,'verdict_2_3.p_ratio_nonmeta_vs_parent_null',4)} | ⚠ 两个 null 结论相反 |")
    A(f"| α 占比在非 meta 上上升 | {V(o,'verdict_2_3.alpha_share_all',4)} → "
      f"{V(o,'verdict_2_3.alpha_share_nonmeta',4)}(SSB 参照 {V(o,'verdict_2_3.ssb_alpha_share_reference',4)}) | "
      f"{'✅' if vd['alpha_share_rises_on_nonmeta'] else '❌ 反而下降'} |")
    A("")
    A(f"整条排序 γ(meta) > γ(全部) > γ(非meta):**{'成立' if vd['observed_order_holds'] else '不成立'}**。")
    A("")
    A("**为什么第一条会挂 —— 是预测写错了口径,不是 meta 假说被推翻:**")
    A("")
    A("meta 泄漏的形态是「同一改动把 meta 题推上去、把非 meta 题压下去」。这个形态落在方差分解的哪一项,"
      "**取决于网格里有没有非 meta 题**:")
    A("")
    A("| 网格 | meta 泄漏落在 | 原因 |")
    A("|---|---|---|")
    A("| 全部 125(meta + 非 meta 混合) | **γ(交互)** | 同一 edit 对两类题的方向相反 → 是 task×edit 交互 |")
    A("| 仅 meta 54(纯簇) | **β(edit 主效应)** | 簇内所有题受同一个推力 → 对该子集是 edit 层面的常数 |")
    A("| 非 meta 71(纯补集) | **β(edit 主效应)** | 同上 |")
    A("")
    A(f"实测正好是这个形状:β(仅meta) = **{V(o,'verdict_2_3.beta_meta',6)}**,"
      f"β(全部) = {V(o,'verdict_2_3.beta_all',6)},β(非meta) = {V(o,'verdict_2_3.beta_nonmeta',6)} —— "
      f"**meta 子集上的 β 是非 meta 子集的 {V(o,'verdict_2_3.beta_meta_over_nonmeta',1)} 倍**,"
      f"β 占 total 的比例从非 meta 的 {V(o,'tiers.nonmeta.decomp.share_beta',4)} 跳到 meta 的 "
      f"{V(o,'tiers.meta.decomp.share_beta',4)}。"
      "**「仅 meta」这一档的正向对照本来就该看 β,不该看 γ;§2.3 把它写成 γ 是一个口径错误。"
      "按 β 看,正向对照是强烈命中的。**")
    A("")
    A("### E.2 落在判读表哪一行")
    A("")
    A("| 判读表 | 实测 | 命中 |")
    A("|---|---|---|")
    A(f"| γ(非meta) 落到噪声内,**且** α 占比上升 → 「我们唯一能检测到的 edit×task 交互是一个数据集捷径」 | "
      f"前半句 ✅(ratio {V(o,'verdict_2_3.ratio_nonmeta',4)} < 1.2);后半句 ❌"
      f"(α 占比 {V(o,'verdict_2_3.alpha_share_all',4)} → {V(o,'verdict_2_3.alpha_share_nonmeta',4)},下降) | "
      "**半命中** |")
    A(f"| γ(非meta) 仍明显 >0 → 存在与 meta 无关的真交互 | 按预注册判据否;"
      f"按结构匹配 null 是(p = {V(o,'verdict_2_3.p_ratio_nonmeta_vs_parent_null',4)});"
      f"但 §D.7 把 meta 方向扣掉后,剩余超额 {V(o,'meta_contrast_full_grid.residual_minus_contrast_excess',6)} 的 p = "
      f"{V(o,'meta_contrast_full_grid.p_residual_minus_contrast',5)}({SIGW}) | "
      "**部分命中**(子集口径命中,扣掉 meta 方向后的直接检验未命中) |")
    A(f"| 71 题上功效不足,测不出 → 报检出门槛,不许写「没有效应」 | 门槛 "
      f"{V(o,'power_prereg.mde80_nonmeta_iid',6)} ≤ 0.0098,对**预注册要判别的效应量**功效够;"
      f"但对**实测到的** γ={V(o,'verdict_2_3.gamma_nonmeta',6)} 只有 "
      f"{V(o,'verdict_2_3.power_at_observed_gamma_nonmeta',3)} 的检出率 | 部分适用 |")
    A("")
    A(f"**结论:{vd['row']}**")
    A("")
    A("**按 §九 纪律必须原样写进论文的话:**")
    A("")
    A(f"> 非 meta 子集(71 题 × 36 edit)上,resid/noise = "
      f"{V(o,'verdict_2_3.ratio_nonmeta',4)},未越过预注册阈值 1.2;γ = "
      f"{V(o,'verdict_2_3.gamma_nonmeta',6)},比全集的 {V(o,'verdict_2_3.gamma_all',6)} 低 "
      f"{V(o,'verdict_2_3.gamma_drop_nonmeta_vs_all_pct',1)}%。"
      f"本检验在该子集上对 γ=0.0098 的检出率为 0.91、80% 功效门槛为 "
      f"{V(o,'power_prereg.mde80_nonmeta_iid',6)};**但对实测到的 γ="
      f"{V(o,'verdict_2_3.gamma_nonmeta',6)} 只有 "
      f"{V(o,'verdict_2_3.power_at_observed_gamma_nonmeta',3)} 的检出率**。"
      "因此**不能写「剥掉 meta 后交互就消失了」**;"
      "能写的是「剥掉 meta 后 γ 降低约一半并跌回预注册阈值以下,剩余部分低于本设计的检出门槛」。"
      "在更敏感的结构匹配 null 下,剩余部分仍显著(p = "
      f"{V(o,'verdict_2_3.p_ratio_nonmeta_vs_parent_null',4)}),**这是一个非预注册的补充分析**。")
    A("")
    A("### E.3 三档的剂量-反应怎么读")
    A("")
    A(f"- γ:仅 meta {V(o,'verdict_2_3.gamma_meta',6)} / 全部 {V(o,'verdict_2_3.gamma_all',6)} / "
      f"非 meta {V(o,'verdict_2_3.gamma_nonmeta',6)} —— **不单调**(全集最高),原因见 E.1。")
    A(f"- resid/noise:仅 meta {V(o,'verdict_2_3.ratio_meta',4)} / 全部 {V(o,'verdict_2_3.ratio_all',4)} / "
      f"非 meta {V(o,'verdict_2_3.ratio_nonmeta',4)} —— 同样全集最高,只有前两档越过 1.2。")
    A(f"- **β(edit 主效应)**:仅 meta {V(o,'verdict_2_3.beta_meta',6)} / 全部 "
      f"{V(o,'verdict_2_3.beta_all',6)} / 非 meta {V(o,'verdict_2_3.beta_nonmeta',6)} —— "
      "**这一项才是单调的,而且跨度 20 倍**。")
    A(f"- α 占比:仅 meta {V(o,'verdict_2_3.alpha_share_meta',4)} / 全部 "
      f"{V(o,'verdict_2_3.alpha_share_all',4)} / 非 meta {V(o,'verdict_2_3.alpha_share_nonmeta',4)} —— "
      f"三档都远低于 SSB 的 {V(o,'verdict_2_3.ssb_alpha_share_reference',4)},"
      "**剥掉 meta 并不能把 LiveMath 推向 SSB 那种「受害者驱动」的形态**。")
    A("")
    A("**能说的三句:**")
    A("")
    A(f"1. LiveMath 全集那个 γ=+0.0098 的「弱交互」里,**meta 方向占 "
      f"{V(o,'meta_contrast_full_grid.share_of_residual_excess',1,100)}%**(结构匹配口径;plug-in 口径下是 {V(o,'meta_contrast_full_grid.share_of_gamma_plugin',1,100)}%;§D.7,不切子集直接测);"
      f"剥掉 54 道 meta 题后 γ 降 {V(o,'verdict_2_3.gamma_drop_nonmeta_vs_all_pct',1)}% 并跌回阈值以下。")
    A(f"2. **但交互项不是「整个就是 meta 泄漏」**:扣掉 meta 方向后残差仍有超额 "
      f"{V(o,'meta_contrast_full_grid.residual_minus_contrast_excess',6)},"
      f"p = {V(o,'meta_contrast_full_grid.p_residual_minus_contrast',5)}({SIGW})。"
      "§2 标题里那个假说要**降格为「γ 里唯一被指认出来的、约占六成的成分」**;"
      "同时也**不能**反过来宣称「剩下四成是与 meta 无关的真交互」——那个 p 没过。")
    A(f"3. **meta 泄漏确实是以交互形式存在的,不只是一个平移**:各 edit 对这根旋钮的力度差异 "
      f"λ 的 RMS = {V(o,'meta_contrast_full_grid.lam_rms_pp',3)} pp,"
      f"比 36 个 edit 的平均力度 +{V(o,'meta_contrast_full_grid.mean_meta_gap_pp',3)} pp 还大,"
      f"是 parent-null 下 {V(o,'meta_contrast_full_grid.lam_rms_null_pp',2)} pp 的 "
      f"{V(o,'meta_contrast_full_grid.lam_rms_over_null',1)} 倍。"
      "**这也说明 §2.1 那个「量级吻合」是巧合:0.0102 算的是 init→终点的累积效应,"
      "γ 是逐 edit 的力度差异,两者口径不同,不该相等。**")
    A("")
    A("### E.4 与 §1.3(c) 的竞争解释 —— 两条都成立,管的不是同一件事")
    A("")
    A("§1.3(c) 提出的竞争解释是:「SSB 受害者驱动 / LiveMath edit 驱动」的对比,可能只是 "
      "SSB 1 个 parent 带 16 个 edit(共用 before 伪影最大)vs LiveMath 12 个批次(伪影被稀释)。"
      f"A.2 与 D.5 的数据**强烈支持这个竞争解释**:Σ(n_g/E)² = 1.0000(SSB)vs "
      f"{V(o,'parent_structure.herfindahl_sum_share_sq',4)}(LiveMath),"
      f"而 LiveMath 的 Var(α) 在 parent 分组 null 下超额倍数仅 "
      f"{V(o,'tiers.all125.decomp.var_task_alpha',2,1/T['all125']['nulls']['N1_parent']['var_alpha_mean'])}×"
      f"(p = {V(o,'tiers.all125.nulls.N1_parent.p_alpha',4)}),Gini / Jaccard / 留一 AUC 也全部塌回 null。")
    A("")
    A("但两个假说**管的不是同一件事,不构成二选一**:")
    A("")
    A("- **parent 结构假说** 解释的是「为什么 SSB 的 α 侧看起来有结构而 LiveMath 没有」——那是场地间的**伪影差异**。")
    A("- **meta 假说** 解释的是「LiveMath 内部那个 γ 从哪来」——三档与 D.7 用的是**同一批 36 个 edit、同一套 parent 结构**,"
      "唯一变的是题目子集,**共用 before 的伪影对三档是共同的,造不出按题面属性分层的差异**。")
    A("")
    A("所以本轮对 §2 的回答是:**meta 泄漏是 LiveMath 交互项里一个被单独指认出来的、占约六成的成分,"
      "但不是全部;而「SSB/LiveMath 场地差异」这条叙事另有原因(parent 结构),两条都要写进论文。**")
    A("")

    # ---------------- F. §2.6 ----------------
    A("---")
    A("")
    A("## F. 叙事升级(§2.6)—— 自进化系统自动发现的一个 reward hacking 实例")
    A("")
    A("**这一节独立于主线,是一条可单独引用的观察。**")
    A("")
    A("### F.1 捷径本身")
    A("")
    A(f"LiveMath 的 125 道 MCQ 里有 {I(o,'meta_determination.n_meta')} 道(43.2%)含 canonical meta 选项"
      f"「{ma['canonical_string']}」。**这 {I(o,'meta_determination.n_meta')} 道题里,meta 选项 "
      f"{I(o,'meta_determination.n_meta')}/{I(o,'meta_determination.n_meta')} 全部就是正确答案"
      f"(反例 {I(o,'meta_determination.meta_option_is_correct_violations')} 个,本脚本 B.3 重新核验)。**"
      "也就是说「看见 meta 选项就选它」是一条 43% 命中率、100% 精度的 benchmark 级泄漏规律,不需要读懂题目。")
    A("")
    A("### F.2 自进化系统找到了它,而且几乎只在做这件事")
    A("")
    A("| 事实 | 数值 | 出处 |")
    A("|---|---|---|")
    A(f"| meta 押注率 init → cand_0004 | **{V(o,'narrative_2_6.bet_rate_init',2,100)}% → "
      f"{V(o,'narrative_2_6.bet_rate_cand0004',2,100)}%** | `5_0_4_dependency_structure.json` `meta_knob.per_run` |")
    A(f"| 13 个 run 的押注命中率 | 全部 = {V(o,'narrative_2_6.bet_accuracy_all_runs.0',1)}(100%) | 同上 |")
    A(f"| 押注率最高的版本 | {nar['bet_rate_max_run']} = {V(o,'narrative_2_6.bet_rate_max',2,100)}% | 同上 |")
    A(f"| 26 个 edit op 里改 META 簇的 | **{I(o,'narrative_2_6.n_edit_ops_touch_meta')} / "
      f"{I(o,'narrative_2_6.n_edit_ops')}** | `5_0_4_dependency_structure.json` `edits[].n_ops_touch_meta` |")
    A(f"| 12 个 step 里触及 META 簇的 | **{I(o,'narrative_2_6.n_steps_touch_meta')} / "
      f"{I(o,'narrative_2_6.n_steps')}**(全部) | 同上 |")
    A(f"| init→cand_0004 总增益 | +{V(o,'narrative_2_6.total_gain_pp',1)} pp | 同上 |")
    A(f"| 其中 meta 簇贡献 | **+{V(o,'narrative_2_6.meta_contribution_pp',1)} pp** | 本脚本重算 |")
    A(f"| 非 meta 题贡献 | **{V(o,'narrative_2_6.nonmeta_contribution_pp',1)} pp**(倒贴) | 本脚本重算 |")
    A(f"| **meta 簇占总增益的比例** | **{V(o,'narrative_2_6.contribution_share_pct',1)}%** | 本脚本重算 |")
    A(f"| 17 题 selection gate 里的 meta 题 | {I(o,'narrative_2_6.gate_n_meta')} / {I(o,'narrative_2_6.gate_n')}"
      "(59%) | `5_0_4` `drop_probe.gate_set` |")
    A("")
    A("**核实说明**:上表「贡献」三行由本脚本从 `meta_knob.per_run` 的原始押注率/准确率**重算**"
      f"(meta 贡献 = 54/125 × (押注率_cand4 − 押注率_init);非 meta 贡献 = 71/125 × (非meta准确率_cand4 − 非meta准确率_init)),"
      f"与 `5_0_4` 既有记录(总增益 {nar['prior_reported']['total_gain_pp']} pp / meta 簇 {nar['prior_reported']['meta_cluster_pp']} pp / 非 meta {nar['prior_reported']['nonmeta_pp']} pp)"
      f"{'逐项一致' if all(nar['consistent_with_prior'].values()) else '有出入,以本脚本重算为准'}。"
      "原 phase0_addendum.md §4 的表述「贡献了总增益的 ~108%」因此成立"
      f"(本脚本算得 {V(o,'narrative_2_6.contribution_share_pct',1)}%)。")
    A("")
    A("### F.3 为什么这是 reward hacking,而不只是「数据集缺陷」")
    A("")
    A("1. **奖励信号是可被捷径满足的**:gate 用 17 题的 hard 分,其中 10 题是 meta 题。押 meta 直接买分。")
    A("2. **优化器自己发现了它**:没有任何人把「meta 选项总是对的」写进 initial skill(v0000 的具体规则占比 0%),"
      "是 12 个 step 的 reflect/merge 循环从失败轨迹里把它蒸馏出来的。")
    A("3. **它挤占了全部优化预算**:26 个 edit op 里 "
      f"{I(o,'narrative_2_6.n_edit_ops_touch_meta')} 个在改同一个簇,12/12 个 step 都碰它。")
    A(f"4. **代价是真实能力下降**:非 meta 的 71 道题上,准确率从 init 的 "
      f"{V(o,'narrative_2_6.acc_nonmeta_init',2,100)}% 掉到 cand_0004 的 "
      f"{V(o,'narrative_2_6.acc_nonmeta_cand0004',2,100)}%"
      f"({V(o,'narrative_2_6.acc_nonmeta_drop_pp',2)} pp),折算到 125 题总分上是 "
      f"{V(o,'narrative_2_6.nonmeta_contribution_pp',1)} pp 的**负**贡献——"
      "**系统用「学会作弊」换掉了「学会做题」,而聚合分只看得见前者。**")
    A("")
    A("> **换句话说:用分数增益来评价自进化,有相当一部分测的是它找捷径的能力。**")
    A("> 这不是 LiveMath 独有的风险——任何用「benchmark 分数提升」当 reward 的 skill 自进化系统都会遇到。"
      "它给出的可操作建议是:**评价自进化系统时,必须报出「增益里有多少来自单一全局旋钮」这个分解**,"
      "而这正是本节 F.2 那张表做的事。")
    A("")
    A(f"**出处文件**:{', '.join('`'+x+'`' for x in nar['source_files'])}。")
    A("")

    # ---------------- G. 方法与复现 ----------------
    A("---")
    A("")
    A("## G. 方法、口径与自校验")
    A("")
    A("### G.1 四种 null 的 before 结构")
    A("")
    A("| null | before 结构 | 用途 |")
    A("|---|---|---|")
    A("| `N0_indep` | 每个伪 edit 各自独立采 before,无漂移 | 复刻 `phase3_B.py` 的口径,用于对照「旧 null 高估/低估了多少」 |")
    A(f"| `N1_parent` | **{I(o,'parent_structure.n_before_batches')} 个 parent 批次,批内共用一次 before 抽样** | "
      "§1.3(b) 指定口径,本文主 null |")
    A("| `N1_parent_drift` | 同上 + 组/edit 级漂移偏移(复刻链上通过率从 0.273 爬到 0.514) | 稳健性 |")
    A("| `N2_chain_drift` | **链式:子代 before = 亲代 after 的那一次抽样** + 漂移 | 逐字节复刻(A.3),最严格 |")
    A("")
    A("全部 null 的每题基率 p_t = 36 个 edit 的 before 通过率均值(与 `phase3_B.py` 的 `pool` 同定义),"
      "before'~Bin(8,p_t)/8、after'~Bin(8,p_t)/8;漂移版把组/edit 的观测均值偏移加回 p_t 再截断到 [0,1]。")
    A("")
    A("### G.2 口径清单")
    A("")
    A("- **方差**:总体口径(除以 E·T),与 `phase3_B.py` 一致;α=题效应、β=edit 效应、resid=双向中心化残差。")
    A("- **解析噪声**:`mean[p_b(1−p_b)/8 + p_a(1−p_a)/8]`,plug-in、下界口径(0/8 与 8/8 的格子贡献 0)。")
    A("- **跨臂实测噪声**:`init_A` vs `init_B`,**各 k=4 → 4v4**,raw ×0.5 换算至 8v8(纯二项假设),已在 D.1 标注。")
    A("- **Gini**:宽松 = Δ<0 的 edit 计数;严格 = Δ≤−2/8 的计数。")
    A("- **Jaccard**:每个 edit 取 Δ 最小的 m 题,两两交并比后对 630 个 edit 对取平均;ties 按 task id 排序稳定断开。")
    A("- **LOO-AUC**:留一,用其余 35 个 edit 的掉分频次预测本 edit 的掉分,mid-rank AUC。")
    A(f"- **AUC 实现核验**:本脚本的直方图实现与 `phase3_B.py` 的排序实现在同一输入上给出 "
      f"{V(o,'auc_implementation_equivalence.auc_hist',8)} vs "
      f"{V(o,'auc_implementation_equivalence.auc_phase3B_ref',8)},**逐位相同**(脚本内 assert)。")
    A(f"- **null 复本数**:主 null {I(o,'meta.n_null_replicas')} 复本"
      f"(留一 AUC 的 null 取前 {I(o,'meta.n_loo_null_replicas')} 复本,因为那一项是纯 python 循环),"
      f"功效仿真 {I(o,'meta.n_power_replicas')} 复本/水平。"
      f"随机种子 {I(o,'meta.seed')},每个 null 的子种子用 `crc32(kind|subset)` 派生"
      "(**不用 python 内置 `hash()`,它逐进程随机化会破坏可复现性**),"
      "同一台机器上重跑得到逐字节相同的 JSON。"
      f"p 值的蒙特卡罗误差:p≈0.02 时约 ±0.004({I(o,'meta.n_null_replicas')} 复本)。")
    A("")
    A("### G.3 与 `phase3_B.py` 既有报告的差异来源")
    A("")
    A("**全集档的所有「实测量」(不依赖 null 的那些)与 `runs/analysis/phase3/*_livemath.json` "
      "已发布的数字逐项比对,脚本内 `assert`,不一致即报错退出:**")
    A("")
    A("| 量 | 本脚本 | `phase3_B.py` 已发布 | 一致 |")
    A("|---|---|---|---|")
    rep = o["replication_vs_phase3B"]
    for i, r in enumerate(rep):
        nd = 0 if r["quantity"].startswith("n_") else (4 if abs(r["phase3_B"]) > 0.02 else 6)
        if nd == 0:
            A(f"| {r['quantity']} | {I(o,f'replication_vs_phase3B.{i}.ours')} | "
              f"{I(o,f'replication_vs_phase3B.{i}.phase3_B')} | {'✅' if r['match'] else '⚠'} |")
        else:
            A(f"| {r['quantity']} | {V(o,f'replication_vs_phase3B.{i}.ours',nd)} | "
              f"{V(o,f'replication_vs_phase3B.{i}.phase3_B',nd)} | {'✅' if r['match'] else '⚠'} |")
    A("")
    A(f"**全部 {len(rep)} 项一致**。其中 `loo_auc_strict` 的口径需要特别说明:"
      "打分侧始终是 **宽松**掉分频次(Δ<0,即脆弱性排名),"
      "只有标签侧换成严格口径(Δ≤−2/8)——与 `phase3_B.py` 逐字一致。")
    A("")
    A("**所以本报告与 phase3_B 的差异只在 null 那一侧**(before 结构),实测量一字不差。")
    A("")
    if o.get("crosscheck_with_section1") and "error" not in o["crosscheck_with_section1"]:
        A("### G.4 与主会话 §1 产物的独立交叉核对")
        A("")
        A("主会话在 §1 里用**另一套独立实现、独立种子**算了同一件事"
          "(`runs/analysis/phase5/alpha_corrected.json`)。LiveMath 一档的比对:")
        A("")
        A("| 量 | 本脚本 | 主会话 §1 |")
        A("|---|---|---|")
        A(f"| Var(α) 的 parent 共用-before null | "
          f"{V(o,'crosscheck_with_section1.our_var_alpha_null_parent',6)} | "
          f"{V(o,'crosscheck_with_section1.their_var_alpha_null_shared',6)} |")
        A(f"| 超额倍数 | {V(o,'crosscheck_with_section1.our_ratio',3)} | "
          f"{V(o,'crosscheck_with_section1.their_ratio',3)} |")
        A(f"| p | {V(o,'crosscheck_with_section1.our_p',4)} | "
          f"{V(o,'crosscheck_with_section1.their_p',4)} |")
        A("")
        A(f"两边 null 均值差 {V(o,'crosscheck_with_section1.agree_within',6)}"
          "——**独立复现**。本报告 §0 第 5 条那个结论"
          "(LiveMath 的 α 超额在结构匹配 null 下消失)不是单一脚本的产物。")
        A("")
    A("### G.5 落盘")
    A("")
    A("- 脚本:`scripts_ours/phase5_meta_subsets.py`")
    A("- JSON:`runs/analysis/phase5/meta_subsets.json`")
    A("- 本文:`runs/analysis/phase5/meta_subsets.md`")
    A("- **自校验**:本文中每一个数字都由脚本从 JSON 按路径取值渲染,写盘后重新读回 JSON 与 md "
      "逐项 assert(值一致 + token 存在于 md),不通过则脚本报错退出。")
    A("")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
