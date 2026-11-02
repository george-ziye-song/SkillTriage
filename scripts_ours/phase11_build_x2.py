#!/usr/bin/env python3
"""phase11 §二:构造"跨修改类型"的七个臂。不改上游代码,每臂整份拷贝 repo。

规则文本用「initial.md 有、pc_del_i.md 没有」的差集**程序化提取**,保证逐字一致、可审计。
"""
from __future__ import annotations
import difflib, hashlib, json, os, shutil, sys

ST = "/remote-home/ziyesong/SkillTriage"
REPO = f"{ST}/downloads/repos/SkillOpt"
SKILL0 = f"{REPO}/skillopt/envs/spreadsheetbench/skills/initial.md"
# 实测:该配置走的是 **codegen_agent**(codegen_agent.py:139 `_build_system`),
# 真正的 harness prompt 是 codegen_system.md(568 字节单行文件,无结尾换行,
# 所以 `wc -l` 会显示 0 —— 我一开始因此看错了)。
# critical_rules.md / react_system.md 在本配置下根本没被调用。
CR0 = f"{REPO}/skillopt/envs/spreadsheetbench/prompts/codegen_system.md"
X2 = f"{ST}/runs/x2"


def md5(s: str) -> str:
    return hashlib.md5(s.encode()).hexdigest()[:10]


def removed_block(base_lines, var_lines):
    """返回 base 里有、var 里没有的那些行(保持原顺序、逐字)"""
    out = []
    for tag, i1, i2, _j1, _j2 in difflib.SequenceMatcher(None, base_lines, var_lines).get_opcodes():
        if tag in ("delete", "replace"):
            out.extend(base_lines[i1:i2])
    return out


def main():
    base = open(SKILL0).read().splitlines(keepends=True)
    cr = open(CR0).read()

    rules = {}
    for i in (1, 2, 3, 4, 5):
        var = open(f"{ST}/runs/pc/skills/pc_del_{i}.md").read().splitlines(keepends=True)
        blk = removed_block(base, var)
        assert blk, f"del_{i} 没提取到被删行"
        rules[i] = blk
        print(f"R{i}: {len(blk)} 行, 首行 = {blk[0].rstrip()[:70]!r}")

    # 搬家后的 skill = initial 减去全部 5 条
    all_removed = set()
    for b in rules.values():
        all_removed.update(b)
    skill_moved = [l for l in base if l not in all_removed]
    assert len(skill_moved) < len(base)

    def harness_with(keep):
        """harness = 原 critical_rules + 被搬过来的规则(逐字,按 R1..R5 顺序)"""
        blocks = []
        for i in (1, 2, 3, 4, 5):
            if i in keep:
                blocks.append("".join(rules[i]).rstrip("\n"))
        if not blocks:
            return cr
        return cr.rstrip("\n") + "\n\n## Additional Required Practices\n" + "\n\n".join(blocks)

    ARMS = {"x2_init": (None, None)}                       # 原版 skill + 原版 harness(两侧共用的 before)
    for i in (1, 2, 3, 4, 5):                              # **skill 侧**:从 skill 删第 i 条
        ARMS[f"x2_s{i}"] = (
            open(f"{ST}/runs/pc/skills/pc_del_{i}.md").read().splitlines(keepends=True), None)
    ARMS["x2_base"] = (skill_moved, {1, 2, 3, 4, 5})       # 搬家基线(harness 侧的 before)
    for i in (1, 2, 3, 4, 5):                              # **harness 侧**:从 harness 删第 i 条
        ARMS[f"x2_h{i}"] = (skill_moved, {1, 2, 3, 4, 5} - {i})

    os.makedirs(X2, exist_ok=True)
    man = {"note": "跨修改类型:把 5 条规则从 ## Skill 段逐字搬到 harness critical_rules 段,再逐条删",
           "rule_texts": {f"R{i}": "".join(b) for i, b in rules.items()},
           "arms": {}}
    for arm, (sk, keep) in ARMS.items():
        d = f"{X2}/repo_{arm}"
        if not os.path.isdir(d):
            print(f"拷贝 repo → {arm} …", flush=True)
            shutil.copytree(REPO, d, ignore=shutil.ignore_patterns(".git", "__pycache__", "*.pyc"))
        sp = f"{d}/skillopt/envs/spreadsheetbench/skills/initial.md"
        cp = f"{d}/skillopt/envs/spreadsheetbench/prompts/codegen_system.md"
        skill_txt = open(SKILL0).read() if sk is None else "".join(sk)
        harness_txt = cr if keep is None else harness_with(keep)
        open(sp, "w").write(skill_txt)
        open(cp, "w").write(harness_txt)
        man["arms"][arm] = dict(skill_md5=md5(skill_txt), harness_md5=md5(harness_txt),
                                skill_chars=len(skill_txt), harness_chars=len(harness_txt),
                                rules_in_harness=sorted(keep) if keep else [],
                                side=("skill" if arm.startswith("x2_s") else
                                      "harness" if arm.startswith("x2_h") else "baseline"),
                                deleted_rule=(None if arm in ("x2_init", "x2_base")
                                              else int(arm[-1])),
                                repo=d, skill_path=sp)
        print(f"  {arm}: skill {len(skill_txt)}B(md5 {md5(skill_txt)}) | "
              f"harness {len(harness_txt)}B(md5 {md5(harness_txt)}) | "
              f"harness 里的规则 {sorted(keep) if keep else '—'}", flush=True)

    # 核验:x2_init 与 x2_base 的「全文 system prompt 信息量」应当相同(只是分段不同)
    a = man["arms"]
    assert a["x2_init"]["skill_chars"] + a["x2_init"]["harness_chars"] > 0
    for i in (1, 2, 3, 4, 5):
        assert a[f"x2_h{i}"]["harness_chars"] < a["x2_base"]["harness_chars"], f"h{i} 没删掉东西"
        assert a[f"x2_s{i}"]["skill_chars"] < a["x2_init"]["skill_chars"], f"s{i} 没删掉东西"
    json.dump(man, open(f"{X2}/manifest.json", "w"), ensure_ascii=False, indent=1)
    print(f"\nsaved {X2}/manifest.json")
    print(f"总计 {len(ARMS)} 臂 × 44 题 × k=8 = {len(ARMS)*44*8} rollout")


if __name__ == "__main__":
    main()
