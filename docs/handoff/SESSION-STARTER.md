# 新会话启动模板

更新时间：2026-11-28

## 1. 最简单方式

日常任务直接新建会话并输入：

```text
Use $a6400-project-ops.

任务：<要做什么>
权限：<只读 / 允许 QEMU / 允许相机只读 / 允许刷机>
```

skill 会自动选择最小交接上下文。

固定提示词模板：

[`NEW-SESSION-PROMPT.md`](NEW-SESSION-PROMPT.md)

在工作区根目录运行：

```powershell
pwsh -NoProfile -File tools/new_handoff_session.ps1 `
  -Task "分析 JPEG 12M 无法用按键保存" `
  -Topics firmware,issues
```

把生成的 `CONTEXT.md` 内容粘贴到新会话即可。

如果项目 skill 已安装，可使用 `$a6400-project-ops`。skill 负责执行同一套
上下文路由、工作门禁和结束回写规则。

## 2. 通用启动提示

不要手工维护另一份副本。使用 `NEW-SESSION-PROMPT.md` 的固定文本，或让生成器
替换其中的占位符。

## 3. 按任务选择主题

### 固件/触控调查

```text
读 README、CURRENT、FIRMWARE、KNOWN-ISSUES。
任务：定位当前触控问题的调用链和索引语义。
本轮默认只读，不刷机。
```

### QEMU 回归

```text
读 README、CURRENT、RUNTIME-QEMU、KNOWN-ISSUES。
任务：在现有本机镜像中复现并对照 stock/V62。
先检查是否已有 QEMU，不要直接启动第二个。
```

### 构建/刷机

```text
读 README、CURRENT、BUILD-DEPLOY、EVIDENCE。
任务：构建候选并准备独立审计。
在审计通过且我明确授权前不要刷机。
```

### 历史追溯

```text
读 README、CURRENT、HISTORY。
只有需要具体旧证据时才打开 archive 中相应章节。
```

## 4. 会话结束回写

新会话完成实质工作后，按影响更新：

```text
CURRENT.md       当前结论、阻塞和下一步
FIRMWARE.md      新 RVA/结构/调用链事实
RUNTIME-QEMU.md  新 QEMU 操作和运行状态
KNOWN-ISSUES.md  行为矩阵和测试结果
BUILD-DEPLOY.md  构建/部署变化
EVIDENCE.md      新证据路径
HISTORY.md       只有方向性变化才写
LEDGER.md        追加一条短记录
```

不要把完整日志、长推理或全部版本历史复制进 `CURRENT.md`。

## 5. 会话结束检查

- 当前基线写了吗
- 证据等级写了吗
- 失败路径写了吗
- 未证明项写了吗
- 产物哈希写了吗
- 是否误改冻结 UI
- 是否更新了正确主题文档
- 是否新增了可能导致后续误读的“临时结论”

