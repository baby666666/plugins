# iKuai plugins

插件源码位于 `plugins/`，由 `build.py` 统一生成 IPK 安装包和插件索引。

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

目前插件库包含 29 个已有插件和 1 个扩展存储设置工具。原有 29 个插件的上游版本、兼容性处理及验证范围见
[插件版本核对表](docs/upstream-versions.md)。更新文件的来源和 SHA-256
记录在 [upstream-lock.json](upstream-lock.json)。

提交前可运行兼容性与文件校验：

```sh
python -m unittest discover -s tests -v
python tools/verify_upstream.py
```

## 发布

仓库仅保留 `main` 分支。推送插件源码、构建脚本或发布工作流的变更后，GitHub Actions 自动构建并直接部署到 GitHub Pages，无需 `gh-pages` 分支。也可手动运行发布工作流。

Ttyd 支持 x86_64，管理页面入口为 `plugins/Ttyd/html/index.html`。
