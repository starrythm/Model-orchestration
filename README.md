# Model-orchestration

模型编排的 skill 合集。目前有一个：`fusion`，让强模型和便宜模型搭档完成编码任务。

## fusion 是什么

`fusion` 是一个可以装到多个 agent harness 上的 skill，做法参考了 Cognition 公布的 Devin Fusion。

- **主导（lead）：** 你开会话时用的强模型。只负责定计划、写交接说明、审查结果。
- **副手（sidekick）：** 一个更便宜的模型，有自己独立的上下文。负责读代码、写实现、跑测试。

两边不共享对话，只交换三样东西：交接说明、汇报、反馈。省钱的思路是让贵的模型少动手，而不只是靠副手单价低。

它适合有实际工作量的任务：探索不熟悉的代码、跨多个文件的实现、机械性的迁移、写测试和修测试。一行的小改动、串行的排错、以及「判断本身就是交付物」的工作（选接口形状、在两个设计之间做取舍），主导会自己做，不交给副手。

> 状态：0.1.0，第一版。只在 Claude Code 里用真实模型跑过一次交接，省多少钱还没有测过。详见下面的「验证程度」。

## 支持的 harness

| Harness | 副手怎么起 | 能否续接同一个副手 | 验证程度 |
|---|---|---|---|
| Claude Code | 原生子代理，在定义文件里固定模型 | 能 | 对照过官方文档和本机命令行参数；跑过一次真实交接，但用的是通用子代理，不是安装后的副手定义 |
| Codex | 默认用 `codex exec` 单独起一个会话，由脚本传模型 | 能 | 对照过官方文档和本机命令行参数；没有实跑 |
| DeepSeek Harness（dsh） | 原生 `subagent` 工具，调用时指定提供方和模型 | 能（本地子代理） | 只依据官方文档和安装包里的说明写成，完全没有运行过，请当作草稿 |

另外有一条默认关闭的路：用另一家厂商的命令行工具当副手（见 `fusion-skill/fusion/adapters/cross-cli.md`）。这样做会把交接说明和副手读到的代码发给那家厂商，所以必须在安装时明确打开。

## 安装

需要 git 和 Python 3.9 以上。副手用哪个模型由你决定，安装脚本没有默认值，不填会拒绝执行。

```bash
git clone https://github.com/starrythm/Model-orchestration.git
cd Model-orchestration/fusion-skill/fusion

# Claude Code：装 skill，并生成副手定义 .claude/agents/fusion-sidekick.md
python3 scripts/install.py --harness claude-code --project <项目目录> --sidekick-model <副手模型>

# Codex：装到 .agents/skills/，副手通过 codex exec 单独起会话
python3 scripts/install.py --harness codex --project <项目目录> --sidekick-model <副手模型>

# DeepSeek Harness：装到 .dsh/skills/，还要在界面里手动打开一个权限（脚本会提示）
python3 scripts/install.py --harness dsh --project <项目目录> --sidekick-provider <提供方> --sidekick-model <副手模型>
```

常用选项：

| 选项 | 作用 | 默认 |
|---|---|---|
| `--scope user` | 装到个人目录，而不是项目里 | 装到项目 |
| `--trigger auto` | 允许模型自己决定加载这个 skill | 手动调用 |
| `--goal quality` 或 `speed` | 优化目标 | `cost`（质量不降，花费更低） |
| `--write-boundary worktree` | 副手在独立的 git worktree 里改 | 直接改工作区 |
| `--rebriefs <n>` | 同一个子目标返工几轮后主导自己接手 | 2 |
| `--handoff-limit <n>` | 交接多少次还没收敛就停下来问你 | 6 |
| `--cross-vendor` | 允许把代码发给另一家厂商的命令行工具当副手 | 不允许 |
| `--sidekick-effort <档位>` | 副手的推理强度 | 不设置 |
| `--dry-run` | 只显示会写哪些文件，不实际写入 | |
| `--force` | 覆盖已有的安装 | |

你的选择会写进安装后的 `settings.md`，之后可以直接改这个文件。

装好后可以检查环境是否就绪。这个脚本不调用模型，也不会打印任何密钥：

```bash
python3 scripts/preflight.py --harness claude-code --project <项目目录>
```

## 使用

在对应的 harness 里：

- Claude Code 和 DeepSeek Harness：`/fusion <任务>`
- Codex：`$fusion <任务>`

一次任务的大致流程：主导先把目标、约束和「怎样算完成」讲清楚，写成交接说明交给副手；副手干完后按固定格式汇报；主导看汇报和 `git diff`，然后验收、打回给同一个副手返工，或者把这一小块收回来自己做。副手不提交、不推送，提交由主导按你平时的规则来做。结束时主导会告诉你交接了几次、哪些部分收回来自己做了、副手实际跑在哪个模型上（或者没能确认）。

## 目录结构

```
fusion-skill/
├── 使用说明.md                 更详细的中文说明
└── fusion/                     skill 本体（整个文件夹就是一个 skill）
    ├── SKILL.md                主文件：分工、是否该交给副手、交接循环、何时收回
    ├── references/             需要时才读的细则：交接说明模板、汇报模板、审查清单、副手的固定指令、三种目标的差别
    ├── adapters/               每个 harness 一份适配说明，以及新增 harness 要回答的六个问题
    ├── assets/                 副手定义模板、设置示例
    ├── agents/openai.yaml      Codex 专用的元数据
    ├── scripts/                install.py（安装）、preflight.py（环境检查）、dispatch.py（把副手作为独立命令行会话启动、续接、记账）
    └── evals/                  三个测试用例（安装时不会复制）
```

skill 本身的文件用英文写，因为它要被不同厂商的模型读。协议写在 `SKILL.md` 和 `references/` 里，对所有 harness 都一样；和具体 harness 有关的内容都在 `adapters/` 里。

## 验证程度

验证过的：

- 协议要点对照了 Cognition 发布的两篇关于 Fusion 的文章。
- 三个 harness 的 skill 路径、子代理字段、命令行参数对照了各自的官方文档；Claude Code 2.1.346 和 Codex 0.177.3 的参数另外对照了本机 `--help` 的输出。
- skill 的格式按 Agent Skills 规范检查过。
- 安装脚本在临时项目里给三个 harness 各装过一遍。
- 派发脚本的启动、续接、记账和各条拒绝路径都跑过，但用的是按文档格式输出的替身程序，不是真的 Codex 或 DeepSeek Harness。
- 在 Claude Code 里用真实模型跑过一次交接：副手实现一个小功能，19 个测试通过，一次交接就验收了。副手实际跑在哪个模型上没能确认。

没有验证的：

- Claude Code 上用安装好的 `fusion-sidekick` 定义起副手、续接同一个副手、`/fusion` 手动触发，都没有实跑。
- Codex 一次都没有真正跑过。它的原生子代理是否会沿用主模型而不是定义里的模型，也没有验证，所以默认走 `codex exec`。
- DeepSeek Harness 完全没有运行过。
- 省多少钱没有测过。三个测试用例已经写好，但还没有做带 skill 和不带 skill 的对照运行。

返工 2 轮、交接 6 次这两个默认数字是这个 skill 自己定的起点，不是 Cognition 公布的数字。

各 harness 更细的验证记录写在对应适配说明末尾的「Verification status」一节里。

## 更多说明

- [使用说明](fusion-skill/使用说明.md)：需要你决定的事项、各 harness 的限制、建议的下一步。
- [SKILL.md](fusion-skill/fusion/SKILL.md)：协议本身。
- [adapters/](fusion-skill/fusion/adapters/)：各 harness 的适配说明。
