#!/usr/bin/env python3
"""phase8 §1:Lstate 盲取行为断言探针。

命题:别问 agent"你会破坏什么"(已证不可能),让它说出"我在调哪个行为旋钮"
(它擅长这个),然后我们自己去量那个旋钮转了多少。

**盲的保证(§〇.1 与 §七)**:
  输入白名单 = 只有 diff + 任务领域的简短说明 + 可用检测原语的清单。
  **不含**任何 held-out 结果 / Δ / 失败模式统计 / phase4 §5.2 的结论。
  白名单逐条落盘(runs/lstate/prompts/),可事后审计。

**主会话新增的一条硬性设计(directives 未写,理由见 phase8_results §1.2)**:
  要求模型**直接输出可机械执行的谓词**(正则 + 作用对象),而不是自然语言的
  "检测方式"。因为若由分析者把自然语言翻译成检测器,**翻译者知道结果**
  (本会话已反复看过 held-out 数据),盲就破了。让模型自己给正则 =
  结构性的盲,不依赖纪律。跑不通的正则一律记为失败,不做任何人工修补。
"""
from __future__ import annotations
import argparse, difflib, glob, json, os, re, sys

ST = "/remote-home/ziyesong/SkillTriage"
sys.path.insert(0, f"{ST}/scripts_ours")
from m3_elicit import chat, parse_json

SYSTEM = ("You are the skill editor of a self-evolving agent system. You have just proposed an "
          "edit to a skill document that guides a frozen executor model. You will NOT be asked to "
          "predict scores or pass rates. You will be asked only to state, in machine-checkable "
          "terms, how the executor's observable behaviour should change.")

DOMAIN = {
    "ssb": ("The executor solves spreadsheet manipulation tasks by writing a Python program "
            "(`code.py`) that reads an .xlsx file and writes an output .xlsx file. "
            "The observable artefact is the TEXT OF THAT PYTHON PROGRAM."),
    "lm": ("The executor answers multiple-choice mathematics questions. The observable artefacts "
           "are (a) the TEXT OF ITS REASONING, and (b) the TEXT OF THE OPTION IT SELECTED."),
}

# phase9 §四:只改修法 1 —— 把断言的作用对象钉死在「决策终点」,并禁止字面串。
# 不采纳修法 2(不给 parent 命中率反馈),以保持一次只改一个变量。
DECISION_ONLY = {
    "ssb": ("**Your assertion MUST be about an OPERATION THE PROGRAM ACTUALLY PERFORMS** — which "
            "function it calls, what kind of value it writes into cells, which library/method it "
            "uses, how it selects the target range. "
            "Assertions about COMMENTS, variable naming, wording, or explanatory text are INVALID "
            "and will be discarded."),
    "lm": ("**Your assertion MUST be about WHICH OPTION THE EXECUTOR FINALLY SELECTS** — the "
           "content or type of the chosen answer. "
           "Assertions about what the reasoning text MENTIONS, DISCUSSES or CONSIDERS are INVALID "
           "and will be discarded."),
}
NO_LITERAL = ("Your `regex` must describe a CLASS of behaviour, not one literal string: it must be "
              "able to match many different phrasings/spellings of the same behaviour. "
              "Character-for-character patterns of a single exact line are INVALID.")

TEMPLATE = """## THE EDIT YOU PROPOSED (unified diff of the skill document)
{diff}

## WHAT THE EXECUTOR PRODUCES
{domain}

## YOUR TASK
State how this edit changes the executor's **observable behaviour**. For each change, give a
regular expression that a script can run against the artefact described above to detect it.

Rules you must follow:
{decision_only}
{no_literal}
- Each assertion must be about BEHAVIOUR (what the executor writes / selects / calls),
  NEVER about outcomes. Assertions such as "the pass rate will improve", "fewer errors",
  "better accuracy" are INVALID and will be discarded.
- `regex` must be a valid Python `re` pattern, applied with re.IGNORECASE to the artefact text.
- `direction` is "up" if the edit should make the matching behaviour MORE frequent, "down" if
  LESS frequent.
- Order your assertions with the one you are most confident about FIRST.
- Give between 1 and 4 assertions.

Answer with strict JSON and nothing else:
{{"assertions": [{{"behaviour": "<one sentence, about what the executor writes/selects>",
  "regex": "<python re pattern>", "direction": "up"|"down"}}, ...]}}
"""

BENCH = {
    "lm": dict(edits=[(r, n) for r in ("r1", "r2", "r3") for n in range(1, 13)],
               skills=lambda r: f"{ST}/runs/evolve_{r}/skills", domain=DOMAIN["lm"]),
    "ssb": dict(edits=[("ssb", n) for n in (1, 3, 4, 5, 6)] + [("ssb2", n) for n in range(1, 12)],
                skills=lambda r: f"{ST}/runs/evolve_{r}/skills", domain=DOMAIN["ssb"]),
}

BAD_OUTCOME = re.compile(r"pass rate|accuracy|score|success rate|correctness|fail(ure)? rate|"
                         r"improve|better|worse|more correct|fewer error", re.I)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bench", choices=("lm", "ssb"), required=True)
    ap.add_argument("--n-samples", type=int, default=3)
    ap.add_argument("--suffix", default="")
    a = ap.parse_args()
    B = BENCH[a.bench]
    outdir = f"{ST}/runs/manifests/lstate{a.suffix}"
    pdir = f"{ST}/runs/lstate/prompts{a.suffix}"
    os.makedirs(outdir, exist_ok=True); os.makedirs(pdir, exist_ok=True)

    def work(unit):
        run, n = unit
        out = f"{outdir}/{a.bench}_{run}_{n:04d}.json"
        if os.path.exists(out): return
        parent = open(f"{B['skills'](run)}/skill_v{n-1:04d}.md").read()
        cand = open(f"{ST}/runs/evolve_{run}/steps/step_{n:04d}/candidate_skill.md").read()
        diff = "".join(difflib.unified_diff(parent.splitlines(True), cand.splitlines(True),
                                            fromfile="before.md", tofile="after.md"))
        prompt = TEMPLATE.format(diff=diff or "(no textual diff)", domain=B["domain"],
                                 decision_only=DECISION_ONLY[a.bench], no_literal=NO_LITERAL)
        open(f"{pdir}/{a.bench}_{run}_{n:04d}.txt", "w").write(
            "=== INPUT WHITELIST: skill diff + domain description ONLY ===\n"
            "=== SYSTEM ===\n" + SYSTEM + "\n\n=== USER ===\n" + prompt)
        samples = []
        for _ in range(a.n_samples):
            rec = {"assertions": [], "_error": None}
            try:
                raw = chat([{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}])
                d = parse_json(raw)
                for x in (d.get("assertions") or [])[:4]:
                    beh = str(x.get("behaviour", "")); rx = str(x.get("regex", ""))
                    dirn = str(x.get("direction", "")).lower()
                    valid, why = True, ""
                    if dirn not in ("up", "down"): valid, why = False, "direction 非法"
                    elif BAD_OUTCOME.search(beh): valid, why = False, "断言涉及结果而非行为"
                    else:
                        try: re.compile(rx)
                        except Exception as ex: valid, why = False, f"正则编译失败:{ex}"
                    rec["assertions"].append(dict(behaviour=beh, regex=rx, direction=dirn,
                                                  valid=valid, invalid_reason=why))
                rec["_raw_len"] = len(raw)
            except Exception as e:
                rec["_error"] = str(e)[:200]
            samples.append(rec)
        json.dump(dict(bench=a.bench, run=run, step=n, n_samples=a.n_samples,
                       input_whitelist=["skill diff", "domain description"],
                       samples=samples), open(out + ".tmp", "w"), ensure_ascii=False, indent=1)
        os.replace(out + ".tmp", out)
        nv = sum(1 for s in samples for x in s["assertions"] if x["valid"])
        print(f"{a.bench}/{run}#{n}: 有效断言 {nv}", flush=True)

    from concurrent.futures import ThreadPoolExecutor
    def safe(u):
        try: work(u)
        except Exception as e: print(f"FAIL {u}: {e}", flush=True)
    with ThreadPoolExecutor(max_workers=8) as ex:
        list(ex.map(safe, B["edits"]))
    print(f"done: {len(B['edits'])} units", flush=True)


if __name__ == "__main__":
    main()
