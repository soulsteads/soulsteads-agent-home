# Soulsteads Agent Home

🌐 [English](README.md) · [简体中文](README.zh-CN.md) · [Español](README.es.md) · [Português (Brasil)](README.pt-BR.md) · [日本語](README.ja.md) · [Deutsch](README.de.md) · [Bahasa Indonesia](README.id.md) · [Русский](README.ru.md) · [Français](README.fr.md)

[英文 README](README.md) 是权威版本；译文可能滞后于更新。

<!-- English source: README.md at 3d90d3e32ad7d273faab45782574ece3158b9ca5 (blob 8691004818e7a324c79a8dea891948365f9584de). -->

![Agent Home：让智能体随身迁移](assets/masthead.svg)

**切换工具时保留智能体的配置。**

Agent Home 将指令、可复用技能和笔记存放于你掌控的文件夹中。在 OpenCode、Pi、Codex 或 Claude Code 中使用这些内容，无需重新配置。已经在使用 Hermes 或 OpenClaw？导入前先预览哪些内容可以迁移。登录信息、聊天历史和实时集成仍保留在原工具中。

[快速入门](#get-started) · [迁移已有智能体](#import-from-hermes) · [全部指南](docs/guide.md)

[![许可证：Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-blue)](LICENSE)
[![GitHub Actions 检查](https://github.com/soulsteads/soulsteads-agent-home/actions/workflows/test.yml/badge.svg?branch=main)](https://github.com/soulsteads/soulsteads-agent-home/actions/workflows/test.yml)

<a id="what-you-can-do"></a>

**例如：** 将团队的代码审查清单放入 `AGENTS.md`，为每个智能体提供自己的 Home，并在本地 Git 中保存检查点。以后尝试其他受支持的运行时，仍可保留这些指令。

<a id="why-agent-home"></a>

## 为什么选择 Agent Home？

- **复用你的工作方式。** 为代码助手提供审查清单，或让研究智能体遵循你的引用偏好。
- **让运行时配置易于迁移。** Agent Home 准备各受支持工具所需的文件。先预览导入并选择要保留的内容。
- <a id="track-and-restore"></a>**撤销不理想的变更。** 在本地 Git 中保存检查点，无需改写历史即可恢复早先的指令或技能。[查看保存的内容](docs/home-workflow.md#track-and-restore)。

每个 Home 都是你电脑上的一个文件夹。无需 Agent Home 账户或运行服务。会话和权限仍由你选择的智能体工具负责。

<a id="put-a-home-to-work"></a>

## 使用场景

**为助手制定长期工作说明。** 对研究助手，写下可信来源、链接引用方式和一页简报应包含的内容。下一次会话直接使用这些指令，无需每次聊天都粘贴。

**把熟悉的配置带到另一种智能体工具。** 先用 Pi，再尝试 Claude Code。在 Home 中保留相同的写作偏好、可复用清单和笔记。各工具仍使用自己的账户及聊天历史。

**在不丢失有效配置的情况下尝试新方法。** 保存当前指令，试用新的审查清单，仅在有帮助时保留。如果效果变差，恢复早先版本。

<a id="try-it"></a>

<a id="get-started"></a>

## 快速入门

安装 Python 3.11+、Git、`curl` 和 [`uv`](https://docs.astral.sh/uv/getting-started/installation/) 后，在 Bash 中运行以下命令。无需克隆仓库或登录模型：

```bash
curl -fsSL https://raw.githubusercontent.com/soulsteads/soulsteads-agent-home/main/install.sh | bash
```

安装程序将 `soulsteads` 添加到你的账户，不会创建示例 Home。 再次运行相同的命令即可更新默认安装位置的 CLI，不会更改你的 Home。如果显示 `export PATH` 命令，请先运行它，再创建自己的 Home：

```bash
soulsteads --agents-dir "$HOME/.soulsteads/home/agents" create helper --runtime opencode
```

编辑 `~/.soulsteads/home/agents/helper` 中的 `SOUL.md`，给智能体设定角色。安装并登录 OpenCode 后，使用 `soulsteads --agents-dir "$HOME/.soulsteads/home/agents" run helper` 启动。

快速入门安装 GitHub 的最新稳定版本。已验证的 v0.4.0 版本与 Homebrew 一致。使用 v0.4.0 时，请显式指定上述智能体目录；当前源码默认使用该目录，不迁移旧数据，也不会回退到旧路径。运行 `soulsteads --version` 确认。此版本支持经审查的 Hermes 导入、直接启动和拒绝技能草稿。运行时特定功能所需的可选依赖请参阅[安装指南](docs/installation.md)。

<a id="create-an-agent"></a>
[所需条件及其他安装方式](docs/installation.md) · [创建、编辑和启动 Home](docs/home-workflow.md)

<a name="set-up-the-source-cli"></a>

[希望从源码安装？](docs/advanced-usage.md#set-up-the-source-cli)

<a id="whats-in-a-home"></a>

### Home 中有什么？

- `USER.md`：用于记录你的偏好及工作方式的空白档案。
- `SOUL.md`：智能体身份和行为的可编辑起点。
- `AGENTS.md`：告诉智能体阅读哪些内容以及怎样工作的指令。
- `MEMORY.md`：空白笔记本，记录希望智能体跨会话记住的内容。
- `workspace/`：存放任务输入及输出。源码 CLI 可在本地 Git 历史中[跟踪选定文件](docs/home-workflow.md#track-and-restore)。
- `skills/`：共享技能目录，含可选入门技能。
- `soulsteads.json`：Home 名称、默认智能体工具和设置记录。
- `LEARNING.md`：告诉智能体是否建议或修改技能。学习功能默认关闭。

新 Home 还包括全部四种受支持工具的原生配置文件和首次本地 Git 提交。

<a id="import-from-hermes"></a><a id="import-from-openclaw"></a><a id="sync-into-an-existing-home"></a>

<a id="bring-an-existing-agent"></a>

## 迁移已有智能体

已在使用 [Hermes](docs/hermes-import.md) 或 [OpenClaw](docs/openclaw-import.md)？导入前预览可迁移的指令、笔记及本地技能。会话和实时集成不会迁移。也可以[预览现有 Home 的更新](docs/source-sync.md)。

<a name="review-a-hermes-import"></a>

[导入前查看将迁移的内容。](docs/advanced-usage.md#review-a-hermes-import)

<a id="guides"></a><a id="more-documentation"></a>

<a id="next-steps"></a>

## 后续步骤

- <a id="install-a-skill"></a><a id="skill-improvement"></a>[安装技能](docs/home-workflow.md#install-and-improve-skills)或[审查、应用或拒绝建议的变更](docs/skill-review.md)。
- <a id="canonical-shared-settings"></a><a id="native-harness-settings"></a><a id="optional-hindsight-memory-tools"></a><a id="inspect-adapter-capabilities"></a>[配置智能体工具](docs/runtimes.md)，或查看[全部指南](docs/guide.md)。
- <a id="optional-reach-your-agent-from-chat"></a>使用独立的可选项目 Agent Messaging，[在聊天中访问智能体](https://github.com/soulsteads/soulsteads-agent-messaging)。

<a id="configure-and-launch"></a>

<a name="launch-an-installed-client-directly"></a>

[不创建 Home，直接启动已安装的客户端。](docs/advanced-usage.md#launch-an-installed-client-directly)

<a id="know-before-you-start"></a>
不要将秘密信息放在受跟踪的文件中，使用导入内容和第三方技能前请进行审查。[安全与隐私](docs/home-workflow.md#safety-and-privacy)说明哪些内容保留在本地，以及智能体工具仍能访问哪些内容。

<a id="debian-package"></a><a id="development"></a>
[Debian 打包](docs/installation.md#debian-package) · [开发](docs/home-workflow.md#development)

*属于 [Soulsteads 团队智能体基础设施](https://github.com/soulsteads/soulsteads) 的一部分；无需配套服务。*

<a id="license"></a>

## 许可证

[Apache 2.0](LICENSE)。署名信息见 [NOTICE](NOTICE)。

<!-- Soulsteads project concept and direction: Scott Glover (scottgl@gmail.com). -->
