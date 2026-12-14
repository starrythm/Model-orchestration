# Model-orchestration

模型编排的 skill 合集。目前有一个：`fusion`，让强模型和便宜模型搭档完成编码任务。

## 如果你是正在读这个仓库的 agent

`fusion` 每个 harness 各有一份，不能混用。使用或安装之前先做这件事：

1. **判断你现在运行在哪个 harness 里。** Claude Code：有 `Agent` 和 `Skill` 工具，Bash 里 `echo $CLAUDECODE` 输出 `1`。Codex：项目指令来自 `AGENTS.md`，skill 用 `$名字` 调用，shell 受沙箱和审批策略约束。DeepSeek Harness：有 `subagent`、`send_message`、`wait_agent` 工具，用 `skill` 工具加载 skill。
2. **判断不了就问用户，不要猜。**
3. **只使用对应的那一份：** `fusion-skill/skills/claude-code/fusion`、`fusion-skill/skills/codex/fusion` 或 `fusion-skill/skills/dsh/fusion`。

English: fusion ships one skill per harness. Work out which harness you are running in (Claude Code, Codex or DeepSeek Harness); if you cannot tell, ask the user; then use only the matching folder under `fusion-skill/skills/`.

## fusion 是什么

做法参考了 Cognition 公布的 Devin Fusion。

- **主导（lead）：** 你开会话时用的强模型。只负责定计划、写交接说明、审查结果、亲自跑验收命令。
- **副手（sidekick）：** 一个更便宜的模型，有自己独立的上下文。负责读代码、写实现、跑测试。

两边不共享对话，只交换三样东西：交接说明、汇报、反馈。省钱的思路是让贵的模型少动手，而不只是靠副手单价低。

三条固定规则，三份 skill 都一样：

1. **默认交接。** 只要用了这个 skill，任务就交给副手，小改动、排错、设计问题背后的事实调查都一样。主导保留的只有做决定、审查验收、提交推送。
2. **主导验收必须自己跑验收命令。** 副手汇报里说「测试通过」不能代替。
3. **副手空闲且上下文够长时，不让它的缓存白白失效。** 具体怎么做每个 harness 不同，见下表。

> 状态：0.3.0。Claude Code 上用真实模型跑过一次交接；Codex 上用真实模型跑过交接、缓存保活和缓存失效时间的测量；DeepSeek Harness 的那一份完全没有运行过。省多少钱没有测过。每份 skill 里的 `references/verification.md` 写明了哪些查过文档、哪些实跑过、哪些没有。

## 三份 skill 的差别

核心协议（分工、默认交接、交接循环、验收、收回阶梯、最终汇报）三份完全相同。下面这些按 harness 分别写：

| | Claude Code | Codex | DeepSeek Harness |
|---|---|---|---|
| 副手怎么起 | 原生子代理，定义文件里固定模型 | `dispatch.py` 用 `codex exec` 单独起会话 | 原生 `subagent` 工具，调用时指定提供方和模型 |
| 续接同一个副手 | `SendMessage` | `dispatch.py continue`（`codex exec resume`） | `send_message` |
| 缓存默认能留多久 | 子代理 5 分钟，订阅用户也一样 | GPT-5.6 及以后 30 分钟；更早的模型约 5 到 10 分钟 | DeepSeek 接口：几小时到几天，自动 |
| 防止缓存失效的办法 | 副手定义里写 `experimental.cacheTtl: 1h`，再辅以主导发保活 | 后台进程定时保活 | 不需要 |
| 保活默认值 | 开；间隔 3000 秒，最多 2 次 | 开；间隔 1500 秒，最多 3 次 | 关 |
| 谁发保活 | 主导（只在它的回合进行中） | 后台进程（主导回合结束后仍在跑） | 不发 |
| 这一份的验证程度 | 跑过一次真实交接，用的不是安装后的副手定义 | 真实跑过交接、保活和缓存测量 | 只依据官方文档写成，没有运行过 |

保活只在两个条件同时满足时进行：副手的上下文达到阈值（默认 30000 token），并且副手空闲、之后还会用到。阈值、间隔、次数都可以在安装时改，也可以关掉。

另有一条默认关闭的路：用另一家厂商的命令行工具当副手（各份 skill 里的 `references/cross-cli.md`）。这样做会把交接说明和副手读到的代码发给那家厂商，所以必须在安装时明确打开。

## 安装

需要 git 和 Python 3.9 以上。副手用哪个模型由你决定，安装脚本没有默认值，不填会拒绝执行。

```bash
git clone https://github.com/starrythm/Model-orchestration.git
cd Model-orchestration/fusion-skill

# 不写 --harness 时脚本自己判断；判断不了会停下来要求你指定，不会猜
python3 install.py --project <项目目录> --sidekick-model <副手模型>

# 或者明确指定
python3 install.py --harness claude-code --project <项目目录> --sidekick-model <副手模型>
python3 install.py --harness codex --project <项目目录> --sidekick-model <副手模型>
python3 install.py --harness dsh --project <项目目录> --sidekick-provider <提供方> --sidekick-model <副手模型>
```

脚本只安装对应的那一份：Claude Code 装到 `.claude/skills/fusion/` 并生成副手定义 `.claude/agents/fusion-sidekick.md`；Codex 装到 `.agents/skills/fusion/`；DeepSeek Harness 装到 `.dsh/skills/fusion/`。同一个项目里同时用 Codex 和 DeepSeek Harness 时两份都要装，DeepSeek Harness 会优先读 `.dsh/skills/` 里自己的那份。

常用选项：

| 选项 | 作用 | 默认 |
|---|---|---|
| `--harness` | 给哪个 harness 安装 | 自动判断，判断不了就报错 |
| `--scope user` | 装到个人目录，而不是项目里 | 装到项目 |
| `--trigger auto` | 允许模型自己决定加载这个 skill | 手动调用 |
| `--write-boundary worktree` | 副手在独立的 git worktree 里改 | 直接改工作区 |
| `--rebriefs <n>` | 同一个子目标返工几轮后主导自己接手 | 2 |
| `--handoff-limit <n>` | 交接多少次还没收敛就停下来问你 | 6 |
| `--cross-vendor` | 允许把代码发给另一家厂商的命令行工具当副手 | 不允许 |
| `--sidekick-cache-ttl 5m` | 仅 Claude Code：副手缓存用 5 分钟而不是 1 小时 | `1h` |
| `--no-keepalive` | 关闭保活 | 按 harness |
| `--keepalive-min-tokens`、`--keepalive-interval`、`--keepalive-max-pings` | 保活的阈值、间隔、次数上限 | 按 harness 和副手模型 |
| `--sidekick-effort <档位>` | 副手的推理强度 | 不设置 |
| `--dry-run` | 只显示会写哪些内容，不实际写入 | |
| `--force` | 覆盖已有的安装 | |

你的选择会写进安装后的 `settings.md`，之后可以直接改这个文件。装好后可以检查环境是否就绪（不调用模型，不打印密钥）：

```bash
python3 <安装位置>/scripts/preflight.py --project <项目目录>
```

## 使用

- Claude Code：`/fusion <任务>`
- Codex：`$fusion <任务>`
- DeepSeek Harness：让 agent 用 fusion skill 做某个任务（文档里只写了模型通过 `skill` 工具加载，没有写用户侧的斜杠命令）

每份 skill 的第一步都是确认当前 harness 和这份 skill 对得上：对不上就停下来告诉你，判断不了就问你。

一次任务的大致流程：主导先把目标、约束和验收命令讲清楚，写成交接说明交给副手；副手干完后按固定格式汇报；主导看汇报和 `git diff`，再亲自把验收命令跑一遍，然后验收、打回给同一个副手返工，或者把这一小块收回来自己做。副手不提交、不推送。结束时主导会告诉你它自己跑了哪些验收命令、交接了几次、哪些部分收回来自己做了、副手实际跑在哪个模型上（或者没能确认）、发了几次保活。

## 目录结构

```
fusion-skill/
├── 使用说明.md          更详细的中文说明
├── install.py           判断 harness，安装对应的那一份
├── build.py             从 src/ 生成 skills/；--check 检查两者是否一致
├── skills/              三份成品，每份都是完整独立的 skill
│   ├── claude-code/fusion/
│   ├── codex/fusion/
│   └── dsh/fusion/
├── src/                 源文件，修改都在这里做
│   ├── core/            三份共用：SKILL.md 模板、references/、scripts/
│   └── harness/<名字>/  每个 harness 自己的部分：副手机制、保活、默认值、验证记录
└── evals/               三个测试用例（按 Claude Code 的工具写的）
```

skill 本身的文件用英文写，因为它要被不同厂商的模型读。改动只在 `src/` 里做，然后运行 `python3 build.py` 重新生成 `skills/`。

## 更多说明

- [使用说明](fusion-skill/使用说明.md)：三条规则的细节、需要你决定的事项、调查和验证的结果、怎么维护。
- 各份 skill 的协议：[Claude Code](fusion-skill/skills/claude-code/fusion/SKILL.md)、[Codex](fusion-skill/skills/codex/fusion/SKILL.md)、[DeepSeek Harness](fusion-skill/skills/dsh/fusion/SKILL.md)。
