# Xiaomi Pad 7（UKE 8GB+256GB）macOS 种子 / vendor_boot 云端构建

这个仓库是一个 **GitHub Actions 工作流**：不需要你自己的 Mac，在 GitHub 提供的 `macos-15-intel` 运行器上，把 [yunbim/UniXNU-uke-macos](https://github.com/yunbim/UniXNU-uke-macos) v0.1.0 发布版 `vendor_boot` 内置的 **108 GiB** 种子扩成 **220 GiB**，再重打包出 `vendor_boot_uke_220gib.img` 并上传为可下载的 Artifact。

> **重要：** 原项目只发布了 8GB+128GB（108 GiB Data）的版本。本工作流生成的 220 GiB 版本是按其分区预算推算的 **8GB+256GB 候选镜像，没有在真机上验证过**。工作流只负责构建，不会连接或刷写你的设备。刷机前请自行决定是否承担变砖/数据清空风险。

## 它做了什么

1. 固定到 `yunbim/UniXNU-uke-macos` 的提交 `7486a3aeccd58f4cda8c1e7701895e18d2908b03` 与 `UniXNU/UniXNU` 的提交 `e839161d2405ef2fcb4bea26ba72e6203aabc1bf`。
2. 下载 v0.1.0 的 `boot_uke.img` 与 `vendor_boot_uke.img`，校验官方 SHA-256。
3. 从发布版 `vendor_boot` 解包出 FAT，再用 `mcopy` 取出里面已有的 108 GiB `scratch-data.img`（packed `.dbr`）。
4. 用上游 `seed-data-grow.py` 在 macOS 运行器里调用 `diskutil apfs resizeContainer` 把它扩到目标大小。
5. 用移植项目的 `repack-payload.py` 把新种子放回 `vendor_boot`，重新提取嵌入的种子并逐字节比较，最后生成 `SHA256SUMS` 和 `BUILD-INFO.txt`。

不需要 Apple IPSW，也不需要本机 macOS；**APFS 扩容这一步仍然实际运行在 GitHub 的 macOS 运行器上**。纯 Windows/Linux 本机没有可靠的替代实现：`diskutil apfs resizeContainer` 是 macOS 专有工具，Linux 的 `apfsprogs` 写出的容器可能被 Apple APFS 驱动拒绝。

## 为什么是 220 GiB

根据本机已备份的分区表，8GB+256GB UKE 的 `userdata` 分区是 **241,617,055,744 字节**（约 225 GiB）。种子需要的空间不只是逻辑大小：

```text
APFS pages      = GiB × 1024³ ÷ 4096
bitmap pages    = ceil(pages ÷ (8 × 4096))
种子占用        = (1 + bitmap pages + pages) × 4096
需要空间        = 种子占用 + 1 GiB 日志保留 + 4 MiB guard
```

目标 220 GiB 时需要约 **221.011 GiB**，还剩约 **4.013 GiB** 安全余量；223 GiB 只剩约 1 GiB，224 GiB 几乎贴着上限。因此工作流默认 220 GiB，并把允许范围限制在 **109–220 GiB**。这是保守的工程估算，不是小米或 UniXNU 官方对 256GB 的认证。

这里的预算按当前 `yunbim` 发布包的实际布局计算：系统根组件 `kernel.macho.vroot` 在 `vendor_boot` 的 payload 里，安装步骤只刷写 `boot_a/b` 与 `vendor_boot_a/b`，不会另刷一份独立的 `userdata-root.img`。因此没有像上游通用 `--auto` 算法那样再扣除一份独立的 userdata 根镜像；如果以后项目改用独立 `userdata-root` 布局，必须重新按根镜像大小计算，不能直接沿用 220 GiB。

## 使用方法

### 1. 把本目录放到 GitHub 仓库

在 GitHub 新建一个空仓库（例如 `uke-macos-256g-actions`；公开仓库使用标准运行器通常不占私有额度，私有仓库会消耗你的 Actions 分钟数，以你的 GitHub 计费设置为准）。然后在本目录执行：

```bash
git init -b main
git add .
git commit -m "Add UKE 8+256 macOS seed workflow"
git remote add origin https://github.com/<你的用户名>/uke-macos-256g-actions.git
git push -u origin main
```

也可以直接用 GitHub 网页上传本目录中的 `.github/workflows/build-uke-vendor-boot.yml` 和 `scripts/extract_seed.py`；`.github` 目录名保持原样。

### 2. 运行工作流

打开仓库的 **Actions → Build UKE 8+256 vendor_boot → Run workflow**，`grow_gib` 保持默认 **220**，运行即可。整个流程可能需要数十分钟，主要耗时在 macOS 运行器编译 EDK II `TianoCompress`、Homebrew 安装 `mtools` 和 APFS 扩容。

### 3. 下载产物

运行成功后，在该次运行页面底部的 **Artifacts** 下载：

```text
uke-256g-vendor-boot-220gib
```

压缩包内包含：

```text
boot_uke.img                       # 与发布版一致，SHA-256 已校验
data-seed-220gib.dbr               # 220 GiB 逻辑大小的 packed seed
vendor_boot_uke_220gib.img         # 重打包后的 UKE vendor_boot（96 MiB）
SHA256SUMS                         # 以上三个文件的 SHA-256
BUILD-INFO.txt                     # 源版本、运行器与警告
seed-report.json                   # 增长后种子的 packed_ramdisk 校验元数据
```

产物保留 14 天（由工作流设置）。GitHub 官方自带的 `macos.yml` 默认只上传日志，所以不能直接下载种子；本工作流专门把镜像和 seed 上传为 Artifact。

### 4. 刷入前务必确认

本工作流 **没有** 自动刷机。确认你理解并接受以下条件后再自行操作：

- 适用设备为 Xiaomi Pad 7 / POCO Pad X1 `uke`、**8GB RAM + 256GB 存储**，当前系统基线为 `OS4.0.5.0.XOZCNXM`；其他内存/存储版本、其他地区固件（如 Global）不应直接使用。
- 首次启动 macOS 会重新初始化 Data 卷，**清空原有 Android 用户数据**；按上游说明会刷写 `boot_a`、`boot_b`、`vendor_boot_a`、`vendor_boot_b` 并切到 A 槽，**没有 Android 双启动**。
- 刷前先备份自己的 `boot_a/b`、`vendor_boot_a/b` 或准备对应区域的官方 Fastboot ROM，以便回退；不要刷 `vbmeta`、`super`、`userdata`、`dtbo`、`modem` 等分区，不要在自定义系统可启动时重新锁定 bootloader。
- 先完成基础校验：解压后核对 `shasum -a 256 -c SHA256SUMS`，确认 `fastboot getvar current-slot` 与设备信息。上游 README（[项目仓库](https://github.com/yunbim/UniXNU-uke-macos)）给出了通用刷入/回退步骤；把其中的 `vendor_boot_uke.img` 换成本工作流生成的 `vendor_boot_uke_220gib.img`。
- 如果首次启动卡在初始化、扩容后无法挂载 Data、或出现分区/存储异常，不要强制刷写 GPT 或锁回 bootloader；回到 fastboot 恢复自己的原厂 `boot` / `vendor_boot` 备份或刷回完整官方 Fastboot ROM。

## 已知限制

- 这是第三方、单人维护、刚发布不久的移植项目。原仓库发布 manifest 明确标注清理后未重新做真机回归（`hardware_retested_after_cleanup: false`），本工作流又额外改动了种子大小，因此 256GB 版本需要你自己承担首次验证风险。
- 上游脚本里的“Data seed 身份”与 APFS 容器 UUID/大小相关；从 108 GiB 扩到 220 GiB 会得到新的种子与存储身份，这是预期行为，但意味着不能把它当作原 108 GiB 种子的等价替换。
- 工作流固定了源码提交和发布资产哈希。如果上游删除 v0.1.0 资产、改写 tag 或 `macos-15-intel` 运行器镜像变化，构建可能失败；此时不要盲目改成未验证的 `main`，应先重新审查差异。

## 本地检查

在 Windows 或任意有 Python 3 的机器上可以检查脚本语法：

```powershell
python -m py_compile scripts/extract_seed.py
```

工作流 YAML 可在推送到 GitHub 前用 `actionlint` 检查；真正的 macOS 命令只能在 GitHub Actions 或另一台 Mac 上执行。

本交付在本地已通过 `actionlint` + `shellcheck` 检查，并用模拟的 `vendor_boot` / `.dbr` 数据验证了 `extract_seed.py` 的提取、预期容量校验与失败清理逻辑。真实发布镜像的提取、APFS 扩容、重打包和真机启动尚未执行验证。
