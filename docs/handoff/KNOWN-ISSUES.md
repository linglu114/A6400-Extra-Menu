# 当前问题与测试矩阵

适用版本：V62 / V66 / V67 / V68 / V69 / V70 / V71 r5  
更新时间：2026-11-29

## 1. 结果分类

不要把失败笼统写成“不能用”：

| 分类 | 含义 |
| --- | --- |
| NO_HIT | 没有命中控件 |
| HIT_NO_OPEN | 命中但未打开 |
| OPEN_NO_MOVE | 打开但高亮不移动 |
| MOVE_NO_COMMIT | 高亮移动但业务值不变 |
| COMMIT_NO_REFRESH | 值可能变化但界面未刷新 |
| REFRESH_NO_PERSIST | 当前保持，退出或冷启动丢失 |
| DUPLICATE_ITEM | 重复选项 |
| BLANK_ITEM | 空选项/占位误命中 |
| CRASH_REBOOT | 卡死或重启 |
| REFRESH_LATENCY_VARIABLE | 刷新最终正确，但视觉完成时间波动 |

## 1A. V71 r5 实机结果

用户实机确认：

- 关闭第一层、按 `MENU` 直接进入第二层后能够刷新。
- 横滑切换页面后能够刷新。
- 触摸功能基本可用，未再把空项/错位/刷新丢失作为当前主要现象。

剩余现象归类为 `REFRESH_LATENCY_VARIABLE`：刷新有时很快，有时较慢；
用户确认没有稳定的页面/操作规律，且慢刷新发生时并未退出或重进菜单。

当前不能把波动只归于 V71 的代码，因为至少有三类候选因素尚未测量：

1. Sony 原生 `binding + refresh` 本身耗时和数据相关差异；
2. 首次建立第二层页面时与原生页面构造/首帧绘制重叠；
3. 照片处理、相册索引、UI animate 等其它任务占用同一 UI 线程。

静态反汇编已确认 `refresh` 内部还会调用一次 `binding`，而 V71 的
`mtf2_sync_refresh()` 当前仍按上游写法先调用 `binding` 再调用 `refresh`。
这可能构成重复绑定，但尚未用事件级耗时证明它是实机波动的主要原因，不能直接
删除。

## 2. V62 设置行为

实机 V62 生产候选 `c688494f1134e33f` 冷启动后确认：

- 第三层触摸可移动高亮并显示选中，但退出菜单再打开不保持；
- 回到拍摄界面显示原设置；
- 不是单个 JPEG 特例，属于跨设置项的提交链缺陷
  `REFRESH_NO_PERSIST`。

| 项目 | 当前观察 | 结论 |
| --- | --- | --- |
| 场景选择 | 正常 | 保持 |
| 拍摄模式 | 正常 | 保持 |
| 曝光补偿 | 正常 | 保持 |
| 闪光模式 | 正常 | 保持 |
| 闪光补偿 | 正常 | 保持 |
| 照片效果 | 正常 | 保持 |
| 图片配置文件 | 正常 | 保持 |
| AF1 主选项 | 多数可用 | 继续观察边缘项 |
| 第三层触摸选中 | 可高亮，退出/重开不保持 | `REFRESH_NO_PERSIST`，当前首要问题 |
| JPEG 影像尺寸 12M | 按键/触摸保存不可靠 | 同时存在映射与提交问题 |
| 创意风格 | 可打开、可选中、不保持 | MOVE_NO_COMMIT |
| 文件格式 AVCHD | 可选中并保持，但重复/空项 | DUPLICATE_ITEM/BLANK_ITEM |
| 记录设置 | 可选中并保持，但可能出现空项 | BLANK_ITEM |
| 语言 | 可选中但不保持 | MOVE_NO_COMMIT |

## 3. JPEG 12M 专项

### 已知节点

```text
raw 1 SR 1 state 1  24M
raw 2 SR 2 state 0  placeholder
raw 3 SR 3 state 0  placeholder
raw 4 SR 4 state 2  12M
raw 5 SR 5 state 0  placeholder
raw 6 SR 6 state 0  placeholder
raw 7 SR 7 state 3  6M
raw 8 SR 8 state 0  placeholder
raw 9 SR 9 state 0  placeholder
```

V62 运行时已确认触摸视觉第 2 行记录 `popup_item=2`，证明
`option_order` 仍包含 `state=0` 的 SR2 占位项。该映射错误独立于普遍提交
失败，不能用一个修复覆盖另一个。

### 九槽是尺寸/比例矩阵

`CautionConfig.so`（SHA256
`bfd1bd7bad0ab3478b894da5dbb51c15464b1bedc4201240ccb61cd743150ef7`）
的 `cmnViewSettingNodesStillImageSizeType21` 位于 RVA `0x00b63cbc`，
共 9 个指针，重定位顺序为：

```text
raw 1 SR1 L 24M       raw 2 SR2 L 20M       raw 3 SR3 L 16M
raw 4 SR4 M 12M       raw 5 SR5 M 10M       raw 6 SR6 M 8.0M
raw 7 SR7 S 6.0M      raw 8 SR8 S 5.1M      raw 9 SR9 S 4.0M
```

当前 `state` 模式与比例映射：

```text
3:2  live raw 1/4/7 = 24M / 12M / 6.0M
16:9 live raw 2/5/8 = 20M / 10M / 5.1M
1:1  live raw 3/6/9 = 16M / 8.0M / 4.0M
```

因此 `option_order` 必须从当前活动三项建立，不能把 SR1..9 全量排序后
当作视觉顺序。该矩阵修复仍不能替代业务模型的提交修复。

## 3A. 普通弹层提交

固件业务写入入口：

```text
CmnSettingNodeUtil::setValueToModel()
viewUnified2.so RVA 0x002ff0cc
-> 节点属性14 ProcId
-> 项属性16/15 ProcValId
-> CmnViewProcessDataMgr vtable +0x3c
```

V62 当前链：

```text
setItemSelectedByIndex
setHltPos
confirm_popup
```

已证实：

- `setItemSelectedByIndex` 只改变节点选择状态；
- `confirm_*` 只构造参数并投递 popup 事件；
- V62 没有调用 `CmnSettingNodeUtil::setValueToModel()` 对应的模型写入；
- 因此业务模型保持在旧值，退出/重开菜单必然恢复原设置。

目前没有 V63 实机测试证据。V63 只能作为二进制对照，不能作为“已实机失败”
记录。

### V66 实机失败

V66 使用：

```text
CmnSettingNodeUtil::setValueToModel(view + 0x15c)
```

该对象假设在 A6400 上错误。`view+0x15c` 是 `PAS_MenuListTab` 当前逻辑
索引，`view+0x16c` 才是模型控制对象。V66 机器码读取
`*(view+0x15c)` 作为虚表并检查其属于 `viewUnified2.so`，实际得到
`0/-1/1/...`，检查失败后在模型写入和 native confirm 之前返回。

实机复现：

```text
DRO/Auto HDR: 自动 -> 关
结果：不生效
```

详细报告：

```text
artifacts/analysis/20261128-v66-dro-object-mismatch/REPORT.md
```

### V67 实机失败

V67 改为：

```text
selected_item = indexed_child(pnode, raw_opt)
0x0020b580(view, pnode, selected_item)
confirm_*()
```

DRO 的静态模型值：

```text
ProcId 41
Off = 0
D-Range Optimizer = 1
Auto HDR = 7
```

用户实机复现 DRO 第二层直接跳回且不保持。只读监视确认选择解析正确，但
`pview=0`，固件模型 helper 未执行。

### V68 实机失败与 V69 修复假设

V68 冷启动确认加载 `4f76eba3337b2548`。用户实测 `关 -> 自动` 仍不保持；
监视器捕获真实选择：

```text
pitem=2 pview=00000000 mstage=1
mnode=20af82a8 mitem=20af8328
```

参数、node、item 正确，但 `ViewSettingMenu` 未找到。V69 在 factory
`0x00205574` 返回后缓存真实 View 对象，提交前重新运行原有 guard。
`f1b9e83358b97ea4` 已刷入，用户实机确认 DRO `关 -> 自动` 生效。
这验证了 factory capture 和 DRO 模型提交路径，不代表 JPEG、AVCHD、语言或
所有第三层设置均已修复。

### 必测条件

- 文件格式：`RAW`
- 文件格式：`JPEG`
- 文件格式：`RAW&JPEG`

每种条件记录：

- 打开尺寸弹层
- 当前 selected index
- 物理键从 24M 到 12M
- 12M child 的 state
- popup `top/hlt`
- Center 前值
- Center 后值
- 关闭菜单后值
- 冷启动后值

### V69 菜单状态回归分类

详细报告：

```text
artifacts/analysis/20261128-v69-menu-state-regressions/REPORT.md
```

用户实机现象与新分类：

| 现象 | 分类 | 当前结论 |
| --- | --- | --- |
| 第二层常显示旧值，半按快门后正确 | `COMMIT_NO_REFRESH` | V69 写入模型后没有执行原生事件成功后的完整 UI 收尾；hook 自己的 refresh 不在普通确认成功路径 |
| 点 A 实际变成 B | `ROW_ITEM_MISMATCH` | `top/hlt` 是 zero-based；`top>0` 时 V69 少加一项，并把 raw child 与 `menu+0x1fc` logical item 混用 |
| 曝光/闪光补偿错位 | `STATE_ITEMS_NOT_FILTERED` | 曝光表同时含 3EV/5EV 组；弹层未使用真实 `isItemSelectableByIndex` |
| 语言不保持或选错 | `ROW_ITEM_MISMATCH + COMMIT_NO_REFRESH` | 默认语言表 34 项，简体中文为第 26 项；弹层通常 `top>0` |
| 创意风格不切换 | `UNRESOLVED_POPUP_OR_TREE_PATH` | 动态表和控件类别仍需失败瞬间的 `popup_vtbl/top/hlt/pnode` |
| JPEG 比例/尺寸错位 | `STATE_ITEMS_NOT_FILTERED` | 九槽 3×3 矩阵；当前三比例各自只有 1/4/7、2/5/8 或 3/6/9 为活动项 |
| AVCHD 重复/空项 | `CONTEXT_TREE_FLATTENED` | 两个 AVCHD 是 60i/60p 与 50i/50p；后续码率/帧率/Proxy 不是同层值 |
| 记录设置空项 | `CONTEXT_TREE_FLATTENED` | `MovieRecordingSetting` 有 17 个上下文表，长度 8 到 33 |
| 出现两个“对焦区域” | `STALE_DUPLICATE_ROW` | AF1 数据有两个 Focus Area 节点，其中一个 `state=0`；半按快门消失支持陈旧绑定 |

当前证据边界：

- 上述分类来自 V69 源码、`viewUnified2.so`/`CautionConfig.so` 反汇编、旧实机
  AF1 读数及用户实机观察。
- 现有归档 monitor 日志没有留下本轮语言/曝光/闪光/白平衡/创意风格失败瞬间，
  无法给出每一项的真实 `top/hlt/popup_vtbl`。
- 2026-11-28 已获用户授权完成一次服务模式只读 monitor 采集；monitor 已停止，
  相机已恢复 Windows 大容量存储。
- 上游远端 `cbc36578103b8f5ae401f96271f9887ab4500dab` 的实机验证实现明确使用
  `opt=top+r+1`、`menu+0x1fc=top+r`、随后 `apply_popup(view)`；V69 当前代码
  已偏离该序列。

2026-11-28 实机只读采集已把主要未知项收敛：

```text
CreativeStyle
  pnode count = 91
  > MTF2_MAX_NODE_ITEMS 64
  -> node invalid / total fallback 128 / mstage=0

SetupLanguage
  total = 33
  scroll action7 期间 ptop 长期为 0 或 1
  -> moveHlt 只移动高亮，不到达 Simplified Chinese raw26
  -> 点击 raw2..6，mstage=7，实际切到其他语言

ExposureCompensation
  total = 52，初始 ptop=4

StillImageSize
  total = 9
  raw2 mstage=7，raw3 mstage=6

WhiteBalance
  total = 17，raw4/raw5 mstage=7
```

### Stock 对照优先级

1. stock QEMU + 物理键
2. V62 QEMU + 物理键
3. stock QEMU + 鼠标/触摸
4. V62 QEMU + 触摸

没有 stock 对照前，不把按键失败直接归因于 hook。

## 4. 创意风格 / 记录设置

这些项目可能涉及动态节点子类。必须记录：

- 外层 `pnode` 的 vptr
- `_getSubNode()` 返回对象
- 活动树的 child count
- 活动树每个 child 的 raw index、SRNum、state
- 当前 popup 是否仍引用外层节点
- 提交事件实际属于外层还是内层

2026-11-28 对 `CautionConfig.so` 逐槽重定位后，记录设置静态边界修正为：

```text
MovieRecordingSetting 导出 17 个 Type 表
节点数范围 8..33
Type07 最大为 33
```

`_getSubNode()` 的 `0x4a` 是 75 个上下文字节的 switch 范围，不是 73 项节点表。
因此 V69 的 64 项上限不是记录设置空行的已知根因；当前首要风险仍是把动态
上下文表扁平化为同层选项。具体当前 Type 和空行 raw index 尚无实机采集。

## 5. 文件格式重复/空项

已确认不是单纯“重复项”：

`CmnViewSettingNodeMovieFileFormat::_getSubNode()`（RVA `0x007e0088`）
读取 BackupManager ID `0x01070316`，在 7 个上下文表间切换，长度分别为
`14/22/33/27/33/38/38`。当前运行态 38 项对应 Type06 或 Type07；
两者开头都是：

```text
MovieFileFormatXAVCS_4K
MovieFileFormatXAVCS_HD
MovieFileFormatAVCHD_60i_60p
MovieFileFormatAVCHD_50i_50p
```

这与 QEMU 屏幕的前四项完全一致。两个 “AVCHD” 是 60i/60p 与 50i/50p
两个上下文节点。后续还有 AVCHD FH/FX/FZ、XAVC 码率、帧率和 Proxy 节点。

逐指针比较确认 `Type06` 与 `Type07` 的 38 个节点完全相同。完整顺序见
`artifacts/analysis/20261128-v69-menu-state-regressions/CONTEXT-TABLES.md`。

V62 把 pnode 的 38 项上下文树当成第三层平面弹层，并继续遍历 6 个视觉槽，
因而既会露出两个 AVCHD 变体，也会把非当前层节点显示成空项。

先确定问题发生在：

- 节点树本身已有重复
- 视觉行到 raw child 映射错误
- `SRNum` 序列去重错误
- popup `top/hlt` 错误
- hook 调用选择后 Sony 重建 UI
- stock 本身在特定格式组合下就有占位项

不能仅凭截图删除一个重复项。

## 6. 触控层级测试

每个版本至少测：

- 第一层六个总类
- 第二层普通设置行
- 第三层普通 popup
- list popup
- 长列表滚动
- 外部返回
- AF1 左右页
- 派生设置节点
- 退出一层后再次进入

## 7. 冷启动与持久化

设置保持必须在退出子菜单后立即验证；持久化必须在完整冷启动后验证。

“再次打开同一弹层仍显示”不能完全证明模型值改变，可能只是节点 selected state
未刷新。

## 8. 当前不应继续的修复

- 把 `apply_popup(view)` 当成所有弹层的通用提交 API
- 继续使用合成事件代替物理 Center
- 继续用 `state != 0` 包打所有控件
- 直接在 JPEG 12M 上添加特殊 case 而不先做 stock 对照
- 用空选项数量反推 raw index

