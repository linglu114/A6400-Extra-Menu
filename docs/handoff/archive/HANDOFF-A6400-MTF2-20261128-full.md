# A6400 FW 2.00 江苏版 MTF2 原生触控交接

更新时间：2026-11-25（Asia/Shanghai）

## 1. 当前结论

当前目标机型是 Sony ILCE-6400、固件 `v2.00`、江苏生产版。项目分支为
`fix/mtf2-a6400-v2-jiangsu`，基于 `main` 的 `4d1c7b9`。当前修改和实验产物
尚未提交，工作树中有许多用户文件、日志、研究材料和构建目录，禁止清理、
reset、checkout 或覆盖。

原生触控的模块/函数定位已经成功，但触摸路径仍会在第三方 UI 加载时立即触发
ARM alignment fault。最新实测中，触碰后不到两秒即 fault，随后 `im.elf`
退出，服务串口返回 `usb_err`，相机重新枚举为大容量存储设备。

最新有效抓取：

[`artifacts/legacy/logs/a6400-touch-capture-20261125.txt`](artifacts/legacy/logs/a6400-touch-capture-20261125.txt)

当前已不再显示“不支持原生触控”的早期门禁错误；现在的问题是原生触控代码
真正开始调用 Sony 控件 hit-test 后，拿到的是 UI 字符串地址而不是有效对象，
最终在 `libObj.so` 的 Vector2 比较路径中崩溃。

## 2. 机型与连接状态

- 相机：Sony ILCE-6400
- 固件：`v2.00`
- 生产地：江苏
- Mass Storage PID：`054c:0ca8`
- Service mode PID：`054c:0336`
- `im.elf` PID：`152`
- UI 线程名：`Appframework`
- 最新抓取结束并重启后，相机已回到 `054c:0ca8`

连接检查应同时看 Windows 和部署用 WSL：

```powershell
usbipd list
wsl.exe -d A6400Deployer -- /bin/sh -c "lsusb | grep -i -E '054c|sony'"
```

`usbipd list` 有时看不到已经进入 WSL 的设备，应以后一条 `lsusb` 为准。

## 3. 最新抓取证据

2026-11-25 的抓取使用新增的
[`tools/a6400_touch_capture.py`](tools/a6400_touch_capture.py)。它保持服务模式
连接，由电脑端循环读取相机状态，并立即把每次结果追加到本地文件。相机重启时
已经落盘的数据不会丢失。

抓取开始时的正常现场：

```text
05a53000-06d49000 r-xp ... /usr/lib/libObj.so
15585000-15e31000 r-xp ... /usr/lib/viewUnified2.so
160fe000-16b9d000 r-xp ... /usr/lib/CautionConfig.so
Name:   im.elf
State:  S (sleeping)
Threads: 182
APP_TID=386
APP_WCHAN=poll_schedule_timeout
```

此时第三方 UI 尚未加载，maps 中没有 `a6400-film-ui`。用户触碰屏幕后，在
第一次 UI 内存采样命令执行期间发生以下 fault：

```text
[  390.520610] Alignment trap: not handling instruction ed907a00 at [<06040fe6>]
[  390.521434] Unhandled fault: alignment exception (0x001) at 0x0df7f3d3
r0: 0x0df7f3d3
r4: 0x0df7f3d3
r5: 0x0df7f3b7
r3: 0x060404d5
lr: 0x0604140f
pc: 0x06040fea
```

随后：

```text
WARNING: file not found: im.elf
=== SAMPLE_001 rc=None ===
[usb_err=]
```

这说明 fault 不是“软件轮询后发现卡死”，而是触摸加载 UI 时在
`Appframework` 路径内立即触发异常。

## 4. 地址还原

> 2026-11-25 后续用官方 v2.00 固件中的真实 `libObj.so` 复核后，确认
> `0x5edfe6` 是“比较两个 Vector2”的叶子函数，不是 `Widget::isHit` 本身。
> 实际调用链见第 19 节；本节下面的现场证据仍然有效，但对函数语义的早期推断
> 应以第 19 节为准。

`libObj.so` RX 基址为 `0x05a53000`：

```text
pc - libObj RX base = 0x06040fea - 0x05a53000 = 0x005edfea
lr - libObj RX base = 0x0604140f - 0x05a53000 = 0x005ee40f
```

崩溃点附近：

```asm
5edfe6: vldr s14, [r0]
5edfea: vldr s15, [r1]
```

`0x06040fe6` 附近的 `ed907a00` 对应未对齐的 VFP `vldr`。r0 低两位是
`0b11`，因此 fault 地址就是 `0x0df7f3d3` 本身。

从多次独立崩溃可反推出本次 UI 基址：

```text
UI base = r0 - 0x63d3 = 0x0df79000
r0 = UI + 0x63d3
r4 = UI + 0x63d3
r5 = UI + 0x63b7
```

查看 UI 二进制 `0x6330..0x6450`：

```text
0x63a1  FILM_SETTINGS_SNAPSHOT\0
0x63b7  上述字符串的 NUL
0x63b8  SHOW_BEFORE_MOVE\0
0x63c9  HIDE_BEFORE_ACTIVE\0
0x63d3  HIDE_BEFORE_ACTIVE 字符串内部
```

也就是说，传给 Sony `Widget::isHit`/Vector2 比较路径的 `r0/r4/r5` 是 UI 只读
字符串区域中的地址，不是合法的、4 字节对齐的 `Vector2` 对象。这是目前最强的
直接故障证据。

前两次崩溃也表现出同一固定偏移：

| 日志 | 大容量存储态的 fault 地址 | 推断 UI 基址 | r0 偏移 | r5 偏移 |
| --- | --- | --- | --- | --- |
| `artifacts/legacy/logs/a6400-ui-live-freeze.txt` | `0x0d88e3d3` | `0x0d888000` | `0x63d3` | `0x63b7` |
| `artifacts/legacy/logs/a6400-waitrelease-live.txt` | `0x10efe3d3` | `0x10ef8000` | `0x63d3` | `0x63b7` |
| 最新抓取 | `0x0df7f3d3` | `0x0df79000` | `0x63d3` | `0x63b7` |

不同 ASLR 基址下偏移完全一致，说明这不是随机堆损坏，而是固定代码路径把固定
字符串区域当作对象使用。

## 5. 已确认的技术事实

### 5.1 原始门禁失败原因

作者 4.3 集成版通过：

```c
dlsym(RTLD_DEFAULT, "ViewSettingMenuToInstance")
```

解析 `viewUnified2.so`。江苏版运行时该库不在自定义 UI 的默认符号作用域内，
所以最初出现：

```text
native_touch_en  = 1
native_touch_ok  = 0
native_touch_hits= 0
```

这不是江苏版 RVA 全部不匹配，也不是普通 `dlsym` 完全不可用。

### 5.2 已修好的模块基址解析

当前源码 [`camera/mtf2_native_touch.h`](camera/mtf2_native_touch.h) 已经：

- 用 `dlsym` 解析 `WidgetLayouter::getWidget` 和 `Widget::isHit`
- 用这两个符号的 `dladdr` 得到 `libObj.so`
- 用 `/proc/self/maps` 解析 `viewUnified2.so` 和 `CautionConfig.so`
- 不依赖 `RTLD_DEFAULT` 查找 `ViewSettingMenuToInstance`
- 对 10 组机器码进行精确匹配
- 增加江苏版 `op_new` 指纹和 `inh_mode RVA`

已验证的模块 RX 基址：

```text
libObj RX base       = 0x05a53000
viewUnified2 RX base = 0x15585000
CautionConfig base   = 0x160fe000
```

关键函数地址：

```text
libObj + 0x5ca857       = WidgetLayouter::getWidget
libObj + 0x5ed0f9       = Widget::isHit
viewUnified2 + 0x205575 = ViewSettingMenuToInstance
```

10 组机器码均匹配，包含江苏版：

```text
libObj.ev_ctor       = 0x000fce20
libObj.op_new_cn     = 0x000fd974
libObj.evmgr_push    = 0x00100d5c
libObj.inh_mode_cn   = 0x0060688c
viewUnified2.apply_pop    = 0x00212ca4
viewUnified2.main_st      = 0x005aa534
viewUnified2.binding      = 0x005ab430
viewUnified2.refresh      = 0x005ac110
viewUnified2.pop_open     = 0x005afb60
viewUnified2.set_pop_row  = 0x005b0f10
```

### 5.3 项目如何实现原生触控

原项目不是向相机注入伪造触摸事件。它把 UI 模块加载进 `im.elf`，在自然
`Appframework` UI 线程的 `animate()` 回调中读取 Sony 当前的触摸状态：

- `touch == 5`：按下/拖动，记录起点和最后坐标
- `touch == 6`：抬手，执行 MTF2 dispatch
- 通过 `WidgetLayouter::getWidget` 找 Sony MENU 实例
- 检查 vtable、菜单状态、popup 和 setting tree
- 对 tab/page/row/popup 门牌调用 `Widget::isHit`
- 根据命中结果调用 `setSelectedIndex`、`enterSelected`、`refresh` 等 Sony API

第三方 Film UI 自己可见时，MTF2 必须暂停，避免与自有触控菜单抢事件。关闭
第三方 UI 后还要等待手指抬起，再恢复 MTF2。

原作者参考实现位于：

[`_research/bionz-x-research/mods/menu_touch_full/menu_touch_full.c`](_research/bionz-x-research/mods/menu_touch_full/menu_touch_full.c)

该实现使用固定/相对的模块 RVA，并通过 SMOD/hook 运行。当前项目则把它嵌进
现有 UI 的 `animate()`，不共享上游 hook 和 RX padding。

## 6. 最新版本的有效发现：补丁跳转可疑

`artifacts/legacy/builds/build-v4.3-mtf2-cn-waitrelease-v1` 相对上一个 dlsym 修复包新增了两处二进制
修改：

```text
0x1372: 00 00 00 00 00 00 00 00
     -> c3 f8 ec 00 01 f0 81 b9

0x1448: 5b e7 00 bf
     -> 01 f0 b9 b9
```

第二处尤其危险。原 `0x1448` 的 `e75b` 是正常 probe 成功后的返回分支：

```text
原逻辑：b 0x1302    ; 正常 epilogue，返回 native_touch_ok=1
现逻辑：b.w 0x27be  ; 进入现有 UI 函数的中间位置
```

从 disassembly 看，`0x27be` 不是带独立栈帧的 trampoline，而是较大 UI 函数
中部的指令序列。不能证明它接收 probe 当前的 sp/r4/r5/r7 寄存器状态。

`0x1372` 的 `str.w r0, [r3, #0xec]` 同样依赖进入该点时的 r3 解释。实际测试
中 wait-release 没有阻止 fault，说明这条路径即使曾经执行，也没有覆盖真正
的首次命中。

另外，新的 view-base gate 在 `0x1360` 有一个 `b.w 0x26de`。`0x26de` 也落在
另一个现有函数的中间，并读取 `[sp, #0x24]`。这可能是有意复用代码片段，但
当前没有任何单元测试、Unicorn 测试或反汇编证明它满足调用约定。

### 结论

- 不要在下一版复用 `UI_PROBE_SUCCESS_JUMP_NEW`
- 不要把 `artifacts/legacy/builds/build-v4.3-mtf2-cn-waitrelease-v1` 当作后续基础
- 在没有控制流证明前，不要继续叠加同类二进制跳转
- dlsymfix-v3 没有 wait-release 的 0x1448 新跳转，但仍然崩溃，所以 0x1448
  不是唯一根因；它是 waitrelease 版本新增的高风险缺陷

## 7. 构建与部署版本历史

| 目录 | package id | UI SHA-256 | 实测状态 |
| --- | --- | --- | --- |
| 作者 4.2 预览包 | `da54c01e9c210ca2` | 原始包 | 早期基线，提示不支持触控 |
| `artifacts/legacy/builds/build-v4.3-mtf2-cn-minimal/local-boot-package-sc` | `dc3508f998771778` | `e01cbfc6409597b05f00f05754bf384a7da582acea4e59895fa505f57ae771dc` | UI 可加载，原生触控仍显示不支持 |
| `artifacts/legacy/builds/build-v4.3-mtf2-cn-dlsymfix-v3` | `045a9c85468d9d25` | `50dd69741a9e99f9573656232bf46d55430ec1b087c07ddb45c5e7d98be77b07` | 开机正常；触摸加载后同一 alignment fault |
| `artifacts/legacy/builds/build-v4.3-mtf2-cn-waitrelease-v1` | `e3a77d5e10924db8` | `5bc8196f96147843f6ac688ad674f5057bf7ff43ee02615935d4c12263e0d7d3` | 最新实测；触摸不到两秒 immediate fault |

`waitrelease-v1` 其他固定值：

```text
UI FNV:   e0acfb7a
Tar SHA:  e54bf30897aa4e1575a9b9cad6107072ff5480508d2f14992678ae65bf1d034c
包大小:   215950 B
上限:     262144 B
剩余:     46194 B
```

各 manifest 中的 `deployment_status` 固定写着
`BUILT_ONLY_NOT_INSTALLED`，不能据此判断是否已经刷过。应以
`/tmp_bt/a6400-film-boot.log` 中的 `package=` 和部署器回读结果为准。

`artifacts/legacy/builds/build-v4.3-mtf2-cn/` 是早先重建 camera-side ELF 的失败实验，禁止作为回滚或
新版本基础。

## 8. 当前源码改动

已修改但未提交：

- `camera/mtf2_native_touch.h`
  - 修正 `viewUnified2.so` 基址来源
  - 新增江苏版 profile 和 `op_new` 指纹
- `camera/native_film_ui_trial3.c`
  - `Ciallo~` 文案
  - wait-release 初版
- `camera/film_native_view.c`
  - `Ciallo~` 文案
- `host-tests/patch_a6400_v2_jiangsu_mtf2.py`
  - 针对作者 4.3 UI 的最小二进制补丁生成器
- `tools/a6400_touch_capture.py`
  - 新增的稳定电脑端循环采样工具
- `tools/a6400_ui_freeze_probe.py`
  - 单次只读冻结快照工具
- `tools/a6400_ui_live_probe.py`
  - 早期持续抓取尝试；当前不可靠，输出中可能只有命令回显

`host-tests/patch_a6400_v2_jiangsu_mtf2.py` 当前包含 wait-release 和有问题的
success jump。新会话应先修脚本，不要直接用它生成下一版。

## 9. 推荐的下一步：先隔离 MTF2

不要继续改 wait-release 后直接刷。先做“UI 正常加载，但 MTF2 强制禁用”的
诊断包。

目标：

1. 保留第三方 UI 的控件创建、绘制和关闭逻辑。
2. 强制 `mtf2_probe_and_init()` 返回 0，或强制 `native_touch_ok=0`。
3. 不调用 `getWidget`、`isHit`、`setSelectedIndex`、`refresh`。
4. 刷入后只触摸加载第三方 UI，暂时不进入 Sony MENU。
5. 观察 UI 是否稳定超过 30 秒，并测试关闭/重新打开。

判断：

- UI 稳定：根因在 MTF2 probe、上下文或 dispatch。
- UI 仍 immediate fault：根因在 UI attach/widget 创建/二进制补丁控制流，
  与 MTF2 `isHit` 分发无关。

源码已有编译开关：

```sh
A6400_MTF2_ENABLE=0
```

它会在 `host-tests/build_ui_trial3.sh` 中定义 `A6400_DISABLE_MTF2`。但当前没有
可用 ARM GCC，不能直接把该开关用于现有二进制补丁包。若拿到可靠 ARM
toolchain，应优先从源码重新构建诊断 UI；如果继续二进制补丁，应只 patch
`mtf2_probe_and_init` 入口为立即返回 0，并在刷入前用反汇编验证 4 字节。

## 10. 若隔离结果指向 MTF2

按以下顺序检查，不要盲调延时：

1. 反汇编验证 `mtf2_probe_and_init` 成功路径
   - `ctx->lookup`
   - `ctx->is_hit`
   - `obj_base`
   - `vu2_base`
   - `cc_base`
   - `prof`
2. 在真实调用 `isHit` 前验证每个第一个参数：
   - 指向可读堆内存
   - 地址至少 4 字节对齐
   - 其对象/vtable 与预期 Sony 类型匹配
3. 第一次触碰只用于加载 UI，不允许 probe/disptach
4. 至少等 UI attach 完成且收到一次完整 release 后，下一次新的 press 才允许
   MTF2
5. wait-release 清零必须附带时间条件和新的 press 边界，不能在同一次 release
   中清完就放行

可疑现状：

```c
} else if(ui_v4.mtf2_wait_release && touch==6) {
    ui_v4.mtf2_wait_release=0;
}
```

随后同一个 tick 计算：

```c
int allow_mtf2=... && !ui_v4.mtf2_wait_release;
```

如果加载 UI 的触摸正好是 release，可能同一 tick 立即放行。但这只是次要风险，
最新二进制版本的跳转问题优先级更高。

## 11. 若隔离结果仍崩

重点转向以下通用 UI/firmware 交互：

- `a6400_ui_attach_v1`
- `WidgetLayouter::getWidget`
- `Widget::isHit`
- Widget 构造、`setLayer`、`setLocalPos`
- `setAnimate`
- ticker/layer 创建
- vtable clone
- native UI load hook 的调用线程和栈布局

最新故障发生在 UI 已完成加载并开始被触摸之后，r0/r5 指向 UI 字符串区，说明
至少有一个本应是对象指针的值被字符串地址污染。应检查：

- 二进制补丁的 Thumb 跳转
- 分支进入函数中部时 sp/r4-r11 状态
- r8 是否仍保存 `Widget::isHit` 的真实符号
- probe 成功后的返回路径
- `ui_v4`/MTF2 context 相对偏移是否与修补后源码一致

### 特别注意

原 probe 在第二、第三次 `dlsym` 之间使用 `mov r8, r0` 保存
`Widget::isHit`。当前二进制补丁把 `0x12f0..0x12fd` 整段 NOP 后，成功路径仍把
`r8` 写进 MTF2 context 的 `is_hit` 字段。必须用反汇编确认修补后的 r8 是否被
正确赋值。这是判断“isHit 指针是否错误”的直接检查点。

## 12. 构建命令

Windows 主机使用 PowerShell 7。项目依赖统一在 `D:\Data\SDK`，不要擅自补装。

当前二进制最小补丁脚本在 WSL Ubuntu-24.04 中运行：

```powershell
wsl.exe -d Ubuntu-24.04 -- bash -lc "cd /mnt/d/Data/Work/Project/A6400-Extra-Menu && python3 host-tests/patch_a6400_v2_jiangsu_mtf2.py '<source-package>' '<new-output-dir>'"
```

作者 4.3 SC 原始输入包：

```text
D:\Data\System\Desktop\A6400-A6100-v4.3-SLEM-WithTouch-3Sound-Win-WSL-Lite\local-boot-package-sc
```

当前脚本要求该包：

```text
package_id = 161584cf85751f77
ui_rva     = 0x18928
ui_bytes   = 1120
```

测试：

```powershell
wsl.exe -d Ubuntu-24.04 -- bash -lc "cd /mnt/d/Data/Work/Project/A6400-Extra-Menu && python3 test_v40_features.py && python3 test_native_film_view.py"
```

历史结果：

```text
test_v40_features.py:     5/5 passed
test_native_film_view.py: 3/3 passed
```

## 13. 刷入命令

只在明确决定刷机后执行。先确认相机已进入服务模式且 WSL 能看到
`054c:0336`：

```powershell
usbipd list
wsl.exe -d A6400Deployer -- /bin/sh -c "lsusb | grep -i -E '054c|sony'"
```

部署：

```powershell
wsl.exe -d A6400Deployer -- python3 /opt/a6400/pmca_deploy_v3_clite.py --pmca-dir /opt/pmca-re --safe-serial --yes <package-dir>
```

包目录必须包含：

```text
bootstrap-local.sh
manifest.json
persistent/a6400-film-boot-v15.tar
```

刷完必须冷启动，CPU/UI 验证不等于冷启动验证。

## 14. 只读抓取

最新可靠工具：

```powershell
wsl.exe -d A6400Deployer -- python3 /mnt/d/Data/Work/Project/A6400-Extra-Menu/tools/a6400_touch_capture.py --seconds 120 --interval 1 --out /mnt/d/Data/Work/Project/A6400-Extra-Menu/artifacts/logs/a6400-touch-capture-next.txt
```

看到：

```text
A6400_TOUCH_CAPTURE_ARMED pid=152
```

后才触摸。每次采样立即写入电脑本地。若相机 fault 并重新枚举，后续命令会显示
`usb_err`，但 fault 前的证据已经保存。

单次快照：

```powershell
wsl.exe -d A6400Deployer -- python3 /mnt/d/Data/Work/Project/A6400-Extra-Menu/tools/a6400_ui_freeze_probe.py --out /mnt/d/Data/Work/Project/A6400-Extra-Menu/artifacts/logs/a6400-freeze-next.txt
```

不要优先使用 `tools/a6400_ui_live_probe.py`；它上一次只抓到命令回显，没有真正
进入采样循环。

## 15. 恢复与熔断

当前相机已经多次自动重启。刷实验包前，优先准备恢复。

SD 标记目录：

[`artifacts/legacy/recovery-markers`](artifacts/legacy/recovery-markers)

包含：

```text
disable_hook
disable.txt
A6400/DISABLE
```

使用方式：

1. 关机。
2. 拔 USB，取 SD 卡接电脑。
3. 把空文件放到卡根目录：
   - `disable_hook`
   - `disable.txt`
   - `A6400/DISABLE`
4. 安全退出卡，插回相机，冷启动。

服务模式更可靠的持久熔断：

```sh
/bin/busybox touch /tmp/disable_hook
/bin/busybox sync
```

如果 SD 标记在早期启动阶段没有被 Linux 挂载，服务模式的
`/tmp/disable_hook` 是最后手段。

回滚：

```powershell
wsl.exe -d A6400Deployer -- python3 /opt/a6400/pmca_deploy_v3_clite.py --pmca-dir /opt/pmca-re --safe-serial --yes --rollback
```

相机卡死后的恢复顺序：

1. 拔 USB。
2. 强制关机。
3. 取电池 10 秒。
4. 保留 SD disable 标记。
5. 冷启动，等原厂 UI 稳定。
6. 确认 Mass Storage `054c:0ca8` 后再接电脑。
7. 不要直接继续服务模式刷写。
8. 恢复完成后删除 SD 标记，否则后续第三方 UI 不会加载。

## 16. 其他待办

### Ciallo 字符

当前源码/Binary patch 仍为 ASCII：

```text
Ciallo~
```

相机字库把 `~` 显示成 `-`。希望显示为全角：

```text
Ciallo～
```

即 `U+FF5E`。同步修改：

- `camera/native_film_ui_trial3.c`
- `camera/film_native_view.c`
- `host-tests/patch_a6400_v2_jiangsu_mtf2.py`
- 测试文件中的字符串预期

“内部 Charo 文件名/变量名”继续保留以兼容现有包。

### 空间

用户确认相机侧可用空间为 256 KiB。当前 waitrelease 包：

```text
215950 / 262144 B
```

还剩 `46194 B`。后续若空间超限，可移除不必要的声音资源，优先保留 UI、
guard、worker 和基础运行脚本。

## 17. 禁止事项

- 不要清空或 reset 工作树
- 不要删除任何 `a6400-*.txt` 现场日志
- 不要删除 `_research`
- 不要覆盖作者原始 4.2/4.3 包
- 不要使用 `artifacts/legacy/builds/build-v4.3-mtf2-cn/`
- 不要在未反汇编验证时继续追加二进制跳转
- 不要刷入 waitrelease-v1 的衍生版
- 不要把“UL 延时”当成根因而继续盲刷
- 不要在相机 fault 后不冷启动就直接重试

## 18. 新会话最短起手路径

1. 读本文件和最新抓取日志。
2. 确认相机当前是 `054c:0ca8`。
3. 用两个反汇编版本核对：
   - minimal UI
   - dlsymfix-v3 UI
   - waitrelease-v1 UI
4. 先修 `patch_a6400_v2_jiangsu_mtf2.py`：
   - 移除 `UI_PROBE_SUCCESS_JUMP_NEW`
   - 移除不可证明的 wait-release stub
   - 核实 r8 是否仍保存 `Widget::isHit`
5. 构建“MTF2 disabled”诊断包，先证明 UI attach 本身稳定。
6. 根据诊断结果进入 MTF2 路径或 UI attach 路径。
7. 每次只改一个变量，每次刷写前准备 SD disable 标记。

## 19. 2026-11-25 续查：官方固件、真实符号与 v5 安全包

### 19.1 开发环境目录修正

当前开发环境根目录按用户要求统一为：

```text
D:\DevEnv
```

`D:\Data\SDK` 是指向 `D:\DevEnv\SDKs` 的 Junction。固件分析工具已放到：

```text
D:\DevEnv\SDKs\FirmwareTools
```

包含：

```text
fwtool_ori
fwtool.py
extract-sony-packman.ps1
sony-fdat-decrypt.mjs
elf-carve-scan.mjs
ubi-reader-venv-ubuntu24   # 本次探测尝试使用，最终不需要 UBI
ubi-reader-venv.failed     # 首次 venv 创建失败留下的空/残目录，可后续清理
```

系统固件、解包结果和研究数据仍在：

```text
D:\Data\Firmware
```

GitHub 浏览器登录窗口已由用户完成，但 `gh auth status` 仍报默认 token
`HTTP 401 / Bad credentials`；本次固件分析不依赖 GitHub，后续若需私有仓库再执行
`gh auth login -h github.com`。

### 19.2 官方固件与 ext2 文件系统

已下载并验证 Sony 官方 ILCE-6400 v2.00 更新包：

```text
D:\Data\Firmware\Sony\ILCE-6400\v2.00\Update_ILCE6400V200.exe
bytes  = 314230712
sha256 = EA460CBEC5F8B62119630F0A653EECA4F4FFAD887670E60C0FD9C0345E6B30A6
```

PackMan 解包后得到：

```text
D:\Data\Firmware\Sony\ILCE-6400\v2.00\extracted\FirmwareData_ILCE6400V200.dat
bytes  = 304833928
sha256 = 78a6881eddd16609758951c80d533ac82042858eac919bd94453941ba6b766f2
```

新工具 [`D:/DevEnv/SDKs/FirmwareTools/sony-fdat-decrypt.mjs`](/D:/DevEnv/SDKs/FirmwareTools/sony-fdat-decrypt.mjs)
不依赖 Python Crypto，使用 Node 内置 AES 完成了 CXD90045/FDAT 解密，并校验：

```text
头部 magic/version/CRC 全部通过
model = 0x81030011 (ILCE-6400)
firmware.fdat bytes  = 303642112
sha256 = B70FA9F17AA3D58E908E729942669C9FEE33D384AD64839F997D1B36C515BE7B
firmware.tar  bytes  = 303498240
sha256 = E48F657D4341C07E8A6D1884616D7AE5E64F0AE8409A57B6C3B946748D767D65
updater.img   bytes  = 143360
sha256 = 09EE888C8A5242A292EEC30DFF3EFF3E017761A573DAB0A89F89D80F2A1C96F81
```

`firmware.tar` 内的 `0700_part_image/dev/nflasha15` 是一个
**ext2 文件系统**，不是连续可 carve 的裸库集合，也不是 UBI：

```text
nflasha15 bytes = 214664192
sha256 = 0E9B19144B021D8B1B1908554A7AC9CDC6F8B9599EEEB1D53118B8832A296E56
```

必须按 inode/块列表用 `debugfs` 还原文件。按连续偏移 carve 得到的 ELF 会在
ext2 碎片边界后变成错误数据，不能用于验证函数。

正确提取命令（WSL Ubuntu）：

```sh
img=/mnt/d/Data/Firmware/Sony/ILCE-6400/v2.00/unpacked-fwtool/firmware.tar_unpacked/0700_part_image/dev/nflasha15
out=/mnt/d/Data/Firmware/Sony/ILCE-6400/v2.00/unpacked-fwtool/extracted-fs/lib
debugfs -R "dump /lib/libObj.so $out/libObj.so" "$img"
debugfs -R "dump /lib/viewUnified2.so $out/viewUnified2.so" "$img"
debugfs -R "dump /lib/CautionConfig.so $out/CautionConfig.so" "$img"
```

已经正确还原并验证 10 个已知 prologue 指纹全部匹配：

```text
D:\Data\Firmware\Sony\ILCE-6400\v2.00\unpacked-fwtool\extracted-fs\lib\libObj.so
bytes  = 20860436
sha256 = 60FFD2B0F31F4BC139A7C13A4F62C25CDEB6A531AD5EF35DF48471E6E36E88B1

D:\Data\Firmware\Sony\ILCE-6400\v2.00\unpacked-fwtool\extracted-fs\lib\viewUnified2.so
bytes  = 11530552
sha256 = 1E2867B6BFF2D4FD4D3B93BACF8C7DA0B9A86F266B4BA1763230E33BADB6E7F2

D:\Data\Firmware\Sony\ILCE-6400\v2.00\unpacked-fwtool\extracted-fs\lib\CautionConfig.so
bytes  = 12070800
sha256 = BFD1BD7BAD0AB3478B894DA5DBB51C15464B1BEDC4201240CCB61CD743150EF7
```

### 19.3 立即 fault 的真实调用链

真实 `libObj.so` 符号：

```text
0x005ed0f8 size 0xda  Widget::isHit(Vector2 const&)
0x005ca856 size 0x28  WidgetLayouter::getWidget(...)
```

`0x5edfe6` 是 Vector2 相等比较的叶子函数：

```asm
5edfe6: ed90 7a00   vldr s14, [r0]
5edfea: edd1 7a00   vldr s15, [r1]
```

根据 fault 寄存器、LR 和栈内容，调用链为：

```text
UI + 0x0f34  hide_menu_widgets() 调 place/Widget::setLocalPos
libObj + 0x601c40  Element::setLocalPos
libObj + 0x5ee3fc  Vector2 比较包装
libObj + 0x5edfe6  Vector2 比较叶子函数
```

`r0` 是 `Element::setLocalPos` 中的 `this + 0x1c`，现场值为：

```text
r0 = 0x0df7f3d3 = UI base + 0x63d3
UI base = 0x0df79000
0x63b8 = "SHOW_BEFORE_MOVE"
0x63c9 = "HIDE_BEFORE_ACTIVE"
```

即传给 `setLocalPos` 的 widget 指针已经是 UI 的只读字符串地址，而不是
`GEN_Label` 堆对象。因此首个 alignment fault 的直接结论是：

> 不是传给 `Widget::isHit` 的 Vector2 未对齐，而是
> `hide_menu_widgets()` 遍历的 label/widget 指针被污染成 UI rodata 字符串指针。

加载完成后的 4096-byte UI RW dump 证明正常状态下布局为：

```text
0x184d4  a6400_ui_trial_trace
0x18924  trace 结束
0x18928  ui base
0x189b8  ui.labels[0]
```

正常时 `ui.labels[0..7]` 都是合法堆指针；因此污染发生在 UI 加载之后的运行期，
不是 BSS 初始布局错误。

### 19.4 对 MTF2 补丁的结论

以下两个缺陷仍然确定存在，v5 已修正：

1. `0x12f2` 的 `mov r8,r0` 必须保留，否则 `ctx->is_hit` 会被调用者残留
   `r8` 污染。
2. v4 的 `0x1358: 01 f0 80 b9` 实际反汇编为 `b.w 0x265c`，跳进其他函数
   中部。v4 不可使用。

v5 正确 gate：

```text
1340  bl 0x11dc
1348  beq 0x1300
134e  bl 0x11dc
1356  beq 0x1300
135a  b 0x137a
1448  b 0x1302
```

v5 构建产物：

```text
D:\Data\Work\Project\A6400-Extra-Menu\artifacts\legacy\builds\build-v4.3-mtf2-cn-dlsymfix-v5
package_id   = 86132403f449bba7
package_bytes = 216239
limit_bytes   = 262144
UI SHA256     = 75c27d4128693ac9c1ea2cc6c740e15cb8ef99c4b181596f782265ea802e292f
UI FNV        = e0a43daf
UI changed    = 118 bytes
deployment_status = BUILT_ONLY_NOT_INSTALLED
```

关键静态断言：

```text
0x12f2 = 80 46              mov r8,r0
0x133c..0x137a gate 精确匹配新常量
0x1448 = 5b e7 00 bf        b 0x1302
gate 中不存在 01 f0 80 b9
```

### 19.5 仍未证实的部分

目前还不能静态证明是哪一个运行期路径把 `ui.labels[*]` 写成 UI rodata 地址。
已知 MTF2 probe/gate 的非法跳转和寄存器污染都会破坏上下文，v5 是先消除这些
确定性缺陷的候选包，但不能把它描述为已证实修复。

下一步必须刷入 v5 实测；**刷机前仍需用户明确同意**，并先确认
`artifacts/legacy/recovery-markers` 已在 SD 卡上。若 v5 仍出现同一 `UI+0x63d3` fault，则下一包
应增加 UI 线程内的 label 指针快照/守卫，而不是继续盲改 Sony RVA。

## 20. 移除 iPhone 快门声并生成 v7 候选包

用户确认不需要 iPhone 快门声。现有三音效循环已缩减为：

```text
静音 -> Ciallo~ -> Bling Bling / SD自订 -> 静音
```

已移除的第三音效槽为：

```text
0x35
Dslr_Emnt_WPS_Push.bin
a6400-charo-push.pcm
```

源码与打包工具已同步修改：

- [`camera/native_film_ui_trial3.c`](camera/native_film_ui_trial3.c)
  - 删除 `A6400_CHARO_PUSH_SOUND_ID`
  - 删除 `mode==3 -> 0x35`
  - 删除简繁 `iPhone` 标签
  - 多音效循环改为 `% 3`
- [`camera/charo_bind.c`](camera/charo_bind.c)
  - `PAIRS[]` 只保留 `0x34` 和 `0x33`
- [`host-tests/build_film_local_boot_package.py`](host-tests/build_film_local_boot_package.py)
  - 不再收集 `a6400-charo-push.pcm`
- [`tools/build_v3_clite.sh`](tools/build_v3_clite.sh)
  - 只要 `connect.pcm` 存在即可启用双音效；不再要求/copy `push.pcm`
- [`tools/pmca_deploy_v3_clite.py`](tools/pmca_deploy_v3_clite.py)
  - 回滚清单和提示文字移除 `0x35`
- [`tools/encode_sony_sds_adpcm.py`](tools/encode_sony_sds_adpcm.py)
  - 删除 `push` slot
- README、CHANGELOG、部署规范、功能状态和测试同步改为两音效。

### 20.1 已验证预构建 UI 的二进制补丁

为复用现有稳定的 daemon/menu/guard，v7 对已验证 UI 做了最小补丁，不重新编译
整片摄像头侧 ELF。

音效循环 `0x43a4`：

```asm
43a4  ldr.w  r3, [r2, #0x90]
43a8  adds   r3, #1
43aa  cmp    r3, #3
43ac  itt    eq
43ae  moveq  r3, #0
43b0  strdeq r3, r3, [r2, #152]  ; mode 回 0 时清 pending/repeating
43b4  str.w  r3, [r2, #0x90]
```

另外把遗留 `mode==3` 的预览、实际播放和标签分支全部改到静音/跳过路径：

```text
0x2e14 -> 2e2a 静音标签
0x43e2 -> 440e 不返回 0x35
0x4456 -> NOP 不选择 0x35
0x6b33 iPhone 文案已替换为零填充的静音文案
```

最终二进制中已不存在字符串 `iPhone`。

### 20.2 v7 产物

```text
D:\Data\Work\Project\A6400-Extra-Menu\artifacts\legacy\builds\build-v4.3-mtf2-cn-two-sound-v7
package_id    = 7c972ec27d2e8a9f
package_bytes = 197026
limit_bytes   = 262144
UI SHA256     = 5c85c7054f5a8c736cbcc2655c3cb49a79210b9d4ad192ad7a4ec1f3e757bd15
UI FNV        = 086a5104
UI changed    = 154 bytes
deployment_status = BUILT_ONLY_NOT_INSTALLED
```

v7 包内只包含：

```text
/tmp/a6400-charo-bind.elf       2916 B
/tmp/a6400-charo-shutter.pcm   29760 B
/tmp/a6400-charo-connect.pcm   24768 B
```

v7 相比 v6 增加升级迁移清理：`prepare.sh` 会删除旧的
`/tmp/a6400-charo-push.pcm` 和 `/tmp_bt/a6400-charo-push.pcm`；安装器回滚清单
仍保留该旧路径，确保旧版本残留也被清掉。v6 本身功能已正确，但推荐只使用 v7。

已静态验证：

- 包内无 `iPhone` / `charo-push` / `WPS_Push` 引用
- `a6400-charo-bind.elf` 不含 push 路径
- 音效循环反汇编严格为 0 -> 1 -> 2 -> 0
- v5 的 MTF2 `r8` 保存、maps gate 和返回尾分支仍全部保留

一个中间错误包 `artifacts/legacy/builds/build-v4.3-mtf2-cn-two-sound-v6-invalid-branch` 被保留用于审计；
其中 `mode==3` 标签分支目标计算错误，**禁止使用或刷入**。

### 20.3 测试状态

相关回归测试全部通过：

```text
test_v39_multi_charo_sound_cycling_and_shutter_ids
test_multi_charo_local_boot_package_optional_slots
test_deployer_commands_stay_under_180_chars_and_retry_rc_none
test_v40_ui_quality_popup_album_and_mtf2_gating
```

完整 `test_native_film_view + test_v39_tools + test_v40_features` 中原有两条
失败已修复 bootstrap 版本断言；目前仅剩 `wsl_deploy.ps1` 缺少 UTF-8 BOM，
该文件与本功能无关。

### 20.4 实机刷入结果（2026-11-25）

v7 已通过 `A6400Deployer` 的 root 会话完成实机部署。相机先以
`054c:0ca8 Sony ILCE-6400` 枚举，服务模式握手期间稳定进入
`054c:0336 Sony USB Device`，部署完成后自动返回 `054c:0ca8`。

关键部署输出：

```text
Using drivers libusb-MSC, libusb-MTP, libusb-vendor-specific
Looking for Sony devices
Querying mass storage device
Sony DSC is a camera in mass storage mode
Switching to service mode
Found a camera in service mode
Authenticating
Uploading 169036 B (3522 chunks)...
Verified up.b64: 3522 lines / 228906 B
V3_CLITE_DEPLOY_OK package=7c972ec27d2e8a9f version=V4.1-SLEM-hany
Done
```

已确认：

- 服务模式认证成功
- 相机端分块上传行数校验成功
- 部署器完成包内文件 SHA-256 校验与安装
- 相机已回到 Mass Storage `054c:0ca8`
- `deployment_status` 为 **INSTALLED_PENDING_MANUAL_COLD_BOOT**

刷写后必须按原项目方法完整断电重开，**不能用服务 shell 的 `reboot -f`
代替**：

1. 拔掉相机 USB 线。
2. 相机关机。
3. 取出电池，等待 10 秒。
4. 装回电池并开机。
5. 首次冷启动等待 35～40 秒。
6. 轻触屏幕一次并松开，再等 2 秒。
7. 长按 `MENU + 放大镜` 约 2 秒，确认第三方菜单出现。
8. 菜单稳定后再插回 USB；静置 8 秒后再运行验证工具。

本次曾用服务 shell 的 `/bin/busybox reboot -f` 试验软重启，内核确实记录了
CPU shutdown，但随后出现 USB/IP 节点掉线和一次服务模式握手超时，不能视为
原项目要求的冷启动验收。该软重启只用于清理旧 RAM，**不改变仍需人工拔电池
冷启动的结论**。

人工冷启动完成后，再运行 `tools/a6400_ui_freeze_probe.py` 或
`tools/a6400_touch_capture.py` 验证。刷写成功不等于冷启动稳定，也不等于
v7 UI 已运行；只有人工冷启动后的 `/tmp_bt/a6400-film-boot.log`、UI maps 和
实际菜单/音效循环结果才能给出验收结论。

### 20.5 v8 probe-stage 诊断包

v7 冷启动后 UI 不再卡死，但 `a6400_ui_v4_v1.native_touch_ok=0`，界面显示
“不支持”。运行中的 `im.elf` 已逐字节读取 10 个 MTF2 指纹点，全部与
江苏版 profile 一致，因此剩余可能失败点是：

- `dlsym` 解析 `WidgetLayouter::getWidget`
- `dlsym` 解析 `Widget::isHit`
- 两个符号的 `dladdr`
- `viewUnified2.so` / `CautionConfig.so` maps 扫描
- `CautionConfig + 0x7c6bc6` 的 `dladdr`

为避免继续盲改 Sony RVA，源码 probe 增加了
`a6400_ui_mtf2_probe_stage_v1`，并把阶段码同步写入
`V4_MTF2_INIT` trace：

```text
1  lookup dlsym 失败
2  isHit dlsym 失败
3  lookup dladdr 失败
4  isHit dladdr 失败
5  两个函数不属于同一模块
6  viewUnified2 模块基址扫描失败
7  CautionConfig 模块基址扫描失败
8  CautionConfig sel_idx dladdr 失败
20 10 个机器码指纹不匹配
100 probe 成功
```

诊断包只替换 UI，保留 v7 已验证的 guard、daemon、worker、音效和模板：

```text
package_id    = 829d98c147fd6ebb
package_bytes = 197210
UI bytes      = 35080
UI SHA256     = 07d2d6017a1cd3373d6e26c950f984f9fdffb49176c7b619bb7b8027733667ab
UI FNV        = a80186c3
ui_rva        = 0x9098
stage symbol  = a6400_ui_mtf2_probe_stage_v1 + 0x9b48
status        = INSTALLED_PENDING_MANUAL_COLD_BOOT
```

v8 已实机刷入：

```text
Verified up.b64: 3526 lines / 229170 B
V3_CLITE_DEPLOY_OK package=829d98c147fd6ebb version=V4.1-SLEM-hany
Done
```

下一步必须再次执行原项目的完整断电冷启动，然后在服务模式读取
`/proc/<im_pid>/mem` 的 UI 基址 + `0x9b48` 四字节阶段码。

### 20.6 v8b：修正诊断包 UI/menu ABI

v8 冷启动日志显示：

```text
FILM_LOCAL_BOOT_STAGED package=829d98c147fd6ebb
FILM_RUNTIME_FAIL stage=initial_settings
```

UI SO 已被 guard 映射进 `im.elf`，但启动流程在读取初始设置时退出。原因是
`artifacts/legacy/builds/build-v4.3-mtf2-cn-two-sound-v7` 的 menu-job 仍内嵌 v7 UI FNV/RVA，与
v8 诊断 UI 不一致。v8 因此无法打开第三方 UI，但未卡死或重启。

v8b 只重建并对齐以下三项：

- `a6400-film-ui-v3-persist.so`
- `a6400-film-menu-job.elf`
- `a6400-film-ram-job.sh`

其余 guard、daemon、worker、native command、启动模板与音效继续复用 v7。

v8b 固定值：

```text
package_id    = e363ce95192a7077
package_bytes = 197285
UI bytes      = 35080
UI SHA256     = 07d2d6017a1cd3373d6e26c950f984f9fdffb49176c7b619bb7b8027733667ab
UI FNV        = a80186c3
ui_rva        = 0x96e8
menu SHA256   = baacb5eab919cd7aaeefd80e67bcc24cd6835cd25fcd654e9d36b6d1079c75a0
menu FNV      = 32270d5c
RAM SHA256    = 8f5b0307935ae715174e3a41410e74ccaad5dcab5f6ab7bf4d5c5b4f68c012cb
RAM FNV       = 7c7db623
stage symbol  = a6400_ui_mtf2_probe_stage_v1 + 0x9b48
status        = INSTALLED_PENDING_MANUAL_COLD_BOOT
```

v8b 已实机刷入：

```text
Verified up.b64: 3528 lines / 229272 B
V3_CLITE_DEPLOY_OK package=e363ce95192a7077 version=V4.1-SLEM-hany
Done
```

下一步必须再次完整断电冷启动，确认：

- boot log 出现 `FILM_RUNTIME_READY initial_enabled=0`
- 长按 `MENU + 放大镜` 能打开第三方 UI
- UI 基址 + `0x9b48` 的阶段码

### 20.7 v8b 冷启动结果：MTF2 已成功，UI 也已 attach

v8b 冷启动后：

```text
FILM_LOCAL_BOOT_BEGIN package=e363ce95192a7077
FILM_STAGE_PREPARED
FILM_LOCAL_BOOT_STAGED package=e363ce95192a7077
INSTALLED selection=0 capacity=24
FILM_RUNTIME_READY initial_enabled=0
```

运行中读取 v8 UI trace：

```text
a6400_ui_mtf2_probe_stage_v1 = 100
V4_MTF2_INIT                 = 1
FILM_ATTACHED_NATIVE
FILM_TICK_READY
V4_BOOT_READY_TOAST
```

这证明：

- UI/menu/script ABI 已经一致
- v8 的 `initial_settings` 失败已消失
- MTF2 probe 全部通过，`native_touch_ok=1`
- UI 已在 `im.elf` 的 Appframework 线程 attach
- 当前只缺 `FILM_MENU_OPENED`，也就是组合键输入状态尚未满足

已对照原包：

```text
D:\Data\System\Desktop\A6400-A6100-v4.3-SLEM-WithTouch-3Sound-Win-WSL-Lite
  \local-boot-package-sc
```

原包与当前包使用同一套 `runtime-start.sh` 流程。原 v7 UI 的
`film_menu_input` 在 `0x5785`，当前源码 UI 在 `0x58a9`；反汇编后的状态机语义
一致，均要求：

1. 先完整松开 `MENU` 和放大镜，得到 `released=1`
2. 再同时按下两个键
3. 连续保持至少 600 ms
4. 首次触发只打开一次，不能在同一次按住期间重复切换

如果 UI 正是由第一次组合键长按触发加载，那么这次长按只完成 UI attach，
不会立即打开菜单；必须先松开，再重新长按一次。

### 20.8 组合键输入诊断包

用户确认 v8b 中没有 UI 弹出。再次读取 `ui.view.menu` 状态：

```text
have_sample = 1
released    = 1
pending     = 0
fired       = 0
visible     = 0
```

这说明 UI 已在 Appframework 线程 attach，输入轮询和“全松开”采样都正常；
问题集中在 `MENU=0x1ab`、放大镜 `0x70dc` 或干扰键 `other` 的实际采样。

已构建并刷入 `A6400_UI_COMBO_DIAGNOSTIC=1` 版本：

```text
package_id = 473a688b584fbb9c
package_bytes = 197426
UI bytes      = 35080
UI SHA256     = c7e1eb49f85abbc2fa5a1e03fa40b75cbd1ba7dfbc79048b03c9950aefd86be5
UI FNV        = f17d07e8
ui_rva        = 0x96e8
```

实机刷入结果：

```text
Verified up.b64: 3532 lines / 229564 B
V3_CLITE_DEPLOY_OK package=473a688b584fbb9c version=V4.1-SLEM-hany
Done
```

该版本会在键状态变化时写入：

```text
COMBO_KEYS menu zoom
COMBO_OTHER other
COMBO_GAP  ...
```

下一步需完整冷启动后按组合键，再读取 UI trace；不能把
`native_touch_ok=1` 误认为第三方 UI 已弹出。

### 20.9 回滚稳定 UI，冻结第三方 UI

后续 UI 源码重建出现卡顿和自动退出。经用户确认，原稳定第三方 UI 是 v7：

```text
package_id = 7c972ec27d2e8a9f
package_bytes = 197026
UI SHA256 = 5c85c7054f5a8c736cbcc2655c3cb49a79210b9d4ad192ad7a4ec1f3e757bd15
UI FNV = 086a5104
```

v7 已重新刷入并再次校验成功：

```text
Verified up.b64: 3522 lines / 228906 B
V3_CLITE_DEPLOY_OK package=7c972ec27d2e8a9f version=V4.1-SLEM-hany
```

从此第三方 UI 冻结：

- 不再修改 `film_menu.c`
- 不再修改 `film_native_view.c`
- 不再修改 `native_film_ui_trial3.c` 的 UI/触摸状态机
- 不再用 v8/v8b/组合键诊断包作为基线

后续只排查 v7 UI 内的 `mtf2_probe_and_init()` 为什么返回
`native_touch_ok=0`。允许修改的范围仅为 MTF2 二进制 patch、MTF2 相关
探针和证据日志，不得再触碰第三方 UI 的显示、组合键或触摸状态机。

## 21. 2026-11-25 MTF2 模块后缀碰撞与 v17

v15 现场中 `native_touch_ok=1`，但在干净的原生 MENU 测试里 `hits=0`。
实测 maps 同时包含：

```text
0cab7000 ModelCautionConfig.so
160fe000 CautionConfig.so
```

v15 的 MTF2 context 却得到：

```text
cc_base = 0x0cab7000
```

根因是 UI 内 `mtf2_find_module_base()` 比较 maps 行末尾时硬编码为 16 字符，
而旧 Caution 后缀 `CautionConfig.so` 同时也匹配 `ModelCautionConfig.so`：

```text
ModelCautionConfig.so
        CautionConfig.so  <- 最后 16 字符
```

因此探针先拿到较小的 `ModelCautionConfig.so` 基址，探针本身仍可成功，
但后续 Sony setting-node vtable 地址：

```text
cc_base + 0xab93e8
```

不可能落在正确模块内，dispatch 一直提前返回，最终表现为
`native_touch_ok=1` 但 `hits=0`。

v17 修复仅改变 maps 后缀相关字节：

```text
0x1246: helper last-N compare 16 -> 17
0x1360: caution PC literal 0x630b -> 0x630a
0x6387: "/viewUnified2.so" -> "b/viewUnified2.so"
```

两个 17 字符后缀分别为：

```text
b/viewUnified2.so
/CautionConfig.so
```

模拟 v15 maps 后，view 只命中 `viewUnified2.so`，Caution 只命中
`CautionConfig.so @ 0x160fe000`。v15 与 v17 UI 二进制只差 19 字节，全部位于
上述三处；`0x12f2 = 80 46`、`0x1448 = 5b e7`、`0x42d4 = 00 bf` 均保持不变。

v17 产物：

```text
package_id   = c6638be53a0d48e7
package_bytes= 196735
UI SHA256    = a1d888a4a8d8b2f25e0ca29d7ff216cb42cf70fb40489f494dacab50722be3e6
UI FNV       = ae0f7a9d
```

新增回归测试 [`test_mtf2_module_suffix.py`](test_mtf2_module_suffix.py)，锁定：

- 旧 16 字符 Caution 后缀会误命中 ModelCautionConfig。
- 新 17 字符后缀只命中正确模块。
- v17 UI 只包含既定后缀修复及保留的关键字节。

下一步实机验收只需先确认两件事：

1. 监控 context 的 `cc` 必须变为 `0x160fe000`。
2. 触摸 Sony 原生 MENU 后 `hits` 应开始增长。

## 22. 作者 MTF2 设计与当前整合版的关键差异

复核 `_research/bionz-x-research/mods/menu_touch_full/README.md` 和
`menu_touch_full.c` 后，确认作者原版 MTF2 是 `/libObj.so` 双 hook：

```text
WidgetSystem::postMousePress
WidgetSystem::postMouseRelease
```

press hook 保存坐标；release hook 调用原 Sony release 后，在**同一次
事件处理调用栈内**立即执行 menu lookup 和 dispatch。此时 Sony MENU 第一层
六分类容器仍处于注册状态。

当前 Extra Menu 整合版没有使用作者的双 hook，而是在第三方 UI 的
`animate()` 下一帧轮询 touch=5/6。v19 实测 lookup 错误码为 `2`，即
`WidgetLayouter::getWidget` 的 layout/container 不存在；这与第一层容器在
release 后已完成关闭/切换相符。

v20b 尝试在 touch=5 首次按下时从轮询路径跳入 dispatch，但实机仍为
`last_action=0 / hits=0`，说明该路径不能可靠替代作者的事件内 hook。

作者菜单层级语义：

- 第一层：root 下 6 个 tab（注入 Mods 时扩到 7）。
- 第二层：tab -> page -> row 设置树。
- 支持 tab、页码、横向翻页、row 首次选中/再次进入、popup 选择和滚动。
- `PAS_MyMenuListTab` 普通行不处理，只允许 tab 切换。

因此下一阶段应把作者已验证的 press/release hook 机制移植到当前包，并让
hook 调用现有 MTF2 dispatch；不应继续在 `animate()` 中尝试猜测事件的更早
时序。

## 23. 2026-11-25 内部事件 hook 移植与 v28 开发包

本轮只做开发和静态/离线验证，没有刷机，也没有修改以下 UI 冻结层：

- `camera/film_menu.c`
- `camera/film_native_view.c`
- `camera/native_film_ui_trial3.c`

### 23.1 正确 hook 目标

作者代码里的名称容易误解。实际应 hook 的是 `libObj.so` 中两个未导出的
`(WidgetSystem *, MouseEvent *)` 处理器，而不是公开的
`WidgetSystem::postMousePress/Release`：

```text
release = 0x005F1DC0
press   = 0x005F1ECC
```

判定证据：

- `0x005F1ECC` 设置鼠标按钮位，随后产生事件类型 `5`，即 press。
- `0x005F1DC0` 清除鼠标按钮位，随后产生事件类型 `6/8/11`，即 release。
- 两者直接读取 `r1+0x14`、`r1+0x15`，与 `(WidgetSystem*, MouseEvent*)`
  一致。
- 公开 `postMousePress/Release` 位于 `0x005F21E0/0x005F2248`，它们自行
  构造 `MouseEvent`，ABI 不同，不能当作作者 hook 使用。
- 官方固件中 press/release 的 12-byte 序言各只出现一次。

### 23.2 新 hook 模块

新增 [`camera/mtf2_hook_module.c`](camera/mtf2_hook_module.c)：

- 由现有 UI loader 在 `a6400_ui_attach_v1()` 成功后
  `dlopen("/tmp_bt/a6400-mtf2-hook.so")` 并调用
  `a6400_mtf2_hook_install_v1()`。
- 使用官方固件原始 12-byte 序言建立独立可执行 trampoline：
  - press 恢复点 `0x005F1ED8 | 1`
  - release 恢复点 `0x005F1DCC | 1`
- trampoline 通过 `mmap` 建立 RW 页，写入后切为 RX，不在可写 `.bss`
  中执行机器码。
- release 入口当前可能已被 UI 引导 guard 占用为
  `df f8 00 f0 <entry> 00 bf 00 bf`；安装器允许原始 release 序言或该 guard
  跳转桩，但 trampoline 仍使用原始 release 序言。
- press/release/UI 旧派发三个补丁点先全部预检，再统一修改；写后校验失败会
  恢复实际旧字节，包括 release 原有 guard 跳转桩。
- 只在 runtime hook 安装成功后关闭第三方 UI 的旧 `animate()` MTF2 派发。
  包内 UI 必须保留原始 `0x4566 = 06 2e 7f f4 ec ae`，不能在打包时提前关闭。
- hook 同时检查 `native_touch_en(+0x10C)` 与
  `mtf2_wait_release(+0xF78)`，第三方 Film Menu、相册和预览打开时不派发。
- `0x0E8C` 是旧 UI 的 `ui_v4.mtf2` 上下文本体，不是指针槽。hook 只发布到
  已确认的 `hits(+0x18)`，不写 `+0x1C lookup`；监控工具已同步真实旧 ABI。
- `viewUnified2.so` 使用强后缀 `b/viewUnified2.so`，Caution 使用
  `/CautionConfig.so`。

### 23.3 v28 开发包

产物：

```text
artifacts/legacy/builds/build-v4.3-mtf2-cn-hook-v28-strong-view-dev
package_id   = b07f0fd82551ca83
package_bytes= 204159 / 262144
UI SHA256    = a1d888a4a8d8b2f25e0ca29d7ff216cb42cf70fb40489f494dacab50722be3e6
hook SHA256  = 45411d232af95da89bdf24713fda845f3bd13ba1f15a891a57e5a29e926473d7
tar SHA256   = d39f4cb447adc0cebf2bf16624561ac43a31dabf39f872efae5d4014ceb9528c
```

包完整性已通过：

- manifest、tar、输入目录 artifact 哈希一致
- hook 权限 `0755`
- check/install/remove req 权限 `0644`
- req operation `0/1/2`
- 三个 req 内嵌同一个 520-byte loader payload，FNV 正确
- UI 关键字节：
  - `0x4566 = 06 2e 7f f4 ec ae`（原始，等待 runtime 关闭）
  - `0x12F2 = 80 46`
  - `0x1448 = 5b e7`
  - `0x42D4 = 00 bf`

测试：

```text
test_mtf2_hook_ports.py: 7/7
test_v40_features.py:    5/5
test_native_film_view.py:3/3
test_mtf2_module_suffix.py:3/3
```

### 23.4 独立子代理复核结论

按用户要求，最终复核由独立子代理完成。v28 审计结论为：

> 没有发现新的确定性阻断项，可进入一次带熔断的受控实机测试；不建议直接
> 作为发布包。

剩余非阻断风险：

- 12-byte 热补丁不是严格多线程原子替换；目前依赖这些处理器只由
  `Appframework` 线程调用的假设，静态侧尚未完全证明。
- 恢复 RX 权限的 `mprotect()` 返回值目前忽略，属于诊断完整性问题。
- 尚无 v28 硬件运行证据。

v28 仍处于“已构建、未刷入”状态。若后续用户明确要求刷入，必须保留 SD
disable 熔断并完整断电冷启动；重点验证 hook 返回 `0`、`lookup` 仍为有效
指针、`hits` 增长、第三方 UI 显示时 MTF2 被暂停，以及无死机/重启。

### 23.5 v28 实机“UI 未启动”根因与 v29 修复

v28 实机启动日志和 guard 状态已确认 boot 与 guard 均正常：

```text
FILM_RUNTIME_READY initial_enabled=0
guard: magic=4D544C47 count=1 error=2
```

`error=2` 对应 UI loader 的 `dlopen(A6400_UI_MODULE_PATH)` 失败。比较 payload
内嵌字符串后确认：

```text
v28 payload: /tmp_bt/a6400-film-ui-v3.so
实际安装: /tmp_bt/a6400-film-ui-v3-persist.so
```

v17 正常 payload 使用 persistent 路径。根因是重新构建 hook 开发包时没有
显式设置 `UI_MODULE_PATH`，而
[`host-tests/build_ui_trial3.sh`](host-tests/build_ui_trial3.sh) 的旧默认值
是 finite-build 路径。

已修复：

- 构建默认值改为 `/tmp_bt/a6400-film-ui-v3-persist.so`。
- 构建脚本强制断言 payload 只包含 persistent 路径。
- [`test_mtf2_hook_ports.py`](test_mtf2_hook_ports.py) 同步覆盖该回归。

v29 候选：

```text
artifacts/legacy/builds/build-v4.3-mtf2-cn-hook-v29-ui-path-fix-dev
package_id   = 45ec278b5225f53b
package_bytes= 204164 / 262144
payload SHA  = 7a5035cf6b8edab9278f38625da241cdcd2e365c1f7e83694ad45e666e5599bd
hook SHA     = 45411d232af95da89bdf24713fda845f3bd13ba1f15a891a57e5a29e926473d7
tar SHA      = f5b13f6203172615f7252f7285fb0bae995747a5e4703a55aeb19366fa9d078d
```

独立子代理审计结论：v29 路径修复通过，未发现确定性阻断项，可以进入受控
实机测试。v29 尚未刷入。

## 24. v30/v31 实机诊断与 layout 查询结论

### 24.1 v30 点击诊断

v30 已实机刷入并读取 `hook_ctx`。有效点击时：

```text
probe_stage = 202
lookup_err  = 2
menu        = 0
x/y         = 321,108
has_press   = 1
```

说明 press/release hook 已实际收到事件，坐标有效，但
`WidgetLayouter::getWidget()` 返回 `ErrorCode=2`。

### 24.2 本机完整固件的静态依据

本机完整固件位于：

```text
D:\Data\Firmware\Sony\ILCE-6400\v2.00\unpacked-fwtool\extracted-fs\lib\libObj.so
```

关键函数：

```text
0x5CA2A0  WidgetLayouter singleton getter
0x5CA856  getWidget(layout, view, resource, &error) ABI wrapper
0x5C6C7C  internal getWidget path
0x5C6B50  first layout-registry lookup
```

`0x5C6C7C` 在 `0x5C6B50` 返回空时明确执行：

```text
error = 2
return 0
```

因此实机 `err=2` 是 **layout ID `0xAADCA2C7` 未找到**，尚未进入 view
`0xDFDC8DDD` 或 resource `0xA056F604` 的查询阶段。继续排查资源 ID 不能
解释该错误。

同时用相机 `/proc/152/mem` 抓取了当前 CN 构建的事件函数窗口：

```text
artifacts/legacy/analysis-artifacts/a6400-libobj-events-5f1d00-5f2400.bin
```

确认当前 CN 构建中真正的 press/release 入口仍为
`0x5F1ECC / 0x5F1DC0`。作者快照中的旧绝对地址不能直接套用到本构建。

### 24.3 v31 ViewManager 诊断

v31 实机结果：

```text
supported       = 1
lookup_err      = 2
menu            = 0
diag_vm         = 0
diag_vm_count   = 0
diag_vm_entries = 0
```

因此该路径下 ViewManager 槽本身为空，不能通过 wrapper vtable/资源 ID
定位 lookup 失败原因。v31 的假设已被实机证据排除。

### 24.4 v32 press/pre-release/post-release 诊断

为避免把“菜单未打开”和“release 原函数执行后布局被移除”混在一起，v32
只修改 hook 诊断，不改 UI：

- press 原函数返回后查询一次；
- release 原函数调用前查询一次；
- release 原函数返回后按原路径再查询一次；
- 同时记录 `0x5CA2A0` 返回的 WidgetLayouter 单例指针。

`hook_ctx` 变为 RVA `0x3088`、112 bytes。读取地址为 hook `rw-p` 映射基址
再加 `0x88`。字段：

```text
+0x38 diag_stage
+0x3C diag_lookup_err
+0x40 diag_menu
+0x44 diag_menu_vtbl
+0x48 diag_expected_vtbl
+0x4C diag_menu_self
+0x50 diag_main_state
+0x54 diag_press_err
+0x58 diag_press_menu
+0x5C diag_pre_err
+0x60 diag_pre_menu
+0x64 diag_layouter
+0x68 diag_x
+0x6A diag_y
+0x6C diag_has_press
```

v32b 候选包：

```text
artifacts/legacy/builds/build-v4.3-mtf2-cn-hook-v32b-prepost-diag-dev
package_id  = 4045b320aa214a5d
hook SHA256 = d217ae8c718872479fe37ee8249562e348d7095f35c989565eacc6ab729cb7d8
tar SHA256  = 9ffe9222c2954032b084f078e15d731ac0ff9df6e8f385cc57004b85227b3fe3
```

v32b 保留 v31 的三项 charo 持久文件，UI 仍为：

```text
a1d888a4a8d8b2f25e0ca29d7ff216cb42cf70fb40489f494dacab50722be3e6
```

测试：

```text
test_mtf2_hook_ports.py: 9/9
test_v40_features.py:    5/5
test_native_film_view.py:3/3
test_mtf2_module_suffix.py:3/3
```

v32b **尚未刷入**。下次实机测试后应读取：

```text
hook rw_base + 0x88, 112 bytes
```

判读：

- `press_err=0` 或 `pre_err=0`，但 `post_err=2`：release 原函数导致布局
  注销，应把 lookup/必要上下文缓存前移到 release 原函数之前。
- 三者均 `err=2` 且 `diag_layouter!=0`：点击时菜单布局确实不在注册表，
  需记录并枚举当前 layout ID。
- `diag_layouter=0`：WidgetLayouter 单例未初始化，需检查相机当前 UI 状态。

独立子代理复审结论：v32b 通过，可保留为下次受控刷机诊断包；本次按用户
要求未刷机。复审同时确认 manifest、tar 15 个成员、权限和哈希自洽，三个
charo 持久文件已恢复并与 v31 逐字节一致；除 hook 以及随新哈希更新的
`prepare.sh`/`runtime-start.sh` 固定字符串外，没有其他组件变化。

残余风险：

- `diag_layouter` 使用的 `0x5CA2A0` 由完整固件静态确认，但诊断版没有单独
  增加该函数 8-byte 指纹；只用于诊断，不应直接作为正式路径保留。
- 三次诊断 lookup 不经过 UI enable/busy 门禁，这是为了区分时序，不可原样
  作为正式运行路径。
- 12-byte 热补丁仍沿用既有非严格多线程原子替换风险。

## 25. v39 启动失败根因与 v40 runtime pin 修复

v39 已刷入，但第三方 UI 未加载。现场日志：

```text
FILM_LOCAL_BOOT_BEGIN package=13e040f50095e455 pid=706
CHARO_BIND_OK ...
CHARO_PREBOOT_BOUND
FILM_STAGE_FAIL stage=source_hash-runtime-start.sh
FILM_LOCAL_BOOT_FAIL stage=prepare
```

根因不是 UI attach 或 hook：

- v39 tar 内实际 `runtime-start.sh` SHA-256 为
  `af937a0ef729e2bd72d3034bc69dccade9d9e6cedc47a519ee795de306278dd4`。
- v39 `prepare.sh` 的两处 `FILM_ARTIFACTS` runtime pin 仍是 v36 的
  `c2151e8be8325afe98911148e3ce82c53a3f8c2dba83c7278fd994c10e3619d8`。
- `prepare.sh` 在复制任何 UI 文件前就中止，因此日志里 `/tmp_bt` 没有 UI、
  hook 或 guard，属于预检失败而不是运行期崩溃。

已修改
[`tools/patch_mtf2_node_vtbl_package.py`](tools/patch_mtf2_node_vtbl_package.py)
和 [`test_mtf2_node_vtbl_package.py`](test_mtf2_node_vtbl_package.py)：

- 先构建带新 package id/UI/hook pin 的 `new_runtime`，计算实际 SHA，再把
  该值同步进 `prepare.sh` 两处 runtime pin。
- 构建器在写包前遍历 `prepare.sh` 两段和 `runtime-start.sh` 一段
  `FILM_ARTIFACTS`，每条声明必须等于 tar 内同名成员实际哈希。
- package id 加入完整修复 recipe，避免复用失败的 v39 id。

v40 候选：

```text
artifacts/build/20261126-v40-v36-node-vtbl-runtime-pin-selfcheck
package_id   = 3f180689208f707c
tar bytes    = 130789
tar SHA256   = 3b8c97f9c7b61e0d01b269e0bf80bfe0fd10807d11fbbc9e97aa563d1010f9ab
prepare SHA  = ffa12e75db05f1edcaa087105f41330adfb3ac1b1b9807801638f698421cf90d
runtime SHA  = 25b79342e78644e55e060c04c713256e8fa56953056acf4ec456af8114e2a88c
UI SHA256    = 24bf918e74a5927ab3c76be340b1b5844c0d8c3df0e2ff6a93a7e5b2bc792536
hook SHA256  = 913e5aabec51650fb1bffa77204db891016271eefb0ea80b08c76fbed75d10d5
```

UI/hook 相比 v36 仍只改指定 4 字节常量：

```text
UI:   0x7314 e893ab00 -> 0074ab00
hook: 0x1E5C e893ab00 -> 0074ab00
      0x1EBC e893ab00 -> 0074ab00
```

测试结果：

```text
包/工具 focused: 33/33 OK
runtime package: 35/35 OK
UI/native feature: 8/8 OK
sh -n、py_compile、项目布局检查全部通过
```

独立子代理从零复核了 41 条 `FILM_ARTIFACTS` pin、bootstrap、manifest、
package id 和最小 patch，结论为无 BLOCKER，可作为受控刷机候选。

v40 已实机刷入：

```text
Verified up.b64: 3675 lines / 238835 B
V3_CLITE_DEPLOY_OK package=3f180689208f707c version=V4.1-SLEM-hany
Done
```

刷写后相机回到 `054c:0ca8 Sony ILCE-6400`。当前状态为
`INSTALLED_PENDING_MANUAL_COLD_BOOT`；下一步执行完整断电冷启动，先确认
第三方 UI 可见，再测试原生 MENU 触控。

## 26. v40 真机触控诊断与 v41 root vtable 修复

v40 冷启动后第三方 UI 正常加载。两次 live 诊断确认：

- UI 和 `a6400-mtf2-hook.so` 都映射在 `im.elf`。
- hook 收到真实 press/release，没有 alignment fault、死机或自动重启。
- 第一层原生菜单打开后，layout registry 新增 `0xAADCA2C7`。
- 一次 press 中 `lookup_err=0`，`menu=0x28116c50`，
  `menu_vtbl=menu+0x9391d0` 且 `menu_self` 正确。
- dispatch 停在 stage `206`，即 root node vtable 检查失败。

关键现场值：

```text
MENU_DIAG addr=0x28116c50 vtbl=0x15ebe1d0 state=0x02
view_id=0x0000009d root_slot=0x2812f2fc root=0x16094cec
expected_root_vtbl=0x16bb5400
MENU_ROOT vtbl=0x16bb7400 words=0x16bb7400 0x15ed62e8 0x00000006 ...
MENU_ROOT_CLASS CautionConfig:18CmnViewSettingNode
```

CautionConfig RX 基址为 `0x160fe000`，因此真实 root vtable RVA：

```text
0x16bb7400 - 0x160fe000 = 0x00ab9400
```

之前 v40 使用的 `0x00ab7400` 会得到 `0x16bb5400`，比真实对象低
`0x2000`。v36 原常量 `0x00ab93e8` 位于 RTTI 元数据区域，也不是对象
vtable；完整固件中 `0xab93f0` 指向 `_ZTS18CmnViewSettingNode`，
`0xab93fc` 指向 `_ZTI18CmnViewSettingNode`。

v41 候选：

```text
artifacts/build/20261126-v41-v36-live-root-vtbl-ab9400
package_id  = c9d451d430205e46
tar bytes   = 130786
tar SHA256  = fed17e9f0913a5fc88297fcf7d9a10290601b216d15fd03b8a488a2a7438e0e9
UI SHA256   = b2035a07b61177375c319e8e80a9710557618d6f9ce8f96e4b7248839b4be1de
hook SHA256 = e460f6b14035ee237dd2d0e99fbe068db26c8fc94a9368463718a5df2935e499
```

二进制仍只修改 UI `0x7314`、hook `0x1E5C/0x1EBC`，统一从
`e893ab00` 改为 `0094ab00`。冻结 UI 源码未重建。

测试与独立子代理终审全部通过，结论为无 BLOCKER，可作为受控刷机候选。
v41 已实机刷入：

```text
Verified up.b64: 3675 lines / 238815 B
V3_CLITE_DEPLOY_OK package=c9d451d430205e46 version=V4.1-SLEM-hany
Done
```

刷写后相机回到 `054c:0ca8 Sony ILCE-6400`。当前状态为
`INSTALLED_PENDING_MANUAL_COLD_BOOT`。若 root 检查开始通过，下一步可能
暴露 tab/page/row 的后续检查问题，需要该轮冷启动实机结果继续验证。

## 27. v42 第一层 ViewGlobalMenu 原生触控实机通过

第一层不是 `PAS_MenuListTab`，而是独立的 `ViewGlobalMenu`：

```text
主 vtable RVA       0x008E1458
次 vtable RVA       0x008E15BC（对象 +0x28）
分类控制器          ViewGlobalMenu +0x14C
控制器类型          MenuLayout
分类数量            +0x0C，当前 A6400 为 6
当前分类索引        +0x14
分类行表            +0x08
方向映射表          +0x04
```

第一层六个控件的 widget ID 来自 `viewUnified2.so` 的 GOT：  
`0x00949790 -> 0x00669970`，六项为：

```text
57AD462E CC48462E 40E3462E B57E462E 2A19462E 9EB4462E
```

现场 `ViewManager` 槽为 0，因此不能只靠 ViewManager 查找第一层。v42 hook
保留 ViewManager 快路径，并增加缓存式 heap-like 映射扫描回退。扫描仅使用
可读映射、上限 64 MiB，每次复用缓存前复验主/次 vtable、`MenuLayout`
vtable、分类数量和当前索引。第二层 `PAS_MenuListTab` 路径仍优先。

关键原生函数：

```text
0x001F9930  更新六分类视觉内容
0x001F9D0A  设置当前分类索引
0x001F98F4  保存索引并进入当前分类
0x005A2A1C  Check_PAS_BtnImageString
```

v42 候选与刷机结果：

```text
artifacts/build/20261127-v42-firstlayer-live-dispatch/candidate-final
package_id  = 75e4375090237b04
tar bytes   = 130315
tar SHA256  = b8942439b30dbc70bffcefbdb9dc9fa54fe2f5a7b3fa796521590d2b33798ce0
hook SHA256 = 6cbd4a9adf3985aae72d94d0ff261d2dc76193b280af04b69f4127202d8b42d6
UI SHA256   = b2035a07b61177375c319e8e80a9710557618d6f9ce8f96e4b7248839b4be1de
```

UI 与 v41 逐字节一致；相对 v41 tar 只改变 `a6400-mtf2-hook.so`、
`prepare.sh`、`runtime-start.sh`。v41 root vtable `0x00AB9400` 保留。

冷启动后的单会话监视日志确认第一层连续产生 6 次 `action=9`：

```text
536,351
353,341
102,340
524,172
326,86
142,110
```

随后第二层分派产生 `action=3`（行选中）、`action=4`（行进入）、
`action=1`（tab）和 `action=6`（popup 选择），MTF2 hit 累计到 16，
未再出现“不支持触控”。

证据：

```text
artifacts/logs/a6400-v42-firstlayer-monitor-read-20261127-01.txt
```

v42 当前状态：`INSTALLED_HARDWARE_VERIFIED`。

## 28. v47 首层扫描失败与 v48 构造器捕获修复

v42 在服务模式第一层成功，但拔 USB 回到正常模式后仍会间歇失效。
v47 增加完整扫描诊断后，失败现场为：

```text
diag_stage=202
lookup_err=3
menu=0
gstage=4
gscan=67108864
gmaps=59..60
gcand=0
gview/gctrl/gcount/gwidgets/gbuttons/ghits=0
```

这说明事件已经到达 hook，第二层 lookup 失败后也进入了第一层扫描，
但 64 MiB 扫描没有产生任何合格候选。v42 的陈旧 `current < count`
门禁不是当前唯一问题；继续扩大堆扫描预算或按地址猜测实例都不可靠。

### 28.1 直接捕获 ViewGlobalMenu 工厂返回对象

`viewUnified2.so` 导出：

```text
ViewGlobalMenuToInstance
RVA = 0x001F976E
size = 36 bytes
```

该函数执行 `operator new(0x158)`、构造对象并返回对象指针。v48 在现有
原子安装事务中加入第三个 hook：构造器返回后立即把真实对象保存到
`global_view_cache`。触摸 release 时仍先处理第二层；第一层路径优先使用
该缓存并逐次复验主/次 vptr、`MenuLayout` controller、count、rows 和 ids，
只有 `getWidget -> check_button -> isHit` 命中后才调用
`set_index/update/open_selected` 并返回 `action=9`。

入口原始 10 字节为：

```text
b0 b5 4f f4 ac 70 00 af 0d 46
```

该函数入口地址是 2 字节对齐，普通 12 字节绝对跳板会越界或落入
`BLX operator new` 中间。最终入口跳板为：

```text
1F976E: DF F8 04 F0   LDR.W PC,[PC,#4]
1F9772: 00 BF         NOP
1F9774: <entry pointer>
```

`1F9774` 为 4 字节对齐字面量地址。原函数 trampoline 也使用：

```text
10-byte original prologue
NOP at +0x0A
LDR.W PC at +0x0C
resume target at +0x10
```

恢复点是 `BLX operator new` 的合法指令边界。构造器入口校验只接受原始
prologue，安装失败关闭；热补丁仍与 press/release/UI patch 同事务回读和
回滚。

### 28.2 缓存生命周期

- 构造器返回对象后覆盖缓存。
- 第一层点击成功后清缓存，下一次打开第一层重新捕获。
- 第一层点击未命中时保留缓存，允许用户重复点击。
- 缓存失效时回退现有多候选扫描，不删除原有第二层触控路径。

### 28.3 候选与验证

```text
artifacts/build/20261127-v48-global-ctor-capture/candidate-r4
package_id  = 420a6a67add36e8e
tar bytes   = 131432
tar SHA256  = b07cad5f930c456ed75de81f401fe5431d29c2cb194e12ce76a2decae36a5ac1
hook SHA256 = 02c0a234828718ee463bacd90df83c329c69132e6a807bd0cba4e5e74130d4a8
UI SHA256   = b2035a07b61177375c319e8e80a9710557618d6f9ce8f96e4b7248839b4be1de
```

UI 与 v42/v47 逐字节一致；相对 v47 tar 只改变
`a6400-mtf2-hook.so`、`prepare.sh`、`runtime-start.sh`。

验证结果：

```text
MTF2 focused:       25/25 OK
runtime/UI 安全测试: 8/8 OK
独立包审计:          passed
独立构造器审计:      passed
independent blockers: none
layout check:        unexpected entries: 0
```

### 28.4 实机结果

刷入结果：

```text
V3_CLITE_DEPLOY_OK package=420a6a67add36e8e version=V4.1-SLEM-hany
Done
```

完整断电冷启动后，用户确认正常模式通过：

- 第一层六个总类可见且可触控。
- 可进入第二层。
- 第二层返回第一层后仍可再次点击总类。
- 第二层触控无回归。

v48 当前状态：`INSTALLED_HARDWARE_VERIFIED`。

### 28.5 最终只读日志记录

实机验收后的只读日志：

```text
artifacts/logs/a6400-v48-hardware-log-20261127-30.txt
```

记录确认：

- 启动日志 package 为 `420a6a67add36e8e`。
- `a6400-film-ui-v3-persist.so` 已映射。
- guard check/install 均 `result=0`，`code_readback=1`、
  `hook_readback=1`、`state_readback=1`。
- `im.elf` 状态为 sleeping，线程数 182，抓取时没有 D 状态任务。
- 日志中未出现 Oops、SIGSEGV、alignment fault、segfault 或 Call trace。
- 仍存在历史噪声 `FILM_RUNTIME_FAIL stage=initial_settings`；该行在 v40、
  v42、v47 已存在，v48 实机触控和两次独立审计均未将其判为阻断。

残余风险：

- `ViewGlobalMenuToInstance` 若因内存分配或构造内部异常抛出 C++ 异常，
  匿名 trampoline 没有独立 unwind 信息；正常路径未触发。
- 构造器在 hook 安装前已经创建对象时缓存无法捕获，只能回退堆扫描。
- 第一层未命中后若完全不触摸第二层而直接退出菜单，验证过的陈旧的缓存
  可能短暂保留；实际分派仍有 vptr/controller/rows/ids 和 `isHit` 防护。

## 29. 第三层触控静态核查

用户新增现象：

- 有些第三层选项能点中、能看到反馈，但不能切换值。
- 有些第三层点边缘可以返回。
- 有些第三层既点不到选项，点边缘也不能返回。

本轮只做静态分析，未修改 UI、hook 或固件包，未刷机、未点击相机。

完整证据与诊断字段见：

`artifacts/analysis/20261127-third-layer-static-audit/REPORT.md`

### 29.1 已证实的固件调用链

固件输入：

```text
viewUnified2.so
SHA-256 = 1E2867B6BFF2D4FD4D3B93BACF8C7DA0B9A86F266B4BA1763230E33BADB6E7F2
```

`ViewSettingMenu` 事件分派：

```text
0x0021355E  TBH 分派入口
event 11  -> 0x002136E4 -> 0x00212CA4
event 127 -> 0x00213A8A -> 0x00212CA4 -> 0x002061D0
```

profile 的 `apply_pop = 0x00212CA4` 只覆盖事件 11 的应用体，不造
`confirm_popup` 的选项参数，也不执行事件 127 后面的关闭收尾。当前 hook
一旦找到 `ViewSettingMenu` 就直接调用 `apply_popup(view)`，反而绕过了
原生确认路径。

`PAS_MenuListPopup` 的原生确认函数：

```text
0x005B038A
  -> 读取 popup + 0x648C（top）
  -> 读取 popup + 0x648D（highlight）
  -> 实际选项 = top + highlight
  -> 构造 ParamList / ParamBase
  -> 读取 popup + 0x277C 的事件 ID
  -> AppWidgetBase::pushEvent(event_id, ParamList)
```

`set_pop_row = 0x005B0F10` 只更新高亮视觉，不提交模型值。当前写入的
`menu + 0x1FC` 也不是 `confirm_popup` 的取值来源，不能代替确认事件。

### 29.2 第三层不是单一控件

固件至少包含：

```text
PAS_MenuPopup
PAS_MenuListPopup
PAS_SelectListTab::openLevel2Popup   0x005B6A50
PAS_SelectListItem::openLevel2Popup  0x005C02D0
PAS_MenuSelectMode::openMenuSelectMode 0x0056DC46
PAS_CheckBox
PAS_Index
PAS_MenuDataSelectBelt
PAS_MenuSelectBeltZako/Wheel/Fn
```

当前 hook 只有固定的 `popup = menu + 0xFB20` 和
`cancel_popup = 0x005AB84C` 一条列表弹层路径，没有按实际控件类型分派。

`PAS_MenuPopup` 构造时登记了：

```text
panel       popup + 0x0314
options A   popup + 0x1070 + row * 0x398
options B   popup + 0x36A8 + row * 0x220
options C   popup + 0x4368 + row * 0x220
options D   popup + 0x5028 + row * 0x220
scroll      popup + 0x2780
auxiliary   popup + 0x064C / 0x5C04 / 0x60D8
```

当前只检查 options A/B。options C/D 完全未覆盖，可以解释部分选项完全
点不到。

### 29.3 边缘返回问题

当前外部点击判断依赖 `popup + 0x064C/0x60D8/0x5C04/0x2780` 和固定矩形
`x=80..560, y=32..456`。其中 `popup + 0x314` 才是通用主面板，
`popup + 0x064C` 只是某个子控件。固定矩形也没有固件布局依据，因此不同
尺寸和布局的第三层会出现边缘误判。

### 29.4 原项目遗留问题

`_research/bionz-x-research/mods/menu_touch_full/README.md` 已记录：

```text
The popup did not commit the selected value in that guest, even with the stock keys.
```

因此“能高亮但不切换”不是 v48 新引入的问题，而是原方案把 live-preview
路径误当成确认提交路径。

### 29.5 下一步

先做只读诊断包，不直接修：

```text
menu / menu_vtbl / menu_state
view / view_vtbl / view+0x14C / view+0x15C
popup / popup+0x648E
pnode / pnode_vtbl / total
visible_count / top / highlight / actual option
popup+0x277C confirm event ID
menu+0x1FC
options A/B/C/D hit mask
panel+0x314 and auxiliary hit mask
control kind
branch code
```

最小修复候选：

1. `PAS_MenuListPopup` 选项命中优先走 `confirm_popup(popup)`。
2. 只有确认事件 ID 无效时，才回退到 `apply_popup(view)`。
3. 外部返回按弹层类型分流，优先验证原生关闭路径。
4. 补齐 options C/D 命中。
5. check box、select mode、belt 类控件单独建分支。

诊断字段和修复候选尚未进入构建或刷机；运行时
`popup + 0x277C` 的实际事件 ID、各类第三层控件分布和面板真实几何仍待
只读采样确认。

## 30. v49 第三层只读诊断候选

v49 仅替换 MTF2 hook 和状态监视器，不改冻结 UI 源码。独立子代理终审
已通过，并已完成实机刷入。

### 30.1 新增诊断字段

`a6400_mtf2_hook_diag_v1` 结构升级为 ABI version `2`，在原有字段后追加：

```text
popup
popup_open
pnode
pnode_vtbl
popup_total
popup_visible
popup_top
popup_hlt
popup_item
popup_event       popup+0x277C
menu_selected     menu+0x1FC
view
view_vtbl
view_mode         view+0x14C
view_widget       view+0x15C
popup_branch
popup_hit_mask
```

分支码：

```text
0 none
1 invalid_pnode
2 invalid_total_or_visible
3 option_preview / apply_popup
4 option_confirm / confirm_popup
5 outside_key_menu
6 outside_native_cancel
7 no_hit
8 unsupported_option_group_C_or_D
9 popup_scroll
```

`popup_hit_mask`：

```text
选项：bit0 A +0x1070+0x398*r
      bit1 B +0x36A8+0x220*r
      bit2 C +0x4368+0x220*r
      bit3 D +0x5028+0x220*r

边缘：bit0 real panel +0x314
      bit1 +0x64C
      bit2 +0x60D8
      bit3 +0x5C04
      bit4 scrollbar +0x2780
```

### 30.2 行为边界

v49 不切换确认路径：

- 找到 `ViewSettingMenu` 时仍调用 `apply_popup(view)`。
- 未找到 `ViewSettingMenu` 时仍调用 `confirm_popup(popup)`。
- C/D 选项组只记录命中，不执行选择；命中时返回
  `MTF2_POPUP_BRANCH_UNSUPPORTED`，便于确认覆盖面缺口。

因此 v49 用于只读区分：

1. 实际 `popup+0x277C` 是哪个事件 ID。
2. 用户点中的选项属于 A/B/C/D 哪组控件。
3. 边缘点落在真实面板、旧候选控件还是完全外部。
4. 当前分支是 apply 预览、原生确认、KEY_MENU、原生 cancel，还是无命中。

### 30.3 构建产物

```text
artifacts/build/20261127-v49-thirdlayer-diag/candidate-r1

package_id  = cc13a82176ba9602
tar bytes   = 131567
tar SHA256  = 408a2d33299fe70e6769568e1f895266d8a0ac6a00c4d7e84385a4f828829c5a
hook SHA256 = c45b9f0db1b418f9e897f5fa1d832f4b4fffb3dc555608f1ca37166ae9e4307c
UI SHA256   = b2035a07b61177375c319e8e80a9710557618d6f9ce8f96e4b7248839b4be1de
```

状态监视器：

```text
artifacts/build/20261127-v49-thirdlayer-diag/monitor/a6400-mtf2-status-monitor.elf
SHA256 = c0b510b813a0ab0476e7a193eb6a003d7cb91e594282b2999946b6cff736ebdf
```

验证：

```text
MTF2 focused:             10/10
v49 package-first-layer:   5/5
node-vtable package:       7/7
UI/runtime:                8/8
layout unexpected entries: 0
```

### 30.4 实机部署状态

2026-11-27 04:54（Asia/Shanghai），`A6400Deployer` 通过 `usbipd-win`
直接识别 `054c:0ca8 Sony ILCE-6400`，并以 `--safe-serial` 完成部署：

```text
Uploading 177192 B (3692 chunks)
Verified up.b64: 3692 lines / 239948 B
V3_CLITE_DEPLOY_OK package=cc13a82176ba9602 version=V4.1-SLEM-hany
```

v49 已完成实机诊断，并由 v50 替代。v49 的日志证实第三层派生设置节点被
基类虚表等值检查错误拒绝；详见下一节。

## 31. v50 第三层派生设置节点修复

### 31.1 实机根因

v49 的第三层日志显示，点击“伽马显示辅助”中心和左侧边缘时均进入
`popup_branch=1`，随后直接返回，因此 `popup_total`、`popup_visible`、
选项命中掩码和边缘判断都没有真正读取。

运行期对象：

```text
pnode       = 0x00370c40
pnode_vtbl  = 0x16bf3858
CautionConfig base = 0x160fe000
vtable RVA  = 0x00af5858
```

固件符号：

```text
_ZTV32CmnViewSettingNodeSLogDispAssist = 0x00af5850
对象 vptr = _ZTV + 8 = 0x00af5858
```

而 v49 只接受：

```text
_ZTV18CmnViewSettingNode = 0x00ab93f8
基类对象 vptr = 0x00ab9400
```

因此“伽马显示辅助”被误判为非法节点。随后运行期内存确认：

```text
pnode + 4 = 0x00370c70  子节点数组
pnode + 8 = 6           子节点数量
六个子节点 vptr = 0x16bb7400（基类 vptr）
```

### 31.2 v50 修复边界

[`camera/mtf2_native_touch.h`](camera/mtf2_native_touch.h) 新增
`mtf2_setting_node_subclass_valid()`。派生节点只有同时满足以下条件才进入
原有 popup 处理：

- `pnode` 至少 12 字节可读。
- `pnode_vtbl` 属于 `CautionConfig.so`。
- 子节点数组按 4 字节对齐且完整可读。
- 子节点数量为 `1..MTF2_MAX_ROWS`。
- 不调用派生节点的任何虚函数，后续仍执行原有总数、可见行数和
  `Widget::isHit` 校验。

冻结 UI 文件未修改，编译 UI 与 v49 逐字节一致。

### 31.3 构建与审计

```text
artifacts/build/20261127-v50-derived-setting-node/candidate-r1

package_id  = 9224ef1aa6900991
tar bytes   = 131627
tar SHA256  = ecb13a8fd8cbeea26b509916f150608e07edf6d94b00f1b5f2e59b0f4b72277a
hook SHA256 = 39bc42e9cebbd5cae6d4e44862a43d5e1d75145c841ab432c17e983fa849b82c
UI SHA256   = b2035a07b61177375c319e8e80a9710557618d6f9ce8f96e4b7248839b4be1de
```

独立子代理审计结论为 `ALLOW_FLASH`，无 BLOCKER。主代理回归 31/31，
独立审计回归 48/48。tar 前后均为 15 个成员，仅
`a6400-mtf2-hook.so`、`prepare.sh`、`runtime-start.sh` 变化。

### 31.4 实机部署状态

2026-11-27 05:40（Asia/Shanghai）完成部署：

```text
Uploading 177242 B (3693 chunks)
Verified up.b64: 3693 lines / 240017 B
V3_CLITE_DEPLOY_OK package=9224ef1aa6900991 version=V4.1-SLEM-hany
```

当前状态为 `INSTALLED_PENDING_MANUAL_COLD_BOOT`。下一步必须拔 USB、拔电池
冷启动，然后测试第三层“伽马显示辅助”能否进入选项、切换值及用边缘返回。

## 32. v51 第三层原生确认提交

### 32.1 v50 实机结果

v50 冷启动后，第三层 `伽马显示辅助` 已从“完全无反应”变为：

```text
能选中
能返回
不能切换到选中项
```

这与静态调用链一致：v50 命中普通 A/B 选项后仍然调用
`apply_popup(view)`，它只是 `ViewSettingMenu` 事件 11 的预览/应用体，
不会构造确认参数，也不会提交新值。

### 32.2 v51 修复

普通 A/B 选项命中时现在执行：

```c
set_popup_row(popup, r);
*(volatile uint32_t *)(menu + 0x1fc) = top + r;
confirm_popup(popup);
```

`confirm_popup=0x005B038A` 的固件行为：

```text
读取 popup + 0x648C    top
读取 popup + 0x648D    highlight
实际选项 = top + highlight
创建 ParamList / ParamBase
读取 popup + 0x277C    确认事件 ID
调用 AppWidgetBase::pushEvent(event_id, ParamList)
```

因此 `view` 是否存在不再决定是否提交。C/D 选项仍只诊断、不执行；
提交后也不额外注入 `KEY_MENU`，先由原生确认事件决定是否自动退出。

### 32.3 构建与审计

```text
artifacts/build/20261127-v51-confirm-popup/candidate-r1

package_id      = e9034eefa86493d8
tar bytes       = 131602
tar SHA256      = 3c01a53c10078024e2fff6e19ba9eb995f9e52458c93f1da245b908e1ca437ab
hook SHA256     = aad65096daba8d83eef0c6fcf5fcb95a7d918ae16a4b377abefa5ab955bb075f
UI SHA256       = b2035a07b61177375c319e8e80a9710557618d6f9ce8f96e4b7248839b4be1de
manifest SHA256 = 826985983bbab0db0b1649c2a63c67ac090fd1bafa779926372e92c0f3e9057b
bootstrap SHA256= 8d9bf0f2836e532c94346d695e2373596be2a7beb73e7e094a120b46221a4b38
```

独立审计结论为 `ALLOW_FLASH`，无 BLOCKER。48 项回归通过；tar 前后均为
15 个成员，仅改变 `a6400-mtf2-hook.so`、`prepare.sh`、
`runtime-start.sh`，编译 UI 逐字节一致。

### 32.4 实机部署状态

2026-11-27 05:53（Asia/Shanghai）完成部署：

```text
Uploading 177209 B (3692 chunks)
Verified up.b64: 3692 lines / 239972 B
V3_CLITE_DEPLOY_OK package=e9034eefa86493d8 version=V4.1-SLEM-hany
```

当前状态为 `INSTALLED_PENDING_MANUAL_COLD_BOOT`。下一步必须冷启动，验证
选择第三个选项后：

1. 显示值是否立即切换。
2. 弹层是否由原生确认事件自动关闭。
3. 若未自动关闭，手动边缘返回后数值是否保持。

## 33. v52 原生 ENTER 提交候选（实机失败）

### 33.1 v51 实机结果

v51 冷启动后，第三层“伽马显示辅助”：

```text
能选中
能返回
仍不能切换
手动返回后不保持
```

因此 `PAS_MenuListPopup::confirm_popup` 在这里虽然会构造 ParamList 并
投递 `popup+0x277C` 事件，但没有完成该内嵌设置菜单的模型提交。

### 33.2 v52 路径

v52 不再在同一触摸内调用 `apply_popup()` 或 `confirm_popup()`。命中普通
A/B 选项后：

```c
set_popup_row(popup, r);
*(volatile uint32_t *)(menu + 0x1fc) = top + r;
mtf2_push_async_event(ctx, 0x15010052u, 4u);
```

`0x15010052` 曾在原项目第二层行进入路径中生效，并使用相同的事件构造器和
`event_type=4`。但它在第三层 popup 中不应被直接视为 Center/确认键。

固件 `ViewSettingMenu` 的 TBH 分派中，事件索引 `0x52` 进入 Sony 原生
菜单输入处理。v52 只投递一次 ENTER，不再叠加预览或 ParamList 确认，
避免重复提交。C/D 选项仍不执行。

### 33.3 构建与独立审计

```text
artifacts/build/20261127-v52-key-enter-commit/candidate-r1

package_id      = ce4c3f018f24699e
tar bytes       = 131613
tar SHA256      = 01d9aa37d754239fb3a37acfd0ec50fb0aa2ef9dca5ce3a70aa355c9d116d0a4
hook SHA256     = 385d0109b0f0802da700b84309997c7eb4f414aa74870f9c179ef6c0e548c668
UI SHA256       = b2035a07b61177375c319e8e80a9710557618d6f9ce8f96e4b7248839b4be1de
manifest SHA256 = 5eb66ef55e60315169cbbabad0bfb956bd2935047e1fa5ca73edfba1f6d8202a
bootstrap SHA256= e30f905c0af5a875733779647af51d66e4046ed94e3221cab9588caa83e1ebae
```

独立子代理审计结论为 `ALLOW_FLASH`，无 BLOCKER。48 项回归通过；
tar 前后均 15 个成员，相对 v51 只改变 `a6400-mtf2-hook.so`、
`prepare.sh`、`runtime-start.sh`，UI 逐字节一致。

### 33.4 待刷状态

已刷入同一审计候选：

```text
artifacts/build/20261127-v52-key-enter-commit/candidate-r1
```

部署结果：

```text
Uploading 177217 B (3693 chunks)
Verified up.b64: 3693 lines / 239985 B
V3_CLITE_DEPLOY_OK package=ce4c3f018f24699e version=V4.1-SLEM-hany
```

冷启动后实测：在第三层点击选项尝试切换后，相机卡死并自动重启。v52
不得继续复用，也不能把 `0x15010052` 单事件路径视为原生中心键的等价实现。

## 34. v52 失败复核与相似项目调查

### 34.1 实机结论

2026-11-27 的 v52 冷启动测试结果为：

```text
第三层点击选项
-> 尝试切换
-> 相机卡死
-> 自动重启
```

因此 v52 是失败且不安全的实验包。v53/v54 未交付；独立审计对两者均为
`BLOCK`。

### 34.2 A6400 原生输入路径

对 `libObj.so` 的有界反汇编确认：

```text
InputService::callback_panel        0x003d2aa0
InputService::createEvent           0x003cf94a
InputService::pushFilterEvent       0x003d1678
snd_InfraInputEvent_to_InputServant 0x003cf6dc
InputService::m_pMyInstanceE        0x013eee9c
```

正常面板按键路径：

```text
_InfraInputEvent.w0 + w2
-> InputService::createEvent(event_id, type=4)
-> InputService::pushFilterEvent(event)
```

`snd_InfraInputEvent_to_InputServant` 只把 24 字节事件复制到 OSAL 队列
`0x014a0429`，不是最终的 UI 分发。

当前 `mtf2_push_async_event()` 直接执行：

```text
operator new(16)
Event::Event(event_id, 4, 1)
EventManager::push(...)
```

它绕过 `createEvent` 与 `pushFilterEvent`，因此 **不等价于物理按键**。这
可以解释 v52 与正常输入路径的行为差异，但“绕过过滤层是唯一死机根因”仍
属于推断，因为事件编号、press/release 对和 popup 状态时序也可能参与。

### 34.3 节点选中不等于设置提交

`CmnViewSettingNode::setItemSelectedByIndex()` 只通过子项
`setItemSelected()` 更新选择状态和节点状态字段。它没有真实值 setter、
业务模型刷新或 Backup 写入。v54 将参数从相对行 `r + 1` 修正为绝对选项
`opt` 只修复了选择索引，不构成提交。

SLogDispAssist 六个选项的静态属性值为：

```text
Off=0, Auto=1, SLog2=2, SLog3=3, HLG_BT2020=4, HLG_709=5
```

但读取这些属性并调用真实设置 setter 的消费者尚未定位。

### 34.4 相似项目

已检查并记录：

```text
ivica00/bionz-x-research
DevCrashDay/a6400
Lost-week-1025/CXD90045-FPSU
chocotan/zve10-qemu
qn06142/zv-e10-re
nolan2628/ZVE10-Astra-Public
nolan2628/ZVE10-Plugin
ma1co/OpenMemories-Platform
ma1co/OpenMemories-Tweak
ma1co/Sony-PMCA-RE
ye-rm/Sony-ZV-E10-RE-Works
```

截至本次调查，没有项目提供 A6400 原厂第三层 popup 的完整：

```text
选择 -> 业务 action -> 设置模型更新 -> 持久化 -> 自动关闭
```

`bionz-x-research` 最新远端提交
`da2488198781eceae182fe327ff271b65b1f999b` 新增 QEMU 触摸屏模型，但配对
回放只覆盖标签页/滑动，仍未覆盖 popup 提交。

`chocotan/zve10-qemu` 证明原 EventManager 功能事件可驱动原菜单，但明确
未实现原厂设置写回。

`nolan2628/ZVE10-Plugin` 证明正常输入链需要保留过滤层，并记录 ZV-E10
中心键基础码 `0x15010040`、按下 `0x15010042`、松开 `0x15010041`；其
`0x15010052` 是 Up。该编号与 A6400 上游第二层“行进入”记录存在跨机型/
跨状态冲突，不能直接泛化。

`nolan2628/ZVE10-Astra-Public` 能把四代硬件触摸经
`InputService::callback_tp_raw()` 桥接到五代 WidgetSystem，但运行的是移植
的新 UI，不是旧 `PAS_MenuListPopup`。

### 34.5 独立审计结论

审计文件：

```text
artifacts/research/20261127-similar-projects-survey/AUDIT.md
```

判定：

```text
调查资料：PASS_WITH_LIMITATIONS
v53/v54 交付：BLOCK
继续按键猜测并刷机：BLOCK
```

### 34.6 下一轮唯一允许的验证顺序

在任何新候选构建前，先只读捕获一次 A6400 冷启动后、原生菜单第三层 popup
已打开时的真实物理 Center：

```text
_InfraInputEvent 完整 24 字节
w0 / w2
InputService::createEvent 实际 event_id
press/release 顺序
pushFilterEvent 是否进入
ViewSettingMenu state/action
view+0x14C
popup+0x648C / 0x648D / 0x648E / 0x277C
pnode 选中前后
设置显示值、关闭后值、重启后值
```

若物理 Center 也不提交值，应停止按键注入方向，改为定位 popup 的业务
action/property setter。只有分别证明高亮、模型选中、业务值、持久化和关闭
五个阶段后，才能宣称第三层提交已实现。

## 35. v55 输入链只读探针（已刷入，等待冷启动）

### 35.1 目的

v52 的 `EventManager::push()` 路径已因实机卡死废弃。在继续实现提交前，
先只读捕获真实物理 Center 在第三层 popup 打开时经过的原生输入链：

```text
InputService::callback_panel
-> InputService::createEvent
-> InputService::pushFilterEvent
```

v55 是观测包，不是第三层设置提交实现。observation 构建中，第三层触摸
只记录诊断，不改变选择、不预览、不确认、不取消、不合成按键。

### 35.2 构建与审计

```text
package_dir
  artifacts/build/20261127-v55-input-probe/candidate-r4

package_id
  e50c2ecd4b600556

bundle_sha256
  e1938185b43f1bae2a66697270f0dc5597b0212e3fb90897308222a513cbab3e

hook_sha256
  dda8460d5ee720a5622c656942bdda7ed2f4f1d6747fd9a6a9f8bc59ad5e7cd0

monitor_sha256
  4ca4f5d5c807d2e4e881a5a3edc535011eb0ef1ee1896f94f97ad2cf68f5d5bb

ui_sha256
  b2035a07b61177375c319e8e80a9710557618d6f9ce8f96e4b7248839b4be1de
```

独立终审由 `/root/v55_final_audit_agent_five` 从零完成，结论为
`PASS_WITH_LIMITATIONS`，无新的确定性崩溃路径。报告：

```text
artifacts/build/20261127-v55-input-probe/FINAL-AUDIT.md
```

终审确认：

- 三个入口 RVA/prologue/Thumb 位正确。
- `callback_panel` 的 PC 相对 `r6` guard literal 已正确重定位。
- `createEvent` 使用 10 字节入口 detour，原 `+10 operator new` 保留。
- `pushFilterEvent` 未跳过 PC 相对加载。
- tar 相对 v50 只改变 hook、prepare、runtime，UI 逐字节未变。
- 普通 hook 仍为 `2effbfc3cef671ab3d2667df4a17d27484cc9c1b1f7cd77d226b1604e1abeafc`。

### 35.3 实机部署

2026-11-27 23:46（Asia/Shanghai）完成部署：

```text
Uploading 178606 B (3721 chunks)
Verified up.b64: 3721 lines / 241865 B
V3_CLITE_DEPLOY_OK package=e50c2ecd4b600556 version=V4.1-SLEM-hany
```

日志：

```text
artifacts/logs/20261127-v55-input-probe/deploy-20261127-234126.txt
```

当前状态为 `INSTALLED_PENDING_MANUAL_COLD_BOOT`。相机已回到
`054c:0ca8`，USB/IP 已解除共享。

### 35.4 冷启动后的第一轮测试

只允许先测试真实物理 Center：

1. 拔 USB、拔电池等待 10 秒，再装电池冷启动。
2. 确认第三方 UI、第一层和第二层触控正常。
3. 接入服务模式并启动 v55 monitor。
4. 等待 `MTF2_INPUT_STATE inputdiag=1 iinstall=0`。
5. 进入原生 MENU 第三层“伽马显示辅助”。
6. 第三层不要触摸选项，只按一次物理 Center。
7. 观察显示值、弹层和重启后持久化状态。
8. 保存 monitor 日志。

如果物理 Center 也不提交，停止按键注入方向，转向 popup 业务 action 和
真实属性 setter。

## 36. v56–v65 交接（2026-11-28）

本节补齐此前没有写入交接文档的 v56–v65。当前产品源码基线已经回滚到
v62；v63–v65 只保留为失败证据，不得作为下一版基础。

三个冻结 UI 文件始终未因这些 hook 实验而修改：

```text
camera/film_menu.c
camera/film_native_view.c
camera/native_film_ui_trial3.c
```

### 36.1 固件 RVA 纠错

本地固件符号和运行时对象确认了以下接口：

| RVA | 符号 | 语义 |
| --- | --- | --- |
| `0x007c6bba` | `CmnViewSettingNode::getSubItemByIndex(int, CmnViewSettingNode**)` | 按原始 child index 取子节点 |
| `0x007c6bc6` | `CmnViewSettingNode::getSubItemBySRNum(int, CmnViewSettingNode**)` | 按逻辑 `SRNum` 取子节点 |
| `0x007c6c16` | `CmnViewSettingNode::getIndexSelectedItem(int&)` | 读取当前选中索引，是 getter |
| `0x007c70da` | `CmnViewSettingNode::setItemSelectedByIndex(int)` | 设置节点选中索引 |

v56 修正了旧代码把 `0x007c6bc6` 当普通 index lookup、把
`0x007c6c16` 误作 setter 的问题。之后任何弹层改动都必须保留这条区分。

### 36.2 版本演进

| 版本 | 主要变化 | 结果和结论 |
| --- | --- | --- |
| v56 | 改用 `getSubItemByIndex` 和真实 setter，验证 selected index | QEMU 中伽马辅助可移动单选标记，外部关闭能保留显示值 |
| v57 | 移除合成事件的提交方向，只走原生事件路径 | 避免继续使用 v52 的 `EventManager::push` 风险 |
| v58 | 按 `PAS_MenuListPopup` / `PAS_MenuPopup` 分派；AF1 区分节点总数和物理可见行 | 独立审计为 `ALLOW_FLASH_WITH_LIMITATIONS`；AF1 基本可用 |
| v59 | popup 使用节点选项映射并继续处理 AF1 | 作为 v60 的中间实验 |
| v60 | `MTF2_MAX_NODE_ITEMS=64`，过滤不可选节点，物理行映射到逻辑选项 | 修复语言 33 项被旧 6 项上限截断；AF1 基本修复 |
| v61 | 尝试按可选值构造 popup 项 | 仍不能解决普通弹层的业务值提交 |
| v62 | 用全节点 `SRNum` 构造唯一逻辑选项序列；JPEG 的 1/4/7 占位节点映射到 24M/12M/6M | 当前回滚基线；多数普通设置改善，但仍有关键缺陷 |
| v63 | 重新尝试原作者 `apply_popup(view)` 提交 | 仍未持久化，不能作为修复 |
| v64 | 继续逻辑选项和提交路径实验 | 不能持久化；行为不稳定 |
| v65 | 增加 view 查找回退，并混入 `apply_popup(view)` | 大面积退化为“能选中不能切换”，已放弃 |

当前根目录不应再生成新的 `build-*` 或 `a6400-*` 产物；实验记录继续放在
`artifacts/build/<日期>-<版本>/`。

### 36.3 v62 当前产物

当前 QEMU hook：

```text
artifacts/build/20261128-v62-popup-srn-list/hook-qemu-r1/a6400-mtf2-hook.so
bytes  = 23304
SHA256 = a2e9e2ce004af83287392090bac4603ea370f973996ab0b1079c9bfd359c87be
```

回滚验证目录：

```text
artifacts/build/20261128-v62-rollback-verify/hook-qemu/a6400-mtf2-hook.so
SHA256 = a2e9e2ce004af83287392090bac4603ea370f973996ab0b1079c9bfd359c87be
```

源码在 WSL 中重新编译后与上述 V62 hook 逐字节一致。30 项聚焦测试通过：

```bash
cd /mnt/d/Data/Work/Project/A6400-Extra-Menu
python3 -m unittest -q \
  test_mtf2_hook_ports.py \
  test_mtf2_firstlayer_package.py \
  test_mtf2_node_vtbl_package.py \
  test_mtf2_module_suffix.py
```

这只是主代理回归和二进制一致性验证，不等同于独立生产审计。V62 若要实机
交付，仍必须由全新子代理重新独立审计；不能引用 V58 的审计结论。

生产 6-tab hook 与 QEMU 7-tab hook 必须分开构建，不能把 QEMU 的 7-tab
产物当作实机包。

### 36.4 v62 已观察到的行为

以下结果来自 QEMU 人工测试，属于运行时观察，不是 stock 固件结论：

已改善或正常：

- 场景选择
- 拍摄模式
- 曝光补偿
- 闪光模式
- 闪光补偿
- 照片效果
- 图片配置文件
- 长列表滚动和外部返回路径中的多数情况
- AF1 页面的主要选项和左右翻页在 v58/v60 后基本可用

仍存在：

- JPEG 影像尺寸：24M 可选；12M/6M 的高亮状态与业务值提交不稳定。
- JPEG 影像尺寸 12M：原生方向键移动到 12M 后也无法可靠保存。
- 创意风格：可以打开第三层，能选中但退出后不保持。
- 文件格式：AVCHD 可以选中并保持，但会出现重复 AVCHD 和空选项。
- 记录设置：可能选中并保持，但可能出现大量空选项。
- 语言：能选中但不保持。
- 个别派生节点仍需按 `_getSubNode()` 返回树判断，不能把所有
  `CmnViewSettingNode` 子类当成同一种布局。

不要把“高亮移动”误报成“设置已提交”。至少应分别检查：

```text
视觉行号
SRNum
原始 children index
pnode selected index
popup top
popup hlt
Params/Event 的确认结果
模型值是否改变
退出后是否保持
冷启动后是否持久化
```

### 36.5 v62 QEMU 现场

当前 V62 QEMU 运行在：

```text
http://127.0.0.1:8650/
run: artifacts/qemu-a6400/20261128-local-image-boot/run-021
serial: artifacts/qemu-a6400/20261128-local-image-boot/run-021/serial.log
```

最新已确认的映射：

```text
UI RX      0d710000
hook RX    0d729000
hook RW    0d72e000
diag       0d72e068   (按 V62 的 +0x5068；仅在该构建/布局有效)
```

Panel 请求必须带：

```text
X-Camera-Panel: 1
Origin: http://127.0.0.1:8650
```

按键仍为：

```text
/press/disp      向上
/press/exposure  向下
/press/drive     向左
/press/iso       向右
/press/center    确认
/press/menu      菜单/返回
```

当前页面停在“影像质量/影像尺寸1”，文件格式为 `RAW&JPEG`，JPEG
影像尺寸显示 `S: 6.0M`。曾尝试用物理按键下移到“JPEG 影像尺寸”并按
Center，但该次等待窗口内没有看到弹层打开；这只说明该次按键/时序没有形成
可用证据，不能据此断言 stock 固件不允许该操作。

本轮整理新增的只读截图：

```text
artifacts/analysis/20261128-v62-jpeg12-firmware/current-lcd.png
artifacts/analysis/20261128-v62-jpeg12-firmware/jpeg-popup-physical-key.png
```

### 36.6 JPEG 12M 的关键未决问题

必须先把以下两种情况分开：

1. **stock 固件限制**：当前为 `RAW&JPEG` 时，业务层是否允许选择 12M；
2. **V62 hook 错误**：hook 把视觉行、SRNum、raw child、selected index
   混用，导致业务层拿到错误选项。

已知 JPEG popup 的实时节点不是连续三行：

| 原始行 | SRNum | state | 界面含义 |
| ---: | ---: | ---: | --- |
| 1 | 1 | 1 | 24M |
| 2 | 2 | 0 | 空占位 |
| 3 | 3 | 0 | 空占位 |
| 4 | 4 | 2 | 12M |
| 5 | 5 | 0 | 空占位 |
| 6 | 6 | 0 | 空占位 |
| 7 | 7 | 3 | 6M |
| 8 | 8 | 0 | 空占位 |
| 9 | 9 | 0 | 空占位 |

因此物理屏幕第 2 行对应原始 child 4，不应直接假定为 child 2。
后续验证必须同时记录：

- 文件格式究竟是 `RAW`、`JPEG` 还是 `RAW&JPEG`；
- 方向键从 24M 移到 12M 前后的 `pnode + 0x18` selected index；
- 12M child 的 `SRNum` 和 `state`；
- Center 前、Center 后、popup 关闭后和冷启动后的模型/Backup 值；
- 是否经过 `InputService::callback_panel -> createEvent ->
  pushFilterEvent`，而不是只看到 hook 自己合成的事件。

### 36.7 不要再继续的路径

- 不要重新启用 v63/v64/v65 的 `apply_popup(view)` 组合。
- 不要重新使用 v52 的 `0x15010052`、`0x15010102` 或
  `EventManager::push()` 作为“按键等价物”。
- 不要只凭一次 QEMU 触摸高亮或一次截图判为提交成功。
- 不要把 QEMU 7-tab hook 装入实机 6-tab 包。
- 不要在未确认 stock 行为前，用改 hook 的方式“修”JPEG 12M。

### 36.8 恢复后的下一轮顺序

在获得新的明确测试授权后，按以下顺序继续：

1. 对当前 V62 QEMU 使用真实物理按键完整复现 JPEG 弹层，并记录节点状态。
2. 用同一份本机固件启动不带第三方 hook 的 stock QEMU，验证 RAW&JPEG、
   JPEG、RAW 三种上下文下 12M 是否可选、是否保持。
3. 反汇编 `viewUnified2.so + 0x00212ca4`、`PAS_MenuPopup` 私有确认
   `0x005a5ab2`、`PAS_MenuListPopup` 确认 `0x005b038a`，确认参数、
   `top/hlt`、`menu+0x1fc` 和 popup 事件之间的关系。
4. 分别抓取 JPEG、文件格式、创意风格、记录设置、语言的原始 child 表和
   `_getSubNode()` 返回树。
5. 只在静态证据和 stock 对照都支持后修改 hook。
6. 先通过 QEMU 全部回归，再生成生产 6-tab 包。
7. 由全新的独立子代理审计生产包；通过后才允许实机刷入和冷启动测试。

## 37. 当前停手点

截至本节，当前工作只完成了：

- 回滚到 V62；
- 验证源码可重建同一 QEMU hook；
- 记录 V62 已改善项和残余问题；
- 记录 JPEG 12M 的节点/索引疑点；
- 归档本轮只读截图。

没有在本轮继续修改 UI、构建新刷机包、刷入实机或改变相机状态。

