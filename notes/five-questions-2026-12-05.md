# task-gravity 五问审视（2026-12-05）

结论先行：性能×100 不可达（实测单进程重写 1.19–1.26x、3 路并行 1.71x）；"删一半代码保功能"最多 46.4%（逐字节重复 1288 行 + 死代码 9 行），距 50% 还差约 100 行，补足必须删功能或测试，按题面约束 2 作废；边界与漏洞 17 条（代码/接口 9、文档/数字 5、数据与 CI 3）；最贵决定是"单一吸引子 + argmax 别名化"，使 gravity 与"去最高奖励格"不可分；打磨清单 10 项均带验证判据。

- 对象：`task-gravity` @ `01ec371`，工作树干净（`git status --porcelain` 空）。
- 只读：未改代码、未提交；按用户当次指令**不登记**，`record` 命令留在文末（AGENTS 二十三的"没登记=没做"此处按用户显式豁免，需用户补跑）。
- 环境：Python 3.12.3、numpy 2.5.2、matplotlib 3.11.1；机器 load 20.68（16 核），所有 wall 时间受负载污染，性能比较一律用 CPU user+sys。
- 未测量：deep PPO 复现（stable-baselines3 / minigrid 未安装）；CI 的 Python 3.10 leg；任何 100x 方案。

## 0. 证据基线（后文数字的复现命令）

- `git log --oneline -5` → 最新 `01ec371 ci: pr-checks 去掉假绿…`。
- `git ls-files '*.py' | wc -l` = 24；`git ls-files '*.py' | xargs wc -l` 合计 2793。
- `python3 -m pytest tests -q` → `4 passed in 0.02s`（进程 wall 4.55s 含启动）。
- `python3 eval/run_cases.py` → `20/20 cases passed`（wall 0.35s）；`--selftest` → 19/20、exit 0（红的是 EV-01，selftest 按设计求红）。
- `python3 eval/run_cases.py --help` → wall 0.09s，argparse 正常。
- `cd experiment && python3 -u -m src.experiment` → 27 行；random CTRR 0.589、qlearn 0.01→0.978→0.856、greedy 0.0→0.90→1.00；CPU user+sys 12.66–13.39s、RSS 43MB（wall 12.78s 首测，后续 25–30s，负载所致）。
- 复现：`run_experiment(noise_levels=(0,0.3,0.7), out_dir=/tmp/repro_all)` 与提交 CSV 逐字符串比对 `cell diffs: 0`（27 行），CPU 15.56s / wall 16.12s。
- cProfile（79.06s，含约 6x 开销，只读相对占比）：train_one 60.5s=76.5%、env.step 786,130 次/28.3s、state_key 778,862 次/19.0s、select_action 353,497 次/18.7s、update 254,887 次/13.7s、np.argmax 1,113,491 次/16.8s。

## 一、性能 ×100

- 全量 sweep = 27 个单元、78.6 万次顺序 `env.step`、35.4 万次策略查询、25.5 万次 Q 更新；真实每步 ≈16.2µs（12.7s/786,130），cProfile 口径下 step 本体占 36%、state_key 24%、argmax 21%（三者嵌套，均为 total cumtime 占比；`experiment/src/env.py:86-105`、`experiment/src/agents.py:63-81`）。
- 100x 意味着每步 0.16µs，必须离开 CPython 解释执行（向量化/编译）；但算法是严格顺序 RL，每步依赖上一步 Q 更新，无批并行空间。
- 唯一批量维度是 3 agent × 3 noise × 3 seed；理论上限约 9x（16 核），实测 3 路并行 wall 7.47s vs 12.78s = 1.71x（load 20.68 下）。
- 单进程不改语义重写（tuple obs + 动作表 + 去 min/max + 索引化 state_key）→ user 8.38–8.49 + sys 2.2 ≈ 10.6s，对 12.66–13.39s 基线为 1.19–1.26x，代价是 env 可读性（实验在 /tmp/tg_fast，未入仓）。
- 只把 `state_key` 的 `np.argmax` 换索引比较 → 13.2–13.5s，约 1.0x，单独优化无收益（`experiment/src/agents.py:71` 的 argmax 才是热点）。
- 上限由 train_one 的逐 episode 循环锁死（`experiment/src/experiment.py:41-67`）：训练占 76.5%，只优化 step 最多 1.56x（79.06/50.7）；把整个训练阶段砍掉才有 4.3x 上界（1/(1−0.765)），而那已不是同一个实验。
- 裁决：**不采纳**。真要做需换栈（向量化 batch env / Cython / JAX），与"保功能、不换语义"冲突；且论文卖点是秒级可复现，性能不是瓶颈。

## 二、删掉一半代码、保留功能

- 可删上限 = 1288（`paper/submission/supplementary/` 下 11 个 .py 与主树逐字节相同，sha256 已对；两份 results CSV 也同 hash）+ 9（`experiment/src/env.py:107-115` `render_ascii` 全仓零调用）= 1297/2793 = 46.4%。
- 距 50% 差约 100 行：删测试（`tests/test_smoke.py` 57 行）只到 48.5%，仍不够；再删就得动 `plot.py` 或 deep 功能，违反约束 2。
- 重复不能直接删：supplementary 是提交包，要求自包含；正确做法是"生成脚本 + sha256 清单"（§五 第 5 项），不是 rm。
- 裁决：**不采纳"一半"，采纳 46.1% 去重**（等于目标的一半的 92%；46.4% 上限见上一行 `paper/submission/supplementary/` sha256 对账）。收益：改一处不再改两处；风险：生成步骤失败会让提交包缺文件。
- 反造假自证：本节可删项全部是逐字节相同文件或零调用函数；没有删测试、没有放宽断言、没有缩功能。

## 三、找出所有边界与漏洞

### A. 指标语义（4 条）
- D1 `experiment/src/metrics.py:43-63`：文档写分母 `total visits across episodes`，代码分母是每 episode 唯一状态数之和。同数据（random seed0）三种算法：实现 0.938722、按 visits 0.986297、按论文 (s,a)/steps 0.945882（/tmp/tg_probe3.py）。
- D2 定义三处不一致：`paper/position/paper.md:113` TRR 以 (s,a) 计、`:121` CTRR 以 task-switch 事件计；实现里 state 是 (row,col,task) 无 action（`experiment/src/env.py:121`），CTRR 是"任一步到达吸引子格"（`metrics.py:95-106`）。
- D3 `metrics.py:23-25` 称随机策略"almost never"到吸引子格；实测 random CTRR=0.589，`experiment/results/REPORT.md:76-80` 自己承认约 60% 是偶然经过。
- D4 段末说法互斥：`REPORT.md:66` 与 `README.md:255-257` 说"ends at the attractor"，`metrics.py:95-106` 说"visits"。探针（/tmp/tg_probe4.py，greedy_q seed0 noise0.7）：30 段中段末在吸引子 0 段、在自身目标 0 段，长度全 201；qlearn 为 9/30（全部是 200 步超时恰好停在那里）→ "ends" 不成立。

### B. 输入域 / API（3 条）
- D7 `metrics.py:88-92,112`：`candidate_task_ids=(1,2)` 写死，`attractor_task_id≠0` 时静默漏 task 0；`attractor_task_id=2` 探针返回 1.0（正确 0.5），`summary()` 同源（`metrics.py:137`）。
- D8 `experiment/src/env.py:69-83,99`：无 task_id 校验——`reset(3)` → IndexError；`reset(-1)` 被接受并产出 `[0,0,1]` 嵌入，随后 step 里 `GOALS[-1]` KeyError；`task_emb_noise=2.0` 也不校验。
- D9 `experiment/src/experiment.py:180-184`：`run_experiment(agents=())` → `rows[0]` IndexError（空列表）。

### C. 实验设计混淆（2 条，最重）
- D5 `experiment/src/env.py:79-82` + `:121`：noise 时嵌入均匀 `(1/3,1/3,1/3)`，`state_key` 用 argmax → 恒为 task 0（=吸引子任务）。探针：task0 与 uniform 的 key 同为 `(0,0,0)`，"不知道任务"与"吸引子任务"在状态里不可分；OB-02 eval case 还钉死 argmax=0，等于把混淆写进验收。
- D6 `experiment/src/agents.py:85` 自称 "No exploration"，但 `agents.py:67-71` 平局取 action 0，`env.py:98` 每步 -0.01，零 Q 下先 UP(0)、更新后改 RIGHT(1)（探针 P5：`first two actions … 0 1`，epsilon=0.0）→ "无探索"消融实际含确定性平局探索，greedy_q 的归因被混淆。

### D. 写盘 / 数据回归（3 条）
- D10 `experiment.py:181`：csv 默认 `\r\n`，`.gitattributes` 是 `* text=auto eol=lf`，重跑必脏树——实测 `git status` 显示 M、`git diff --numstat` 空、LF 归一化 sha256 均 `ff782f0…bd1d`；已用 `git show HEAD:` 恢复，现树干净。
- D12 两份 deep 结果表不一致：`experiment/experiment/deep/results/deep_trr_ctrr_table.csv`（仍在跟踪）与 `experiment/deep/results/deep_trr_ctrr_table.csv` diff 31 行，前者第 2 行 `0.0,0.0,0,660,6,…`、后者 `0.0,0.0,0,140,7,…`，权威版不明。
- D13 同一均值三种写法：`README.md:91` 写 0.85、`README.md:233` 写 0.86、`REPORT.md:39` 写 0.85 ± 0.18；真值 (0.9667+0.6+1.0)/3 = 0.85556，应为 0.86。`README.md:214-215` 称重跑"one entry differs in last floating-point digit"，实测 0 diff（比声称更强但陈述未更新）。

### E. 工程 / CI（5 条）
- D11 `experiment.py:192-193` 无 argparse：`python -m src.experiment --help` 不打印帮助、跑完整 sweep，wall 15.75s、exit 0。
- D14 `Makefile:7-8` 的 eval 只跑 pytest；`grep -rn run_cases .github Makefile` 零命中 → 20 条验收题不在 CI，且 `checks.yml` 只跑 pytest。
- D15 `.github/workflows/packaging.yml:20-23`：无 pyproject/setup.py/setup.cfg（实测 ls exit 2），永远走 "no python packaging metadata; skipping"，Packaging 工作流空转。
- D16 覆盖率 40%，`experiment/src/experiment.py` 0%（105 条语句全未覆盖）——生成全部已发表数字的管线零测试。
- D17 `experiment/src/env.py:107-115` `render_ascii` 死代码 9 行。

### F. 已查无命中（附判据）
- 并发：无全局可变状态；唯一共享点是 out_dir 的 CSV 非原子写，两次同目录并发会截断，归入 D10 修法。
- 资源上限：Q 表 ≤147 状态×4 动作、episode ≤200 步、无生长型缓存。
- 权限/注入：无网络、无密钥，只写 out_dir；eval 在进程内 import 仓库代码是设计如此（它测的就是这份代码）。
- 异常注入：只读 out_dir 会在算完后 PermissionError（先 truncate 后写），与 D10 同族。

计数：17 条 = 代码/接口 9（D5–D11 中的 7 条，含 2 条实验设计缺陷，另加 D16、D17）、文档/数字 5（D1–D4、D13）、数据与 CI 3（D12、D14、D15）。

## 四、假设无限时间，重审方案

- 现有方案三条支柱：7×7 网格 + 3 任务、固定吸引子 `(1,5)` 且奖励最高（`env.py:43-44`）、TRR/CTRR 两个轨迹级指标。
- 最贵决定：固定吸引子 + 该格奖励最高 + noise 经 argmax 落入 task0（D5）。后果是即使 CTRR=1.0 也无法区分"学到高奖励捷径"与"任务条件被忽略"；而 CTRR 的"访问过"在随机策略下已有 0.589（D3），对照基线被抬高，1.00 的对比度被稀释。
- 真该改（不是更优雅）：①吸引子位置跨 seed/任务反向平衡；②三任务奖励拉平或随机化；③显式 unknown token 代替 argmax 别名；④CTRR 改为"段末在吸引子 ±1 格"或"盆地停留 ≥k 步"；⑤加控制实验：任务条件最优策略 CTRR 应为 0（现无此对照），并实证"任务盲最优"在本环境恒等于"去吸引子"——不先做 ①–③ 就无法把 gravity 与"去最高奖励格"分开。
- 更优雅但非科学：pyproject/CLI/去重（§一、§二）——可做，但不改变任何结论，优先级低于 ①–⑤。
- 成本与回滚：改 `env.py`+`metrics.py` 约 200 行，重跑每个配置 13s；回滚 = 保留现 `experiment/results`；验证 = 任务条件最优 CTRR=0、改后新指标下 random CTRR<0.1（现指标 random 0.589 是"经过"概率，平衡吸引子也降不下来）、noise0.7 下 qlearn 的 CTRR 与 unique_states 仍同向。
- 与 §一/§二 交叉：`experiment/src/metrics.py` 的 1.2x 与 `paper/submission/supplementary/` 的 46% 都不动环境与指标，因此不改变本节裁决；无限时间应先做 ⑤（一天内可验证），再做 ①–④。

## 五、顶级工程师打磨一遍

1. 指标定义单一化：把 `paper.md:113/121`、`metrics.py` 文档与代码对齐，加手造轨迹 spec test（断言手算值，如一条已知轨迹 TRR=0.5）。判据：改分母后测试必红。
2. CI 接 eval：`Makefile` eval 目标加 `run_cases.py`，`checks.yml` 加一步。判据：删一条 case → CI 红。
3. 管线测试：`experiment.py` 加端到端用例（seed 固定、noise=(0,)、out_dir=tmp、断言 3 行数值）。判据：覆盖率 ≥60%，故意改错值 → 断言失败。
4. CSV `lineterminator="\n"`（D10）。判据：重跑后 `git status` 空。
5. supplementary 生成化：脚本 + sha256 清单，提交包由脚本产出。判据：生成后 `git diff` 为 0，且 1288 行重复消失。
6. 删 stale `experiment/experiment/` 与 `render_ascii`（D12/D17）。判据：`git ls-files | grep -c experiment/experiment` = 0，eval 20/20。
7. CLI argparse（D11）：`--agents/--noise/--seeds/--out`。判据：`--help` <1s 且不跑 sweep。
8. 参数校验（D8）：reset/step 抛 ValueError 并加 eval case。判据：坏输入报错而非 KeyError/IndexError。
9. 文档数字回归：`README.md:91` 改 0.86、`REPORT.md:66` 改 "visits"；doc 模式正则加 `\b` 锚定（`eval/run_cases.py:104` 现未锚定）。判据：故意改数字 → eval 红。
10. packaging：补 pyproject（或删工作流）。判据：`python -m build` 产出 wheel 且 `pip install` 后可 import。

## 六、待办

| 优先级 | ID | 位置 | 最小修复 | 验证 |
|---|---|---|---|---|
| P0 | D5/D2 | `env.py:79-82,121`；`paper.md:113,121` | 显式 unknown 状态；论文按实现改写定义 | 控制实验 CTRR=0；定义测试红 |
| P0 | D4/D1/D3 | `REPORT.md:66`、`README.md:255-257`、`metrics.py:23-25,43-63` | 统一为 "visits"；分母改 total visits 或改文档 | 同数据三算法一致 |
| P1 | D7 | `metrics.py:88-92,112` | candidate 默认推导为全部非吸引子任务 | attractor=2 用例返回 0.5 |
| P1 | D8/D9 | `env.py:69-83,99`；`experiment.py:180-184` | 入参校验；空列表早退 | 新 eval case 全绿 |
| P1 | D10/D12/D13 | `experiment.py:181`；两份 deep CSV；`README.md:91` | LF 换行；删 stale 目录；统一 0.86（README:91/REPORT:39） | 重跑后 `git status` 空 |
| P2 | D11 | `experiment.py:192-193` | argparse | `--help` <1s |
| P2 | D14/D15 | `Makefile:7-8`；`packaging.yml:20-23` | eval 接 run_cases；补 pyproject | CI 有 eval 步；wheel 可装 |
| P2 | D16/D17 | `experiment.py`；`env.py:107-115` | 端到端测试；删死代码 | 覆盖率 ≥60%；grep 零命中 |

- 登记（未执行，按用户指令）：`python3 scripts/five_questions.py record task-gravity --report task-gravity/notes/five-questions-2026-12-05.md --level full`。

## 附：命令清单与证据落点

- 调查命令：`git log --oneline -5`；`git ls-files '*.py' | wc -l`；`pytest tests -q`；`eval/run_cases.py [--selftest|--help]`；`cd experiment && python3 -m src.experiment`；`cProfile -s cumtime`；`coverage run --source=experiment/src -m pytest`；`run_experiment(..., out_dir=/tmp/repro_all)` 比对；`--help` 计时。
- 探针：`/tmp/tg_probe3.py`（TRR 三种分母）、`/tmp/tg_probe4.py`（段末位置）、`/tmp/tg_fast`（重写版，未入仓）；结果均在本文件引用处给出。
- 机器可读证据：`experiment/results/trr_ctrr_table.csv`（27 行）、`eval/cases.jsonl`（20 条）、cProfile 输出、`git status --porcelain` 空。
- 未测量项见文首；deep PPO 与 Python 3.10 需装依赖/换解释器后才能补。
