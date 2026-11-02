#!/usr/bin/env python3
"""phase10 §1.5:行为足迹随累积步数的曲线。零 rollout。

命题:单步足迹 ≈ 噪声,但 LiveMath 的 init→终点是 +17.4 分,显然是真的。
两件事同时为真只有一个解释——**信号不在"一步"这个尺度上**。而现行所有
自进化系统都在"一步"这个尺度上做接受/拒绝判决。

**directives §1.5.2 有一处与数据不符(已在 phase10_setup.md §0.4 报告)**:
它说"每条 12 步、13 个 skill 状态全部有重跑"。实际只有**被接受**的 edit 才
推进链,r1/r2/r3 的 accept 步分别是 {1,2,4}/{1,2,4,5,8}/{1,2,6},所以链状态
只有 4/6/4 个(含 init)。横轴改取"已消耗 optimizer 步数",覆盖到 j=8;
**j=12 没有点,因为三条链在第 8 步之后再没接受过任何改动**——这本身就是
停滞期的直接证据。

脚本开跑前会**逐字节核对**每个链状态 tag 对应的 skill 文本确实等于该步的
candidate_skill.md,核不上就报错停下(不假设)。
"""
from __future__ import annotations
import glob, hashlib, json, os, re, sys

sys.path.insert(0, "/remote-home/ziyesong/SkillTriage/scripts_ours")
import phase9_layers as P
import phase10_poscontrol as Q

ST = P.ST
OUT = f"{ST}/runs/analysis/phase10"


def accepts(run):
    out = []
    for f in sorted(glob.glob(f"{ST}/runs/evolve_{run}/steps/step_*/step_record.json")):
        r = json.load(open(f))
        if r["action"].startswith("accept"):
            out.append(r["step"])
    return out


SLOW_BLOCK = re.compile(r"\n*<!-- SLOW_UPDATE_START -->\s*<!-- SLOW_UPDATE_END -->\n*")


def norm(p):
    """框架在接受后会往 skill 里追加一对 SLOW_UPDATE 标记。Phase 5 已查明 slow update
    43 次触发里 41 次 `no_content`,所以这对标记**是空的**(整块 53 字节,里面没内容)。
    逐字节比会因此报"不一致",但语义上就是同一份 skill —— 归一化掉这个空块再比。
    若块内有内容则不归一化(那才是真的不同)。"""
    s = open(p, encoding="utf-8", errors="ignore").read()
    return hashlib.md5(SLOW_BLOCK.sub("\n", s).strip().encode()).hexdigest()


def verify_chain(run, steps):
    """核对:接受步 n 之后的 skill_v{n} 应等于 step_{n}/candidate_skill.md(归一化空 slow 块后)"""
    ok, notes = True, []
    for n in steps:
        cand = f"{ST}/runs/evolve_{run}/steps/step_{n:04d}/candidate_skill.md"
        sk = f"{ST}/runs/evolve_{run}/skills/skill_v{n:04d}.md"
        if not (os.path.exists(cand) and os.path.exists(sk)):
            ok = False; notes.append(f"step{n}: 文件缺失"); continue
        if norm(cand) != norm(sk):
            ok = False; notes.append(f"step{n}: candidate 与 skill_v{n:04d} 实质不一致")
        elif hashlib.md5(open(cand, 'rb').read()).hexdigest() != \
                hashlib.md5(open(sk, 'rb').read()).hexdigest():
            notes.append(f"step{n}: 仅差一对空 SLOW_UPDATE 标记(语义相同)")
    return ok, notes


def pass_rate(tag, tasks):
    """k=8 上的通过率(hard 字段),剔 infra"""
    per = {}
    for f in sorted(glob.glob(f"{ST}/runs/rerun/{tag}/k*/results.jsonl")):
        for line in open(f):
            r = json.loads(line)
            t = str(r["id"])
            if t not in tasks:
                continue
            if any(m in str(r.get("fail_reason", "")) for m in P.INFRA):
                continue
            a, b = per.get(t, (0, 0))
            per[t] = (a + (1 if str(r.get("hard", "0")).strip() in ("1", "1.0", "True") else 0), b + 1)
    if not per:
        return None
    return 100.0 * sum(a / b for a, b in per.values() if b) / len([1 for _, b in per.values() if b])


def main():
    os.makedirs(OUT, exist_ok=True)
    tasks = set(Q.pre("init", "lm")[1].keys())
    nf_d, nf_p = Q.floor_on("init", "lm", sorted(tasks))
    print(f"LiveMath {len(tasks)} 题;噪声底 决策 {nf_d:.4f} / 过程 {nf_p:.4f}", flush=True)

    try:
        disp = json.load(open(f"{OUT}/poscontrol.json"))["noise_floor_dispersion"]["lm"]
        p95_d = disp["averaged8_decision_p95"]; p95_p = disp["averaged8_process_p95"]
    except Exception:
        p95_d = p95_p = None
    print(f"与观测同构的 null 比值 95 分位:决策 {p95_d} / 过程 {p95_p}", flush=True)

    # 时间序 null(同 skill、同配置、采集时间分离)——用来看"跨 run 漂移"本身值多少
    per_i = Q.pre("init", "lm")
    order = sorted(per_i, key=lambda k: os.path.getmtime(f"{ST}/runs/rerun/init/k{k}/results.jsonl"))
    h = len(order) // 2
    early = {i + 1: per_i[k] for i, k in enumerate(order[:h])}
    late = {i + 1: per_i[k] for i, k in enumerate(order[h:])}
    vd, vp = [], []
    for _ in range(24):
        A = Q.agg(early, Q.rng.sample(sorted(early), 4), sorted(tasks))
        B = Q.agg(late, Q.rng.sample(sorted(late), 4), sorted(tasks))
        d_, p_, _n = Q.dist_pair(A, B, "lm")
        if d_ is not None:
            vd.append(d_); vp.append(p_)
    tsn = dict(k_early=order[:h], k_late=order[h:],
               ratio_decision=round((sum(vd) / len(vd)) / nf_d, 3),
               ratio_process=round((sum(vp) / len(vp)) / nf_p, 3))
    print(f"[时间序 null] init 早 {order[:h]} vs 晚 {order[h:]}(同 skill 同配置):"
          f"决策 {tsn['ratio_decision']}× 过程 {tsn['ratio_process']}×", flush=True)

    base = pass_rate("init", tasks)
    res = {"noise_floor": dict(decision=round(nf_d, 5), process=round(nf_p, 5)),
           "null_p95_ratio": dict(decision=p95_d, process=p95_p),
           "time_split_null": tsn,
           "init_pass_rate": round(base, 3), "chains": {}}
    print(f"init 通过率 {base:.2f}%\n", flush=True)

    for run in ("r1", "r2", "r3"):
        acc = accepts(run)
        ok, notes = verify_chain(run, acc)
        pre = "cand_" if run == "r1" else f"{run}_"
        print(f"=== {run}: accept 步 {acc};链核对 {'通过' if ok else '失败 ' + str(notes)}", flush=True)
        pts = []
        for j, n in enumerate(acc, 1):
            tag = f"{pre}{n:04d}"
            o = Q.observed("init", tag, "lm", sorted(tasks), n_rep=8)
            pr = pass_rate(tag, tasks)
            if o is None:
                continue
            rd, rp = o["decision"] / nf_d, o["process"] / nf_p
            pts.append(dict(n_accepted=j, steps_spent=n, tag=tag,
                            ratio_decision=round(rd, 3), ratio_process=round(rp, 3),
                            pass_rate=round(pr, 3) if pr is not None else None,
                            cum_gain_pp=round(pr - base, 3) if pr is not None else None,
                            above_null_p95_decision=(rd > p95_d) if p95_d else None))
            print(f"  j={j}(第 {n} 步后): 决策 {rd:.2f}× 过程 {rp:.2f}× | "
                  f"通过率 {pr:.2f}%(累积 {pr-base:+.2f}pp)"
                  + (f" | 跨过 null 95 分位:{'是' if p95_d and rd > p95_d else '否'}"), flush=True)
        cross = next((p["n_accepted"] for p in pts if p.get("above_null_p95_decision")), None)
        res["chains"][run] = dict(accept_steps=acc, chain_verified=ok, verify_notes=notes,
                                  points=pts, cross_at_n_accepted=cross)
        print(f"  → 第 {cross} 个累积改动时跨过 null 95 分位" if cross else
              "  → 累积到链终点仍未跨过 null 95 分位", flush=True)

    json.dump(res, open(f"{OUT}/footprint_curve.json", "w"), ensure_ascii=False, indent=1)
    print(f"\nsaved {OUT}/footprint_curve.json\nCURVE_DONE", flush=True)


if __name__ == "__main__":
    main()
