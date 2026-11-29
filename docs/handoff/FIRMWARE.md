# 固件与原生触控事实

目标：Sony ILCE-6400、固件 2.00、江苏生产版  
当前实现：V69 `f1b9e83358b97ea4`，已刷入并由用户实机确认 DRO 生效

本文只记录可复用的固件逆向事实。完整历史见
[`HISTORY.md`](HISTORY.md)。

## 1. 本机固件输入

```text
artifacts/qemu-a6400/20261128-local-image-boot/local-libs/viewUnified2.so
SHA256 = 1e2867b6bff2d4fd4d3b93bacf8c7da0b9a86f266b4ba1763230e33badb6e7f2

artifacts/qemu-a6400/20261128-local-image-boot/local-libs/CautionConfig.so
SHA256 = bfd1bd7bad0ab3478b894da5dbb51c15464b1bedc4201240ccb61cd743150ef7

artifacts/qemu-a6400/20261128-local-image-boot/local-libs/libObj.so
SHA256 = 60ffd2b0f31f4bc139a7c13a4f62c25cdeb6a531ad5ef35df48471e6e36e88b1
```

地址一律按“模块载入基址 + RVA”使用。RVA 只有在模块 SHA-256 和入口指纹同时
匹配时才有效。

## 2. 模块与基址解析

已知做法：

- `WidgetLayouter::getWidget` 和 `Widget::isHit` 由符号解析后，用 `dladdr`
  得到 `libObj.so` 的基址。
- `viewUnified2.so`、`CautionConfig.so` 从 `/proc/self/maps` 精确解析。
- 模块名必须匹配精确后缀，例如 `/CautionConfig.so`，不能宽松匹配
  `ModelCautionConfig.so`。
- 不能假设 `RTLD_DEFAULT` 能看见所有固件库符号。

## 3. 关键函数

### libObj.so

```text
0x005ca857  WidgetLayouter::getWidget
0x005ed0f9  Widget::isHit
0x005edfe6  Vector2 比较叶子函数
```

### viewUnified2.so

```text
0x00212ca4  apply_popup
0x00205575  ViewSettingMenuToInstance
0x005a4da0  PAS_MenuPopup::cast
0x005a5158  PAS_MenuPopup::closeMenuPopup
0x005a5ab2  PAS_MenuPopup 私有确认
0x005a6e44  PAS_MenuPopup::setHltPos
0x005a6e78  PAS_MenuPopup::moveHlt
0x005af6a4  PAS_MenuListPopup::cast
0x005afb60  popup open
0x005b038a  PAS_MenuListPopup 确认
0x005b0f10  PAS_MenuListPopup::set_pop_row
```

### CautionConfig.so

```text
0x007c6bba  CmnViewSettingNode::getSubItemByIndex
0x007c6bc6  CmnViewSettingNode::getSubItemBySRNum
0x007c6c16  CmnViewSettingNode::getIndexSelectedItem
0x007c6db2  CmnViewSettingNode::getIntPropertyByIndex
0x007c6f04  CmnViewSettingNode::isItemSelectableByIndex
0x007c6f8c  CmnViewSettingNode::isItemGrayout
0x007c70da  CmnViewSettingNode::setItemSelectedByIndex
0x007c715c  CmnViewSettingNode::setItemGrayout
0x007c72cc  CmnViewSettingNode::getSubNode
0x002fe9ea  CmnSettingNodeUtil::getProcIdForItem
0x002fea3a  CmnSettingNodeUtil::getProcValIdForItem
0x002ff0cc  CmnSettingNodeUtil::setValueToModel
0x0043905c  CmnViewProcessDataMgr::CmnViewProcessDataMgr
```

## 4. CmnViewSettingNode 布局

```text
+0x00  vtable
+0x04  children pointer
+0x08  child count
+0x0c  properties
+0x18  selected index
+0x1c  SRNum
+0x20  item ID
+0x24  state
```

已知状态：

- `state=0`：通常表示隐藏、占位或不可选。
- `state=1/2`：通常是可选/选中相关状态。
- `state=2/4/6`：常见于 selected。
- `state=3/4/5/6`：可能包含 grayout。

不能只靠 `state != 0` 解释全部语义，必要时应调用真实
`isItemSelectableByIndex` / `isItemGrayout` 并封存结果。

## 5. 动态节点子类

以下设置可能返回另一棵活动树：

```text
CmnViewSettingNodeCreativeStyle
CmnViewSettingNodeHFRSettingRecordSetting
CmnViewSettingNodeSuperSlowSettingRecordSetting
CmnViewSettingNodeSetupLanguage
CmnViewSettingNodePictureEffect
CmnViewSettingNodePictureProfile
```

处理派生节点时必须验证：

- vptr 属于 `CautionConfig.so`
- 对象和 children 数组可读
- child count 在允许范围
- 已调用 `_getSubNode()` 取得真正活动树（若该控件使用该机制）

不能因为基类 vptr 匹配就把所有派生节点当成相同布局。

## 6. 弹层和控件类别

第三层不是单一 popup。至少可能有：

```text
PAS_MenuPopup
PAS_MenuListPopup
PAS_CheckBox
PAS_Index
PAS_MenuDataSelectBelt
PAS_MenuSelectBeltZako
PAS_MenuSelectBeltWheel
PAS_MenuSelectBeltFn
PAS_SelectListItem
PAS_MenuSelectMode
```

不同控件需要不同 hit-test 和确认路径。未知类型必须安全返回。

## 7. 六类索引

| 名称 | 来源 | 用途 |
| --- | --- | --- |
| 视觉行 | 屏幕第几行 | 用户点击位置 |
| raw child index | pnode children 数组槽位 | `getSubItemByIndex` |
| `SRNum` | child `+0x1c` | 逻辑选项编号 |
| selected index | node `+0x18` | 节点选择状态 |
| popup `top` | popup `+0x648c` | 当前列表顶部 |
| popup `hlt` | popup `+0x648d` | 当前高亮 |

相邻概念还包括 `menu + 0x1fc` 和 popup 确认事件构造出的 item。任何代码必须
明确操作的是哪一种。

### JPEG 尺寸实例

```text
raw 1 SR 1 state 1   24M
raw 2 SR 2 state 0   占位
raw 3 SR 3 state 0   占位
raw 4 SR 4 state 2   12M
raw 5 SR 5 state 0   占位
raw 6 SR 6 state 0   占位
raw 7 SR 7 state 3   6M
raw 8 SR 8 state 0   占位
raw 9 SR 9 state 0   占位
```

屏幕第 2 行不能简单映射为 raw child 2。

### JPEG 尺寸/纵横比九槽矩阵

`CautionConfig.so` 的 `cmnViewSettingNodesStillImageSizeType21`
（RVA `0x00b63cbc`，9 个重定位指针）给出：

```text
raw 1 SR1 L24      raw 2 SR2 L20      raw 3 SR3 L16
raw 4 SR4 M12      raw 5 SR5 M10      raw 6 SR6 M8.0
raw 7 SR7 S6.0     raw 8 SR8 S5.1     raw 9 SR9 S4.0
```

三种比例各取一列：

```text
3:2  -> raw 1/4/7
16:9 -> raw 2/5/8
1:1  -> raw 3/6/9
```

这是固件数据表和运行态 `state` 模式共同支持的结论。当前 3:2 下只有
raw 1/4/7 非零，所以视觉行必须映射到当前活动三项，而不是 SR1..9。

## 8. 设置提交链

至少要分开验证：

```text
hit-test
-> popup hlt
-> node selected index
-> native action/event
-> ParamList/ParamBase
-> 业务模型值
-> view refresh
-> popup 关闭
-> 退出保持
-> 冷启动保持
```

已证实的业务模型写入链：

```text
CmnSettingNodeUtil::setValueToModel()
-> node property 14 (ProcId)
-> item property 16 (ProcValId), fallback property 15
-> CmnViewProcessDataMgr vtable +0x3c(ProcId, ProcValId)
```

`ViewSettingMenu` 可直接复用的原生 helper：

```text
RVA     0x0020b580
入口    f8 b5 04 46 00 af 15 46
ABI     model_commit(view, node, selected_item)
```

它从 `node` 读属性 14，从 `selected_item` 读属性 15/16，再调用
`*(view+0x16c)` 控制对象的虚表 `+0x3c`。固件自身的 RVA `0x00210896` 和
`0x00210e28` 同样以 `view, base_node, selected_child` 调用该 helper。

### ViewSettingMenu 偏移修正

`apply_popup`（RVA `0x00212ca4`）先写 `view+0x15c = -1`，随后从
`PAS_MenuListTab` 取得当前逻辑项并写回 `view+0x15c`。RVA `0x005aa36e`
在该对象 `+0x1d8 == 0` 时返回 `*(menu+0x1fc)`，否则返回 `-1`。因此：

```text
view+0x15c = 当前菜单逻辑索引（整数）
view+0x16c = 模型控制对象
```

不能把 `view+0x15c` 当作 `CmnSettingNodeUtil`、对象指针或虚表。V66 的
`setValueToModel(view+0x15c)` 因此被模块归属检查挡住，DRO 也在模型写入
和 native confirm 之前返回。

### DRO/Auto HDR 数据

```text
root: cmnViewSettingNodeRootDRO_Auto_HDR
label: DRO/Auto HDR
ProcId: 41

Off                 ProcValId 0
D-Range Optimizer   ProcValId 1
Auto HDR            ProcValId 7
```

D-Range Optimizer 子项 `Auto/Lv1..Lv5` 为 `1..6`；Auto HDR 子项
`Auto/1.0EV..6.0EV` 为 `7..13`。

`CmnViewSettingNode::setItemSelectedByIndex`（`0x007c70da`）只解析目标
child 并调用 child 的选择状态方法（虚表 `+0xb8`），不进入上述模型写入链。

V62 的 popup confirm（`0x005a5ab2` / `0x005b038a`）只构造
`ParamList`/`ParamBase` 并调用 `AppWidgetBase::pushEvent`，函数体本身没有
模型写入。

已证实：

- `setItemSelectedByIndex` 只改节点状态，不是业务 setter。
- `apply_popup(view)` 不能单独证明确认提交。
- `PAS_MenuPopup` 私有确认会构造 ParamList/ParamBase 并投递
  `popup + 0x277c` 对应事件。
- `PAS_MenuListPopup` 有自己的确认和行设置路径。
- popup 事件被投递不等于目标业务模型接受并保存该值。

V62 实机进一步确认：

- `setItemSelectedByIndex + setHltPos + confirm_*` 可以产生可见高亮，
  但退出菜单再打开不保持；
- 因而是完整 UI 提交链中的“业务模型写入”缺失；
- V62 未调用 `CmnSettingNodeUtil::setValueToModel()` 对应的模型写入；
- 上游 E0520 记录的实机路径为：

```text
menu + 0x1fc = top + r
apply_popup(view)
```

上游 E0520 曾声称该路径写入 `BackupManager`/model，但后续配对回放与其
冲突，因此不能把 `apply_popup(view)` 当作所有弹层的通用提交证明。V62 的
普通路径测试明确排除了这条模型应用分支。

### MovieFileFormat 上下文树

`CmnViewSettingNodeMovieFileFormat::_getSubNode()`（RVA `0x007e0088`）
从 `BackupManager::Bkup_Read(0x01070316, &byte)` 读取上下文，然后选择
七种 `MovieFileFormat` 节点表之一；对应 count 为
`14/22/33/27/33/38/38`。

当前 38 项运行态对应 Type06 或 Type07。两者开头均为：

```text
XAVCS_4K
XAVCS_HD
AVCHD_60i_60p
AVCHD_50i_50p
```

所以屏幕上的两个 AVCHD 标签来自两个不同上下文节点，不是同一值重复。
其后的 AVCHD FH/FX/FZ、XAVC 码率、帧率和 Proxy 项属于后续树层，不能直接
按 pnode child count 当成当前弹层选项。

## 9. 输入链

正常物理输入至少经过：

```text
InputService::callback_panel
-> InputService::createEvent
-> InputService::pushFilterEvent
```

相关地址：

```text
0x003d2aa0  InputService::callback_panel
0x003cf94a  InputService::createEvent
0x003d1678  InputService::pushFilterEvent
0x003cf6dc  snd_InfraInputEvent_to_InputServant
0x013eee9c  InputService::m_pMyInstanceE
```

`EventManager::push()` 不是物理按键等价物，已证明有卡死/重启风险。

### ViewSettingMenu factory 捕获

`ViewSettingMenuToInstance` 是可导出的 factory，不是 singleton getter：

```text
RVA       0x00205574
入口字节  b0 b5 4f f4 74 70 00 af
行为      operator new(0x3d0)
          -> ViewSettingMenu ctor RVA 0x00204c90
          -> 返回对象指针
```

V69 的 hook 只覆盖前 8 个完整指令字节，trampoline 重放
`push {r4,r5,r7,lr}; mov.w r0,#0x3d0; add r7,sp,#0` 后跳到 factory+8。
factory 返回非空对象时写入 `setting_view_cache`；后续模型提交前仍调用
`mtf2_setting_view_valid()` 重新检查主/次 vtable、CautionConfig 根节点和
controller。

## 10. 禁止路径

- `0x15010052` 单事件提交
- `0x15010102`
- 直接 `EventManager::push`
- 跳到函数中部
- 未验证 `view` 就调用 `apply_popup(view)`
- 把 QEMU 基址/函数地址硬编码进产品包

## 11. 仍未解决

- JPEG 12M 在 stock 与 V62 下的保存差异。
- `apply_popup`、popup confirm 和菜单原生 Center 的真实业务分支关系。
- 专用节点 `_getSubNode()` 活动树的完整提交链。
- 文件格式两个 AVCHD 的来源已确认；具体空白视觉行仍需实机 raw index 现场。
- 语言和创意风格根因已在第 12 节实机确认；记录设置仍需专项复现。
- V63 二进制在实机上的行为；当前没有 V63 实机测试证据。
- `PAS_MenuPopup` 与 `PAS_MenuListPopup` 是否必须使用不同的业务 setter。
- 恢复模型提交后，动态节点是否还需要 `_getSubNode()` 活动树。

## 12. V69 菜单状态回归补充（2026-11-28）

详细报告：

```text
artifacts/analysis/20261128-v69-menu-state-regressions/REPORT.md
```

### 模型成功后缺少原生收尾

`ViewSettingMenu` 事件 `0x42` 经 `0x0021389c` 进入 `0x00210d94`。其成功链为：

```text
0x0020b580(view,node,item)
-> 0x0020c2e8(view)
-> 0x0020b6e4
-> 0x0020a9d4
-> 0x00209128
-> 0x00210d20
-> 0x00209068
```

`0x0020c2e8` 通过 `0x00207f28`/`0x00207930`/`0x0020c288` 更新当前内容和控件
状态。V69 hook 只调用 `0x0020b580` 后立即 `confirm_*`，没有复刻这段事件级
收尾。`apply_popup` RVA `0x00212ca4` 在模型成功后也还有
`0x002093c8`、`0x00212b40`、`0x0020ae64`、`0x0020af00` 等后续。

`mtf2_sync_refresh()` 的 `0x005ab430 + 0x005ac110` 只用于页签、页码点、第二层
行和少数取消路径，不在普通弹层提交成功后调用。因此业务值可保存，而第二层
字符串/数值不刷新；半按快门重新进入原生路径时恢复正确。

### popup 索引是 zero-based

```text
PAS_MenuPopup::convHltPosToItem
0x005a5a95 -> return top + hlt

PAS_MenuListPopup 确认
0x005b038a -> ParamBase(top + hlt)
```

两条固件路径都没有 `+1`。`0x005aa36e` 返回的 `menu+0x1fc` 也应是
selected subitem SR number minus 1。V69 在 list popup 的 `top>0` 分支使用
`top-1+r`，并把 one-based `indexed_child` raw index 写入 `menu+0x1fc`，导致
长列表少一项以及 native 字段 one-based/zero-based 混用。

上游 `ivica00/bionz-x-research` 远端
`cbc36578103b8f5ae401f96271f9887ab4500dab` 的实机验证
`menu_touch_full.c` 仍使用：

```c
unsigned opt = top + r + 1u;
*(volatile uint32_t *)(menu + 0x1fcu) = top + r;
apply_popup(view);
```

因此 V69 的 `top ? top - 1 + r : r` 与 `menu+0x1fc=opt` 是后引入的回归，而不是
对上游路径的等价实现。

### 动态 `_getSubNode()` 不是 vtable+0xf0

以下 vtable 的 `+0xf0` 都解析到基类
`CmnViewSettingNode::getSubNode` RVA `0x007c72cc`；它只返回 `this+4/+8`。

真正的上下文选择器是类内 `_getSubNode()`：

| 类 | RVA | 表长度 |
| --- | ---: | --- |
| `SetupLanguage` | `0x00824da0` | 33 / 34 |
| `CreativeStyle` | `0x007db958` | 6 / 7 / 13 / 19 / 91 / 98 |
| `MovieFileFormat` | `0x007e0088` | 14 / 22 / 33 / 27 / 33 / 38 / 38 |
| `HFRSettingRecordSetting` | `0x007dc924` | 3 / 5 / 5 / 8 |
| `SuperSlowSettingRecordSetting` | `0x007de344` | 3 / 5 / 8 |
| `WhiteBalance` | `0x007df720` | 9 到 19，共 20 个表 |
| `ExposureCompensation` | `0x007f5908` | 13 / 19 / 42 / 52 等 |
| `MovieRecordingSetting` | `0x007f5b88` | 17 个表，8 到 33 项 |

这些选择器读取 BackupManager ID `0x01070316`，并在对应节点构造时写回
`node+4/+8`。因此“调用 vtable+0xf0 就能刷新动态树”的说法不成立；上下文变化
必须走原生节点/页面重建，或经过实机验证后调用对应私有选择器。

2026-11-28 逐槽重定位复核进一步确认：

- `StillImageSizeType21` 为 9 项，是当前 A6400 的三比例矩阵；
- `MovieFileFormatType06` 与 `Type07` 的 38 个节点指针完全相同；
- `MovieRecordingSetting` 的 17 张表节点数依次落在 8 到 33；
- `MovieRecordingSetting::_getSubNode()` 的 `0x4a` 是
  `context_byte - 1` 的分支上界，不是 73 项节点表。

完整表内容和可复现脚本见
`artifacts/analysis/20261128-v69-menu-state-regressions/CONTEXT-TABLES.md`。

### 选项过滤必须使用真实 selectable API

V69 第二层行使用 `0x007c6f04 isItemSelectableByIndex`，但弹层仍以
`SRNum + state` 自建 `option_order`，并把 `state=0` 占位项纳入。已验证的
后果包括 JPEG 九槽矩阵错误和曝光补偿 3EV/5EV 两组状态项混排。

### V69 实机 monitor 结论

2026-11-28 的 V69 实机只读采集确认：

- `ExposureCompensation` 为 52 项，实际捕获 `ptop=4`；
- `WhiteBalance` 为 17 项，raw4/raw5 model stage 均为 7；
- `CreativeStyle` 节点 count 为 91，超过 hook 的 64 项上限，节点被拒绝，
  `total` 兜底为 128，model stage 为 0；
- `SetupLanguage` 为 33 项，滚动期间 `ptop` 停在 0/1，当前 generic popup
  使用 `PAS_MenuPopup::moveHlt` RVA `0x005a6e78` 只移动 hlt，不能推进 top；
- `StillImageSize` 为 9 项，raw2 提交成功而 raw3 返回 model failure；
- `StlImageAspectRatio` 为 3 项，提交成功。

证据与 vtable 映射见
`artifacts/analysis/20261128-v69-menu-state-regressions/LIVE-RESULTS.md`。

