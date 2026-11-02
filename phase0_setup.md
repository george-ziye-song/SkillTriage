# Phase 0 Setup — SkillTriage 最小闭环

> v1,2026-09-11。规则:**实际跑的值必须和本文档一致;要改参数,先改这里再跑**。
> 每个参数标注来源:`[代码]` = 抄自基座代码(给文件路径),`[论文]` = 抄自论文(给 table/section),`[自定]` = 我们自己定的(给理由)。
> Phase 0 目标(engineering_plan §3):跑通最小进化循环;产出 **H0**(k=2 式 flip 里 noise flip 占比)和 **L0**(editor 自报预测 breakage 的 precision/recall 基线);go/no-go 判据见 §10。

---

## 1. 硬件与节点

| 项 | 值 |
|---|---|
| 节点 | 容器 hostname `5ede7c2d7318`,**8×NVIDIA A100 80GB PCIe**(nvidia-smi 确认,2026-09-11 全部空闲) |
| GPU 分配 | **只允许使用 GPU 4–7(用户 2026-09-11 明确指示;GPU 0–3 属于其他人)**。当前:GPU 4 = executor server(Qwen3.5-4B,port 8000);GPU 5 = optimizer/editor server(Qwen3.5-9B,port 8001);GPU 6–7 备用(k=8 重跑高峰可加 replica,用完释放)。启动初期曾误用 GPU 0/1,当日已迁移并重启全部任务 |
| 磁盘 | GPFS `/remote-home/ziyesong`(持久盘;根盘/容器盘会被清空,任何产出不落在 `/root` `/tmp`) |
| 断点续跑 | SkillOpt 原生 `runtime_state.json`(trainer 支持 resume)[代码 skillopt/engine/trainer.py];长任务必须依赖它(共享服务器约定) |

## 2. 软件环境(全部版本 pin 死)

| 组件 | 值 | 说明 |
|---|---|---|
| vLLM server 环境 | conda env `oprd_repro`:Python 3.12.13、**vllm 0.19.1**、torch 2.10.0+cu128 | 现成环境,零安装 |
| SkillOpt client 环境 | `/remote-home/ziyesong/SkillTriage/venv`(Python 3.12.13 venv) | `pip install -e downloads/repos/SkillOpt json_repair`(tuna 镜像);json_repair 必装,否则非 OpenAI backend 的自由格式 JSON edits 会被静默丢弃 [代码 SkillOpt/requirements.txt 注释] |
| SkillOpt 代码版本 | github.com/microsoft/SkillOpt @ **79124b3**(2026-09-11 shallow clone,MIT) | 本地 `SkillTriage/downloads/repos/SkillOpt` |
| 参照 repo 版本 | rethinkskill @ 8252445;AHE @ 8b2a55d;HarnessLens @ 369a5c8 | 协议参照/备胎/baseline |
| 网络规则 | 一切下载 `env -u http_proxy -u https_proxy -u all_proxy`;HF 走 `HF_ENDPOINT=https://hf-mirror.com` 且必须 `HF_HUB_DISABLE_XET=1` | hub 1.26 默认 Xet 协议连 cas-server.xethub.hf.co,不在镜像内,401(2026-09-11 实测) |

## 3. 模型

| 角色 | 模型 | HF repo(hf-mirror 已验证存在) | 本地路径 | 服务 |
|---|---|---|---|---|
| executor(做题) | Qwen3.5-4B | `Qwen/Qwen3.5-4B` | `/remote-home/ziyesong/models/Qwen3.5-4B` | vLLM OpenAI endpoint,GPU 0,port 8000 |
| optimizer / editor(改 skill + 写预测 manifest) | Qwen3.5-9B | `Qwen/Qwen3.5-9B` | `/remote-home/ziyesong/models/Qwen3.5-9B` | vLLM OpenAI endpoint,GPU 1,port 8001 |

- 选型来源:executor = SkillOpt 官方用过的 Qwen 档位 [论文 SkillOpt Table 1 的 Qwen3.5-4B 行],且 `.env.example` 示例就是 `QWEN_CHAT_MODEL=Qwen/Qwen3.5-4B` [代码 SkillOpt/.env.example];editor 用 9B 对应 engineering_plan §6.2。
- 可行性依据:Qwen3.5-4B 在 LiveMath no-skill = **22.4**(> engineering_plan 的 15% 红线,不必预设换 9B)[论文 SkillOpt Table 1];Qwen 系 skill 效应旁证:WikiSkill 4B/9B +12.3/+17.5 [论文 WikiSkill],RethinkingSkills 八模型分析 Qwen3.5-Plus 为正 [论文 2608.02636 A12]。
- 注意:Qwen3.5 是多模态架构(`qwen3_5`,image-text-to-text);我们只用纯文本。vLLM 0.19.1 对该架构的支持在 §9 首次起服时验证,不行则升级 vllm(备选:pip 装最新 vllm 到新 env)。

### vLLM serve 命令(精确)

```bash
# executor:Qwen3.5-4B,GPU 0,port 8000
CUDA_VISIBLE_DEVICES=0 /remote-home/share/data116/ziyesong/miniconda3/envs/oprd_repro/bin/python -m vllm.entrypoints.openai.api_server \
  --model /remote-home/ziyesong/models/Qwen3.5-4B \
  --served-model-name Qwen/Qwen3.5-4B \
  --host 127.0.0.1 --port 8000 \
  --max-model-len 32768 --gpu-memory-utilization 0.90

# editor:Qwen3.5-9B,GPU 1,port 8001(同上,改 model/name/port=8001;
# 但 --max-model-len 131072!见下)
```

- `--host 127.0.0.1` [自定:共享服务器不对外暴露端口]。
- `--max-model-len`:**4B(executor)= 32768;9B(editor)= 131072** [自定+实测教训 2026-09-11:进化 step 1 的 reflection 调用(9B 读 8 条失败轨迹的 minibatch)输入即达 24,769 tokens,+8000 输出超 32768 → HTTP 400 全灭。9B 侧上下文改 131072(模型上限 262144,A100-80G 放 9B 的 KV cache 无压力);4B 只做单题 rollout,32768 足够]。
- **不传 `--generation-config` 覆盖**:采样参数按请求端为准(见 §5),请求没发的参数(top_p 等)落到模型自带 `generation_config.json` 的默认值——该文件的实际内容下载后抄录在 §9 [代码事实:qwen_backend 不发 top_p,见 §5]。

## 4. 数据集(Phase 0 只用 LiveMath)

| 项 | 值 | 来源 |
|---|---|---|
| 数据集 | LiveMathematicianBench(月更数学论文 MCQ) | [代码 SkillOpt data/README.md] |
| HF repo | `LiveMathematicianBench/LiveMathematicianBench`(dataset) | 同上 |
| **revision pin** | `b72450f6ce96c26158d64d945a5d31ef7727be41` | [代码 SkillOpt data/livemathematicianbench_id_split/split_manifest.json 的 source_revision]——必须 pin,否则月更后文件变多、切分错位 |
| 源文件 | `data/202511/qa_202511_final.json`、`data/202512/...`、`data/202601/...`、`data/202602/...` 共 4 个月度文件,177 题 | 同 manifest |
| 本地位置 | `SkillTriage/downloads/datasets/LiveMathematicianBench`(若该 revision 含多于 4 个月度文件 → 建 curated 目录只放这 4 个,因为 loader 递归 glob 全部 `qa_*_final.json` [代码 dataloader.py `_iter_monthly_files`]) | |
| split | **直接按官方 id_split 的 ID 清单物化**(`data/livemathematicianbench_id_split/{train,val,test}/items.json` 的 id → 从 4 个月度文件 rehydrate 完整 item)→ `runs/livemath_split_official/`,`split_mode=split_dir` 使用;**train 35 / val(selection) 17 / test 125**,177 个 id 全部命中,2026-09-11 校验通过 | [代码 id_split manifest]。**弃用 ratio 现场切分**:实测 ratio 2:1:7 + seed 42 在当前代码下切出 35/18/124,与官方 35/17/125 差一题(取整实现与官方生成时不同)——教训:能拿 ID 清单就不要信"同 seed 重切" |
| 判分 | 程序化零 LLM:抽 `<answer>` 标签 → label 归一化(strip/upper/去 `.):`)→ 与 gold 精确匹配;per-item 选项确定性打乱(sha256(seed:id)) | [代码 envs/livemathematicianbench/evaluator.py] |
| 初始 skill | `skillopt/envs/livemathematicianbench/skills/initial.md`(MCQ 启发式,约 200 词) | [代码] |

**split 的用法映射**(engineering_plan §6.1):evolve split = SkillOpt 原生 train(35)+val(17);**held-out measurement split = test(125),只做 k=8 重跑、对进化不可见**。Phase 0 不再单独切 final test [自定:177 题切不出第三份有统计力的集合;LiveMath 月更,202603+ 的新月份留作将来的天然 final test]。

## 5. 解码参数(最关键一节)

### 5.1 executor(rollout 与 k=8 重跑,同一套)

| 参数 | 值 | 来源 |
|---|---|---|
| temperature | **0.7** | [代码 qwen_backend.py `_resolve_temperature`:role env → generic env → **默认 0.7**]。我们不设 env,即用默认 |
| top_p | **不发送**(落到模型 `generation_config.json` 的 server 端默认;实际值见 §9) | [代码 qwen_backend payload 只含 model / messages / max_tokens / temperature / chat_template_kwargs,无 top_p] |
| max_tokens | **8000**,发送键名 `max_tokens` | [代码:`QWEN_CHAT_MAX_TOKENS` 默认 8000;发送值 = min(env 配置 max_completion_tokens=16384, backend max_tokens=8000) = 8000;`USE_MAX_COMPLETION_TOKENS` 默认 false → 用 `max_tokens` 键][livemath config 的 16384 是给 GPT 写的,qwen_chat 默认 cap 到 8000,non-thinking MCQ 足够] |
| thinking mode | **disabled**(发送 `chat_template_kwargs: {enable_thinking: false}`)。**必须用角色级 cfg key**:`model.target_qwen_chat_thinking_mode=disabled model.optimizer_qwen_chat_thinking_mode=disabled`(外加 generic 的一份) | [代码 configs/_base_/default.yaml 注释:"Pin disabled 复现发表的 non-thinking 数字"]。**坑(2026-09-11 实测)**:只设 generic `model.qwen_chat_thinking_mode` 无效——YAML 默认里角色级 key 是空串 `""`(非 None),会遮蔽 generic 值并映射回 server_default,而 Qwen3.5 模板默认**开** thinking。判据:运行日志不得出现 "thinking mode is left to the server's chat template" 警告 |
| reasoning_effort | 不发送(qwen_chat 显式丢弃该参数) | [代码 qwen_backend.py L506-509 `del reasoning_effort`] |
| seed | **不发送**(qwen_chat payload 无 seed 字段);k=8 的 8 个样本靠 temperature 采样彼此独立 | [代码事实]。与 engineering_plan §4 "seed 不同"的偏差见 §8-1 |
| max_turns | 1(单轮 MCQ) | [代码 configs/livemathematicianbench/default.yaml] |
| exec_timeout | 300 s / 次调用 | 同上 |
| workers(并发) | 64 | 同上 |

### 5.2 optimizer / editor(Qwen3.5-9B)

与 5.1 相同的 backend 默认:temperature 0.7、top_p 不发送、max_tokens 8000、thinking disabled [代码 qwen_backend 同一套 role env 机制,OPTIMIZER_* 前缀可分开配,我们不配即同默认]。论文没写 optimizer 的解码参数,按代码默认执行 [规则:代码没有才查论文,论文也没有则用代码默认]。

### 5.3 k=8 重跑协议

| 项 | 值 | 来源 |
|---|---|---|
| k | 8 次独立 rollout / 题 / skill 版本 | [engineering_plan §2.1;AFlow 每候选 5 次的先例,论文 AFlow §4] |
| 实现 | `scripts/eval_only.py --config ... --skill <skill_vNNNN.md> --split test` 外层跑 8 遍,每遍独立 out_root | [代码 scripts/eval_only.py;它原生单遍,外层循环是我们的包装] |
| before 侧共享 | 同一 parent skill 状态只跑一次 k=8,该状态下所有候选 edit 共享 before | [engineering_plan §6.3 省钱点] |
| 标签规则 | 每题算 pass rate(x/8);regression 候选门槛 = 下降 ≥2/8 **且** two-proportion binomial test p<0.05;全表做 BH-FDR 校正,raw / corrected 双报 | [engineering_plan §2.6/§4] |
| 对照口径 | 同时复刻 AHE 的口径("k 全 pass 才记 pass",flip=状态翻转)算一遍,两套并报直接可比 | [代码 AHE evolve.py `compute_stats` / `compute_iteration_diff`] |
| 成本 | 125 题 × 8 = 1000 次单轮生成 / 侧;15 个 edit 的 after 侧 ≈ 1.5 万次生成,4B vLLM 单卡轻松 | [engineering_plan §6.3] |

## 6. SkillOpt 循环参数(全抄官方默认,只覆盖 model/backend/数据路径)

来自 `configs/_base_/default.yaml` + `configs/livemathematicianbench/default.yaml` [代码],逐项:

| 参数 | 值 | 说明 |
|---|---|---|
| train.num_epochs | 4 | |
| train.batch_size | 40(LiveMath train 只有 35 → 实际全量) | |
| train.accumulation | 1 | |
| train.seed | 42 | |
| gradient.minibatch_size | 8 | reflection 的 failure/success 分组批 |
| gradient.merge_batch_size | 8 | |
| gradient.analyst_workers | 16 | |
| optimizer.learning_rate | 4(每步最多 4 条 edit) | textual LR |
| optimizer.min_learning_rate | 2 | |
| optimizer.lr_scheduler | cosine | |
| optimizer.skill_update_mode | patch | |
| optimizer.use_slow_update | true,slow_update_samples 20 | epoch 级 |
| optimizer.use_meta_skill | true | |
| evaluation.use_gate | true(gate = selection 分**严格大于**才 accept,打平拒)[代码 evaluation/gate.py] | Phase 0 观测模式:gate 照常运行,我们只旁路记录;不拦截 |
| **train.num_epochs(我们的偏差)** | 进化 run 用 **12**(官方默认 4) | [自定] LiveMath train=35 < batch=40 → 每 epoch 只 1 个 step/候选;4 epochs 只产 4 个候选,达不到 Phase 0 需要的 10–15 个 edit(engineering_plan §3 0.4)。12 epochs ≈ 12 个候选(accepted+rejected)。其余循环参数不动;论文口径对照时注明此偏差 |
| **slow update / meta skill 的实际状态(事后偏差,2026-09-11 实测)** | 配置开着(官方默认),但**guidance/memory 调用每个 epoch 都 fail-soft 失败**,等效于全程关闭 | 原因:这两个 optimizer 调用把 20 个对比样本的完整轨迹塞进 prompt,输入 ~123k tokens,+8000 输出超过 9B server 的 131072 上限 → HTTP 400,trainer 捕获后打印 "no guidance/memory produced" 继续跑。影响评估:核心循环(reflect→aggregate→gate)不受影响;slow update 的 per-task 四分类对比统计(improved/regressed/…)照常产出并记录;skill 的 SLOW_UPDATE 保护区全程为空 → step 级 edit 谱系更干净。每个 epoch 失败方式一致,等效配置自洽。Phase 1 若要启用这两件:9B server 提到 262144,或减小 slow_update_samples |
| env.* | 见 §4/§5 | |

**我们的覆盖项**(通过 `--cfg-options` / 环境变量,其余一律不动):

```
model.optimizer_backend=qwen_chat  model.target_backend=qwen_chat
model.optimizer=Qwen/Qwen3.5-9B    model.target=Qwen/Qwen3.5-4B
model.qwen_chat_thinking_mode=disabled
env.split_mode=ratio  env.data_path=<curated 数据目录>  env.split_output_dir=runs/livemath_split
env.out_root=runs/evolve_r1
环境变量:TARGET_QWEN_CHAT_BASE_URL=http://127.0.0.1:8000/v1
        OPTIMIZER_QWEN_CHAT_BASE_URL=http://127.0.0.1:8001/v1
        QWEN_CHAT_API_KEY=dummy(vLLM 不校验,占位)
```

## 7. 测量层(Phase 0 范围内的 M1/M3/M5)

- **M1(日志)**:Phase 0 直接用 SkillOpt 原生落盘,零改码——每步 `out_root/steps/step_NNNN/` 自动写 `merged_patch.json`(全部候选)、`ranked_edits.json`(被选 edits,gate 前)、`candidate_skill.md`、`edit_apply_report.json`、`selection_eval/`(per-task 结果)、`step_record.json`(accept/reject)、`trajectory_digest.json`(rejected edits);外加每步 skill 快照 `skills/skill_vNNNN.md` [代码 trainer.py,见 notes/repo_SkillOpt.md §3]。
- **M3(预测采集,L0 条件)**:每个 edit 产生后、k=8 重跑前,用 editor 同款 Qwen3.5-9B 按 **AHE 规范版 manifest** 格式生成预测:字段 `predicted_impact.expected_fixes` / `predicted_impact.at_risk_regressions` / `rationale`,外加我们的 `condition: L0`、`predictor`、强制 `timestamp` [代码 AHE skills/.../change-manifest-schema.json;engineering_plan §2 草案的 `predicted_regressions` 字段名弃用,对齐 AHE]。L0 输入 = 该 edit 的动机错题记录 + skill diff + **held-out 任务清单摘要**(125 题的 id + 题干前 ~150 字符),**不含**依赖信息。清单是必需件:editor 从没见过 held-out 题,没有清单它无法点名任务 id;所有 L 级条件都带同一份清单,级差只在依赖/历史证据 [自定,协议决策 2026-09-11;AHE 在同一套 89 题上进化+预测所以没这个问题,我们的 held-out 测量必须显式给任务宇宙]。manifest 落盘时间戳必须早于重跑开始(时间线隔离)。每 edit 采 3 次预测取并/平均 [engineering_plan §6.2 "每条件采 3 次"]。可选对照:同时在 evolve split(editor 见过的题)上采一份预测,与 AHE 的 in-distribution 设定直接可比。
- **M5(打标)**:§5.3 的双口径。脚本骨架抄 AHE `compute_iteration_diff`(9 态转移矩阵 + per-task (prev_n_pass, cur_n_pass))[代码 AHE evolve.py L830],在其上加 binomial + BH。
- L0 评分:predicted vs true(fix / regression 分开,precision + recall),对照 AHE 的 33.7/51.4/11.8/11.1 [论文 AHE Fig.4]。

## 8. 与 engineering_plan 的已知偏差(诚实记录)

1. **k=8 无 per-call seed**:qwen_chat 不发 seed,样本随机性来自温度采样(每次结果不可逐位复现,但统计上等价)。后续要 seed 级复现可给 qwen_backend.py 加 `seed` 字段(约 5 行);Phase 0 不改基座代码 [自定:少动仪器]。
2. **top_p 非显式 0.95**:engineering_plan §6.2 写 top-p 0.95,但基座代码不发 top_p → 以代码行为为准,用模型 generation_config 默认,实际值记录在 §9。
3. **不切独立 final test**:见 §4 映射。
4. **LiveMath 上 true regression 预期偏低**:RethinkingSkills Table A13 显示其招牌 6.6 分案例三次重跑翻转(+6.0)——LiveMath 是 noise-flip 富集场。Phase 0 在此的主产出是 **H0 分解和 L0 基线**;"true fix 与 true regression 各 ≥10" 的 go/no-go 若 LiveMath 达不成,按计划转 SpreadsheetBench(Phase 1)再判,不算 kill [notes/proposal_fact_check.md §五]。

## 9. 实测记录(跑到哪填到哪)

- [x] 模型下载:4B 完成(18G);**两个模型的 repo 都没有 `generation_config.json`** → 请求端不发的采样参数落到 vLLM server 默认:**top_p = 1.0、top_k = -1(不截断)、无 repetition penalty**。结论:实际解码 = temperature 0.7(client 发)+ top_p 1.0(vLLM 默认)。架构 `Qwen3_5ForConditionalGeneration`(model_type `qwen3_5`,多模态,max_position 262144)
- [x] vllm 0.19.1 加载 Qwen3.5 成功(qwen3_5 架构,vit attention=FLASH_ATTN,GDN linear-attn Triton/FLA kernel;torch.compile 43s;两个 server 起服正常,烟测通过)
- [x] split 校验:**ratio 现场切分 = 35/18/124,与官方不一致 → 弃用**;改为按官方 id_split 物化 `runs/livemath_split_official/`(35/17/125,177 id 全命中,2026-09-11)
- [x] base pass rate(4B + initial skill,test 125,k=1,thinking disabled):**hard = 0.2560**(32/125;runs/base_rate_4b;论文参考:no-skill 22.4 / SkillOpt 后 52.0)→ 高于 15% 红线,4B 起步确认。真 no-skill 对照(空 skill 文件):**hard = 0.2560**——与 initial skill 完全同分,initial skill 在 4B 上零净聚合增益(per-task 是否同集合待 M5 级对比;这也预示 evolve 起点附近 gate 信号将主要由噪声主导,正合 H0 研究)
- [x] 进化 run 启动(2026-09-11,runs/evolve_r1,12 epochs × 1 step;`[initial skill] .../initial.md (1018 chars)` 已确认;base_seeds=[43] 为 trainer 派生默认;slow update 的接受策略是官方默认 force-accept/unconditional)
- **两个启动期的坑(已修,写给复现者)**:① `env.skill_init` 是相对路径,工作目录不在 SkillOpt repo 根时会静默 fallback 到 blank skill(日志出现 "no initial skill file — starting from blank" 即中招)→ 必须传绝对路径;② `evaluation.eval_test` 官方默认 true(每 epoch 在 test 上跑 k=1),我们改 false [自定]:test 只留给 k=8 重跑,省 12×125 次生成、并让 post-hoc L0 采集相对 test 的时间线更干净
- [x] **initial skill 的 k=8 完成(2026-09-11)**:8 次独立 k=1 的聚合分横跨 **0.232–0.304**(29~38 题,极差 7.2pp);per-task 分布(runs/labels/status_init.json):0/8 有 45 题,8/8 仅 7 题,**中间地带(不稳定题)73/125 = 58.4%**,mean rate 0.273
- [x] **H0 null 实验(同一 skill 自比,init k1-4 vs k5-8,runs/labels/null_init_AvsB.json)**:我们的口径(Fisher p<0.05 + Δ≥2/8)= **0 true_fix / 0 true_break(零假阳性,校准通过)**;**AHE k=2 口径 = 9 个幻影 regression + 9 个幻影 fix(无任何 edit)**;理论期望(Σp²(1−p²) 按实测 rate 分布)= 8.3,与观测 9 吻合。含义:在本 testbed 的 flakiness 下,AHE 式 k=2 flip 标签的噪声底 ≈ 8-9 个/轮/125 题——H0 的核心测量已经落地。注意 null 用的是 4v4(单个 8 次集合只能这么拆),正式 edit 标签用 8v8
- [x] 最小进化 run 完成(2026-09-12):12 步 = **3 accept(step 1/2/4)+ 9 reject**;selection 0.1765→0.7059;held-out k=8 均值 init 0.273 → 终点 0.447。全部 13 个 skill 状态 k=8 重跑完毕(worker 自动消费)
- [x] **H0 与 L0 数字已出,完整结果见 `phase0_results.md`**。要点:AHE k=2 口径 199 个 regression 标签 vs true 11 个(**94.5% 噪声**);L0 对 true break 的 precision **1.2%**(≈随机),fix/break 不对称复现(recall 52.9% vs 27.3%);gate 审计抓到 2 次假拒绝(edit 8/10 held-out 实为 +3.0/+2.8pp)。**go/no-go 通过,进 Phase 1**
- 协议教训(Phase 1 要改的):k=8 支撑 raw+null 校准级标签,FDR-hard 需对候选任务定向 k=16~32;L0 需在线采集(本轮为事后离线+输入白名单)

## 10. go/no-go(engineering_plan §3 Phase 0 原文)

管线稳定;edits 有真实效应(true fix 与 true regression 都存在,各 ≥10);L0 复现 blindness。若 true regression 几乎不出现 → 换 SpreadsheetBench 或放宽 edit 幅度再试;仍无 → 回到选题讨论(诚实 kill 条件)。

## 11. 运行手册(按顺序)

```bash
V=/remote-home/ziyesong/SkillTriage/venv/bin/python
CFG=/remote-home/ziyesong/SkillTriage/downloads/repos/SkillOpt/configs/livemathematicianbench/default.yaml

# 0) 下载(已在跑):bash downloads/dl_models.sh(去代理 + hf-mirror + DISABLE_XET)
# 1) 起两个 vLLM server(§3 命令),健康检查:curl 127.0.0.1:8000/v1/models
# 2) 环境变量(§6);切分 materialize + 校验(§9)
# 3) base rate:$V downloads/repos/SkillOpt/scripts/eval_only.py --config $CFG \
#      --skill downloads/repos/SkillOpt/skillopt/envs/livemathematicianbench/skills/initial.md \
#      --split test --cfg-options env.split_mode=ratio env.data_path=... env.out_root=runs/base_rate ...
# 4) 最小进化:$V downloads/repos/SkillOpt/scripts/train.py --config $CFG --cfg-options <§6 覆盖项>
# 5) k=8 重跑:对 runs/evolve_r1/skills/skill_v*.md 每版本,eval_only.py --split test × 8 遍
# 6) M3 manifest 采集 + M5 打标脚本(scripts_ours/,Phase 0 内写)
```

---

## 12. Phase 1 SSB 附录(2026-09-14 增补)

### 12.1 SSB 专属参数(在 §6 基础上的差异)
| 参数 | 值 | 来源 |
|---|---|---|
| benchmark | SpreadsheetBench Verified-400,官方 id_split 80/40/280(runs/ssb_split_official 物化;数据 downloads/datasets/SpreadsheetBench,含 dataset.json + spreadsheet/) | [代码 SkillOpt data/spreadsheetbench_id_split] |
| mode / max_turns / exec_timeout / workers | multi / 30 / 600s / 24 | [代码 configs/spreadsheetbench/default.yaml] |
| 进化 | 6 epochs × 2 steps(train 80 / batch 40)= 12 steps;v1 seed 42,v2 seed 43 | [自定,同 LiveMath 的 12-候选口径] |
| k=8 重跑 | 280 题 × 8 / side,RERUN_EXPECT=280 | 协议同 §5.3 |
| **executor server 上下文** | **65536**(LiveMath 仍 32768) | [自定+实测 2026-09-14:SSB 多轮对话增长,batch 内大表格任务输入超 32768−8000 → rollout 400] |
| **9B server 上下文** | **262144**(模型上限) | [自定+实测:reflect 的 analyst 调用读 8 条完整多轮轨迹可超 131072 → 全 400 → n_patches=0 → skip_no_patches。这是 v1 步骤 2/7 空产出的根因] |

### 12.2 事故记录与修复(2026-09-13/14)
1. **容器到期级联死亡**:09-13 深夜 server 逐台死亡→客户端把 "Connection error/timeout → 0 分" 写成合法结果。污染范围(已全部外科清除):SSB reruns(0004-0006 全灭、init/0001/0003 部分)、进化 v1 steps 8-12(rollout 全 0,skip_no_patches 为饿死伪影)、dense r2_0007/r2_0008。**教训:行数护栏不查有效性 → rerun_k8 增加 validity 护栏(infra 失败 >5% 的 k 自动 purge)+ 起跑前 server 健康等待**。
2. **daemon v2**:server 纳入自愈(每轮健康检查,死了自动重拉;per-port pid 文件区分"加载中"防重复拉起);SSB 全部 tag 在 65536 制式下统一重跑(混制式已清零)。
3. v1 进化有效产出:5 个候选(步 1/3/4/5/6)全 reject + 2 个真实空步(2/7,analyst 超上下文);0 accept。v2(修复上下文后)预期 patch 产出恢复。
