# 证据与日志索引

更新时间：2026-11-28

本文只索引证据，不复制日志正文。读取大日志时先按关键词定位或读取尾部。

## 1. 当前基线

```text
artifacts/build/20261128-v62-popup-srn-list/
artifacts/build/20261128-v62-rollback-verify/
```

V62 QEMU hook：

```text
artifacts/build/20261128-v62-popup-srn-list/hook-qemu-r1/a6400-mtf2-hook.so
SHA256 a2e9e2ce004af83287392090bac4603ea370f973996ab0b1079c9bfd359c87be
```

V62 实机生产候选：

```text
artifacts/build/20261128-v62-flash-candidate/package-r1/
package_id = c688494f1134e33f
production hook = 4424d943e375978692ba01ce6247882753fd9630e83dd18c7b44e168f6c69ce6
independent audit = ALLOW_FLASH_WITH_LIMITATIONS
```

实机日志：

```text
artifacts/logs/20261128-v62-flash-candidate/predeploy-diag.txt
artifacts/logs/20261128-v62-flash-candidate/deploy-package-r1.log
artifacts/logs/20261128-v62-flash-candidate/postdeploy-diag.txt
```

关键结果：实际启动 `c688494f1134e33f`；第三层触摸可高亮，但退出/重开
不保持，属于 `REFRESH_NO_PERSIST`。

V66 实机候选：

```text
artifacts/build/20261128-v66-model-commit/hook-prod/a6400-mtf2-hook.so
artifacts/build/20261128-v66-model-commit/package-r1/FINAL-AUDIT.md
artifacts/logs/20261128-v66-model-commit/deploy-package-r1.log
package_id = 9e5238e01dcd252d
independent audit = ALLOW_FLASH_WITH_LIMITATIONS
deployment log = service-mode connection timeout (no success code)
```

精确哈希：

```text
hook      39f14ca9609cc49d0289ea9fba31dddce09e34e1446ad1b9d78423b0deac6975
tar       692b3333b04c938d0c423ece33c80fe941165e4a4c3ea78a62976605975c047c
manifest  ae201f10a5846a30f29b3ce7e903e7137d70e247ef47219a5902407d2caf7e0f
bootstrap cc53a879176538fb1397ca5cfbc8fb936739231ff7ffafc96739b1af25c8f3dc
UI        a1d888a4a8d8b2f25e0ca29d7ff216cb42cf70fb40489f494dacab50722be3e6
```

V66 已运行这一事实由物理启动现场日志证明，不由上述失败部署日志证明。
用户实机复现：`DRO/Auto HDR: 自动 -> 关` 不生效。

V67 实机候选与部署：

```text
artifacts/build/20261128-v67-native-model-commit/
  hook-prod/a6400-mtf2-hook.so
  hook-rebuild/a6400-mtf2-hook.so
  package-r1/FINAL-AUDIT.md
artifacts/logs/20261128-v67-native-model-commit/deploy-package-r1.log
package_id = d27ad110c13da8a3
independent audit = ALLOW_FLASH_WITH_LIMITATIONS
deployment = V3_CLITE_DEPLOY_OK
```

```text
hook      ceeb79ae1b0f713fc189194340606013538fbaa2559f88a60dd772fa31ae327e
tar       bb2ffba05f9c0c61be239eb17f99efded9505465a65b43ddb77dda336d903698
manifest  1110db1f6c275441e15739bed871c99375b68491065bccf176e4ca0ce4811c20
bootstrap de90eb9c2c85d85ea5b0a9e0d4d342857d26b06f10ab828355a1887be8a522dd
UI        a1d888a4a8d8b2f25e0ca29d7ff216cb42cf70fb40489f494dacab50722be3e6
audit     b49adcc3533e67f90980448aa26f7893c11dd56208e9d43c8e42b2b9879ca4b8
```

V67 部署成功不是冷启动结论。用户明确要求本轮不使用 QEMU。

V66 DRO 错误对象根因：

```text
artifacts/analysis/20261128-v66-dro-object-mismatch/REPORT.md
```

结论：`view+0x15c` 是菜单逻辑索引，`view+0x16c` 是模型控制对象；
原生 helper 为 `0x0020b580(view,node,item)`。

V62 遗留问题复核：

```text
artifacts/analysis/20261127T204147Z-v62-legacy-review/
artifacts/analysis/20261128-v62-commit-rootcause/
```

根因复核报告：

```text
artifacts/analysis/20261128-v62-commit-rootcause/REPORT.md
```

结论：V62 只更新节点/弹层选择状态并投递 confirm 事件，没有调用
`CmnSettingNodeUtil::setValueToModel()` 对应的业务模型写入。

V68 r2 View 回退诊断候选与部署：

```text
artifacts/build/20261128-v68-view-cache-diagnostic/package-r2/FINAL-AUDIT.md
artifacts/build/20261128-v68-view-cache-diagnostic/package-r2/
artifacts/logs/20261128-v68-view-cache-diagnostic/predeploy-diag.txt
artifacts/logs/20261128-v68-view-cache-diagnostic/predeploy-diag.log
artifacts/logs/20261128-v68-view-cache-diagnostic/deploy-package-r2.log
package_id = 4f76eba3337b2548
independent audit = ALLOW_FLASH_WITH_LIMITATIONS
deployment = V3_CLITE_DEPLOY_OK
```

```text
hook      3508d4c5e1f897dfbbf5c5ecb21d8c133eea3f084d8f23a6e17572f96adf48ab
tar       c787d9fea51a1d5778f70b51e3bf83c99b3a8ef815bce966a71d77db4580df35
manifest  cc882f36cce0326f1aa11971bc0946d25ccf3f189b7ea421bc4ec181ac99fde2
bootstrap 2e696346b1c19d52d37c7c9b40ab0d051433b93ec037fe5b4f0281b722a63ac9
UI        a1d888a4a8d8b2f25e0ca29d7ff216cb42cf70fb40489f494dacab50722be3e6
audit     ed33bdc4fa4c24325ef32b2cea0d2ca43e36309e7c73f0706594c9a36e4bf059
deploy    713af5eb0c3921f3ffa8ee364ba2e3e1841810fda8ecd74cde54ef22c9d917fa
```

部署前诊断确认服务器上的启动版本为 v67 `d27ad110c13da8a3`。部署成功后相机
从服务模式恢复为 Windows 大容量存储 `054c:0ca8`；这不等同于冷启动验证。

V68 实机失败与 V69 factory 捕获候选：

```text
artifacts/logs/20261128-v68-view-cache-diagnostic/postdeploy-diag-r2.txt
artifacts/logs/20261128-v68-view-cache-diagnostic/monitor-read-v68-off-to-auto-r3.txt
artifacts/build/20261128-v69-setting-factory/hook-prod/
artifacts/build/20261128-v69-setting-factory/hook-rebuild/
artifacts/build/20261128-v69-setting-factory/package-r1/
artifacts/logs/20261128-v69-setting-factory/deploy-package-r1.log
artifacts/logs/20261128-v69-setting-factory/USER-RESULT.md
artifacts/logs/20261128-v69-setting-factory/posttest-diag-v69-r3.txt
artifacts/logs/20261128-v69-setting-factory/monitor-read-v69-current.txt
```

```text
package     f1b9e83358b97ea4
hook        b1152a9d09ab4c00791ad2c782ce4f56655b14f2df3ea975d57928b3c2e0ea79
tar         18bdcf0d61955db9ca5772ef9b1c40bdab6f3872a513558ae81221c482eec850
manifest    e4e81bf36eb1320229702cbf7e206d05410f0e4c9b7f93e208dd0783a75e2156
bootstrap   2b00b5936e27cf55fc65a7395ecf747a04fde6c498b20fa300663ebfd6128bee
audit       327eccf2578566f2330817cfff284222da8746caf41b13430c5396a912094236
deploy      2d55afd2da0b814a78b685fd860fbc53a14fc4c6fa1bda87928ccf67889331fd
user result 67a4e2c5e894b4e124f0c16721740762f2c4c6daee2b92f4e40bd5f59939a3b3
posttest diag ba2381080c4af71a0a6233d0ad773aea0b071c6e79a755b7bcf0a59df1b7be46
monitor read c216108d5fd949adda696c92491448d71bee3eb4e1e2314d1ac5c9bdf6b0ce0f
```

V68 冷启动确认 `4f76eba3337b2548`。真实 DRO 选择记录为
`pitem=2 pview=00000000 mstage=1`，表示 View 定位失败而模型 helper 未执行。
V69 已写入相机，部署器返回 `V3_CLITE_DEPLOY_OK package=f1b9e83358b97ea4`。
用户在该包刷入后确认 DRO `关 -> 自动` 生效。该证据是用户操作观察，
事后监视器另确认 factory cache 已建立并复用：
`pview=20a4bc10 pviewvt=15e67270 pvmode=1 mvsrc=3`。采样时
`mstage=0` 是因为最后动作是 `pbr=6` 原生取消，不是成功提交那一帧；
没有留下 `mstage=7` 的事件级日志。

V69 菜单显示/点击错位/动态树分析：

```text
artifacts/analysis/20261128-v69-menu-state-regressions/REPORT.md
artifacts/analysis/20261128-v69-menu-state-regressions/tools/disasm_arm_elf.py
```

本轮复核的现有日志：

```text
artifacts/logs/20261128-v69-setting-factory/posttest-diag-v69-r3.txt
artifacts/logs/20261128-v69-setting-factory/monitor-read-v69-current.txt
artifacts/logs/20261128-v68-view-cache-diagnostic/monitor-read-v68-off-to-auto-r3.txt
artifacts/logs/20261127-v49-thirdlayer-diag/
```

日志结论：V69 package/factory cache 已证实；归档 monitor 的 `ptop` 样本均为 0，
且没有成功点击时的 `mstage=7`，不能替代本轮语言/曝光/闪光等失败现场。

本轮新增文件哈希：

```text
79c9abba500fc9e25c7a3cd1290de0ca9a432373a53cc44c1558a40e6cd1794c
  artifacts/analysis/20261128-v69-menu-state-regressions/REPORT.md

d82366d7792a6f094618220f2f0f33590961eea60c005c58391036199facb33e
  artifacts/analysis/20261128-v69-menu-state-regressions/tools/disasm_arm_elf.py

cc60f9ef297a7e85e16ce4e1ec9fef39d2db0631f4d819846bf0a598ad08d103
  artifacts/analysis/20261128-v69-menu-state-regressions/LIVE-RESULTS.md

f700be3206e94285b8ecfa9de3ee5799107ace9f6dd2c50f154eaa97e9825777
  artifacts/analysis/20261128-v69-menu-state-regressions/tools/capture_monitor_log.py
```

上游对照：

```text
repo    ivica00/bionz-x-research
commit  cbc36578103b8f5ae401f96271f9887ab4500dab
file    mods/menu_touch_full/menu_touch_full.c
result  opt=top+r+1; menu+0x1fc=top+r; apply_popup(view)
```

V69 实机只读菜单采集：

```text
artifacts/analysis/20261128-v69-menu-state-regressions/LIVE-RESULTS.md
artifacts/logs/20261128-v69-menu-state-regressions/monitor-start-v69-live.txt
artifacts/logs/20261128-v69-menu-state-regressions/monitor-ready-v69-live.txt
artifacts/logs/20261128-v69-menu-state-regressions/monitor-interaction-v69-live.txt
artifacts/logs/20261128-v69-menu-state-regressions/pnode-52-v69-live.txt
artifacts/logs/20261128-v69-menu-state-regressions/creative-style-node-v69-live.txt
artifacts/logs/20261128-v69-menu-state-regressions/monitor-stop-v69-live.txt
artifacts/logs/20261128-v69-menu-state-regressions/monitor-verify-stopped-v69-live.txt
```

连续 monitor 日志：

```text
bytes  247284
SHA256 82a8749842f0feeb60c6c61ebce931ce780013898c272034d8c1a22d4e9c9388
```

采集辅助日志：

```text
299473663904af8d91c10c221ffea694a91ef84af7744872fe24d29783adbb15
  monitor-start-v69-live.txt

d651ee1e3bd36067d7600cdc1677268517c70ba1b60664936be2b00b5ac44007
  monitor-ready-v69-live.txt

0755e05f93479da2ffedef95303012f08675adea3e27af7a0d75e042f2bc689f
  pnode-52-v69-live.txt

d8890d4ebe3507c8a81ff71797334dc4edef4df46c9a7290e13033f6d583af36
  creative-style-node-v69-live.txt

b3af6dbf733d70f6ea394d63879a8a64707c696a96828185b26f7cc41138f6d9
  monitor-stop-v69-live.txt

e82aaf6baebb44b4c6e811cbd50ceca8e8fbb2fb9647cb73fe5c25c74f225da4
  monitor-verify-stopped-v69-live.txt
```

关键结果：CreativeStyle count91、Language total33 且 top 停在0/1、
ExposureCompensation ptop4、StillImageSize raw3 model failure。

### CautionConfig 动态表逐槽复核

```text
artifacts/analysis/20261128-v69-menu-state-regressions/CONTEXT-TABLES.md
SHA256 dbbc5f6def2bc36d9e11ec3de1a958b783309a11ab1584d6699c55a5c7c4a97d

artifacts/analysis/20261128-v69-menu-state-regressions/tools/dump_caution_tables.py
SHA256 e9c65337ee43ae61a341fee9e0dc737d53da75b04813beab148b568876b2dcd1

CautionConfig.so
SHA256 bfd1bd7bad0ab3478b894da5dbb51c15464b1bedc4201240ccb61cd743150ef7
```

结果：JPEG `StillImageSizeType21` 9 槽矩阵确认；MovieFileFormat Type06/07
都是 38 项且完全相同；MovieRecordingSetting 为 17 张表、8 到 33 项。

### V71 r5 入口与横滑刷新候选

```text
package      7189f4f5bf6068a2
tar sha256   9bd34ebaade071196214dfb0cf41e778336c9e6af2cdf9ca3e8f319fdb6618f4
hook sha256  d5191dbcecaca2e31afb3c02d0b930deb2635ae4cea4ad6c388ea216e0bf4043
UI sha256    a1d888a4a8d8b2f25e0ca29d7ff216cb42cf70fb40489f494dacab50722be3e6
```

```text
artifacts/build/20261128-v71-entry-swipe-refresh/package-r5/FINAL-AUDIT.md
SHA256 d05a8b32cfdc3c98b0af3cbc1fd9b071d174a4d116c03268fded95f789e65c45

artifacts/logs/20261129-v71-entry-swipe-refresh/deploy-package-r5.log
SHA256 439d8c3f2de86892532052928dcb14544732ba94cc1f183cc922949db5cce790
```

部署结果：`V3_CLITE_DEPLOY_OK package=7189f4f5bf6068a2`。冷启动和用户实机
首帧/横滑证据由用户观察确认：两者均能刷新成功，触摸基本可用；刷新视觉耗时
存在快慢波动。该证据为 user observation，不是事件级计时日志。

## 2. 历史 QEMU 证据

```text
artifacts/qemu-a6400/20261128-local-image-boot/
  local-libs/
  run-021/
    serial.log
    serial.serial.log
```

最近 V62 映射：

```text
UI RX      0d710000
hook RX    0d729000
hook RW    0d72e000
diag       0d72e068
```

跨重启无效。

## 3. JPEG 12M 新证据

```text
artifacts/analysis/20261128-v62-jpeg12-firmware/current-lcd.png
artifacts/analysis/20261128-v62-jpeg12-firmware/jpeg-popup-physical-key.png
artifacts/analysis/20261128-v62-jpeg12-firmware/jpeg-popup-physical-center.png
```

注意：

- 当前截图证明页面状态和当时画面。
- 物理 Center 未在等待窗口内打开弹层，不足以单独证明 stock 限制。

## 4. 第三层历史证据

```text
artifacts/build/20261127-v49-thirdlayer-diag/
artifacts/build/20261127-v50-derived-setting-node/
artifacts/build/20261127-v51-confirm-popup/
artifacts/build/20261127-v52-key-enter-commit/
artifacts/build/20261127-v55-input-probe/
```

v52 是危险失败证据，只用于观察，不作为实现基础。

## 5. v56–v65

```text
artifacts/build/20261128-v56-thirdlayer-index-confirm/
artifacts/build/20261128-v57-native-only-events/
artifacts/build/20261128-v58-popup-dispatch-af1/
artifacts/build/20261128-v59-nodeitems-popup-af1/
artifacts/build/20261128-v60-selectable-row-map/
artifacts/build/20261128-v61-popup-selectable-values/
artifacts/build/20261128-v62-popup-srn-list/
artifacts/build/20261128-v63-popup-apply-commit/
artifacts/build/20261128-v64-popup-logical-options/
artifacts/build/20261128-v65-popup-view-fallback/
```

## 6. 审计

```text
artifacts/build/20261128-v58-popup-dispatch-af1/candidate-r2/FINAL-AUDIT.md
```

V58 审计只对 V58 哈希有效，不能用于 V62 生产交付。

## 7. 研究资料

```text
_research/bionz-x-research/
_research/sony-a6400-research/
```

外部资料只用于提出假设；本机镜像和实机结果才决定最终行为。

## 8. 日志规范

- 不用 `Get-Content` 无界读取几十万行日志。
- 使用 `Select-String` 查关键词。
- 使用 `Get-Content -Tail` 看最近状态。
- 截取上下文后把必要片段写入新的分析记录。
- 不删除、不覆盖失败日志。
- 日志中出现序列号、照片、证书、密钥或原始内存时按私有数据保护。

