# 当前状态

更新时间：2026-11-29（Asia/Shanghai）  
当前基线：V71 r5 已写入；用户实机确认刷新成功，触摸基本可用  
目标：Sony ILCE-6400、固件 2.00、江苏生产版

## V71 r5 实机功能通过，剩余刷新延迟波动

V70 实机结果表明大部分菜单交互已恢复，用户进一步确认：

- 普通点击切换后会刷新并显示正确当前值。
- 横滑切页/切 tab 不刷新或刷新过晚，下一次触摸会读旧页。
- 进入第二层时不立即刷新，会先显示旧值。
- 用户关闭第一层，按 `MENU` 直接进入第二层；该直达路径必须首帧刷新。

V71 r5 只改入口与横滑刷新时序：

- `ViewSettingMenu` factory 返回后刷新一次。
- 原始 press/release 发现新菜单实例时刷新一次，同实例去重。
- 首次在新菜单实例触摸时补刷新兜底。
- 横滑在 state 5 达到阈值时立即翻页并刷新。
- `swipe_attempted`/`swipe_consumed` 防止重复尝试和 release 二次翻页。
- state 6 保留无拖动样本时的 release fallback。

```text
package      7189f4f5bf6068a2
tar bytes    134438
tar sha256   9bd34ebaade071196214dfb0cf41e778336c9e6af2cdf9ca3e8f319fdb6618f4
manifest     79b8108d1cb2805610828928547257e148251cc33ea607df17af45bd2fc35207
bootstrap    b07d80083e3e3dc5041a72075e752cac8dc84df220fd2b9de4736946bfa53ac1
production hook
             d5191dbcecaca2e31afb3c02d0b930deb2635ae4cea4ad6c388ea216e0bf4043
QEMU hook    b3cd6b96e713e997004d3f148b032085f56f952897dc430bc0eb9084ffd6b9ab
UI           a1d888a4a8d8b2f25e0ca29d7ff216cb42cf70fb40489f494dacab50722be3e6
```

- 36 项聚焦测试通过；生产/QEMU 独立重建逐字节一致。
- 独立审计 `ALLOW_FLASH_WITH_LIMITATIONS`，报告 SHA-256
  `d05a8b32cfdc3c98b0af3cbc1fd9b071d174a4d116c03268fded95f789e65c45`。
- 用户明确回复“刷”后已部署；日志返回
  `V3_CLITE_DEPLOY_OK package=7189f4f5bf6068a2`。
- 部署日志：
  `artifacts/logs/20261129-v71-entry-swipe-refresh/deploy-package-r5.log`，
  SHA-256 `439d8c3f2de86892532052928dcb14544732ba94cc1f183cc922949db5cce790`。
- 用户实机反馈：进入第二层、横滑后都能刷新成功，触摸功能基本可用。
- 剩余的已确认缺陷不是“刷新丢失”，而是视觉刷新耗时不稳定：
  有时很快，有时明显较慢；慢刷新没有稳定的操作类型规律，也没有退出/重进菜单。
  逐事件耗时尚未记录。

当前应继续观察：

1. 不按“MENU 直达第二层”或“横滑”分类猜测；两种路径都可能随机快慢。
2. 记录每轮 UI 调度等待、binding、refresh 和首帧完成耗时。
3. 若继续优化，先用单调时钟诊断，再决定是否去掉重复 binding 或延后刷新，
   不在没有测量的情况下再次改刷新链。

## V69 已刷入基线

V68 已被实机证伪。冷启动确认实际包为 `4f76eba3337b2548`，但
`DRO/Auto HDR` 的 `关 -> 自动` 操作仍不保持。v68 hook 监听到真实选择：

```text
pitem=2 pview=00000000 mstage=1
mnode=20af82a8 mitem=20af8328
```

说明参数、节点和项都正确，但 `ViewSettingMenu` 定位失败，模型 helper 没有执行。
`menu=20a1d410` 所在映射为 `20a00000-20b00000 rw-p`，v68 已扫描该 1 MiB
映射但未命中，因此问题不是“扫描范围小于 16 MiB”。

静态反汇编与上游记录共同确认 `ViewSettingMenuToInstance` 是 factory，而不是
singleton getter：RVA `0x00205574`，入口
`b0 b5 4f f4 74 70 00 af`，分配 `0x3d0`，调用构造器 `0x00204c90` 后返回对象。
V69 因此精确 hook 这个 factory，在原生返回后缓存非空
`ViewSettingMenu*`；提交前仍调用原有 `mtf2_setting_view_valid()` 完整验证。

```text
package      f1b9e83358b97ea4
tar bytes    133668
tar sha256   18bdcf0d61955db9ca5772ef9b1c40bdab6f3872a513558ae81221c482eec850
manifest     e4e81bf36eb1320229702cbf7e206d05410f0e4c9b7f93e208dd0783a75e2156
bootstrap    2b00b5936e27cf55fc65a7395ecf747a04fde6c498b20fa300663ebfd6128bee
prepare      16528d1d7b0050541b065b529336a6c4b2e4cebd918026062c180f66105ea673
runtime      b3848e24ed88b3a911cd5f86629a7c084405a86fe0b053ceab7afbfa627facd6
hook bytes   17688
hook sha256  b1152a9d09ab4c00791ad2c782ce4f56655b14f2df3ea975d57928b3c2e0ea79
UI sha256    a1d888a4a8d8b2f25e0ca29d7ff216cb42cf70fb40489f494dacab50722be3e6
```

- 源码可重建候选 hook，逐字节一致。
- 32 项聚焦测试通过，无 skip。
- v68/v69 tar 均为 15 成员，无增删，只改变 hook、prepare、runtime。
- 独立审计：`ALLOW_FLASH_WITH_LIMITATIONS`，报告 SHA-256
  `327eccf2578566f2330817cfff284222da8746caf41b13430c5396a912094236`。
- 实机部署：`V3_CLITE_DEPLOY_OK package=f1b9e83358b97ea4`。
- 部署日志 SHA-256：
  `2d55afd2da0b814a78b685fd860fbc53a14fc4c6fa1bda87928ccf67889331fd`。
- 实机结果：v69 刷入后测试 DRO `关 -> 自动`，用户回复“生效了”。
- 证据级别：用户实机操作确认。事后只读监视器捕获
  `pview=20a4bc10 pviewvt=15e67270 pvmode=1 mvsrc=3`，证明 factory cache
  已建立并被复用；成功操作当时的 `mstage=7` 没有留下事件级日志。

审计时无法静态证明 `ViewSettingMenuToInstance` 一定在 hook 安装之后首次调用。
本次 DRO 生效说明该实机路径中的 factory cache 已成功工作。仍需验证 JPEG
九槽比例映射、AVCHD 上下文树、语言和其它第三层设置。

## V69 当前菜单回归诊断

详细报告：

```text
artifacts/analysis/20261128-v69-menu-state-regressions/REPORT.md
```

当前问题已拆成三条独立根因，不能再归成单一“没有提交”：

1. `COMMIT_NO_REFRESH`：V69 在 `0x0020b580` 成功后没有执行原生事件/apply 的
   后续 UI 收尾，`mtf2_sync_refresh()` 也不在普通确认成功路径。业务值可保存，
   但第二层仍显示旧字符串/数值；半按快门重建界面后才正确。
2. `ROW_ITEM_MISMATCH`：`PAS_MenuPopup` 和 `PAS_MenuListPopup` 均使用
   `top+hlt`（zero-based）。V69 在 `top>0` 时使用 `top-1+r`，并把 one-based
   raw child 写入 zero-based 的 `menu+0x1fc`。长列表会少一项，且直接 model
   commit 与 native confirm 可能提交不同项。
   上游远端 `cbc36578103b8f5ae401f96271f9887ab4500dab` 的实机验证实现仍为
   `opt=top+r+1`、`menu+0x1fc=top+r`、随后 `apply_popup(view)`。
3. `STATE_ITEMS_NOT_FILTERED / CONTEXT_TREE_FLATTENED`：弹层 `option_order`
   仍把 `state=0` 占位项排入，并未使用真实 `isItemSelectableByIndex`。JPEG
   九槽、曝光补偿 3EV/5EV 组、语言 34 项、MovieFileFormat/RecordSetting
   上下文树都会受此影响。

动态节点的 `vtable+0xf0` 已确认始终是基类
`CmnViewSettingNode::getSubNode`（`0x007c72cc`），只返回 `node+4/+8`；
真正的上下文表选择器是各类私有 `_getSubNode()`，并由构造函数调用。不能给
所有弹层补一次 `vtable+0xf0` 来“修复动态树”。

采集前，归档 monitor 日志中的 `ptop` 全为 0，也没有本轮语言/曝光/闪光等
失败瞬间；不能把 QEMU 或旧日志冒充为本轮实机凭据。

2026-11-28 21:51–21:55 已在用户授权后完成一次实机只读 monitor 采集：

```text
CreativeStyle pnode count = 91，超过 MTF2_MAX_NODE_ITEMS=64
-> 节点校验失败，ptotal 兜底 128，mstage=0

SetupLanguage total=33，滚动时 ptop 长期停在 0/1
-> moveHlt 只移动高亮，简中 raw26 无法到达
-> 实际点击 raw2–6，mstage=7，切到了其他语言

ExposureCompensation total=52，初始 ptop=4
WhiteBalance total=17，raw4/raw5 mstage=7
StillImageSize total=9，raw2 mstage=7，raw3 mstage=6
ImageAspectRatio total=3，mstage=7
```

证据：

```text
artifacts/analysis/20261128-v69-menu-state-regressions/LIVE-RESULTS.md
artifacts/logs/20261128-v69-menu-state-regressions/monitor-interaction-v69-live.txt
SHA256 82a8749842f0feeb60c6c61ebce931ce780013898c272034d8c1a22d4e9c9388
```

monitor PID 2226 已结束，相机已恢复 Windows 大容量存储 `054c:0ca8`。

## 动态上下文表复核更正

2026-11-28 已用
`artifacts/analysis/20261128-v69-menu-state-regressions/tools/dump_caution_tables.py`
逐槽解析 `CautionConfig.so`：

```text
StillImageSizeType21   9 项，当前 A6400 JPEG 的 3 比例 × 3 尺寸矩阵
MovieFileFormatType06 38 项
MovieFileFormatType07 38 项，且与 Type06 完全相同
MovieRecordingSetting 17 个 Type 表，节点数 8..33
```

旧记录中的“记录设置 18 个表、8 到 73 项”不准确。`0x4a` 是
`MovieRecordingSetting::_getSubNode()` 的上下文字节分支范围，不是节点数；
64 项上限也不是记录设置空行的已知根因。

JPEG 的 3:2 -> raw 1/4/7、16:9 -> raw 2/5/8、1:1 -> raw 3/6/9
已由 `Type21` 表、旧运行态 state 和实机 raw3 model failure 交叉确认。
文件格式两个 AVCHD 来源也已确认；记录设置仍缺当前 Type 和空行 raw index 的
实机只读采集。

完整证据：

```text
artifacts/analysis/20261128-v69-menu-state-regressions/CONTEXT-TABLES.md
SHA256 dbbc5f6def2bc36d9e11ec3de1a958b783309a11ab1584d6699c55a5c7c4a97d
```

## V68 r2 实机候选

V68 r2 在 V67 原生模型提交路径上增加同映射 `ViewSettingMenu` 回退和
`model_view_source/model_stage` 诊断。三个冻结 UI 源码未改，生产配置为 6-tab。

```text
package      4f76eba3337b2548
tar bytes    133451
tar sha256   c787d9fea51a1d5778f70b51e3bf83c99b3a8ef815bce966a71d77db4580df35
manifest     cc882f36cce0326f1aa11971bc0946d25ccf3f189b7ea421bc4ec181ac99fde2
bootstrap    2e696346b1c19d52d37c7c9b40ab0d051433b93ec037fe5b4f0281b722a63ac9
prepare      d8e7f8529b0af64a2ea2c364f49e066298b0f50ee359a4806c0d039324d03a88
runtime      9063f6644bb37fa9b148280ca3c02348c62c55695db90071601b4c1b1e5f2a22
hook bytes   17688
hook sha256  3508d4c5e1f897dfbbf5c5ecb21d8c133eea3f084d8f23a6e17572f96adf48ab
UI sha256    a1d888a4a8d8b2f25e0ca29d7ff216cb42cf70fb40489f494dacab50722be3e6
```

- 独立审计：`ALLOW_FLASH_WITH_LIMITATIONS`，报告 SHA-256
  `ed33bdc4fa4c24325ef32b2cea0d2ca43e36309e7c73f0706594c9a36e4bf059`。
- 实机部署：`V3_CLITE_DEPLOY_OK package=4f76eba3337b2548`。
- 部署日志 SHA-256：
  `713af5eb0c3921f3ffa8ee364ba2e3e1841810fda8ecd74cde54ef22c9d917fa`。
- 当前状态：启动 tar 已原子替换并逐成员校验；尚未取证冷启动，不得把部署成功
  或 USB 从服务模式恢复为 `054c:0ca8` 当作成功。

下一步必须先执行拔 USB、关机、取电池至少 10 秒、冷启动，然后：

1. 回读启动日志中的 package `4f76eba3337b2548`。
2. 测试 DRO“自动 -> 关”，记录 `mvsrc/mstage/pview`。
3. 退出菜单重开并返回拍摄界面确认保持。
4. 检查第一层、第二层和至少一个普通弹层无回归。
5. 保留失败现场、监视器日志和 hook 加载日志。

## V67 实机候选

V67 修正 V66 的错误对象假设：不再把 `view+0x15c` 当
`CmnSettingNodeUtil`，而是在节点选中后用
`0x0020b580(view,node,item)` 调用原生模型提交链。UI 三个冻结源码文件未改：

```text
package      d27ad110c13da8a3
tar bytes    132858
tar sha256   bb2ffba05f9c0c61be239eb17f99efded9505465a65b43ddb77dda336d903698
manifest     1110db1f6c275441e15739bed871c99375b68491065bccf176e4ca0ce4811c20
bootstrap    de90eb9c2c85d85ea5b0a9e0d4d342857d26b06f10ab828355a1887be8a522dd
hook bytes   17672
hook sha256  ceeb79ae1b0f713fc189194340606013538fbaa2559f88a60dd772fa31ae327e
UI sha256    a1d888a4a8d8b2f25e0ca29d7ff216cb42cf70fb40489f494dacab50722be3e6
```

- 独立审计：`ALLOW_FLASH_WITH_LIMITATIONS`，报告 SHA-256
  `b49adcc3533e67f90980448aa26f7893c11dd56208e9d43c8e42b2b9879ca4b8`。
- 实机部署：`V3_CLITE_DEPLOY_OK package=d27ad110c13da8a3`。
- 当前状态：已写入，尚未取证冷启动；不得把部署或 USB 重新枚举当作成功。

下一步必须先执行拔 USB、关机、取电池至少 10 秒、冷启动，再验证：

1. `DRO/Auto HDR` 从自动切到关，退出菜单重开并回拍摄界面确认保持。
2. 再测一个普通弹层和至少一个 JPEG 尺寸项，记录动作前后业务值。
3. 第一层、第二层、AF1 和长列表无回归。
4. 无卡死、watchdog、OOM 或异常重启。

## V66 实机失败结论

V66 包 `9e5238e01dcd252d` 已实际运行，但 DRO“自动 -> 关”实机不生效。
根因不是 DRO ID 映射：A6400 `view+0x15c` 是菜单逻辑索引，而 V66 把它
当成 `CmnSettingNodeUtil` 对象；模块归属检查失败后，函数在模型写入和
native confirm 之前返回。详细证据见：

```text
artifacts/analysis/20261128-v66-dro-object-mismatch/REPORT.md
```

`artifacts/logs/20261128-v66-model-commit/deploy-package-r1.log` 本身只有
连接超时，不含 `V3_CLITE_DEPLOY_OK`；V66 已运行这一事实来自物理启动现场
日志，不应再用该部署日志冒充部署成功。

## 当前源码与产物

- 分支：`fix/mtf2-a6400-v2-jiangsu`
- 产品源码在 V62 基线上叠加 V67 单一变量：
  `setItemSelectedByIndex + setHlpPos/set_pop_row + 0x0020b580(view,node,item)
  + confirm_*`。
- 三个 UI 文件仍冻结，未经用户明确授权不得修改。
- V62 QEMU hook：

```text
artifacts/build/20261128-v62-popup-srn-list/hook-qemu-r1/a6400-mtf2-hook.so
bytes  = 23304
SHA256 = a2e9e2ce004af83287392090bac4603ea370f973996ab0b1079c9bfd359c87be
```

- 回滚重建验证：

```text
artifacts/build/20261128-v62-rollback-verify/hook-qemu/a6400-mtf2-hook.so
SHA256 = a2e9e2ce004af83287392090bac4603ea370f973996ab0b1079c9bfd359c87be
```

- V62 源码可重新构建出上述 QEMU hook 的完全同字节产物。
- 30 项聚焦测试在此前回滚验证中通过。
- V62 生产候选已通过独立审计并写入实机：

```text
package  c688494f1134e33f
hook     4424d943e375978692ba01ce6247882753fd9630e83dd18c7b44e168f6c69ce6
UI       a1d888a4a8d8b2f25e0ca29d7ff216cb42cf70fb40489f494dacab50722be3e6
tar      42fe269d6de8ffa52fca4879182950a8525e631caeba47f4474bba1ef16bf33b
```

- 实机冷启动后诊断确认启动包为 `c688494f1134e33f`，没有 hook 加载错误。

## V62 已知行为

UI 可达性已改善，但不能据此认为设置已提交：

- 场景选择
- 拍摄模式
- 曝光补偿
- 闪光模式
- 闪光补偿
- 照片效果
- 图片配置文件
- AF1 页面主要选项和左右翻页
- 多数长列表滚动路径

以上项目即使能命中、打开、移动高亮，也必须重新验证退出后保持；实机已证明
“显示选中”不等于业务值改变。

实机确认的当前首要缺陷：

- 第三层触摸普遍只改变高亮/选中状态；退出菜单再打开或回到拍摄界面后，
  设置恢复原值。归类为 `REFRESH_NO_PERSIST`，不是 JPEG 12M 特例。

仍需解决：

- JPEG 影像尺寸 12M 不能通过原生按键可靠保存。
- JPEG 尺寸 12M/6M 的触摸提交仍不稳定。
- 创意风格可打开第三层，能选中但退出后不保持。
- 文件格式 AVCHD 可出现重复项和空项。
- 记录设置可出现空项。
- 语言能选中但不保持。

## 当前优先问题

冷启动后首先验证 V67 是否让 DRO 业务模型真正提交。V62 使用
`setItemSelectedByIndex + setHltPos + confirm_*`：

- `setItemSelectedByIndex` 只改变设置节点/child 的选择状态；
- `confirm_*` 只构造 `ParamList` 并投递 popup 事件；
- 没有调用固件业务写入入口
  `CmnSettingNodeUtil::setValueToModel()`（`viewUnified2.so 0x002ff0cc`）。

V67 使用固件自身的模型提交 helper：

```text
viewUnified2.so RVA 0x0020b580
0x0020b580(view, node, selected_item)
```

它读取 node 属性 14（`ProcId`）和 selected item 属性 15/16
（`ProcValId`），再调用 `view+0x16c` 控制对象虚表 `+0x3c`。DRO 根节点
`ProcId=41`，子项 `Off=0 / D-Range Optimizer=1 / Auto HDR=7`。

目前没有 V63 实机测试证据。V63 只有构建产物和二进制对照材料，不能写成
“V63 已实机失败”。

JPEG 影像尺寸的已知实例：

```text
3:2  -> raw 1/4/7 = 24M / 12M / 6.0M
16:9 -> raw 2/5/8 = 20M / 10M / 5.1M
1:1  -> raw 3/6/9 = 16M / 8.0M / 4.0M
```

该矩阵由 `CautionConfig.so` 的 `StillImageSizeType21` 九指针表与 3:2
运行态 state 模式交叉确认。

AVCHD 也已确认是上下文树误当平面列表：

- `MovieFileFormat::_getSubNode()` 读取 ID `0x01070316`；
- 七种表长度为 `14/22/33/27/33/38/38`；
- 当前 38 项表的开头就是 `XAVCS_4K / XAVCS_HD / AVCHD_60i_60p /
  AVCHD_50i_50p`，与屏幕前四项一致；
- 两个 AVCHD 标签实际是 60i/60p 与 50i/50p 两个上下文节点，后续
  FH/FX/FZ、帧率和 Proxy 节点不能被直接当作弹层选项。

下一步：

1. 设计单一变量实验，验证如何从当前设置节点安全调用
   `CmnSettingNodeUtil::setValueToModel()` 对应的模型写入；
2. JPEG 映射修复单独使用当前活动三项（1/4/7、2/5/8 或 3/6/9）；
3. 不把提交修复与 JPEG 占位过滤、动态 `_getSubNode()` 修复混在同一版；
4. 对每个弹层记录点击前、点击后、关闭后、重新打开后的业务值；
5. 新候选必须重新构建、聚焦测试和独立审计后才再次刷机。

## QEMU 边界

用户已明确要求先处理实机，不使用 QEMU 验收。不要把既有 QEMU 现场当作
V69 菜单回归或后续候选的放行凭据；当前只接受实机冷启动和失败操作现场。

## 禁止直接沿用

- v63 `apply_popup(view)` 提交实验
- v64 逻辑选项实验
- v65 view fallback
- v52 的 `0x15010052` / `EventManager::push` 路径
- 任意跳入大型函数中部的二进制补丁
- QEMU 7-tab hook 混入实机 6-tab 包

## 建议的下一步

1. 若要抓当前失败瞬间，先获得切入服务模式并临时上传只读 monitor 的明确授权。
2. 分别记录语言、曝光补偿、闪光补偿、白平衡、创意风格和 JPEG 的
   `popup_vtbl/top/hlt/r/pnode/item/state/mstage`。
3. 第一版修复只统一索引语义，并让一次点击只有一个最终业务提交来源。
4. 第二版再接入原生 post-commit 收尾/重绑定；不要把 `0x20b580` 成功当成 UI
   已刷新。
5. JPEG 占位过滤、MovieFileFormat/RecordSetting 上下文树和动态节点重建分开
   验证，不混成同一个候选。

## 用户授权边界

- `c688494f1134e33f` 的实机写入由用户在 2026-11-28 当前请求明确授权，并且
  已完成部署与冷启动诊断。
- `9e5238e01dcd252d` 的实机写入由用户在 2026-11-28 当前请求明确授权；
  已实际运行并被用户实机判定 DRO 不生效。
- `d27ad110c13da8a3` 的实机写入由用户在 2026-11-28“不要用 QEMU，直接改包
  实机测试”明确授权；已完成构建、31 项测试、独立审计和部署。
- `f1b9e83358b97ea4` 的实机写入由用户在 2026-11-28 明确回复“刷”授权；
  已部署、冷启动，并由用户实机确认 DRO `关 -> 自动` 生效。
- 2026-11-28 当前请求允许安全的实机操作，但未明确授权 USB 模式切换、服务模式
  临时写入、刷机或重启。
- 历史授权覆盖 v67 冷启动、实机触摸测试和失败恢复；不覆盖后续新哈希候选。
- 用户明确要求本轮不使用 QEMU。
- `7189f4f5bf6068a2` 的实机写入由用户在 2026-11-29 回复“刷”明确授权；
  已部署，尚未冷启动验证。

