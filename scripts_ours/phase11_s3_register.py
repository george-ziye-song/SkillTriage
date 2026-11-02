#!/usr/bin/env python3
"""把 Phase 11 §三 已确定的 infra 发现登记进 canonical_numbers.json。
这些数不依赖后续采集结果,是四次验收当场测得的。"""
import json, os
ST="/remote-home/ziyesong/SkillTriage"; LEDGER=f"{ST}/runs/analysis/canonical_numbers.json"; TODAY="2026-09-22"
new={}
def add(k,v,d,s,dat,note=None):
    new[k]=dict(value=v,definition=d,source_script=s,source_data=dat,computed=TODAY,
                cited_by=["phase11_section3_setup.md","phase11_results.md"],supersedes=[],
                note=note,status="current",superseded_by=None)
SCR="scripts_ours/phase11_x3_accept.py"; DAT="runs/analysis/phase11/section3_acceptance.json"

add("phase11_s3_infra_trajectory", [64.17, 26.25, 18.75, 2.5],
    "SSB 进化 rollout 的 infra 失败率,四次验收依次:历史那轮 / 修完前 3 处后 / 修完第 4 处后 / "
    "修完第 5 处后。口径 = 精确标记(task-timeout, llm-call-failed, Connection reset, Broken pipe, "
    "chat call failed)占全部 rollout;**不可用 '500' 等宽松串**,会撞上单元格数值",
    SCR, DAT,
    note="验收线 <5%。**4/5/6 三处修复是开跑后才查出来的**,而它们是同一类毛病的三次显形:"
         "窗口与超时参数当初按 LiveMath 的单题 rollout 定,对 SSB 的多轮 agent 与大 minibatch "
         "analyst 全都不够。此前它们混在一起被归因成『server 争抢』")
add("phase11_s3_fix4_context_window", 32768,
    "修复 4 之前 4B executor 的 `--max-model-len`。SSB 是 30 轮 agent,输入一超 "
    "`max_completion_tokens`(16384)就必然 HTTP 400(16384+16384=32768 正好撞上限);"
    "模型 config.json 的 text_config.max_position_embeddings 实为 **262144**。改为 131072 后 400 清零",
    SCR, "runs/logs/x3_vllm_8000.log",
    note="**不是新发现**:Phase 6 审计里就记了『860 条 @16384 在 4B executor 日志』,"
         "当时归类为『与 optimizer 无关』而放过。它很可能是历史那轮 64.17% 的一大块成因")
add("phase11_s3_fix5_train_rollout_median_s", 595,
    "训练 rollout(带 `use_eval_feedback=True`)的每题耗时**中位数**,秒。"
    "用 `predictions/<task>/` 里首末文件的 mtime 间隔量得,n=40",
    SCR, "runs/evolve_x3a/steps/step_0001/",
    note="对照:评测臂(臂C/D,无反馈循环)同机同并发同窗口下中位仅 **85 秒**、p90 267 秒。"
         "**600 秒的 exec_timeout 正好砍在训练 rollout 的中位数上** → 改为 1800(仅进化臂;"
         "臂C/D 保持 600,因为那是所有历史 rerun 层的口径)")
add("phase11_s3_fix6_analyst_prompt_tokens", 131073,
    "analyst(reflect 阶段)一次调用的总 token 数 = 123,073 输入 + 8,000 输出,"
    "而 9B optimizer 的 `--max-model-len` 是 131,072 → **超出 1 个 token**,HTTP 400",
    SCR, "runs/x3/analyst_crash_a9.jsonl",
    note="**是修改 3(给 reflect.py 两个被吞的 except 加结构化留痕)当场抓到的**,第一步就 3 次。"
         "上游只 `traceback.print_exc()` 然后 return None,于是 trainer 的 `skip_no_patches` "
         "同时表示『没东西可修』和『analyst 崩了』——Phase 4 对 SSB 停滞的归因出错正是这个机制。"
         "修法:9B `--max-model-len` → 262144(模型上限);**不改 minibatch_size**,那会改变梯度协议")

led=json.load(open(LEDGER)); nums=led["numbers"]; added=[]
for k,v in new.items():
    if k in nums: v["cited_by"]=sorted(set(nums[k].get("cited_by",[])+v["cited_by"]))
    else: added.append(k)
    nums[k]=v
led["tally"]={"total":len(nums),
              "current":sum(1 for v in nums.values() if v.get("status")=="current"),
              "superseded":sum(1 for v in nums.values() if v.get("status")=="superseded")}
led["meta"]["date"]=TODAY
json.dump(led,open(LEDGER+".tmp","w"),ensure_ascii=False,indent=1); os.replace(LEDGER+".tmp",LEDGER)
print(f"新增 {len(added)} 条;台账 tally = {led['tally']}")
for k in added: print("  +",k,"=",nums[k]["value"])
