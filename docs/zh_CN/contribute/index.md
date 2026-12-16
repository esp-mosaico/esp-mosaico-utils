# 贡献指南

[English](../../en/contribute/index.md)

欢迎为 ESP-Mosaico Utils 项目贡献内容！

## 如何贡献

欢迎为 ESP-Mosaico Utils 贡献内容，如 bug 修复、新增功能、完善文档等。你可通过
[GitHub Pull Requests](https://docs.github.com/en/pull-requests/collaborating-with-pull-requests/proposing-changes-to-your-work-with-pull-requests/about-pull-requests)
提交贡献内容。

请先 fork 本仓库，并基于 `main` 创建分支。每个 Pull Request 聚焦一项改动，不相关的改动请拆分为多个 PR。请使用英文编写 commit message，说明改动内容及其动机，并在 PR 描述中说明改动原因和验证方式。

## 准备工作

在提交 Pull Request 前，请先确认以下注意事项：

- 阅读 [AGENTS.md](../../../AGENTS.md) 了解仓库规则，阅读
  [WORKFLOW.md](../../../WORKFLOW.md) 了解与所改动 owner 对应的本地检查命令。
- 是否已针对改动运行最小的现有检查？Tools、Shared、ESP-Iris 和 Workbench
  各自有对应的测试；仅文档改动无需构建。
- 每个 Pull Request 是否只聚焦一项逻辑改动，不相关的修改是否已另开 PR？
- 注释、文档和 commit message 是否使用清晰的英文书写，且无拼写或语法错误？
- 如改动涉及公共 API、协议标识符或 ABI，是否在没有迁移需求时保持稳定？
- 如改动涉及 UI，是否包含相关的原生场景或 Workbench 测试？
- 贡献内容是否完全由你独立创作，或已获得兼容的开源许可？请参阅下方的法律规范。
- 如不能确定上述任意内容，请提交 Pull Request 并在评论区寻求反馈。

## Pull Request 提交流程

创建 Pull Request 后，PR 评论区中可能会有一些讨论。

CI 会运行仓库布局检查、host 测试、质量检查、前端测试和固件构建矩阵。请保持检查通过；维护者审阅后会将改动合并到 `main`。

## 法律规范

在贡献被接受前，你需签署我们的[贡献者协议](contributor-agreement.md)。该协议将在 Pull Request 过程中自动推送：托管的 CLA Assistant 机器人会在 PR 上评论并给出签署链接，签署一次即可覆盖后续所有贡献。你保留对自己贡献内容的版权。

本仓库的许可状态请参阅 [LICENSES.md](../../../LICENSES.md)。
