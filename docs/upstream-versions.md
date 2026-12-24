# 插件版本核对与兼容性说明

核对日期：2026-12-24。基线提交：`5f53c32c5a3404d0e35cae6fdf97619b19afa6b6`。
按照“优先兼容现有配置，更新到可兼容的最新版本”处理全部 29 个插件。
其中 15 个更新程序内核，1 个修复安装脚本，13 个保持原版本。
插件包版本与内核版本分别列出，未通过简单修改版本号冒充内核升级。

| 插件目录 | 插件包版本 | 本次程序版本 | 处理说明及上游 |
| --- | --- | --- | --- |
| Ttyd | 1.1.9 → 1.1.17 | 1.6.3 → 1.7.7 | [ttyd](https://github.com/tsl0922/ttyd/releases/tag/1.7.7)；原独立 version 文件已为 1.1.16，统一升至 1.1.17；增加 `-W` 保持终端可写 |
| adguard | 2.0.2 → 2.0.3 | 0.108.0-b.69 → 1.0.3 | [AdGuard Home](https://github.com/AdguardTeam/AdGuardHome/releases/tag/v1.0.3) 官方三架构包；旧 YAML 通过新版检查及迁移 |
| alist | 2.0.0 → 2.0.1 | 原开发构建 → 3.70.0 | [AList](https://github.com/AlistGo/alist/releases/tag/v3.70.0)；x86_64/arm64 使用官方 musl 静态包，MIPS 从相同标签构建软浮点版，保留数据目录 |
| clash | 2.1.1 → 2.2.0 | ShellCrash 1.9.2beta3 → 1.9.4；Mihomo 1.19.3 → 1.19.36 | [ShellCrash](https://github.com/juewuy/ShellCrash/releases/tag/1.9.4)、[Mihomo](https://github.com/MetaCubeX/mihomo/releases/tag/v1.19.36)、ttyd 1.7.7；保留配置升级，备份并迁移旧开关值 |
| ddnsgo（DDNSTO） | 2.0.0 → 2.0.1 | 3.0.2 → 4.2.9 | [发布方包定义](https://github.com/linkease/nas-packages/tree/master/network/services/ddnsto)及 Koolcenter 官方包；修正打包目标路径，保留 ddwebdav 和 token |
| docker | 保持 1.1.22 | 保持 18.09.9 | [Docker 静态包](https://download.docker.com/linux/static/stable/)已有 29.10.2；现有启动器使用旧 shim、overlay2 参数和 API。缺少目标固件内核及容器迁移验证，保留原配套版本，不能称为最新兼容版 |
| frpc | 1.2.0 → 1.2.1 | 0.62.1 → 0.72.1 | [FRP](https://github.com/fatedier/frp/releases/tag/v0.72.1)；旧 INI 示例通过新版 verify |
| frps | 1.2.0 → 1.2.1 | 0.62.1 → 0.72.1 | 同上；修复默认 INI 键、无效变量赋值和日志输出路径 |
| gecoos | 保持 2.0.1 | 保持 V2.2_202509121818 | [官方站点](https://www.gecoos.com/)核对时返回 503，无法确认更高兼容包，不替换现有程序 |
| linkease | 1.1.9 → 1.1.10 | 1.6.7 → 1.7.7；公共工具 1.7.6 | [官方运行时](https://github.com/istoreos/istoreos-app-hub/releases/tag/linkease-runtime-v1.7.7)；公共工具校验后内容与原包一致；修复启动时程序目录处理，保留运行数据 |
| lucky | 2.0.0 → 2.0.1 | 2.17.6 → 3.5.0 | [Lucky](https://github.com/gdy666/lucky/releases/tag/v3.5.0) 万吉版；沿用 `-cd` 配置目录，MIPS 选择软浮点 |
| mds | 保持 2.0.0 | 保持 msd_lite 1.11.0 | [msd_lite](https://github.com/rozhuk-im/msd_lite) 当前源码仍标记 1.11.0，无新的正式发布；保留针对固件 uClibc 的原构建 |
| npc | 保持 1.1.9 | 0.26.10 | 已为原项目 [NPS 最新发布](https://github.com/ehang-io/nps/releases/tag/v0.26.10)，未切换第三方分支 |
| nps | 保持 1.2.0 | 0.26.10 | 同上 |
| openp2p | 保持 3.25.11.1 | 3.25.11 | 已为 [OpenP2P 最新发布](https://github.com/openp2p-cn/openp2p/releases/tag/v3.25.11)，保留仓库现有安装修复 |
| pppoe-scan | 1.0.0 → 1.0.1 | 2.5.3-dev → 2.5.5 | [ppp](https://github.com/ppp-project/ppp/tree/v2.5.5) 的 discovery 工具，x86_64 静态构建，保留现有命令行参数 |
| smartdns | 2.0.0 → 2.0.1 | 1.2023.08.11 → Release48.5 | [SmartDNS](https://github.com/pymumu/smartdns/releases/tag/Release48.5)；x86_64/arm64 用官方包，MIPS 从相同标签构建软浮点版本，避免官方硬浮点包改变原设备 ABI |
| socat | 保持 1.1.9 | 使用固件提供的 socat | 插件未捆绑 socat 二进制，升级该程序需要相应固件支持 |
| socks5 | 4.2.1 → 4.2.2 | Mihomo 1.19.25 → 1.19.36 | x86_64 使用 compatible 构建，MIPS 使用软浮点构建；保留现有分流和 DNS 逻辑 |
| socks5-extapi | 1.0.1 → 1.0.2 | 仓库自有脚本 | 修复安装脚本缺失 `then`，保留 token |
| syslog | 保持 1.0.1 | 固件配套脚本 | 未找到较新的可验证配套版本，保留 |
| tailscale | 1.98.3 → 1.106.6 | 1.98.3 → 1.106.6 | [官方稳定源](https://pkgs.tailscale.com/stable/)当前可下载的 x86_64 静态包；GitHub 已有 1.106.7，但对应静态包校验地址返回 404，故未使用 |
| uu | 保持 2.0.0 | 安装时由官方接口获取 | 现有安装器动态获取 UU 程序，没有固定捆绑内核可替换 |
| vidblock | 保持 2.0.0 | 固件配套脚本 | 未找到较新的可验证配套版本，保留 |
| vlmcsd | 保持 1.1.9 | 保留原程序 | 未确认到适合当前固件的更高官方构建，不冒充已更新 |
| vnt | 1.2.7 → 1.2.8 | 1.2.14 → 1.2.16 | [VNT 1.x 最新发布](https://github.com/vnt-dev/vnt/releases/tag/v1.2.16)；2.0.13 更改程序及配置，按兼容要求暂不跨大版本 |
| vnts | 保持 1.0.2 | 1.2.12 | 已是 [VNTS 1.x 最新发布](https://github.com/vnt-dev/vnts/releases/tag/v1.2.12)；暂不跨至 2.0.9 |
| vremote | 保持 1.2.5 | 固件配套脚本 | 未找到较新的可验证配套版本，保留 |
| zerotier | 1.1.9 → 1.1.10 | 1.14.1 → 1.16.2 | [ZeroTier](https://github.com/zerotier/ZeroTierOne/releases/tag/1.16.2) 官方源码静态构建，保留网络配置和原 CLI 接口 |

固件配套插件还与 [iKuaiPatch/plugins](https://github.com/iKuaiPatch/plugins/tree/b80d7ca75ca204d79d684c90bb07c481939ae83f) 核对。
保留项不表示已经证明其为全球最新版本；缺少可信发布物或固件验证的限制已列明。

## 配置兼容与回退

ShellCrash 首次升级在持久化配置目录生成 `ShellCrash.cfg.before-1.9.4` 和
`command.env.before-1.9.4`。迁移保留订阅、密钥、自定义规则和现有防火墙范围，
将旧中文开关值转换为 1.9.4 使用的 ON/OFF，保留自选数据目录及 iKuai 的订阅更新入口。
升级类型从重装改为保留配置更新。迁移不会执行上游会修改系统用户、服务和 shell 配置的初始化流程。
ShellCrash 的 MIPS ttyd 保留原有 `1.7.7-40e79c7` 软浮点构建；官方同版本 MIPS 下载物为硬浮点，不能直接替换。

其他程序继续使用原配置路径。AdGuard Home、AList 等程序首次运行可能进行上游数据格式迁移；
部署前应备份原插件持久化目录及旧安装包。回退程序时同时恢复对应的旧配置和数据库，
不要直接用旧内核运行已经迁移的数据。

## 源码构建记录

ZeroTier 使用提交 `fe29cd88886e4f58547ba7f740b2d73eb49ab222`：

```sh
make -j4 ZT_STATIC=1 ZT_SSO_SUPPORTED=0
strip zerotier-one
```

仅构建默认 MPL 客户端，不启用非自由控制器；未加入 SSO 支持。
pppoe-discovery 使用提交 `4dc474cacfa045d1ee1b10c388d8c864e3ed3b30`：

```sh
cp pppd/pppdconf.h.in pppd/pppdconf.h
sed -i 's/#undef PPPD_VERSION/#define PPPD_VERSION "2.5.5"/' pppd/pppdconf.h
gcc -O2 -static -s -I. -Iinclude \
  -DHAVE_UNISTD_H -DHAVE_SYS_IOCTL_H -DHAVE_SYS_SOCKET_H -DHAVE_NET_IF_H \
  -DHAVE_NETPACKET_PACKET_H -DHAVE_LINUX_IF_ETHER_H -DHAVE_NETINET_IN_H \
  -DSIZEOF_UNSIGNED_SHORT=2 -DSIZEOF_UNSIGNED_INT=4 -DSIZEOF_UNSIGNED_LONG=8 \
  pppd/plugins/pppoe/pppoe-discovery.c pppd/plugins/pppoe/discovery.c \
  pppd/plugins/pppoe/if.c pppd/plugins/pppoe/common.c -o pppoe-discovery
```

以上 x86_64 构建使用 Debian GCC/G++ 14.2.0，静态链接，带相应许可证。
SmartDNS MIPS 构建来源、工具链及库版本记录在 `upstream-lock.json`，
使用 GCC 11.2.1 的 mipsel-linux-muslsf 工具链、OpenSSL 3.5.10 LTS 和
`STATIC=yes` / `-msoft-float`，不修改上游程序源代码。

SmartDNS 源码提交为 `2cfe33407d6effb547759c97b775940f0407ff96`。
解压工具链和 OpenSSL 后，令 `cross` 为工具链的绝对前缀、`prefix` 为库安装目录：

```sh
# 在 OpenSSL 3.5.10 源码目录
CC="${cross}gcc" AR="${cross}ar" RANLIB="${cross}ranlib" ./Configure linux-generic32 \
  --prefix="$prefix" --openssldir=/etc/ssl --libdir=lib no-shared no-tests no-apps -Os
make -j4 build_libs
make install_dev
# 在 SmartDNS Release48.5 源码目录
make -C src -j4 CC="${cross}gcc" AR="${cross}ar" STATIC=yes VER=1.2026.11.20-0147 \
  EXTRA_CFLAGS="-I$prefix/include -Os -msoft-float" EXTRA_LDFLAGS="-L$prefix/lib"
"${cross}strip" src/smartdns
```

AList MIPS 使用提交 `719a4931ff6e271383a7d3cbf220f2001f1932dd`、
[官方前端 3.70.0](https://github.com/AlistGo/alist-web/releases/tag/3.70.0)、Go 1.26.12 和同一软浮点工具链。
将前端 `dist` 解压到 `public/`，设置 `GOOS=linux GOARCH=mipsle GOMIPS=softfloat CGO_ENABLED=1`，
`CC`/`CXX` 指向该工具链，执行 `go build -trimpath -tags=jsoniter`。
链接参数为 `-w -s -linkmode external -extldflags '-static -fpic'`，并通过 `-X` 设置
`github.com/alist-org/alist/v3/internal/conf` 包的 `Version=v3.70.0`、`WebVersion=3.70.0`、
`GitCommit=719a4931`、`BuiltAt=2026-12-24` 和原作者字段。
该工具链宿主程序是 i386，本次在 x86_64 环境通过 Debian QEMU user 7.2 执行。

## 验证范围

- 七项自动检查覆盖全部 shell 脚本语法、ShellCrash 配置备份与幂等迁移、纯净模式/自定义内核/防火墙范围、订阅入口、DDNSTO 包路径。
- 核对更新文件 SHA-256 和 ELF 架构；官方发布提供摘要的文件同时对照发布摘要。
- 在 x86_64 环境运行新版程序的版本或帮助命令；AdGuard 旧 YAML、FRP 旧 INI 和 Mihomo 最小配置通过检查。
- MIPS 在 QEMU 24Kc（无硬件浮点）上运行版本或帮助命令；AList ARM64 也通过模拟版本检查。这些仅验证启动，不替代设备测试。
- 全量构建 29 个插件、60 个安装包，核对索引、安装入口权限、元数据、二进制映射内容及 DDNSTO 目标路径。

以上不等同于 iKuai 真机测试。尚未验证各固件内核、ARM/MIPS 设备上的服务运行、
真实账户和历史数据库迁移、转发规则及吞吐表现。应先在对应架构的设备上验证，再批量部署。
