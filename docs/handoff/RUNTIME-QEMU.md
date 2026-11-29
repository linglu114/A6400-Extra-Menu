# QEMU 运行时与诊断

更新时间：2026-11-28

## 1. 当前定位

本项目使用从本机相机提取的固件镜像和固件库做 QEMU 验证。QEMU 是回归环境，
不能替代实机冷启动。

最近一次 V62 运行：

```text
http://127.0.0.1:8650/
artifacts/qemu-a6400/20261128-local-image-boot/run-021
```

是否仍在运行必须先检查，不要直接再开第二个实例。

## 2. 启动位置与输入

研究环境：

```text
_research/sony-a6400-research/qemu-a6400/tools/rear_panel.py
```

最近的 WSL 进程使用：

```text
A6400_QEMU_DIR=/home/builder/sony-a6400-qemu-11.1.3-touch-fresh
A6400_TIMING=-icount shift=0,sleep=off
SUBMICRO_FRAMES=<workspace>/artifacts/qemu-a6400/20261128-local-image-boot/submicro-frames-powered.bin
SUBMICRO_FRAMES_SHA=7dfdd07a5b9292ec20187c934663f39bc470718372d33a4d9e2a7872fbc664c2
```

QEMU 使用 `-icount shift=0`，单实例可能占满一个 CPU 核。不要无必要并行启动多个。

## 3. Panel HTTP API

所有请求必须带：

```text
X-Camera-Panel: 1
Origin: http://127.0.0.1:<port>
```

常用端点：

```text
GET  /lcd.png
POST /press/<key>
POST /touch
GET  /emu
POST /emu/pause
POST /emu/resume
POST /emu/restart
```

按键：

```text
/press/disp      向上
/press/exposure  向下
/press/drive     向左
/press/iso       向右
/press/center    确认
/press/menu      菜单/返回
```

PowerShell 示例：

```powershell
$h = @{
  'X-Camera-Panel' = '1'
  'Origin' = 'http://127.0.0.1:8650'
}
Invoke-WebRequest -UseBasicParsing -Method Post `
  -Uri 'http://127.0.0.1:8650/press/center' -Headers $h
Invoke-WebRequest -UseBasicParsing `
  -Uri 'http://127.0.0.1:8650/lcd.png' `
  -OutFile 'artifacts\tests\manual\center.png'
```

HTTP 200 只表示 panel 接收请求，不代表相机完成业务处理。必须截图和/或读取内存。

## 4. 最近映射

V62 `run-021` 曾确认：

```text
UI RX      0d710000
hook RX    0d729000
hook RW    0d72e000
diag       0d72e068
```

这些地址仅对那次运行有效。重启后必须从 `/proc/<pid>/maps` 和新 diag 符号重新
定位。

## 5. 内存读取器

最近构建：

```text
artifacts/qemu-a6400/20261128-local-image-boot/run-011/bin/a6400-qemu-mem-reader.elf
```

重启后 `/tmp_bt` 不保留，需要重新上传。用法：

```text
a6400-qemu-mem-reader.elf <pid> ADDRESS
a6400-qemu-mem-reader.elf <pid> --dump START LENGTH
a6400-qemu-mem-reader.elf <pid> --find START LENGTH VALUE
```

示例中的 PID 148 只是某次 `im.elf`，不能跨启动假定不变。

## 6. 状态读取原则

每次触控/按键测试至少记录：

```text
action
hits
popup_open
pnode
pnode_vtbl
popup_total
popup_visible
popup_top
popup_hlt
popup_item
selected index
branch code
hit mask
```

测试设置提交时再加：

```text
动作前业务值
动作后业务值
关闭菜单后的业务值
冷启动后的业务值
```

## 7. Stock 对照

当前很多问题需要通过 stock QEMU 判断是原生限制还是 hook 回归。标准比较：

1. 相同本机镜像和固件库。
2. stock：不加载第三方 UI、不安装 V62 hook。
3. hooked：加载相同第三方 UI 和 V62 hook。
4. 两边使用相同文件格式、菜单层级、按键序列和等待时间。
5. 比较 UI、业务值和串口异常，而不是只比较截图。

QEMU 中物理键未响应也可能由时序或焦点造成，不能立即写成 stock 不支持。

## 8. 第三方 UI bootstrap

历史可复用目录：

```text
artifacts/build/20261128-v60-selectable-row-map/qemu-bootstrap/
```

包括：

```text
a6400-film-ui-v3-persist.so
a6400-install-persist.req
a6400-ui-load-guard-30s-32
```

guard 必须使用兼容相机旧 libc 的时间 ABI 构建：

```text
-D_FILE_OFFSET_BITS=32 -D_TIME_BITS=32
```

否则可能出现超大/错误时间。

## 9. 运行记录

每次 run 保留：

- `serial.log`
- 启动参数
- 注入 mod 的哈希
- 截图
- 关键内存/状态样本
- 测试操作序列
- 失败现象和是否重启

不要在旧 run 目录上覆盖新现场。

## 10. 资源纪律

- 先检查 8650–8659 是否已有实例。
- 默认只有一个 QEMU。
- 需要启动第二实例前说明原因并停止旧实例。
- 不连续轮询不变状态；先等待、必要时发 Windows 通知。
- 用户做人工点击时，先明确监测已就绪和允许操作的时机。

