# 构建、刷机与恢复

更新时间：2026-11-28

## 1. 环境

- Windows 终端使用 PowerShell 7。
- POSIX 工具、`cc`、`make` 和 ARM 编译在 WSL2 中执行。
- 开发环境根目录：`D:\DevEnv`。
- 产品目标：ILCE-6400 FW 2.00 江苏版。
- UI 三个冻结文件未经明确授权不得修改。

## 2. 构建类型

| 类型 | 用途 | 要求 |
| --- | --- | --- |
| production 6-tab | 实机候选 | 不允许 QEMU 7-tab 配置 |
| QEMU 7-tab | MOD Loader 实验 | 不能刷入实机 |
| input probe | 只读输入链观测 | 不执行合成提交 |

每次构建必须记录：

- 源码版本/关键文件哈希
- UI、hook、tar、manifest、bootstrap 哈希
- package id
- tar 字节数
- 生产/QEMU 类型
- 测试和审计状态

## 3. 新产物路径

```text
artifacts/build/<日期>-<版本或任务>/
artifacts/logs/<日期>-<任务>/
artifacts/analysis/<日期>-<任务>/
artifacts/qemu-a6400/<日期>-<任务>/run-NNN/
```

不要在仓库根目录创建新 `build-*` 或 `a6400-*.txt`。

## 4. V62 回滚验证

源码应能重建：

```text
artifacts/build/20261128-v62-rollback-verify/hook-qemu/a6400-mtf2-hook.so
SHA256 = a2e9e2ce004af83287392090bac4603ea370f973996ab0b1079c9bfd359c87be
```

聚焦测试：

```bash
cd /mnt/d/Data/Work/Project/A6400-Extra-Menu
python3 -m unittest -q \
  test_mtf2_hook_ports.py \
  test_mtf2_firstlayer_package.py \
  test_mtf2_node_vtbl_package.py \
  test_mtf2_module_suffix.py
```

测试通过只证明聚焦边界，不等同于实机验证。

## 4A. V62 实机写入记录

独立审计：

```text
artifacts/build/20261128-v62-flash-candidate/package-r1/FINAL-AUDIT.md
verdict = ALLOW_FLASH_WITH_LIMITATIONS
package = c688494f1134e33f
```

部署日志：

```text
artifacts/logs/20261128-v62-flash-candidate/deploy-package-r1.log
V3_CLITE_DEPLOY_OK package=c688494f1134e33f
```

冷启动后诊断：

```text
artifacts/logs/20261128-v62-flash-candidate/postdeploy-diag.txt
FILM_LOCAL_BOOT_BEGIN package=c688494f1134e33f
FILM_RUNTIME_READY initial_enabled=0
```

实机结果：包正常启动，但第三层触摸选中后退出/重开不保持。该包只证明
部署和启动边界，不能作为触摸提交成功版本。

当前候选哈希：

```text
manifest af190a0f818ee83dd402683f8419b42271afa8caa542d831e862607dba2b8b5d
bootstrap c68527902235d71f54c0aa18902d7aef20be210611eb045a8a8e4ba20f0e7b37
tar      42fe269d6de8ffa52fca4879182950a8525e631caeba47f4474bba1ef16bf33b
hook     4424d943e375978692ba01ce6247882753fd9630e83dd18c7b44e168f6c69ce6
UI       a1d888a4a8d8b2f25e0ca29d7ff216cb42cf70fb40489f494dacab50722be3e6
```

## 4B. V66 业务模型提交候选

源码改动：

```text
camera/mtf2_native_touch.h
test_mtf2_hook_ports.py
```

唯一运行时假设：在弹层行设置之后、原生确认之前调用
`CmnSettingNodeUtil::setValueToModel(view + 0x15c)`，补上业务模型写入链。
冻结 UI 源码没有修改，编译后 UI 与 V62 逐字节相同。

独立审计：

```text
artifacts/build/20261128-v66-model-commit/package-r1/FINAL-AUDIT.md
verdict = ALLOW_FLASH_WITH_LIMITATIONS
package = 9e5238e01dcd252d
```

部署日志：

```text
artifacts/logs/20261128-v66-model-commit/deploy-package-r1.log
```

注意：该日志实际停在服务模式连接超时，不含 deploy success。V66 确实运行的
证据来自物理启动现场日志；这份失败部署日志不得被引用为部署成功凭据。

当前候选哈希：

```text
manifest ae201f10a5846a30f29b3ce7e903e7137d70e247ef47219a5902407d2caf7e0f
bootstrap cc53a879176538fb1397ca5cfbc8fb936739231ff7ffafc96739b1af25c8f3dc
tar      692b3333b04c938d0c423ece33c80fe941165e4a4c3ea78a62976605975c047c
hook     39f14ca9609cc49d0289ea9fba31dddce09e34e1446ad1b9d78423b0deac6975
UI       a1d888a4a8d8b2f25e0ca29d7ff216cb42cf70fb40489f494dacab50722be3e6
```

实机结果：V66 的 `DRO/Auto HDR: 自动 -> 关` 不生效。根因是
`view+0x15c` 被错误当作 `CmnSettingNodeUtil`；该槽位实际是菜单逻辑索引。

## 4C. V67 原生模型提交候选

唯一变量：选中 child 后调用固件原生 helper
`viewUnified2.so RVA 0x0020b580(view,node,item)`，不再使用
`setValueToModel(view+0x15c)`。冻结 UI 未重建。

```text
package      d27ad110c13da8a3
tar bytes    132858
tar sha256   bb2ffba05f9c0c61be239eb17f99efded9505465a65b43ddb77dda336d903698
manifest     1110db1f6c275441e15739bed871c99375b68491065bccf176e4ca0ce4811c20
bootstrap    de90eb9c2c85d85ea5b0a9e0d4d342857d26b06f10ab828355a1887be8a522dd
hook         ceeb79ae1b0f713fc189194340606013538fbaa2559f88a60dd772fa31ae327e
UI           a1d888a4a8d8b2f25e0ca29d7ff216cb42cf70fb40489f494dacab50722be3e6
```

独立审计：

```text
artifacts/build/20261128-v67-native-model-commit/package-r1/FINAL-AUDIT.md
verdict = ALLOW_FLASH_WITH_LIMITATIONS
report sha256 = b49adcc3533e67f90980448aa26f7893c11dd56208e9d43c8e42b2b9879ca4b8
```

部署日志：

```text
artifacts/logs/20261128-v67-native-model-commit/deploy-package-r1.log
V3_CLITE_DEPLOY_OK package=d27ad110c13da8a3
```

部署成功不等于冷启动或设置保持成功。下一步必须拔 USB、关机、取电池至少
10 秒，冷启动后先测 DRO“自动 -> 关”。

## 4D. V68 r2 View 回退诊断候选

唯一变量：保留 v67 的 `0x0020b580(view,node,item)` 模型提交，在主路径失败后
只扫描包含当前 `menu` 的同一可写映射，寻找并通过完整 guard 验证
`ViewSettingMenu`。生产 6-tab，三个冻结 UI 源码未改。

```text
package      4f76eba3337b2548
tar bytes    133451
tar sha256   c787d9fea51a1d5778f70b51e3bf83c99b3a8ef815bce966a71d77db4580df35
manifest     cc882f36cce0326f1aa11971bc0946d25ccf3f189b7ea421bc4ec181ac99fde2
bootstrap    2e696346b1c19d52d37c7c9b40ab0d051433b93ec037fe5b4f0281b722a63ac9
prepare      d8e7f8529b0af64a2ea2c364f49e066298b0f50ee359a4806c0d039324d03a88
runtime      9063f6644bb37fa9b148280ca3c02348c62c55695db90071601b4c1b1e5f2a22
hook        3508d4c5e1f897dfbbf5c5ecb21d8c133eea3f084d8f23a6e17572f96adf48ab
UI          a1d888a4a8d8b2f25e0ca29d7ff216cb42cf70fb40489f494dacab50722be3e6
```

独立审计：

```text
artifacts/build/20261128-v68-view-cache-diagnostic/package-r2/FINAL-AUDIT.md
verdict = ALLOW_FLASH_WITH_LIMITATIONS
report sha256 = ed33bdc4fa4c24325ef32b2cea0d2ca43e36309e7c73f0706594c9a36e4bf059
```

实机部署：

```text
artifacts/logs/20261128-v68-view-cache-diagnostic/predeploy-diag.txt
artifacts/logs/20261128-v68-view-cache-diagnostic/deploy-package-r2.log
V3_CLITE_DEPLOY_OK package=4f76eba3337b2548 version=V4.1-SLEM-hany
deploy log sha256 = 713af5eb0c3921f3ffa8ee364ba2e3e1841810fda8ecd74cde54ef22c9d917fa
```

部署前只读诊断确认当时启动包为 v67 `d27ad110c13da8a3`，当前 boot tar 为
132858 字节。部署器随后逐成员校验并替换为 r2 的 133451 字节 tar。下一步必须
拔 USB、取电池至少 10 秒后冷启动，再回读 v68 启动包并测试 DRO。

## 4E. V69 View factory 捕获候选

唯一变量：精确 hook `ViewSettingMenuToInstance` factory，在原生函数返回后缓存
真实 `ViewSettingMenu*`。冻结 UI 未修改。

```text
package      f1b9e83358b97ea4
tar bytes    133668
tar sha256   18bdcf0d61955db9ca5772ef9b1c40bdab6f3872a513558ae81221c482eec850
manifest     e4e81bf36eb1320229702cbf7e206d05410f0e4c9b7f93e208dd0783a75e2156
bootstrap    2b00b5936e27cf55fc65a7395ecf747a04fde6c498b20fa300663ebfd6128bee
prepare      16528d1d7b0050541b065b529336a6c4b2e4cebd918026062c180f66105ea673
runtime      b3848e24ed88b3a911cd5f86629a7c084405a86fe0b053ceab7afbfa627facd6
hook         b1152a9d09ab4c00791ad2c782ce4f56655b14f2df3ea975d57928b3c2e0ea79
UI           a1d888a4a8d8b2f25e0ca29d7ff216cb42cf70fb40489f494dacab50722be3e6
```

独立审计：

```text
artifacts/build/20261128-v69-setting-factory/package-r1/FINAL-AUDIT.md
verdict = ALLOW_FLASH_WITH_LIMITATIONS
report sha256 = 327eccf2578566f2330817cfff284222da8746caf41b13430c5396a912094236
```

审计关键限制：加载器在首次自然触摸松手后安装 hook；如果
`ViewSettingMenuToInstance` 已在安装前调用，则缓存为空并回退到 v68 旧路径。

实机部署：

```text
artifacts/logs/20261128-v69-setting-factory/deploy-package-r1.log
V3_CLITE_DEPLOY_OK package=f1b9e83358b97ea4 version=V4.1-SLEM-hany
deploy log sha256 = 2d55afd2da0b814a78b685fd860fbc53a14fc4c6fa1bda87928ccf67889331fd
```

部署成功不等于冷启动或设置保持成功。下一步必须拔 USB、取电池至少 10 秒，
冷启动后回读 v69 package 并测试 DRO `关 -> 自动`。

## 4F. V71 r5 入口与横滑刷新候选

单项假设：普通点击已经能刷新；遗漏只发生在第二层直达入口和横滑时序。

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

独立审计：

```text
artifacts/build/20261128-v71-entry-swipe-refresh/package-r5/FINAL-AUDIT.md
verdict = ALLOW_FLASH_WITH_LIMITATIONS
report sha256 = d05a8b32cfdc3c98b0af3cbc1fd9b071d174a4d116c03268fded95f789e65c45
```

实机部署：

```text
artifacts/logs/20261129-v71-entry-swipe-refresh/deploy-package-r5.log
V3_CLITE_DEPLOY_OK package=7189f4f5bf6068a2 version=V4.1-SLEM-hany
deploy log sha256 = 439d8c3f2de86892532052928dcb14544732ba94cc1f183cc922949db5cce790
```

部署后相机恢复大容量存储。尚未冷启动；回滚点为 V70
`7dfc88b8b661410c`。冷启动必须先在不触摸的情况下验证 MENU 直达第二层
首帧值，再测试横滑后立即触摸。

## 5. 构建前检查

- 当前源码基线是否正确
- 三个 UI 文件是否未变
- stock 对照是否完成
- hook 入口、RVA、Thumb 位是否重新核对
- 是否引入新的危险事件或函数中部跳转
- 生产和 QEMU 是否分开
- 失败包是否保留

## 6. 刷机授权

以下动作必须有用户当前明确授权：

- 写相机分区
- 切服务模式
- 刷入 package
- 重启/强制断电
- USB 重新绑定或模式切换
- 写 SD 卡或格式化

“分析”只读，不自动包含上述动作。

## 7. 刷机前

1. 全新独立子代理审计当前 package。
2. 确认审计中的全部哈希与当前文件一致。
3. 确认生产 6-tab 包。
4. 确认恢复标记和回滚方案。
5. 确认电量、数据线和 USB 模式。
6. 明确本轮只验证哪些行为。

## 8. 恢复标记

```text
SD:/disable_hook
SD:/disable.txt
SD:/A6400/DISABLE
```

服务模式最后手段：

```sh
/bin/busybox touch /tmp/disable_hook
/bin/busybox sync
```

恢复后必须删除 SD 停用标记，否则后续第三方 UI 不会加载。

## 9. 冷启动验收

1. 确认部署日志中的 package id。
2. 回读关键文件哈希。
3. 拔 USB。
4. 关机并取电池至少 10 秒。
5. 冷启动并等待系统稳定。
6. 验证 UI 加载条件。
7. 测第一层、第二层、第三层。
8. 测设置退出保持和冷启动保持。
9. 检查无卡死、watchdog、OOM 和异常重启。

USB 重新枚举或脚本返回 OK 不能代替冷启动验收。

## 10. 失败处理

- 保留串口/监视器日志。
- 保留失败 package。
- 记录相机当时的 PID、屏幕、模式和 USB 状态。
- 不在脏会话中直接重复刷写。
- 优先冷启动回稳定状态，再继续只读诊断。

## 11. 版本回滚

回滚必须写清：

- 目标旧版本
- 对应 hook/tar/package 哈希
- 重新构建命令
- 回读哈希
- 是否冷启动验证

不能只复制一个同名 `.so` 并假定已经回滚。

