# A6400 Extra-Menu 交接入口

更新时间：2026-11-28（Asia/Shanghai）  
当前源码基线：V62  
当前分支：`fix/mtf2-a6400-v2-jiangsu`

这个目录用于替代每次加载整份数千行交接文档。新会话默认只读本文件和
`CURRENT.md`，再根据任务读取 1–2 个主题文档。

## 日常最简方式

在同一个项目里新建一个**全新任务**，第一条消息直接写：

```text
Use $a6400-project-ops.

任务：分析 JPEG 12M 为什么无法用按键保存。
权限：只读，不刷机。
```

skill 会自行读取入口、当前状态和必要的主题文档。日常调查不需要运行生成器。

只有需要可复现的完整上下文、长时间任务或生产交付审计时，才使用下方的固定
提示词生成器。

## 最短启动

1. 读本文件。
2. 读 [`CURRENT.md`](CURRENT.md)。
3. 按“任务路由”只加载需要的主题文档。
4. 读根目录 `AGENTS.md` 和
   [`../经验教训与工程规范.md`](../经验教训与工程规范.md) 中与任务有关的规则。
5. 在动手前确认本轮是否授权 QEMU、USB、写卡或刷机。

## 任务路由

| 当前任务 | 最少需要读取 |
| --- | --- |
| 只想知道当前进展 | `README.md`、`CURRENT.md` |
| 查固件 RVA、对象布局、触控调用链 | 再加 `FIRMWARE.md` |
| 启动或操作 QEMU、抓内存/截图 | 再加 `RUNTIME-QEMU.md` |
| 分析当前设置项或第三层回归 | 再加 `KNOWN-ISSUES.md` |
| 构建、刷机、冷启动、恢复 | 再加 `BUILD-DEPLOY.md` |
| 查历史版本为何失败 | 再加 `HISTORY.md` |
| 找日志、截图、构建包 | 再加 `EVIDENCE.md` |
| 新开一个 Codex 会话 | 读 `SESSION-STARTER.md`，或运行下方生成器 |

固定新会话提示词位于
[`NEW-SESSION-PROMPT.md`](NEW-SESSION-PROMPT.md)。生成器读取该文件，只替换
任务、主题、Git 基线和时间占位符。

## 不默认加载

完整原始交接已冻结为：

[`archive/HANDOFF-A6400-MTF2-20261128-full.md`](archive/HANDOFF-A6400-MTF2-20261128-full.md)

该文件只用于追溯旧实验细节，不作为新会话入口。它包含 v1–v65 的完整长历史，
除非新问题确实需要核对旧日志/旧版本，不要加载。

## 新会话生成器

项目 skill：

```text
.agents/skills/a6400-project-ops/
```

仓库内是唯一源，安装/同步到 Codex 技能目录：

```powershell
pwsh -NoProfile -File tools/sync_project_skill.ps1
```

在工作区根目录执行：

```powershell
pwsh -NoProfile -File tools/new_handoff_session.ps1 `
  -Task "分析 JPEG 12M 无法用按键保存" `
  -Topics firmware,issues
```

可用主题：

```text
current
firmware
qemu
issues
build
history
evidence
```

工具会在 `artifacts/handoff-sessions/<时间>-<任务名>/CONTEXT.md` 生成一段可以直接
粘贴到新会话的启动上下文。工具只读仓库和写该生成目录，不接触相机。

## 文档更新规则

- `CURRENT.md`：只保留当前事实、未决问题和下一步，保持短小。
- `FIRMWARE.md`：固件观察、RVA、结构、已证调用链和未知项。
- `RUNTIME-QEMU.md`：QEMU 当前现场和可复现操作。
- `BUILD-DEPLOY.md`：构建、部署、冷启动和恢复边界。
- `KNOWN-ISSUES.md`：当前版本行为矩阵和测试结论。
- `HISTORY.md`：只写压缩后的版本时间线，不粘贴长日志。
- `EVIDENCE.md`：证据索引和哈希，不复制证据正文。
- `LEDGER.md`：每次实质工作的追加式短记录。

任何新会话结束时，只更新受影响的主题文档、`CURRENT.md` 和 `LEDGER.md`。
不要把所有过程重新塞回入口文档。

## 上下文预算

- 默认入口：`README.md + CURRENT.md`
- 正常工作：入口再加 1–2 个主题文档
- 没有明确必要，不加载 `HISTORY.md` 和完整 archive
- 不把整份 `serial.log` 直接读入；先用 `Select-String` 或尾部片段定位

