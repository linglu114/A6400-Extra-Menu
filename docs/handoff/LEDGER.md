# 交接变更记录

本文件只追加短记录。详细内容写入对应主题文档。

## 2026-11-28

- 将原始 2937 行交接冻结为
  `archive/HANDOFF-A6400-MTF2-20261128-full.md`。
- 建立短入口、当前状态、固件、QEMU、问题、构建、历史、证据和新会话模板。
- `tools/new_handoff_session.ps1` 已通过 smoke test，能够生成按主题裁剪的新会话上下文。
- 新增固定新会话提示词 `NEW-SESSION-PROMPT.md`，生成器改为读取并填充该模板。
- 新增项目 skill `.agents/skills/a6400-project-ops/`，负责上下文路由、工作门禁和结束回写。
- 项目 skill 已同步到 `C:\Users\linglu\.codex\skills\a6400-project-ops`，整树摘要一致。
- 当前源码基线回滚到 V62。
- V62 QEMU hook：
  `a2e9e2ce004af83287392090bac4603ea370f973996ab0b1079c9bfd359c87be`
- 当前首要问题：JPEG 12M 无法通过原生按键可靠保存，需先做 stock 对照。
- UI 三个冻结文件未修改。
- 形成 V62 生产候选 `c688494f1134e33f`，通过独立审计
  `ALLOW_FLASH_WITH_LIMITATIONS` 后写入实机。
- 冷启动诊断确认实际包为 `c688494f1134e33f`，无 hook 加载错误。
- 实机发现第三层触摸普遍只更新高亮，退出/重开不保持；
  归类为 `REFRESH_NO_PERSIST`。V62 当前提交路径缺少上游
  `apply_popup(view)` 模型提交。
- 指令级复核定位到更直接的根因：V62 的
  `setItemSelectedByIndex + confirm_*` 只修改节点/弹层状态并投递事件，
  没有走 `CmnSettingNodeUtil::setValueToModel()` ->
  `CmnViewProcessDataMgr vtable+0x3c` 的业务模型写入。
- 更正记录：目前没有 V63 实机测试凭据；V63 只能作为二进制对照，不得写成
  “已实机失败”。
- 保留部署、冷启动诊断和失败现场；禁止在未重新审计的新候选上直接刷机。
- 固件 `StillImageSizeType21` 九指针表确认 JPEG 尺寸是比例矩阵：
  `raw 1/4/7 = 3:2`、`2/5/8 = 16:9`、`3/6/9 = 1:1`；V62 的全 SR 排序
  会误把占位 child 纳入视觉行映射。
- `MovieFileFormat::_getSubNode()` 确认电影格式有 `14/22/33/27/33/38/38`
  七种上下文表；当前 38 项表前四项为 XAVC 4K、XAVC HD、
  AVCHD_60i_60p、AVCHD_50i_50p，证实重复 AVCHD 是两个上下文节点。
- 构建 V66 单一变量候选 `9e5238e01dcd252d`：普通弹层在原生确认前调用
  `CmnSettingNodeUtil::setValueToModel(view + 0x15c)`，补上业务模型写入。
- V66 production hook `39f14ca9609cc49d0289ea9fba31dddce09e34e1446ad1b9d78423b0deac6975`；
  31 项聚焦测试通过；独立审计结论 `ALLOW_FLASH_WITH_LIMITATIONS`。
- V66 已通过实机部署，设备返回
  `V3_CLITE_DEPLOY_OK package=9e5238e01dcd252d`。当前等待物理冷启动和触摸保持测试。
- 更正：现有 v66 部署日志实际为服务模式连接超时，不含成功码；v66 已运行的
  依据是物理启动现场日志。用户实机发现 DRO“自动 -> 关”不生效。
- 指令级定位 v66 根因：A6400 `view+0x15c` 是菜单逻辑索引，不是
  `CmnSettingNodeUtil`；`view+0x16c` 才是模型控制对象。v66 的模块归属检查
  失败后，在模型写入和 native confirm 前返回。
- 构建 v67 单变量修复 `d27ad110c13da8a3`，改为选中 child 后调用固件原生
  `0x0020b580(view,node,item)`。31 项聚焦测试通过，独立审计为
  `ALLOW_FLASH_WITH_LIMITATIONS`，设备端返回
  `V3_CLITE_DEPLOY_OK package=d27ad110c13da8a3`。
- 用户明确要求本轮不使用 QEMU；v67 下一步只做实机冷启动、DRO 和普通弹层
  保持测试。
- 用户实机反馈 v67 在 DRO 第二层直接跳回且不保持；只读监视确认选择解析正确，
  但 `pview=0`，原生模型 helper 未执行。
- 构建 v68 r2 `4f76eba3337b2548`，新增同映射 `ViewSettingMenu` 回退和模型阶段
  诊断；31 项测试通过，独立审计为 `ALLOW_FLASH_WITH_LIMITATIONS`。
- v68 r2 已写入实机，设备返回
  `V3_CLITE_DEPLOY_OK package=4f76eba3337b2548`。部署前回读 v67，部署器逐成员
  校验 r2 tar；当前等待拔 USB、取电池至少 10 秒后的物理冷启动和 DRO 测试。
- v68 冷启动已确认运行 `4f76eba3337b2548`；用户实测 `关 -> 自动` 仍不保持。
  监视器抓到 `pitem=2 pview=0 mstage=1`，证明 ViewSettingMenu 定位失败，
  模型 helper 未执行。
- 静态反汇编确认 `ViewSettingMenuToInstance` 是 alloc(0x3d0) + ctor + return
  的 factory。构建 v69 `f1b9e83358b97ea4`，hook 捕获真实返回对象；32 项测试
  和逐字节重建通过，独立审计为 `ALLOW_FLASH_WITH_LIMITATIONS`。候选尚未刷入。
- 用户明确授权后，将 v69 `f1b9e83358b97ea4` 刷入实机，部署器逐成员校验并返回
  `V3_CLITE_DEPLOY_OK`。相机恢复为大容量存储；等待拔电冷启动和 DRO
  `关 -> 自动` 实机测试。
- v69 刷入后，用户实机确认 DRO `关 -> 自动` 已生效。factory capture
  修复路径得到用户观察支持；JPEG 比例映射、AVCHD 上下文树、语言和其它第三层
  设置仍未验证。
- 事后只读日志确认 v69 package、boot tar 和 hook 实际加载；监视器捕获
  `pview=20a4bc10 pviewvt=15e67270 pvmode=1 mvsrc=3`。当时 `mstage=0`
  来自随后一次原生取消，成功提交的 `mstage=7` 未被事件级日志保留。
- 结合 V69 源码与 `viewUnified2.so`/`CautionConfig.so` 反汇编，把菜单回归拆成
  三条独立链：原生 post-commit 收尾缺失、popup `top/hlt/raw/menu+0x1fc`
  索引混用、动态上下文表被扁平化。报告：
  `artifacts/analysis/20261128-v69-menu-state-regressions/REPORT.md`。
- 确认 `PAS_MenuPopup`/`PAS_MenuListPopup` 的 item 都是 `top+hlt`（zero-based），
  V69 对 `top>0` 的 `top-1+r` 不一致，且 `menu+0x1fc` 写入了 one-based raw
  child，属于明确的点击错位缺陷。
- 对照上游远端 `ivica00/bionz-x-research` commit
  `cbc36578103b8f5ae401f96271f9887ab4500dab`：其 A6400 实机验证实现为
  `opt=top+r+1`、`menu+0x1fc=top+r`、随后 `apply_popup(view)`，与 V69 当前
  双提交/索引路径不一致。
- 确认 `vtable+0xf0` 的 `getSubNode` 始终是基类 `0x007c72cc`，真正的上下文
  选择器是各类私有 `_getSubNode()`，并在节点构造时写回 `node+4/+8`；不能把
  基类虚函数当成动态树刷新 API。
- 复核现有日志：归档 `ptop` 全为 0 且没有成功点击事件级 `mstage=7`；当前失败
  项的真实 popup type/top/hlt 尚未采集。未切换服务模式、未刷机、未改源码。
- 经用户再次明确授权，切入服务模式并只读运行 V68 monitor（V69 实机包不变），
  连续采集菜单触摸 247284 字节；PID2226 随后停止，相机恢复大容量存储。
- 实机证实：CreativeStyle 节点 91 项超过 `MTF2_MAX_NODE_ITEMS=64`，导致
  `mstage=0`；SetupLanguage 33 项滚动时 `ptop` 停在 0/1，`moveHlt` 不能翻页；
  ExposureCompensation 捕获 `ptop=4`；StillImageSize raw3 model commit 返回失败。
- 逐槽解析 CautionConfig 动态表：JPEG `StillImageSizeType21` 为 9 项三比例矩阵；
  MovieFileFormat Type06/07 都是 38 项且完全相同；MovieRecordingSetting 为
  17 张表、8 到 33 项。更正旧记录的“18 个表、8 到 73 项”，`0x4a` 是上下文
  分支范围而不是节点数。证据：
  `artifacts/analysis/20261128-v69-menu-state-regressions/CONTEXT-TABLES.md`。
- V70 `7dfc88b8b661410c` 实机后，用户确认普通点击切换会正确刷新，但横滑和
  进入第二层仍因未及时刷新而显示旧值；用户使用“第一层关闭、MENU 直达第二层”。
  根因边界收敛为入口刷新缺失和横滑刷新过晚，不再归因于模型提交本身。
- 构建 V71 r5 `7189f4f5bf6068a2`：factory/press/release/新菜单首触均有入口刷新；
  横滑在 state 5 阈值处提前翻页并刷新，`swipe_attempted`/`swipe_consumed`
  保证单次。36 项聚焦测试通过，生产/QEMU 独立重建一致。
- V71 r5 独立审计 `ALLOW_FLASH_WITH_LIMITATIONS`，报告 SHA-256
  `d05a8b32cfdc3c98b0af3cbc1fd9b071d174a4d116c03268fded95f789e65c45`。
  用户回复“刷”后部署成功，日志返回
  `V3_CLITE_DEPLOY_OK package=7189f4f5bf6068a2`；等待冷启动首帧与横滑测试。
- 用户实机反馈 V71 r5：第二层和横滑均能刷新成功，触摸功能基本可用。问题从
  `REFRESH_MISSING` 收敛为 `REFRESH_LATENCY_VARIABLE`，即视觉刷新有时快、
  有时慢；慢刷新没有稳定操作规律，也没有退出/重进菜单。尚无事件级耗时数据，
  暂不改包。

