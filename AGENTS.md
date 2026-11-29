# A6400-Extra-Menu 项目工作规则

本文件适用于本仓库根目录及其所有子目录。除非用户明确要求，否则不要用整理仓库为理由删除、覆盖、重命名或批量移动用户已有的实验产物。

当前阶段的原则是“冻结历史、规范新增”：历史根目录产物先登记，不迁移；新产物统一进入 `artifacts/`。

## 1. 当前工作边界

- 当前分支为 `fix/mtf2-a6400-v2-jiangsu`。工作树可能包含用户正在进行的研究、日志、构建目录和未跟踪源码，均默认属于用户资产。
- 开发环境统一使用 `D:\DevEnv`；Windows 侧命令使用 PowerShell 7，POSIX shell、`cc`、`make` 测试在 WSL2 中执行。
- 禁止运行 `git reset --hard`、`git checkout --`、`git clean`、递归删除构建目录或清理日志。
- UI 层冻结：除非用户明确要求修改界面，不要改动以下文件：
  - `camera/film_menu.c`
  - `camera/film_native_view.c`
  - `camera/native_film_ui_trial3.c`
- 原生触控、hook、部署器和测试的修改必须保持现有状态机、ABI、哈希钉选和回滚边界；不得为了“测试通过”而放宽校验。
- 实机写入、模式切换、刷机、重启和相机 USB 操作必须由用户当前请求明确授权。只读诊断也必须保留现场日志。

## 2. 目录与产物

- `camera/`：产品源码和原生 UI/触控实现。
- `host-tests/`：构建、打包和主机端验证脚本。
- `tools/`：部署、提取、分析和辅助工具。
- `docs/`：面向维护者的文档、规范和发布检查。
- `_research/`：独立研究和上游参考材料；不要把研究目录的规则复制成产品层的实现假设。
- `artifacts/`：新建的生成物根目录。新的构建、日志、抓取、截图和测试输出统一放到：
  `artifacts/<领域>/<UTC 时间>-<版本或任务名>/`
- `artifacts/legacy/analysis-artifacts/`：已归档的分析证据目录，保留原状；新分析不要继续把二进制块散落在仓库根目录。
- 仓库根目录只应放项目入口、源码目录和已登记的历史文件。新的 `build-*`、`a6400-*.txt`、临时截图、manifest 和抓取文件不得再创建在根目录。
- 历史 `build-*` 和 `a6400-*` 已迁移到 `artifacts/legacy/`；后续不得再在根目录创建同类产物。测试脚本中的路径必须使用归档后的新位置。

## 3. 命名

- 新目录使用小写短横线命名：`<用途>-<日期>-<版本>`。
- 新产物目录必须能回答：谁生成、什么固件/输入、什么命令、是否实机、是否可复现。
- 版本、package、hook、tar、UI 和配置输入必须有 SHA-256 或项目既有 pin；不要用“最新”“最终”“临时”代替版本证据。
- 日志中涉及照片、序列号、证书、Wi-Fi、设备密钥、SD 卡内容或原始内存时，按私有数据处理，不提交到 Git。

## 4. 证据与验证

- 明确区分：
  - 静态反编译/源码观察
  - host 仿真
  - QEMU/Unicorn 模拟
  - 实机只读观察
  - 实机写入或冷启动验证
- host 测试、模拟成功和实机成功不能互相冒充。
- 每次构建或部署前先运行相关的 focused tests；改动代码后运行项目测试入口。
- Windows PowerShell 缺少 `cc`、`make`、`sh` 时，测试失败不能当作代码失败；先在声明的 WSL2 环境重跑。
- 失败日志、崩溃现场和未完成包必须保留；不要用重试成功覆盖失败证据。
- 对相机分区、固件、libObj、viewUnified2、CautionConfig 等输入，先核对大小、SHA-256 和来源。不得通过修改哈希或放宽校验来消除不匹配。

## 5. 硬件安全

- 相机端默认只读；任何 `/dev/nflasha*` 写入、分区格式化、`/dev/mem` 扫描、SD 写卡或服务模式切换都必须有明确当前授权。
- 当前已知高风险动作继续遵守 `HANDOFF-A6400-MTF2.md` 和 `_research/bionz-x-research/AGENTS.MD` 中的限制；其中禁止项优先于“想快速验证”的便利。
- 刷机完成后按既有流程拔 USB、拔电池冷启动并验证，不把“USB 重新枚举”当作成功。

## 6. Git 与清理

- 不自动提交、不自动 amend、不自动 rebase、不自动推送。
- `git status` 中的未跟踪文件先分类，不要直接把整个目录加入暂存区。
- 清理只允许在用户明确同意且有 dry-run 清单后进行；优先归档或移动到 `artifacts/legacy/`，不要直接删除。
- 新增规则或目录调整后，先运行：
  `python -m tools.check_project_layout`
  该工具只读检查，不会移动文件。

## 7. 审计

- 用户要求“审计”时，必须由独立子代理完成；主代理可以修复问题，但不能用自审替代独立审计结论。
- 审计报告必须列出已证实项、未证实项、限制和残余风险。

## 8. 交接文档加载

- 新会话默认先读 `docs/handoff/README.md` 和 `docs/handoff/CURRENT.md`，再按任务只加载 1–2 个主题文档。
- 日常新会话可直接以 `Use $a6400-project-ops.` 开始并写明任务/授权；固定提示词生成器只用于需要可复现上下文、长任务或生产交付审计的场景。
- 不要默认加载 `docs/handoff/archive/` 下的完整历史，也不要无界读取整份大型日志。
- 每次实质工作结束时更新 `CURRENT.md`、受影响的主题文档和 `LEDGER.md`；不要把完整过程重新写回入口文档。
- 可用 `pwsh -NoProfile -File tools/new_handoff_session.ps1 -Task "<任务>" -Topics <主题>` 生成新会话上下文。
- 固定新会话提示词只在 `docs/handoff/NEW-SESSION-PROMPT.md` 维护；不要在其他文档复制出第二份可执行版本。
- 项目级 skill 源位于 `.agents/skills/a6400-project-ops/`；更新后运行 `tools/sync_project_skill.ps1` 同步到 Codex 技能目录。

