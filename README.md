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

## 逻辑图

```mermaid
flowchart TD
    A["用户给出任务"] --> B{"当前是哪个 harness？"}
    B -->|"判断不了"| Q["问用户"]
    Q --> B
    B -->|"确定"| C["主导：定目标和验收命令，写交接说明"]
    C --> D["副手：实现、测试、汇报"]
    D --> E["主导：看 diff，亲自跑验收命令"]
    E --> F{"通过了吗？"}
    F -->|"没通过，返工不到 2 轮"| D
    F -->|"返工满 2 轮"| G["主导收回这一块自己做"]
    F -->|"通过"| H{"还有子目标吗？"}
    G --> H
    H -->|"有"| C
    H -->|"没有"| I["主导：提交，向用户汇报"]
    D -.->|"副手空闲且上下文够长"| K["按 harness 保活缓存"]
```

交接满 6 次还没收敛时，主导停下来问用户。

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

保活只在两个条件同时满足时进行：副手的上下文达到阈值（默认 30000 token），并且副手空闲、之后还会用到。阈值、间隔、次数都可以在安装时改，也可以关掉。

另有一条默认关闭的路：用另一家厂商的命令行工具当副手（各份 skill 里的 `references/cross-cli.md`）。这样做会把交接说明和副手读到的代码发给那家厂商，所以必须在安装时明确打开。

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

- [使用说明](fusion-skill/使用说明.md)：三条规则的细节、各 harness 的缓存和保活、怎么维护。
- 各份 skill 的协议：[Claude Code](fusion-skill/skills/claude-code/fusion/SKILL.md)、[Codex](fusion-skill/skills/codex/fusion/SKILL.md)、[DeepSeek Harness](fusion-skill/skills/dsh/fusion/SKILL.md)。
