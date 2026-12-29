# iKuai plugins

插件位于 `plugins/`，由 `build.py` 统一构建或原样复制 IPK 安装包，并生成插件索引。

插件源地址：<https://baby666666.github.io/plugins/plugins.json>

## 插件市场手动选择扩展分区

在 NativeRouting 3.7.27 x64 的插件市场 2.0.5 中刷新软件源，安装 **扩展存储设置 2.0.0**，然后重新打开插件市场。
右侧 **扩展存储空间 → 点击这里设置** 可列出分区和可用容量。启用后可点 **更换分区**。
左侧内置存储仍显示日志分区。安装和刷新不会自动选盘，只有点击 **确认切换** 才会迁移已有安装包并更新后续安装目录。
切换前请备份数据并停止 AList，切换后请保持数据盘在线。

详见[选盘规则、迁移范围和检查方法](docs/storage-move.md)。

## 构建

使用 Python 3.11 或更新版本：

```sh
python build.py plugins build
```

安装包生成于 `build/ipk/`，插件索引为 `build/plugins.json`。

目前插件库包含 29 个已有插件、1 个扩展存储设置工具及 mitmcap 主程序与菜单入口两个预编译包。原有 29 个插件的上游版本、兼容性处理及验证范围见
[插件版本核对表](docs/upstream-versions.md)。更新文件的来源和 SHA-256
记录在 [upstream-lock.json](upstream-lock.json)。

提交前可运行兼容性与文件校验：

```sh
python -m unittest discover -s tests -v
python tools/verify_upstream.py
```

## 发布现成 IPK

`plugins/mitmcap/` 保存用户提供的 `mitmcap_1.1.3-1_x86_64.ipk`。
`plugins/luci-app-mitmcap/` 保存配套菜单入口 `luci-app-mitmcap_1.1.3-1_all.ipk`。
两个包分别原样发布；菜单入口需配合主程序使用。
各自的外部 `metadata.json` 使用 `prebuilt` 映射声明每个架构对应的包文件，
`logo.png` 仅用于插件市场列表。构建时按市场约定命名复制包文件，
并将条目加入 `plugins.json`，不解包、不执行、不重新打包。

两个包的名称、版本 `1.1.3-1` 和架构（主程序为 `x86_64`，菜单为 `all`）取自上传文件名，
作者未提供；仅核对整包 SHA-256 以确保上传与发布文件一致，未检查包内内容或验证设备安装兼容性。
在 x86_64 设备的插件市场刷新上述插件源后可找到两个条目；先安装主程序，再安装菜单入口。

## 发布

仓库仅保留 `main` 分支。推送插件源码、构建脚本或发布工作流的变更后，GitHub Actions 自动构建并直接部署到 GitHub Pages，无需 `gh-pages` 分支。也可手动运行发布工作流。

Ttyd 支持 x86_64，管理页面入口为 `plugins/Ttyd/html/index.html`。
