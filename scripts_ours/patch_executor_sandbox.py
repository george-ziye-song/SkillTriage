#!/usr/bin/env python3
"""给 SkillOpt 副本的 codegen executor 打「输入沙箱」补丁。用法:patch_executor_sandbox.py <repo_dir>

**为什么**(2026-09-24 审计):`executor.run_generated_code` 已经在临时目录里跑脚本,但把**真实数据集路径**
注成 INPUT_PATH。模型代码一旦 `wb.save(INPUT_PATH)` / 另存到同目录 / `os.remove`,就直接改写共享数据集。
Phase 2(09-17)和本轮(09-22~24)两次事故、共 13 个 _init.xlsx 被改写或删除,机制都是这个。
react 路径(rollout.py:317-321)早就把输入 copy2 到 work_dir 再跑,codegen 路径漏了。

**改法**(对上游语义透明):在同一个 TemporaryDirectory 里把 input_path 拷一份,把**拷贝的路径**注进脚本。
输出仍写到真实 output_path,评测不受影响。GPFS 不支持 chattr +i,root 又无视权限位,所以这是唯一可靠的防线。
**只打在我们的副本上,不动 downloads/repos/SkillOpt(Phase 2 用『git 零修改』当过复现凭证)。**
"""
import sys, os, shutil
repo = sys.argv[1]
f = f"{repo}/skillopt/envs/spreadsheetbench/executor.py"
s = open(f, newline="").read()
if "SkillTriage 输入沙箱" in s:
    print(f"  {repo}: 已打过补丁"); sys.exit(0)
nl = "\r\n" if "\r\n" in s else "\n"
old = (f"    ) as temp_dir:{nl}"
       f"        runner = os.path.join(temp_dir, \"runner.py\"){nl}")
new = (f"    ) as temp_dir:{nl}"
       f"        # SkillTriage 输入沙箱(2026-09-24):模型代码只能碰输入的临时拷贝,{nl}"
       f"        # 不能改写共享数据集。与 rollout.py 的 react 路径(copy2 到 work_dir)对齐。{nl}"
       f"        _sandbox_input = os.path.join(temp_dir, os.path.basename(input_path)){nl}"
       f"        shutil.copy2(input_path, _sandbox_input){nl}"
       f"        script = RUNNER_TEMPLATE.format({nl}"
       f"            input_path=_sandbox_input, output_path=output_path,{nl}"
       f"            user_code_indented=indented,{nl}"
       f"        ){nl}"
       f"        runner = os.path.join(temp_dir, \"runner.py\"){nl}")
assert s.count(old) == 1, f"{repo}: 锚点未唯一命中({s.count(old)})"
s = s.replace(old, new, 1)
if f"import shutil{nl}" not in s:
    s = s.replace(f"import tempfile{nl}", f"import shutil{nl}import tempfile{nl}", 1)
shutil.copy2(f, f + ".orig")
open(f, "w", newline="").write(s)
import ast; ast.parse(s.replace("\r\n", "\n"))
print(f"  {repo}: 已打沙箱补丁(原件存为 executor.py.orig)")
