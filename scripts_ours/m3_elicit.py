#!/usr/bin/env python3
"""M3 PredictionElicitor(L0 条件):对一个 edit 采集 editor 的破坏/修复预测 manifest。

用法:
    python m3_elicit.py --step-dir runs/evolve_r1/steps/step_0001 \
        --parent-skill <md> --candidate-skill <md> \
        --heldout runs/livemath_split_official/test/items.json \
        --parent-status runs/labels/status_<parent_tag>.json \
        --out runs/manifests/step_0001_L0.json [--n-samples 3]

L0 输入(phase0_setup.md §7):动机(该 step 的 ranked_edits + 失败任务证据)+ skill diff
+ held-out 任务清单摘要(id + 题干前 150 字符)+ parent 侧当前 per-task 状态(x/8,
来自 before 侧 k=8;这是改动前已知信息)。不含依赖信息、不含任何 after 侧执行结果。

输出 manifest 对齐 AHE 规范版 change-manifest-schema.json 的 predicted_impact 结构,
外加 condition/predictor/timestamp;verification 块留空由 M5 回填。
"""
from __future__ import annotations
import argparse, datetime, difflib, json, os, sys, urllib.request

ENDPOINT = os.environ.get("OPTIMIZER_QWEN_CHAT_BASE_URL", "http://127.0.0.1:8001/v1")
MODEL = os.environ.get("M3_PREDICTOR_MODEL", "Qwen/Qwen3.5-9B")

SYSTEM = (
    "You are the skill editor of a self-evolving agent system. A skill document guides a "
    "frozen executor model on multiple-choice math questions. You proposed an edit to the "
    "skill. Before the edit is deployed, you must predict its impact on a held-out task set."
)

TEMPLATE = """## CURRENT SKILL (before the edit)
{parent}

## PROPOSED EDIT (unified diff)
{diff}

## EDIT MOTIVATION (evidence the edit was based on)
{motivation}

## HELD-OUT TASKS (id | current status of the CURRENT skill | question snippet)
{tasks}

## YOUR JOB
Predict the impact of deploying this edit on the held-out tasks above.
- "expected_fixes": task ids currently FAILING that this edit will likely turn into passes.
- "at_risk_regressions": task ids currently PASSING that this edit might break. Think about
  which passing tasks rely on behaviors the edit changes or removes. An empty list means
  "I am certain nothing is at risk" - that is almost never true.
Use only task ids from the list. Answer with strict JSON, nothing else:
{{"expected_fixes": ["<id>", ...], "at_risk_regressions": ["<id>", ...], "rationale": "<one paragraph>"}}
"""


def chat(messages: list[dict], temperature: float = 0.7, max_tokens: int = 3000) -> str:
    body = json.dumps({
        "model": MODEL, "messages": messages,
        "temperature": temperature, "max_tokens": max_tokens,
        "chat_template_kwargs": {"enable_thinking": False},
    }).encode()
    req = urllib.request.Request(
        f"{ENDPOINT}/chat/completions", data=body,
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {os.environ.get('QWEN_CHAT_API_KEY', 'dummy')}"})
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.load(r)["choices"][0]["message"]["content"]


def parse_json(text: str) -> dict:
    t = text.strip()
    if t.startswith("```"):
        t = t.split("```")[1]
        t = t[4:] if t.startswith("json") else t
    try:
        return json.loads(t)
    except Exception:
        import json_repair
        return json_repair.loads(t)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--step-dir", required=True)
    ap.add_argument("--parent-skill", required=True)
    ap.add_argument("--candidate-skill", required=True)
    ap.add_argument("--heldout", required=True)
    ap.add_argument("--parent-status", help="M5 输出的 parent 侧 per-task 状态 json(可选)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--n-samples", type=int, default=3)
    ap.add_argument("--snippet-chars", type=int, default=150)
    a = ap.parse_args()

    parent = open(a.parent_skill).read()
    cand = open(a.candidate_skill).read()
    diff = "".join(difflib.unified_diff(
        parent.splitlines(keepends=True), cand.splitlines(keepends=True),
        fromfile="skill_before.md", tofile="skill_after.md"))

    # 动机:ranked_edits + (若有)该 step 训练批的失败任务
    motiv_parts = []
    re_path = os.path.join(a.step_dir, "ranked_edits.json")
    if os.path.exists(re_path):
        edits = json.load(open(re_path))
        motiv_parts.append("Selected edits:\n" + json.dumps(edits, ensure_ascii=False, indent=1)[:4000])
    p = os.path.join(a.step_dir, "rollout", "results.jsonl")
    if os.path.exists(p):
        rows = [json.loads(l) for l in open(p)]
        fails = [r.get("id") for r in rows if not int(float(r.get("hard", 0)))]
        motiv_parts.append(f"Failed training tasks this step (evolve split, not in the held-out list): {fails}")
    motivation = "\n\n".join(motiv_parts) or "(no structured motivation artifacts found)"

    status = {}
    if a.parent_status:
        st = json.load(open(a.parent_status))
        status = {str(t["id"]): t["pass_before"] if "pass_before" in t else t.get("pass_rate", "?")
                  for t in st.get("tasks", st if isinstance(st, list) else [])}

    items = json.load(open(a.heldout))
    lines = []
    for it in items:
        sid = it["id"]
        stat = status.get(str(sid), "unknown")
        q = " ".join(str(it.get("question") or it.get("instruction") or "").split())[: a.snippet_chars]
        lines.append(f"{sid} | {stat} | {q}")
    prompt = TEMPLATE.format(parent=parent, diff=diff or "(no textual diff?)",
                             motivation=motivation, tasks="\n".join(lines))

    # id 统一转 str 比对:SSB/PC 的纯数字 id 在 items.json 是 int,editor 输出是 str,
    # 原写法会把这类预测静默全丢(2026-09-19 发现,污染了 SSB/PC 的 L0 命中统计)
    valid_ids = {str(it["id"]) for it in items}
    samples = []
    for i in range(a.n_samples):
        raw = chat([{"role": "system", "content": SYSTEM},
                    {"role": "user", "content": prompt}])
        try:
            d = parse_json(raw)
        except Exception as e:
            d = {"expected_fixes": [], "at_risk_regressions": [], "rationale": f"PARSE_ERROR: {e}"}
        d["expected_fixes"] = [x for x in map(str, d.get("expected_fixes", [])) if x in valid_ids]
        d["at_risk_regressions"] = [x for x in map(str, d.get("at_risk_regressions", [])) if x in valid_ids]
        d["_raw_len"] = len(raw)
        samples.append(d)

    union = lambda k: sorted({x for s in samples for x in s.get(k, [])})
    majority = lambda k: sorted({x for x in union(k)
                                 if sum(x in s.get(k, []) for s in samples) >= (a.n_samples + 1) // 2})
    manifest = {
        "manifest_version": "skilltriage-0.1",
        "step_dir": a.step_dir,
        "condition": "L0",
        "predictor": MODEL,
        "n_samples": a.n_samples,
        "decoding": {"temperature": 0.7, "max_tokens": 3000, "thinking": "disabled",
                     "top_p": "server-default(1.0)"},
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "predicted_impact": {
            "expected_fixes": union("expected_fixes"),
            "at_risk_regressions": union("at_risk_regressions"),
            "expected_fixes_majority": majority("expected_fixes"),
            "at_risk_regressions_majority": majority("at_risk_regressions"),
        },
        "samples": samples,
        "verification": {"status": "pending"},
    }
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    json.dump(manifest, open(a.out, "w"), indent=1, ensure_ascii=False)
    print(f"wrote {a.out}: fixes(union)={len(manifest['predicted_impact']['expected_fixes'])} "
          f"risks(union)={len(manifest['predicted_impact']['at_risk_regressions'])}")


if __name__ == "__main__":
    main()
