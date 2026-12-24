#!/bin/bash
# Single-use package for the unmodified NativeRouting 3.7.27 x64 store.
# A reboot must never initiate or repeat a migration.
case "${1:-}" in
    boot) exit 0 ;;
    new|upgrade|reinstall) ;;
    *) exit 1 ;;
esac

self=$(cd "$(dirname "$0")" && pwd -P) || exit 1
. "$self/script/plugin_storage.sh" || exit 1
. /etc/mnt/plugins/configs/config.sh || exit 1
[ "$(uname -m)" = x86_64 ] && [ "$self" = /tmp/iktmp/plugins/nr_storage_move ] &&
    [ "$EXT_PLUGIN_INSTALL_DIR" = /tmp/iktmp/plugins ] && [ "$EXT_PLUGIN_RUN_INMEM" = yes ] || {
    echo "仅支持 3.7.27 x64 默认插件运行模式。"
    exit 1
}

migrate_once() {
    local package="$EXT_PLUGIN_IPK_DIR/nr_storage_move.ipk"
    case "$EXT_PLUGIN_IPK_DIR" in
        /etc/log/plugins|/etc/mnt/plugins) [ ! -L "$EXT_PLUGIN_IPK_DIR" ] || return 1 ;;
        *) plugin_storage_valid || { echo "原数据盘未就绪，请先挂载原盘。"; return 1; } ;;
    esac
    # The stock store writes this package before invoking install.sh. Remove
    # only the just-uploaded utility, so it will never be restored on boot.
    if [ -f "$package" ] && [ ! -L "$package" ]; then
        if [ "$(tar -xzOf "$package" ./html/metadata.json 2>/dev/null)" = "$(cat "$self/html/metadata.json")" ]; then
            rm -f "$package" || return 1
        elif [ ! -s "$package" ]; then
            rm -f "$package" || return 1
        else
            echo "迁移工具副本不完整，请先在系统分区腾出少量空间并重新上传。"
            return 1
        fi
    fi
    # The store filters by CPU only. Refuse an identified, different firmware
    # version before copying any user data or changing the active directory.
    if [ -r /etc/release ]; then
        local version
        version=$(unset VERSION; . /etc/release && printf '%s' "${VERSION:-}") || return 1
        if [[ "$version" =~ ([0-9]+\.[0-9]+\.[0-9]+) ]] && [ "${BASH_REMATCH[1]}" != 3.7.27 ]; then
            echo "本工具仅适用于 NativeRouting 3.7.27 x64，请核对固件版本。"
            return 1
        fi
    fi
    plugin_storage_prepare || return 1
    echo "插件安装包目录已确认 $EXT_PLUGIN_IPK_DIR"
}
plugin_storage_locked migrate_once 2>&1
rc=$?
if [ "$rc" != 0 ]; then
    echo "迁移未完成，请核对插件路径、磁盘空间和挂载状态。"
fi
exit "$rc"
