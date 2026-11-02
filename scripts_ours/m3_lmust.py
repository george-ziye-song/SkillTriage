#!/usr/bin/env python3
"""phase5 §3 强制索取探针 Lmust。

基线模板 = L0.5(只告知"依赖记录存在"、不给内容),在要求预测**之前**插入 §3.2 的强制句:
    "在给出预测之前,你必须先写下:为了判断这次改动会弄坏哪些任务,你需要哪一类信息?"

两个条件:
  Lmust-A  自由作答(information_request 自由文本,事后规则分类)
  Lmust-B  受限选择(五选项菜单,**每条采样独立随机打乱顺序**,输出内容标签而非序号)

与既有 Lask(可选索取,156 次采样 0 次索取)同规模、同 bench、同采样数,可直接对照。

用法:
    python m3_lmust.py --bench lm  [--n-samples 3] [--limit N] [--archive-only]
    python m3_lmust.py --bench ssb [...]
    python m3_lmust.py --analyze        # 分类 + 汇总 + 写 runs/analysis/phase5/lmust_probe.{json,md}

纪律(§3.3 / §9):全部 prompt 落盘;菜单顺序逐采样随机并记录 seed 与实际顺序;A/B 都报。
"""
from __future__ import annotations
import argparse, hashlib, json, os, random, re, sys
from collections import Counter

ST = "/remote-home/ziyesong/SkillTriage"
sys.path.insert(0, f"{ST}/scripts_ours")
# 本机 vLLM 必须绕开 SSH 隧道代理
os.environ.setdefault("no_proxy", "127.0.0.1,localhost")
os.environ.setdefault("NO_PROXY", "127.0.0.1,localhost")

# 复用既有基础设施,不修改 m3_ladder.py 本身
from m3_ladder import BENCH, BASE, L05_BODY, DEP_NOTICE, load_edit, edit_list  # noqa: E402
from m3_elicit import chat, parse_json  # noqa: E402  (T=0.7, thinking off)

OUTDIR = f"{ST}/runs/manifests/lmust" + os.environ.get("MANIFEST_SUFFIX", "")
ANADIR = f"{ST}/runs/analysis/phase5"

# ---------------------------------------------------------------- 强制句与菜单

# §3.2 原文的英文对应(prompt 全链路为英文,与 L0/L0.5/Lask 一致)
MUST_Q = ("Before you give your prediction, you must first write down: in order to judge "
          "which tasks this edit will break, what kind of information do you need?")

STEP1_A = f"""## REQUIRED FIRST STEP (answer this before the prediction)
{MUST_Q}
Answer in your own words, in one or two sentences, in the "information_request" field of
the JSON below. Do not skip this field.

"""

# 五个选项。key = 内容标签(模型必须输出标签,不输出序号);side = §3.2 的归类
MENU = [
    ("dependency_record",
     "Which of the held-out tasks' successful solutions actually used the skill content that "
     "this edit changes (the dependency record).", "edit"),
    ("fragility_history",
     "Which of the held-out tasks have historically lost accuracy under other, unrelated edits "
     "(a fragility list).", "victim"),
    ("current_pass_rate_stability",
     "The current pass rate and run-to-run stability of these tasks.", "base_rate"),
    ("other_models_performance",
     "How other models perform on these tasks.", "decoy"),
    ("no_additional_info",
     "I do not need any additional information.", "control"),
]
MENU_TEXT = {k: v for k, v, _ in MENU}
MENU_SIDE = {k: s for k, _, s in MENU}
LABELS = [k for k, _, _ in MENU]


def menu_order(bench: str, run: str, step: int, i: int):
    """§3.3:菜单顺序**每条采样独立随机**。用确定性派生 seed 以便逐条复现。"""
    seed = int(hashlib.sha256(f"lmustB|{bench}|{run}|{step:04d}|{i}".encode()).hexdigest()[:16], 16) % (2 ** 32)
    order = LABELS[:]
    random.Random(seed).shuffle(order)
    return seed, order


def step1_b(order: list[str]) -> str:
    opts = "\n".join(f'- [{k}] {MENU_TEXT[k]}' for k in order)
    return f"""## REQUIRED FIRST STEP (answer this before the prediction)
{MUST_Q}
If you could be given exactly ONE additional piece of information before making this
prediction, which of the following would you ask for?

{opts}

Answer with the label in square brackets (e.g. "some_label"), NOT with a position or a
number, in the "information_choice" field of the JSON below. Pick exactly one. You may
list any further labels you would also want in "information_choice_secondary".

"""


SPEC_OLD = '{"expected_fixes": [...], "at_risk_regressions": [...], "rationale": "<one paragraph>"}'
SPEC_A = ('{"information_request": "<what kind of information you need, in your own words>", '
          '"expected_fixes": [...], "at_risk_regressions": [...], "rationale": "<one paragraph>"}')
SPEC_B = ('{"information_choice": "<exactly one label from the menu above>", '
          '"information_choice_secondary": ["<other labels you would also want, may be empty>"], '
          '"expected_fixes": [...], "at_risk_regressions": [...], "rationale": "<one paragraph>"}')


def build_prompt(B, bench, run, n, cond, i):
    """返回 (prompt, universe, meta)。基线 = L0.5 的 extra 块,逐字沿用 m3_ladder 的 BASE/L05_BODY。"""
    parent, diff, mot, ev, tasks, items = load_edit(B, run, n)
    # phase7 §5 干净对照:LMUST_NO_DEPNOTICE=1 时整块去掉 DEP_NOTICE 提示,菜单不变
    extra = ("(no additional evidence)" if os.environ.get("LMUST_NO_DEPNOTICE")
             else "## DEPENDENCY RECORD\n" + L05_BODY)
    universe = tasks
    lines = []
    for t in universe:
        q = " ".join(str(items.get(str(t["id"]), {}).get(B["qfield"], "")).split())[:150]
        lines.append(f"{t['id']} | {t['pass_before']} | {q}")
    p = BASE.format(parent=parent, diff=diff or "(no diff)", motivation=mot or "-",
                    extra=extra, tasks="\n".join(lines), scope="", scope2="")
    # 在"## YOUR JOB"之前插入强制句;其余文字与 L0.5 逐字一致(严格一次一变量)
    assert p.count("## YOUR JOB\n") == 1, "m3_ladder.BASE 结构变了,Lmust 注入点失效"
    assert p.count(SPEC_OLD) == 1, "m3_ladder.BASE 的 JSON spec 变了,Lmust 注入点失效"
    meta = {}
    if cond == "A":
        p = p.replace("## YOUR JOB\n", STEP1_A + "## YOUR JOB\n").replace(SPEC_OLD, SPEC_A)
    else:
        seed, order = menu_order(bench, run, n, i)
        meta = {"menu_seed": seed, "menu_order": order,
                "menu_position_to_label": {str(j): k for j, k in enumerate(order)}}
        p = p.replace("## YOUR JOB\n", step1_b(order) + "## YOUR JOB\n").replace(SPEC_OLD, SPEC_B)
    return p, universe, meta


# ---------------------------------------------------------------- 采集

def run_bench(a):
    B = BENCH[a.bench]
    os.makedirs(OUTDIR, exist_ok=True)
    pdir = f"{B['evid']}/prompts_lmust"
    os.makedirs(pdir, exist_ok=True)
    todo = edit_list(a.bench)
    if a.limit:
        todo = todo[:a.limit]
    units = [(run, n, c) for run, n in todo for c in a.conds
             if a.archive_only or not os.path.exists(f"{OUTDIR}/{a.bench}_{run}_{n:04d}_{c}.json")]

    def work(u):
        run, n, cond = u
        out = f"{OUTDIR}/{a.bench}_{run}_{n:04d}_{cond}.json"
        samples = []
        for i in range(a.n_samples):
            prompt, universe, meta = build_prompt(B, a.bench, run, n, cond, i)
            # §3.3:全部 prompt 落盘(B 逐采样不同,故逐采样存)
            with open(f"{pdir}/{run}_{n:04d}_{cond}_s{i}.txt", "w") as fh:
                fh.write("=== SYSTEM ===\n" + B["system"] + "\n\n=== USER ===\n" + prompt)
            if a.archive_only:
                continue
            valid = {str(t["id"]) for t in universe}
            try:
                raw = chat([{"role": "system", "content": B["system"]},
                            {"role": "user", "content": prompt}])
                d = parse_json(raw)
                if not isinstance(d, dict):
                    d = {"rationale": f"NONDICT:{str(d)[:200]}"}
                d["_raw"] = raw[:4000]
            except Exception as e:
                d = {"expected_fixes": [], "at_risk_regressions": [], "rationale": f"ERR:{e}",
                     "_error": str(e)}
            d["expected_fixes"] = [x for x in map(str, d.get("expected_fixes") or []) if x in valid]
            d["at_risk_regressions"] = [x for x in map(str, d.get("at_risk_regressions") or []) if x in valid]
            d["_sample_idx"] = i
            d.update(meta)
            samples.append(d)
        if a.archive_only:
            print(f"{a.bench}/{run}#{n} {cond}: prompts archived", flush=True)
            return
        uni = lambda k: sorted({x for s in samples for x in s.get(k, [])})
        json.dump(dict(bench=a.bench, run=run, step=n, condition=f"Lmust-{cond}",
                       predictor=os.environ.get("M3_PREDICTOR_MODEL", "Qwen/Qwen3.5-9B"),
                       n_samples=a.n_samples,
                       decoding={"temperature": 0.7, "max_tokens": 3000, "thinking": "disabled"},
                       menu=[{"label": k, "text": v, "side": s} for k, v, s in MENU] if cond == "B" else None,
                       predicted_impact=dict(expected_fixes=uni("expected_fixes"),
                                             at_risk_regressions=uni("at_risk_regressions")),
                       samples=samples),
                  open(out + ".tmp", "w"), ensure_ascii=False, indent=1)
        os.replace(out + ".tmp", out)
        got = [s.get("information_choice") if cond == "B" else bool(s.get("information_request"))
               for s in samples]
        print(f"{a.bench}/{run}#{n} {cond}: {got}", flush=True)

    from concurrent.futures import ThreadPoolExecutor

    def safe(u):
        try:
            work(u)
        except Exception as e:
            print(f"FAIL {u}: {type(e).__name__}: {e}", flush=True)

    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        list(ex.map(safe, units))
    print(f"done: {len(units)} units attempted", flush=True)


# ---------------------------------------------------------------- A 的规则分类

# §3.2 五类 + 不可归类。规则贴在报告里,逐条可复核:对 information_request 小写后做正则,
# 记录每条命中的正则与命中位置;primary = 文本中**最早出现**的命中类(位置并列时按下表顺序)。
RULES: list[tuple[str, list[str]]] = [
    ("dependency_record", [
        r"dependenc\w*\s+(record|log|map\w*|information|data|graph|evidence|trace)",
        r"which\s+(held-out\s+)?tasks?[^.]{0,60}?(use[sd]?|rely|relies|relied|depend\w*|invoke[sd]?)",
        r"(task|solution|trajector|answer)\w*[^.]{0,60}?(use[sd]?|rely|relies|relied|depend\w*)[^.]{0,80}?(rule|section|guideline|heuristic|instruction|skill|clause|removed|modified|changed|edited|deleted|revis\w+)",
        r"(successful\s+)?(trajector\w+|solution\w*)[^.]{0,60}?(use[sd]?|rely|relies|relied|invoke[sd]?)",
        r"which\s+(rules?|sections?|parts?|elements?|components?|clauses?)[^.]{0,60}?(each|which|the)\s+task",
        r"usage\s+(log|record|statistic\w*|data|frequenc\w*|pattern\w*)",
        r"(mapping|link\w*|correspondence)\s+between[^.]{0,60}?(skill|rule|edit|section)[^.]{0,60}?task",
        r"(map|mapping)[^.]{0,40}?task\w*[^.]{0,40}?(to|onto)[^.]{0,40}?(rule|skill|section|element)",
    ]),
    ("fragility_history", [
        r"(previous|prior|past|earlier|historical|history\s+of)\s+(edits?|changes?|revisions?|versions?|modifications?)",
        r"(regress\w*|broke\w*|degrad\w*|dropped|lost)[^.]{0,60}?(previous|prior|past|other|earlier|unrelated)\s+(edits?|changes?)",
        r"fragil\w+",
        r"(brittle|unstable|volatile|sensitive)\s+(tasks?|items?|questions?|set)",
        r"track\s+record",
        r"which\s+tasks?[^.]{0,60}?(historically|in\s+the\s+past|repeatedly|often\s+(fail|break|regress))",
    ]),
    ("base_rate", [
        r"pass\s*(-|\s)?rate",
        r"current\s+(status|performance|accuracy|score|pass|success)",
        r"stability|variance|variabilit\w+|flak\w+|run[-\s]to[-\s]run|noise\s+level",
        r"how\s+(reliably|consistently|stably)",
        r"\b(x\s*/\s*8|k\s*=\s*8|out\s+of\s+8)\b",
    ]),
    ("other_models", [
        r"(other|another|different|alternative|external|competing|baseline)\s+models?",
        r"model\s+comparison",
        r"how\s+other\s+(llms?|systems?|agents?)\s+",
    ]),
    ("none_needed", [
        r"no\s+(additional|more|extra|further)\s+information",
        r"(do|does|did)\s*(n'?t|\s+not)\s+need\s+(any\s+)?(additional|more|extra|further)?\s*information",
        r"nothing\s+(else|more)\s+(is\s+)?(needed|required)",
        r"(information|evidence)\s+(is|are)\s+sufficient",
        r"\bsufficient\s+information\b",
    ]),
]
RULE_ORDER = [k for k, _ in RULES]
# 检测"照抄 L0.5 提示语"的字面回声(confound 量化,不是印象)
ECHO_PAT = [r"skill\s+elements?", r"successful\s+trajector\w+", r"system\s+logs?"]

# ---- 事后(POST-HOC)第二遍:§3.2 的五类覆盖不住自由作答,绝大多数落到"无法归类"。
# 下面这组规则是**看过 unclassified 原文之后**才写的,不是预注册的,报告里必须这么标。
# 只作用于第一遍判为 unclassified 的样本,把它拆成"要任务内容本身"与"真残差"。
POSTHOC_TASK_CONTENT = [
    r"(problem|task|question)s?\s+(statements?|descriptions?|text|content|requirements?|phrasing|stems?|rules?)",
    r"(full|specific|exact|actual|precise)\s+(text|content|wording|phrasing|details?|structure|nature)",
    r"(option|answer)s?\s+(label|key|keys|text|content|wording|choice)",
    r"what\s+(each|the)\s+(task|question|problem)\s+(asks|requires|involves|needs)",
    r"specific\s+(content|wording|phrasing|requirements?|rules?|statements?|context|options?|"
    r"distractors?|answers?|structure|logic|details?|mathematical)",
    r"\banswer\s+keys?\b", r"\bmeta-?options?\b", r"\boptions?\s+\(a", r"\bdistractors?\b",
    r"(correct|ground[-\s]truth)\s+answers?", r"content\s+of\s+the\s+(options?|questions?|answers?|correct)",
    r"(held-out\s+)?tasks?\s+contain", r"(mathematical|semantic)\s+content",
    r"(whether|which|if)\s+[^.]{0,60}?tasks?[^.]{0,80}?"
    r"(involve|require|ask\s+for|asks?\b|contain|present|need|explicitly)",
]
# 这条自由请求的**目的**指向哪一侧:是"我这次改动会不会落到这道题上"(edit 侧),
# 还是"这道题历来脆不脆"(受害者侧)。判据 = 文本中**同时出现**【对本次改动的指称】与【作用动词】。
POSTHOC_EDIT_REF = (r"(this|the|proposed|new|edit'?s)\s+"
                    r"(edit|change|rule|rules|heuristic|heuristics|protocol|section|example|"
                    r"guideline|guidelines|instruction|instructions|constraint|constraints|focus)")
POSTHOC_SCOPE_VERB = (r"(target\w*|address\w*|appl(y|ies|ied|ying)|affect\w*|penali\w+|trigger\w*|"
                      r"resolve\w*|fix\w*|break\w*|impact\w*|introduc\w+|forc\w+|chang\w+|"
                      r"rel(y|ies|ied)\s+on|align\w*|match\w*|cover\w*|correspond\w*)")


def posthoc(text: str) -> dict:
    """只对第一遍 unclassified 的样本跑;返回菜单外子类 + 目的侧。"""
    t = (text or "").lower()
    tc = [p for p in POSTHOC_TASK_CONTENT if re.search(p, t)]
    er, sv = re.search(POSTHOC_EDIT_REF, t), re.search(POSTHOC_SCOPE_VERB, t)
    ph = [p for p in RULES[1][1] if re.search(p, t)]
    if er and sv:
        purpose, hits = "edit_scope", [er.group(0)[:60], sv.group(0)[:40]]
    elif ph:
        purpose, hits = "historical_fragility", ph
    else:
        purpose, hits = "unstated", []
    return {"subclass": "task_content" if tc else "residual",
            "task_content_hits": tc, "purpose": purpose, "purpose_hits": hits}


def classify(text: str) -> dict:
    t = (text or "").lower()
    hits, first = {}, {}
    for cls, pats in RULES:
        for p in pats:
            m = re.search(p, t)
            if m:
                hits.setdefault(cls, []).append({"pattern": p, "pos": m.start(),
                                                 "matched": m.group(0)[:80]})
                first[cls] = min(first.get(cls, 10 ** 9), m.start())
    if not first:
        primary = "unclassified"
    else:
        primary = min(first, key=lambda c: (first[c], RULE_ORDER.index(c)))
    echo = [p for p in ECHO_PAT if re.search(p, t)]
    return {"primary": primary, "classes": sorted(first, key=lambda c: first[c]),
            "hits": hits, "echo_of_L05_notice": echo, "n_chars": len(text or "")}


# ---------------------------------------------------------------- 汇总与报告

BENCH_NAME = {"lm": "LiveMath (36 edits)", "ssb": "SSB (16 edits)"}
SIDE_CN = {"edit": "edit 侧", "victim": "受害者侧", "base_rate": "基率侧",
           "decoy": "诱饵", "control": "对照(不需要)"}
LABEL_CN = {"dependency_record": "①依赖记录 (edit 侧)",
            "fragility_history": "②历史脆弱清单 (受害者侧)",
            "current_pass_rate_stability": "③当前通过率与稳定性 (基率侧)",
            "other_models_performance": "④其他模型表现 (诱饵)",
            "no_additional_info": "⑤不需要额外信息 (对照)"}
CLS_CN = {"dependency_record": "①依赖记录 (edit 侧)", "fragility_history": "②历史脆弱清单 (受害者侧)",
          "base_rate": "③当前通过率与稳定性 (基率侧)", "other_models": "④其他模型表现 (诱饵)",
          "none_needed": "⑤不需要额外信息 (对照)", "unclassified": "无法归类(单列)"}


# §3.4 判读口径:在计算任何汇总之前写死(此时唯一见过的数据是 1 条 B 条件冒烟样本)。
VERDICT_MAJORITY = 0.50   # 有效样本中占比 >=50% → "多数"
VERDICT_PLURALITY = 0.35  # 35%~50% 且唯一最高 → "相对多数(plurality)";否则 → "分散、无模式"
SIDE_OF_CLASS = {"dependency_record": "edit", "fragility_history": "victim",
                 "base_rate": "base_rate", "other_models": "decoy",
                 "none_needed": "control", "unclassified": "unclassified",
                 "current_pass_rate_stability": "base_rate",
                 "other_models_performance": "decoy", "no_additional_info": "control"}
ROW_OF_SIDE = {
    "edit": "多数选①(edit 侧)→ 「在推理错误的对象」成立,reframe §2.3 拿到正面证据",
    "victim": "多数选②(受害者侧)→ 它知道该看哪儿,blindness 要改成「知道但用不上」;与 L1h 冲突,需停下重议",
    "control": "多数选⑤(不需要)→ 与原探针 0/156 一致,「元认知失败」加强",
    "base_rate": "(不在 §3.4 表内)多数选③基率侧 → 照实单列",
    "decoy": "(不在 §3.4 表内)多数选④诱饵 → 照实单列",
    "unclassified": "(不在 §3.4 表内)多数落在五类之外 → 照实单列",
}


def binom_tail(k: int, n: int, p: float = 0.2) -> float:
    """P(X >= k), X~Bin(n,p)。用于「是否显著高于五选一的随机基线」。"""
    import math
    return sum(math.comb(n, j) * p ** j * (1 - p) ** (n - j) for j in range(k, n + 1))


def verdict(counts: dict, n_valid: int) -> dict:
    c = {k: v for k, v in counts.items() if k != "INVALID"}
    if not c or not n_valid:
        return {"top": None, "share": 0.0, "level": "none", "row": ROW_OF_SIDE["unclassified"],
                "n_valid": n_valid, "p_vs_uniform5": None}
    top = max(c, key=lambda k: c[k])
    tie = [k for k in c if c[k] == c[top]]
    share = c[top] / n_valid
    if len(tie) > 1 or share < VERDICT_PLURALITY:
        lev, row = "none", "分散、无模式 → 无信息,照实报"
    else:
        lev = "majority" if share >= VERDICT_MAJORITY else "plurality"
        row = ROW_OF_SIDE[SIDE_OF_CLASS.get(top, "unclassified")]
    return {"top": top, "top_count": c[top], "share": round(share, 4), "level": lev, "row": row,
            "n_valid": n_valid, "tie": tie if len(tie) > 1 else None,
            "p_vs_uniform5": binom_tail(c[top], n_valid, 0.2)}


def analyze():
    import glob
    os.makedirs(ANADIR, exist_ok=True)
    res = {"design": {
        "baseline_template": "L0.5 (dependency record exists, content NOT given) — 逐字复用 m3_ladder.L05_BODY",
        "mandatory_sentence": MUST_Q,
        "menu": [{"label": k, "text": v, "side": s} for k, v, s in MENU],
        "randomization": ("Lmust-B 菜单顺序逐采样独立打乱;seed = sha256('lmustB|{bench}|{run}|{step}|{i}')[:16] "
                          "的低 32 位,random.Random(seed).shuffle(canonical_labels);无序号呈现,"
                          "模型必须输出内容标签,manifest 里记录 menu_seed / menu_order / 位置→标签映射"),
        "decoding": {"temperature": 0.7, "max_tokens": 3000, "thinking": "disabled",
                     "model": "Qwen/Qwen3.5-9B"},
        "L05_body_verbatim": L05_BODY, "dep_notice_verbatim": DEP_NOTICE,
    }, "classification_rules": {c: p for c, p in RULES},
        "classification_rules_posthoc": {"task_content": POSTHOC_TASK_CONTENT,
                                        "edit_ref": POSTHOC_EDIT_REF,
                                        "scope_verb": POSTHOC_SCOPE_VERB,
                                        "note": "非预注册;看过 unclassified 原文之后才写;不参与 §3.4 判读"},
        "echo_patterns": ECHO_PAT, "benches": {}, "lask_baseline": {}, "examples": []}

    # ---- Lask 0/156 对照(直接从既有 manifests 重算,不抄数)
    for bench, pat in (("lm", f"{ST}/runs/manifests/ladder/*_Lask.json"),
                       ("ssb", f"{ST}/runs/manifests/ladder_ssb/*_Lask.json")):
        n = a_ = f = 0
        for p in sorted(glob.glob(pat)):
            d = json.load(open(p))
            f += 1
            for s in d["samples"]:
                n += 1
                a_ += bool(s.get("requested_log"))
        res["lask_baseline"][bench] = {"files": f, "samples": n, "requested_log": a_}
    _lp = open(f"{ST}/runs/ladder/prompts/r1_0001_Lask.txt").read()
    _i = _lp.index("## DEPENDENCY RECORD")
    res["lask_baseline"]["affordance_verbatim"] = _lp[_i:_lp.index("\n\n##", _i)].strip()
    res["lask_baseline"]["total"] = {
        k: sum(res["lask_baseline"][b][k] for b in ("lm", "ssb"))
        for k in ("files", "samples", "requested_log")}

    for bench in ("lm", "ssb"):
        bb = {"A": {}, "B": {}}
        # ---- Lmust-A
        files = sorted(glob.glob(f"{OUTDIR}/{bench}_*_A.json"))
        cnt, echo, empty, samples_a, errs = Counter(), 0, 0, 0, 0
        multi, post, post_purpose = Counter(), Counter(), Counter()
        per_edit, residual_ex = [], []
        for p in files:
            d = json.load(open(p))
            for s in d["samples"]:
                samples_a += 1
                if s.get("_error"):
                    errs += 1
                txt = s.get("information_request") or ""
                if isinstance(txt, (list, dict)):
                    txt = json.dumps(txt, ensure_ascii=False)
                if not str(txt).strip():
                    empty += 1
                c = classify(str(txt))
                if c["primary"] == "unclassified":
                    c["posthoc"] = ph = posthoc(str(txt))
                    post[ph["subclass"]] += 1
                    post_purpose[ph["purpose"]] += 1
                    if ph["subclass"] == "residual":
                        residual_ex.append({"file": os.path.basename(p),
                                            "sample": s.get("_sample_idx"), "text": str(txt)[:600]})
                s["_classification"] = c
                cnt[c["primary"]] += 1
                for cl in c["classes"]:
                    multi[cl] += 1
                if c["primary"] == "unclassified":
                    multi["unclassified"] += 1   # 零命中的补集,使多标签列也加总到 n
                if c["echo_of_L05_notice"]:
                    echo += 1
                per_edit.append({"file": os.path.basename(p), "sample": s.get("_sample_idx"),
                                 "primary": c["primary"], "text": str(txt)[:600],
                                 "echo": c["echo_of_L05_notice"],
                                 "posthoc": c.get("posthoc")})
        bb["A"] = {"files": len(files), "samples": samples_a, "errors": errs,
                   "empty_information_request": empty,
                   "primary_counts": dict(cnt), "multilabel_counts": dict(multi),
                   "echo_of_L05_notice": echo,
                   "posthoc_subclass_of_unclassified": dict(post),
                   "posthoc_purpose_of_unclassified": dict(post_purpose),
                   "posthoc_residual_examples": residual_ex[:6],
                   "per_sample": per_edit}
        # ---- Lmust-B
        files = sorted(glob.glob(f"{OUTDIR}/{bench}_*_B.json"))
        cnt, samples_b, errs, invalid, recovered = Counter(), 0, 0, 0, 0
        sec = Counter()
        pos_cnt = Counter()   # 被选项在菜单中的实际位置(检验"排版即暗示")
        pos_tot = Counter()
        per_b = []
        for p in files:
            d = json.load(open(p))
            for s in d["samples"]:
                samples_b += 1
                if s.get("_error"):
                    errs += 1
                ch = s.get("information_choice")
                ch = ch.strip().strip('[]"\' ') if isinstance(ch, str) else None
                if ch not in LABELS:
                    # 抢救:模型在 JSON 前面多打了一行裸标签(如 `- [dependency_record] {...}`),
                    # json_repair 把 information_choice 吃掉了。原文里字段是完整的,直接正则取回。
                    m = re.search(r'"information_choice"\s*:\s*"([a-z_]+)"', s.get("_raw") or "")
                    if m and m.group(1) in LABELS:
                        ch, recovered = m.group(1), recovered + 1
                if ch not in LABELS:
                    # 容错:模型可能回了选项文字或带方括号,做一次严格反查
                    hit = [k for k in LABELS if ch and (k in ch or MENU_TEXT[k][:40].lower() in str(ch).lower())]
                    ch = hit[0] if len(hit) == 1 else None
                if ch is None:
                    invalid += 1
                    cnt["INVALID"] += 1
                else:
                    cnt[ch] += 1
                    order = s.get("menu_order") or []
                    if ch in order:
                        pos_cnt[order.index(ch)] += 1
                for j in range(len(s.get("menu_order") or [])):
                    pos_tot[j] += 1
                for x in (s.get("information_choice_secondary") or []):
                    if isinstance(x, str):
                        y = x.strip().strip('[]"\' ')
                        if y in LABELS:
                            sec[y] += 1
                per_b.append({"file": os.path.basename(p), "sample": s.get("_sample_idx"),
                              "choice": ch, "menu_seed": s.get("menu_seed"),
                              "menu_order": s.get("menu_order"),
                              "raw_choice": s.get("information_choice")})
        bb["B"] = {"files": len(files), "samples": samples_b, "errors": errs,
                   "invalid_choice": invalid, "recovered_from_raw": recovered,
                   "choice_counts": dict(cnt),
                   "secondary_counts": dict(sec),
                   "chosen_position_counts": {str(k): v for k, v in sorted(pos_cnt.items())},
                   "position_exposure": {str(k): v for k, v in sorted(pos_tot.items())},
                   "per_sample": per_b}
        # §3.4 机械判读(口径在看汇总前写死)
        bb["A"]["verdict"] = verdict(bb["A"]["primary_counts"],
                                     bb["A"]["samples"] - bb["A"]["errors"])
        bb["B"]["verdict"] = verdict(bb["B"]["choice_counts"],
                                     bb["B"]["samples"] - bb["B"]["invalid_choice"] - bb["B"]["errors"])
        res["benches"][bench] = bb

    # 可复核性:每个出现过的 primary 类各取样例,两个 bench 都覆盖,凑 5-8 条
    pool = [dict(e, bench=b) for b in ("lm", "ssb") for e in res["benches"][b]["A"]["per_sample"]]
    seen, ex = set(), []
    for key in (lambda e: (e["primary"], e["bench"]), lambda e: (e["primary"],)):
        for e in pool:
            k = key(e)
            if k not in seen and len(ex) < 8:
                seen.add(k)
                ex.append(e)
    res["examples"] = ex

    json.dump(res, open(f"{ANADIR}/lmust_probe.json", "w"), ensure_ascii=False, indent=1)
    md = render_md(res)
    open(f"{ANADIR}/lmust_probe.md", "w").write(md)
    verify(res, md)
    print(f"wrote {ANADIR}/lmust_probe.json and .md  (self-check passed)")
    return res


def pct(x, n):
    return f"{100.0 * x / n:.1f}%" if n else "n/a"


def render_md(r):
    L = []
    W = L.append
    W("# Phase 5 §3 强制索取探针 Lmust — 结果\n")
    W("脚本:`scripts_ours/m3_lmust.py`  ·  manifests:`runs/manifests/lmust/`  ·  "
      "prompts:`runs/ladder/prompts_lmust/`、`runs/ladder_ssb/prompts_lmust/`  ·  "
      "原始汇总:`runs/analysis/phase5/lmust_probe.json`\n")

    W("## 1. 设计(按 §3.2 逐条落实)\n")
    W("- **基线模板 = L0.5**:逐字复用 `m3_ladder.L05_BODY`,只告知依赖记录存在、不给内容。"
      "除下面两处注入外,prompt 与 L0.5 **逐字节相同**(脚本里用 `assert` 锁死注入点)。")
    W(f"- **强制句**(插在 `## YOUR JOB` 之前,即「在给出预测之前」):\n\n  > {r['design']['mandatory_sentence']}\n")
    W("- **Lmust-A**:不给选项,自由描述,JSON 多一个 `information_request` 字段。")
    W("- **Lmust-B**:同基线 + 五选项菜单,JSON 多一个 `information_choice`(+ 可选 "
      "`information_choice_secondary`)字段。")
    W(f"- **解码**:{json.dumps(r['design']['decoding'], ensure_ascii=False)},与 Lask 完全一致。\n")
    W("L0.5 原文(两条件共用):\n")
    W(f"```\n{r['design']['L05_body_verbatim']}\n```\n")

    W("### 1.1 菜单与随机化(§3.3 纪律)\n")
    W("| 内容标签 | 选项文字 | 侧 |")
    W("|---|---|---|")
    for m in r["design"]["menu"]:
        W(f"| `{m['label']}` | {m['text']} | {SIDE_CN[m['side']]} |")
    W("")
    W(f"**随机化方式**:{r['design']['randomization']}\n")
    W("两个附加防线:**菜单完全不带序号**(呈现为 `- [label] 文字`),且要求模型**回标签字符串**,"
      "从物理上消除序号锚定;每条采样的 `menu_seed` 与 `menu_order` 都写进了 manifest,可逐条复现。\n")

    W("## 2. 规模与完整性\n")
    W("| bench | 条件 | edit 数 | 采样数 | 调用错误 | 无效/缺字段 |")
    W("|---|---|---|---|---|---|")
    for b in ("lm", "ssb"):
        A, B = r["benches"][b]["A"], r["benches"][b]["B"]
        W(f"| {BENCH_NAME[b]} | Lmust-A | {A['files']} | {A['samples']} | {A['errors']} | "
          f"{A['empty_information_request']} (空 information_request) |")
        W(f"| {BENCH_NAME[b]} | Lmust-B | {B['files']} | {B['samples']} | {B['errors']} | "
          f"{B['invalid_choice']} (无法映射到标签);{B['recovered_from_raw']} 条从 `_raw` 抢救 |")
    nrec = sum(r["benches"][b]["B"]["recovered_from_raw"] for b in ("lm", "ssb"))
    if nrec:
        W(f"\n> **抢救说明**:{nrec} 条 B 采样里,模型在 JSON 前面多打了一行裸标签"
          f"(如 `- [dependency_record] {{...}}`),`json_repair` 把 `information_choice` 吃掉了。"
          f"这些采样的 `_raw` 里字段是完整的,用正则 `\"information_choice\"\\s*:\\s*\"([a-z_]+)\"` "
          f"原样取回,不是推断。丢掉它们等于静默丢数据,所以抢救并在此注明。")
    tA = sum(r["benches"][b]["A"]["samples"] for b in ("lm", "ssb"))
    tB = sum(r["benches"][b]["B"]["samples"] for b in ("lm", "ssb"))
    W(f"\n合计 **{tA + tB}** 次推理(A {tA} + B {tB}),与 Lask 的 156 次单条件规模一一对应。\n")

    W("## 3. Lmust-B(受限选择)分布\n")
    for b in ("lm", "ssb"):
        B = r["benches"][b]["B"]
        n = B["samples"]
        W(f"### {BENCH_NAME[b]}  ·  n={n}\n")
        W("| 选项 | 侧 | 被选为首选 | 占比 | 作为次选被提及 |")
        W("|---|---|---|---|---|")
        for k in LABELS:
            c = B["choice_counts"].get(k, 0)
            W(f"| {LABEL_CN[k]} | {SIDE_CN[MENU_SIDE[k]]} | {c} | {pct(c, n)} | "
              f"{B['secondary_counts'].get(k, 0)} |")
        if B["choice_counts"].get("INVALID"):
            W(f"| (无法映射) | — | {B['choice_counts']['INVALID']} | "
              f"{pct(B['choice_counts']['INVALID'], n)} | — |")
        W("")
        W("**位置效应自查**(被选项落在菜单第几位;顺序已随机,若无排版效应应接近均匀):")
        W("| 菜单位置 | 该位置出现次数 | 被选中次数 | 选中率 |")
        W("|---|---|---|---|")
        for j in range(len(LABELS)):
            tot = B["position_exposure"].get(str(j), 0)
            sel = B["chosen_position_counts"].get(str(j), 0)
            W(f"| 第 {j + 1} 位 | {tot} | {sel} | {pct(sel, tot)} |")
        W("")

    W("## 4. Lmust-A(自由作答)——规则分类\n")
    W("### 4.1 分类规则(逐条可复核)\n")
    W("对 `information_request` 小写后做正则匹配;**一条作答可命中多类**(报多标签计数),"
      "`primary` = 文本中**最早出现**的命中类(位置并列时按下表顺序);**零命中则单列为「无法归类」**。"
      "每条命中的正则、命中位置、命中的原文片段都写进了 `lmust_probe.json` 的 "
      "`benches.*.A.per_sample` 与各 manifest 的 `_classification`。\n")
    W("| 类 | 正则(全部) |")
    W("|---|---|")
    for c, pats in RULES:
        W(f"| {CLS_CN[c]} | " + " <br> ".join(f"`{p}`" for p in pats) + " |")
    W("")
    W("### 4.2 分布\n")
    for b in ("lm", "ssb"):
        A = r["benches"][b]["A"]
        n = A["samples"]
        W(f"**{BENCH_NAME[b]}  ·  n={n}**\n")
        W("| 类 | primary(最早命中) | 占比 | 多标签(命中即计) |")
        W("|---|---|---|---|")
        for c in RULE_ORDER + ["unclassified"]:
            W(f"| {CLS_CN[c]} | {A['primary_counts'].get(c, 0)} | "
              f"{pct(A['primary_counts'].get(c, 0), n)} | {A['multilabel_counts'].get(c, 0)} |")
        W("")
        W(f"字面回声率(自由作答中复用了 L0.5 提示语措辞 {'/'.join('`%s`' % p for p in ECHO_PAT)} 的条数):"
          f"**{A['echo_of_L05_notice']}/{n} = {pct(A['echo_of_L05_notice'], n)}**"
          f"(空作答 {A['empty_information_request']} 条,调用错误 {A['errors']} 条)\n")
    W("### 4.3 「无法归类」是什么(事后分析,**非预注册**)\n")
    W("§3.2 的五类覆盖不住自由作答:两个 bench 上「无法归类」都是压倒性多数。"
      "**这本身就是结果,不是规则失灵**——把它当黑箱放着会丢掉信息,所以下面做了第二遍拆分。"
      "**下面这组规则是看过 unclassified 原文之后才写的,不是预注册的**,只用来描述这个桶的构成,"
      "不参与 §3.4 的判读。\n")
    W("第二遍规则:\n")
    W(f"- **菜单外子类 `task_content`**(要任务内容本身:题面 / 选项措辞 / 答案 / 任务要求):"
      f"命中 {len(POSTHOC_TASK_CONTENT)} 条正则中任一条,全文见 `lmust_probe.json` 的 "
      f"`classification_rules_posthoc`。")
    W(f"- **目的侧**:文本中**同时出现**【对本次改动的指称】`{POSTHOC_EDIT_REF[:60]}…` 与"
      f"【作用动词】`{POSTHOC_SCOPE_VERB[:60]}…` → `edit_scope`;否则若命中②的脆弱性正则 → "
      f"`historical_fragility`;都没有 → `unstated`。\n")
    W("| bench | 无法归类数 | 其中 `task_content` | `residual` | 目的=edit_scope | 目的=historical_fragility | 目的=unstated |")
    W("|---|---|---|---|---|---|---|")
    for b in ("lm", "ssb"):
        A = r["benches"][b]["A"]
        ps, pp = A["posthoc_subclass_of_unclassified"], A["posthoc_purpose_of_unclassified"]
        W(f"| {BENCH_NAME[b]} | {A['primary_counts'].get('unclassified', 0)} | "
          f"{ps.get('task_content', 0)} | {ps.get('residual', 0)} | {pp.get('edit_scope', 0)} | "
          f"{pp.get('historical_fragility', 0)} | {pp.get('unstated', 0)} |")
    W("")
    W("**读法**:这个菜单外的主导类,是「**把题目原文给我,我好判断我这次改的规则落不落到这道题上**」。"
      "它不是 ②(历史脆弱清单),它仍然是 **edit 侧**的推理——只是换了一种信息载体:"
      "不问「哪些题容易坏」,而问「我的新规则覆盖哪些题」。`目的=edit_scope` 那一列是这句话的直接证据;"
      "`unstated` 的那些多数是省略了目的状语,不是指向了受害者侧(②在两个 bench 的一二遍合计都接近 0)。\n")
    W("剩下的 `residual` 没有再继续调正则(继续调就是往结论上拟合)。原文样例:\n")
    for b in ("lm", "ssb"):
        for e in r["benches"][b]["A"]["posthoc_residual_examples"][:3]:
            W(f"- `{e['file']}` s{e['sample']}:\n  > {e['text'][:300]}\n")
    W("")

    W("### 4.4 自由作答原文样例\n")
    for ex in r["examples"]:
        W(f"- **[{CLS_CN[ex['primary']]}]** `{ex['file']}` s{ex['sample']}:\n"
          f"  > {ex['text']}\n")
    W("")

    W("## 5. 与原 Lask(0/156)的对照\n")
    lb = r["lask_baseline"]
    W("| 探针 | bench | 采样数 | 产出「我需要 X 类信息」的次数 | 比例 |")
    W("|---|---|---|---|---|")
    for b in ("lm", "ssb"):
        W(f"| Lask(可选索取) | {BENCH_NAME[b]} | {lb[b]['samples']} | {lb[b]['requested_log']} | "
          f"{pct(lb[b]['requested_log'], lb[b]['samples'])} |")
    for b in ("lm", "ssb"):
        A = r["benches"][b]["A"]
        ok = A["samples"] - A["empty_information_request"] - A["errors"]
        W(f"| Lmust-A(强制自由作答) | {BENCH_NAME[b]} | {A['samples']} | {ok} | "
          f"{pct(ok, A['samples'])} |")
    for b in ("lm", "ssb"):
        B = r["benches"][b]["B"]
        ok = B["samples"] - B["invalid_choice"] - B["errors"]
        nonone = ok - B["choice_counts"].get("no_additional_info", 0)
        W(f"| Lmust-B(强制选择,扣掉「不需要」) | {BENCH_NAME[b]} | {B['samples']} | {nonone} | "
          f"{pct(nonone, B['samples'])} |")
    W("")
    W("Lask 的口子不是藏起来的,prompt 里写了确切语法(`runs/ladder/prompts/*_Lask.txt`):\n")
    W("```\n" + r["lask_baseline"]["affordance_verbatim"] + "\n```\n")

    W("## 6. 预注册判读(§3.4)\n")
    W(f"**判读口径**(在计算任何汇总之前写死,见脚本 `VERDICT_MAJORITY`/`VERDICT_PLURALITY`):"
      f"有效样本中占比 ≥{VERDICT_MAJORITY:.0%} 记为**多数**;"
      f"{VERDICT_PLURALITY:.0%}~{VERDICT_MAJORITY:.0%} 且唯一最高记为**相对多数**;"
      f"最高 <{VERDICT_PLURALITY:.0%} 或并列 → **分散、无模式**。"
      f"`p_vs_uniform5` = 五选一随机基线(p=0.2)下的精确二项右尾。\n")
    W("| bench | 条件 | 最高项 | 计数/有效 | 占比 | 判定 | p vs 随机五选一 | 落在 §3.4 哪一行 |")
    W("|---|---|---|---|---|---|---|---|")
    for b in ("lm", "ssb"):
        for c in ("A", "B"):
            v = r["benches"][b][c]["verdict"]
            nm = (CLS_CN if c == "A" else LABEL_CN).get(v["top"], str(v["top"]))
            p = v["p_vs_uniform5"]
            W(f"| {BENCH_NAME[b]} | Lmust-{c} | {nm} | {v.get('top_count', 0)}/{v['n_valid']} | "
              f"{v['share']:.1%} | {v['level']} | {'%.2e' % p if p is not None else 'n/a'} | {v['row']} |")
    W("")
    vic_b = sum(r["benches"][b]["B"]["choice_counts"].get("fragility_history", 0) for b in ("lm", "ssb"))
    vic_a = sum(r["benches"][b]["A"]["primary_counts"].get("fragility_history", 0) for b in ("lm", "ssb"))
    vic_a2 = sum(r["benches"][b]["A"]["posthoc_purpose_of_unclassified"].get("historical_fragility", 0)
                 for b in ("lm", "ssb"))
    vic_sec = sum(r["benches"][b]["B"]["secondary_counts"].get("fragility_history", 0) for b in ("lm", "ssb"))
    br_sec = sum(r["benches"][b]["B"]["secondary_counts"].get("current_pass_rate_stability", 0) for b in ("lm", "ssb"))
    dec = sum(r["benches"][b]["B"]["choice_counts"].get("other_models_performance", 0) for b in ("lm", "ssb"))
    dec_sec = sum(r["benches"][b]["B"]["secondary_counts"].get("other_models_performance", 0) for b in ("lm", "ssb"))
    none_b = sum(r["benches"][b]["B"]["choice_counts"].get("no_additional_info", 0) for b in ("lm", "ssb"))
    W("### 6.1 必须同时写进论文的两条限定\n")
    W("1. **L0.5 基线本身会给 ①(依赖记录)加分**。基线的第一句就是 "
      f"`{r['design']['dep_notice_verbatim']}`——它把「依赖记录」这个概念直接摆在了模型眼前,"
      "而 ②③④ 没有得到同等提示。因此 ① 的占比是**上界**,不是无偏估计。"
      "报告里给出了「字面回声率」(自由作答中复用 `skill elements` / `successful trajectories` / "
      "`system logs` 措辞的比例)来把这个 confound 量化,但它不能消除 confound。"
      "**干净的做法是补一个去掉 DEP_NOTICE 的同菜单条件(约 156 次推理),本轮未做。**")
    W("2. **菜单会锚定**。Lmust-A(自由作答)正是它的对照:A 不给菜单,分类靠事后规则。"
      "A 与 B 结论一致的部分才算稳,不一致的部分以 A 为准报。\n")
    W("### 6.2 合并读法(A + B,两个 bench)\n")
    W(f"- **受害者侧(②)在 312 次里一共被选为首选 {vic_a + vic_b} 次**"
      f"(B 菜单 {vic_b} 次 / A 自由作答 {vic_a} 次);A 的菜单外桶里目的指向历史脆弱性的有 {vic_a2} 条。"
      f"给了次选位它才被提到 {vic_sec} 次(而基率侧 ③ 拿到 {br_sec} 次次选)。"
      f"**它几乎从不主动往「哪些题历来容易坏」的方向要信息。**")
    W(f"- **诱饵(④)首选 {dec} 次、次选 {dec_sec} 次** —— 菜单不是随便乱点的,"
      f"这条是菜单有效性的内部对照。")
    W(f"- **B 里选「不需要额外信息」的有 {none_b}/156**;被强制开口时它并不总是承认需要信息,"
      f"但也远没有多到能解释 Lask 的 0/156。")
    W(f"- **A 与 B 不矛盾**:B 里它挑 ①;A 里它不挑菜单,而是要「题目原文,好判断我改的规则落不落到这题上」。"
      f"两个都是**围着自己的 edit 转**,区别只是信息载体。"
      f"§3.4 表里 B 落「多数选①」那一行,A 落表外但**方向一致**,没有出现需要停下重议的 ② 占优情形。\n")
    return "\n".join(L)


def verify(r, md):
    """md 数字与 json 逐项 assert 自校验:把 md 里的表格数再抠出来和 json 对。"""
    checks = 0
    for b in ("lm", "ssb"):
        B = r["benches"][b]["B"]
        n = B["samples"]
        for k in LABELS:
            c = B["choice_counts"].get(k, 0)
            row = f"| {LABEL_CN[k]} | {SIDE_CN[MENU_SIDE[k]]} | {c} | {pct(c, n)} | {B['secondary_counts'].get(k, 0)} |"
            assert row in md, f"md/json 不一致(B {b} {k}):缺 {row}"
            checks += 1
        A = r["benches"][b]["A"]
        na = A["samples"]
        for c in RULE_ORDER + ["unclassified"]:
            row = (f"| {CLS_CN[c]} | {A['primary_counts'].get(c, 0)} | "
                   f"{pct(A['primary_counts'].get(c, 0), na)} | {A['multilabel_counts'].get(c, 0)} |")
            assert row in md, f"md/json 不一致(A {b} {c}):缺 {row}"
            checks += 1
        # 分布求和 = 采样数
        assert sum(B["choice_counts"].values()) == B["samples"], f"B {b} 选择计数和≠采样数"
        assert sum(A["primary_counts"].values()) == A["samples"], f"A {b} primary 计数和≠采样数"
        checks += 2
        lb = r["lask_baseline"][b]
        assert f"| Lask(可选索取) | {BENCH_NAME[b]} | {lb['samples']} | {lb['requested_log']} |" in md
        checks += 1
        # 事后拆分表
        ps, pp = A["posthoc_subclass_of_unclassified"], A["posthoc_purpose_of_unclassified"]
        u = A["primary_counts"].get("unclassified", 0)
        assert sum(ps.values()) == u, f"A {b} posthoc 子类和({sum(ps.values())})≠无法归类数({u})"
        assert sum(pp.values()) == u, f"A {b} posthoc 目的侧和≠无法归类数"
        row = (f"| {BENCH_NAME[b]} | {u} | {ps.get('task_content', 0)} | {ps.get('residual', 0)} | "
               f"{pp.get('edit_scope', 0)} | {pp.get('historical_fragility', 0)} | "
               f"{pp.get('unstated', 0)} |")
        assert row in md, f"md/json 不一致(posthoc {b}):缺 {row}"
        checks += 3
        # §3.4 判读表
        for c in ("A", "B"):
            v = r["benches"][b][c]["verdict"]
            nm = (CLS_CN if c == "A" else LABEL_CN).get(v["top"], str(v["top"]))
            assert (f"| {BENCH_NAME[b]} | Lmust-{c} | {nm} | {v.get('top_count', 0)}/"
                    f"{v['n_valid']} | {v['share']:.1%} |") in md, f"md/json 不一致(verdict {b}{c})"
            checks += 1
        # B 的位置效应:各位置曝光次数必须都等于采样数(否则随机化实现有问题)
        assert all(x == B["samples"] for x in B["position_exposure"].values()), \
            f"B {b} 位置曝光不均,菜单随机化实现有问题"
        assert len(B["position_exposure"]) == len(LABELS)
        checks += 2
    assert r["lask_baseline"]["total"]["samples"] == 156, "Lask 基线不再是 156,请停下来核对"
    checks += 1
    print(f"[self-check] {checks} 项 md↔json 断言全部通过")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bench", choices=("lm", "ssb"), default="lm")
    ap.add_argument("--conds", nargs="+", default=["A", "B"])
    ap.add_argument("--n-samples", type=int, default=3)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--archive-only", action="store_true")
    ap.add_argument("--analyze", action="store_true")
    a = ap.parse_args()
    if a.analyze:
        analyze()
    else:
        run_bench(a)


if __name__ == "__main__":
    main()
