#!/usr/bin/env python3
"""phase11 §三:造两条臂的 repo 副本,并给 reflect.py 加"崩溃留痕"。上游 repo 不动。

修改只有一处,且**不改控制流**:`reflect.py` 的两个
`except Exception: traceback.print_exc(); return None` 里各加一行,把被吞掉的
analyst 崩溃写成结构化 JSON。否则 trainer 的 `skip_no_patches` 同时表示
"没东西可修"和"analyst 崩了"(Phase 4 的 SSB 停滞归因就是这么出错的)。
"""
from __future__ import annotations
import hashlib, os, shutil, sys

ST = "/remote-home/ziyesong/SkillTriage"
REPO = f"{ST}/downloads/repos/SkillOpt"
X3 = f"{ST}/runs/x3"

HELPER = '''

def _record_analyst_crash(kind: str) -> None:
    """SkillTriage 补丁(phase11 §三):把被吞掉的 analyst 崩溃落成结构化痕迹。

    上游这两处 `except` 只 print traceback 就 return None,于是 trainer 的
    `skip_no_patches` 同时表示"没东西可修"和"analyst 崩了"——Phase 4 的 SSB
    停滞归因正是因此出错。本函数**不改控制流**,只多写一行记录。
    """
    import time
    p = os.environ.get("SKILLTRIAGE_ANALYST_CRASH_LOG")
    if not p:
        return
    try:
        with open(p, "a") as fh:
            fh.write(json.dumps({"ts": time.time(), "kind": kind,
                                 "exc": traceback.format_exc()[-2000:]},
                                ensure_ascii=False) + "\\n")
    except Exception:
        pass
'''

OLD_F = """    except Exception:  # noqa: BLE001
        traceback.print_exc()
    return None


def run_success_analyst_minibatch("""
NEW_F = """    except Exception:  # noqa: BLE001
        traceback.print_exc()
        _record_analyst_crash("failure")          # SkillTriage 补丁:留痕
    return None


def run_success_analyst_minibatch("""


def md5(p):
    return hashlib.md5(open(p, "rb").read()).hexdigest()[:10]


def main():
    os.makedirs(X3, exist_ok=True)
    for arm in ("a9", "b35"):
        d = f"{X3}/repo_{arm}"
        if not os.path.isdir(d):
            print(f"拷贝 repo → {arm} …", flush=True)
            shutil.copytree(REPO, d, ignore=shutil.ignore_patterns(".git", "__pycache__", "*.pyc"))
        f = f"{d}/skillopt/gradient/reflect.py"
        s = open(f).read()
        if "_record_analyst_crash" in s:
            print(f"  {arm}: 已打过补丁,跳过"); continue
        assert s.count(OLD_F) == 1, f"{arm}: failure 分支锚点未唯一命中"
        s = s.replace(OLD_F, NEW_F, 1)
        # success 分支:文件末尾那个 except(此时 failure 分支已改名,不会误伤)
        tail_old = """    except Exception:  # noqa: BLE001
        traceback.print_exc()
    return None"""
        assert s.count(tail_old) == 1, f"{arm}: success 分支锚点未唯一命中({s.count(tail_old)} 处)"
        s = s.replace(tail_old, """    except Exception:  # noqa: BLE001
        traceback.print_exc()
        _record_analyst_crash("success")          # SkillTriage 补丁:留痕
    return None""", 1)
        # helper 插到 import 块之后(第一个 def 之前)
        i = s.index("\ndef ")
        s = s[:i] + HELPER + s[i:]
        open(f, "w").write(s)
        import ast; ast.parse(s)
        print(f"  {arm}: reflect.py 已打补丁并通过语法检查 (md5 {md5(f)})", flush=True)

    # 核验:补丁不改控制流 —— 两个 except 块仍然 return None
    for arm in ("a9", "b35"):
        s = open(f"{X3}/repo_{arm}/skillopt/gradient/reflect.py").read()
        assert s.count("_record_analyst_crash(\"failure\")") == 1
        assert s.count("_record_analyst_crash(\"success\")") == 1
        assert s.count("def _record_analyst_crash") == 1
    print("\n两条臂的补丁核验通过(各 1 处 failure + 1 处 success + 1 个 helper)")


if __name__ == "__main__":
    main()
