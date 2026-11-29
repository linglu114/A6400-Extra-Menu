# A6400 MTF2 交接入口

本文件不再承载完整历史，以避免每个新会话重复加载数千行上下文。

## 从这里开始

1. [`docs/handoff/README.md`](docs/handoff/README.md)
2. [`docs/handoff/CURRENT.md`](docs/handoff/CURRENT.md)
3. 按任务只加载 1–2 个主题文档：
   - 固件/触控：[`docs/handoff/FIRMWARE.md`](docs/handoff/FIRMWARE.md)
   - QEMU：[`docs/handoff/RUNTIME-QEMU.md`](docs/handoff/RUNTIME-QEMU.md)
   - 当前问题：[`docs/handoff/KNOWN-ISSUES.md`](docs/handoff/KNOWN-ISSUES.md)
   - 构建/刷机：[`docs/handoff/BUILD-DEPLOY.md`](docs/handoff/BUILD-DEPLOY.md)
   - 历史摘要：[`docs/handoff/HISTORY.md`](docs/handoff/HISTORY.md)
   - 证据索引：[`docs/handoff/EVIDENCE.md`](docs/handoff/EVIDENCE.md)

## 当前基线

- 源码：V62
- 分支：`fix/mtf2-a6400-v2-jiangsu`
- 主要未决问题：JPEG 12M 无法通过原生按键可靠保存
- UI 三个冻结文件未经明确授权不得修改

## 新会话生成器

项目级 skill 源：

```text
.agents/skills/a6400-project-ops/
```

固定提示词：

```text
docs/handoff/NEW-SESSION-PROMPT.md
```

```powershell
pwsh -NoProfile -File tools/new_handoff_session.ps1 `
  -Task "分析 JPEG 12M 无法用按键保存" `
  -Topics firmware,issues
```

生成器只读取仓库并写入 `artifacts/handoff-sessions/`，不会接触相机。

## 完整历史

原始 2937 行交接已冻结在：

[`docs/handoff/archive/HANDOFF-A6400-MTF2-20261128-full.md`](docs/handoff/archive/HANDOFF-A6400-MTF2-20261128-full.md)

只有需要核对具体旧实验或旧日志时才打开该文件。

