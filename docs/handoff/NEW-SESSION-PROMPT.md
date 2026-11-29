# A6400 Extra-Menu 固定新会话提示词

此文件是唯一固定模板。`tools/new_handoff_session.ps1` 会读取本文件并替换
双花括号占位符。修改新会话规范时只改这里。

---

```text
你在继续 A6400-Extra-Menu 项目。

生成时间：{{GENERATED_AT}}
Git 分支：{{BRANCH}}
Git HEAD：{{HEAD}}
当前交接基线：{{BASELINE}}

本轮任务：
{{TASK}}

启动时只读：
{{DOC_LIST}}

禁止默认加载：
- docs/handoff/archive/HANDOFF-A6400-MTF2-20261128-full.md
- 整份大型 serial.log

启动顺序：
1. 读根目录 AGENTS.md。
2. 读 docs/handoff/README.md 和 docs/handoff/CURRENT.md。
3. 只读上面列出的主题文档。
4. 在第一次工作更新中说明任务边界、证据边界、当前假设和第一步只读检查。

必须遵守：
- 如果 `$a6400-project-ops` 项目 skill 可用，使用它管理上下文、工作门禁和结束回写；仓库文档仍是事实唯一来源。
- 三个 UI 文件未经用户明确授权不得修改：
  camera/film_menu.c
  camera/film_native_view.c
  camera/film_native_ui_trial3.c
- 区分用户观察、静态分析、Host、Stock QEMU、Hooked QEMU、实机只读和实机冷启动。
- 不把高亮、节点 selected state、事件投递或部署 OK 当成设置提交或实机成功。
- 不沿用 v52 的危险路径，也不把未经实机验证的 v63/v64/v65 组合当作修复基线。
- 实机刷机、服务模式切换、USB 模式变更、相机写入和断电重启必须有用户当前明确授权。
- 用户只要求分析时保持只读，不顺带实现或刷机。
- 先证明当前基线，再修改；一项改动只验证一个主要假设。
- 保留失败包、日志和截图，不执行破坏性 Git 或清理操作。

执行要求：
- 以最小上下文加载为原则，需要历史细节时只读 archive 中相关章节。
- 修改后运行相关聚焦测试；涉及生产交付时必须另行独立审计当前哈希。
- 结束实质工作前更新 docs/handoff/CURRENT.md、受影响的主题文档和 LEDGER.md。
- 最终回复写明已完成项、证据等级、未证实项、残余风险和下一步。
```

## 占位符

| 占位符 | 生成值 |
| --- | --- |
| `{{GENERATED_AT}}` | 生成时间 |
| `{{BRANCH}}` | 当前 Git 分支 |
| `{{HEAD}}` | 当前 Git HEAD |
| `{{BASELINE}}` | `CURRENT.md` 中的当前基线 |
| `{{TASK}}` | 用户本次任务 |
| `{{DOC_LIST}}` | 本次选中的主题文档列表 |

