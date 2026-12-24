#!/bin/bash
# Install the picker only. Data moves exclusively through the confirmed save action.
set -o pipefail
name=nr_storage_move
self=$(cd "$(dirname "$0")" && pwd -P) || exit 1
[ "$self" = /tmp/iktmp/plugins/nr_storage_move ] || exit 1
. /etc/mnt/plugins/configs/config.sh || exit 1
. "$self/script/plugin_storage.sh" || exit 1
web=/usr/ikuai/www/plugins/02.pgstore/index.html
store=/usr/ikuai/script/plugin_pgstore.sh
api=/usr/ikuai/function/plugin_pgstore
if [ -f "$api" ] && grep -q '^PLUGIN_NAME="02.pgstore"' "$api"; then
    store=$(readlink -f "$api") || exit 1
fi
case "$store" in
    /usr/ikuai/script/plugin_pgstore.sh|/usr/ikuai/function/plugin_pgstore) ;;
    *) echo "插件市场接口路径不匹配，已停止安装。"; exit 1 ;;
esac
state=/etc/mnt/plugins/configs/nr_storage_move
html=/usr/ikuai/www/plugins/nr_storage_move
service=/usr/ikuai/function/plugin_nr_storage_move
package="$EXT_PLUGIN_IPK_DIR/$name.ipk"
work=$(mktemp -d /tmp/iktmp/nr-store.XXXXXX) || exit 1
trap 'rm -rf "$work"' EXIT

# Keep changes reversible across upgrades, including when the stock installer
# removes the previous runtime directory before invoking the new installer.
digest() {
    sha256sum < "$1" | awk '{print $1}'
}

matches() {
    [ -f "$2" ] && [ -f "$1" ] && [ ! -L "$1" ] || return 1
    local sum
    sum=$(digest "$1") && [ -n "$sum" ] && [ "$sum" = "$(cat "$2")" ]
}

replace_file() {
    local tmp
    plugin_storage_same "$1" "$2" && return 0
    tmp=$(mktemp "$2.nr.XXXXXX") || return 1
    if cp -p "$1" "$tmp" && plugin_storage_same "$1" "$tmp" && mv -f "$tmp" "$2"; then
        return 0
    fi
    rm -f "$tmp"
    return 1
}

prepare_file() {
    local slot="$1" live="$2" original="$state/$1.original"
    [ -f "$live" ] && [ ! -L "$live" ] || return 1
    if [ -f "$original" ]; then
        [ ! -L "$original" ] && { plugin_storage_same "$live" "$original" ||
            matches "$live" "$state/$slot.applied"; } || return 1
    else
        grep -q 'nr-storage-market' "$live" && return 1
        replace_file "$live" "$original" || return 1
    fi
    cp -p "$live" "$work/$slot.before" || return 1
    if [ "$operation" = remove ]; then
        cp -p "$original" "$work/$slot.next" || return 1
    else
        awk -v mode="$slot" -v base="$self" -f "$self/script/render.awk" "$original" > "$work/$slot.next" &&
            grep -q 'nr-storage-market' "$work/$slot.next" || return 1
    fi
    if [ "$slot" = store ]; then
        bash -n "$work/$slot.next" && chmod 755 "$work/$slot.next" || return 1
    else
        chmod 644 "$work/$slot.next" || return 1
    fi
    if [ -f "$state/$slot.applied" ]; then
        cp -p "$state/$slot.applied" "$work/$slot.last" || return 1
    fi
    digest "$work/$slot.next" > "$work/$slot.sum" && [ -s "$work/$slot.sum" ]
}

apply_pair() {
    local slot
    plugin_storage_same "$web" "$work/web.before" && plugin_storage_same "$store" "$work/store.before" || return 1
    if replace_file "$work/store.next" "$store" && replace_file "$work/web.next" "$web" &&
       replace_file "$work/store.sum" "$state/store.applied" &&
       replace_file "$work/web.sum" "$state/web.applied"; then
        return 0
    fi
    replace_file "$work/web.before" "$web"
    replace_file "$work/store.before" "$store"
    for slot in web store; do
        if [ -f "$work/$slot.last" ]; then
            replace_file "$work/$slot.last" "$state/$slot.applied"
        fi
    done
    return 1
}

link_owned() {
    [ -L "$2" ] && [ "$(readlink "$2")" = "$1" ]
}

register_link() {
    link_owned "$1" "$2" && return 0
    [ ! -e "$2" ] && [ ! -L "$2" ] && ln -s "$1" "$2" || return 1
    touch "$work/$3"
}

remove_link() {
    if link_owned "$1" "$2"; then rm -f "$2"; fi
}

install_ui() {
    local version
    [ "$(uname -m)" = x86_64 ] && [ "$EXT_PLUGIN_INSTALL_DIR" = /tmp/iktmp/plugins ] &&
        [ "$EXT_PLUGIN_RUN_INMEM" = yes ] || return 1
    # The stock manager can run the uploaded copy even when the persistent
    # copy was truncated. Only install a picker that can be restored on boot.
    [ -s "$package" ] && [ ! -L "$package" ] && tar -tzf "$package" >/dev/null || {
        echo "插件安装包未完整保存，请先腾出少量磁盘空间后重新安装。"
        return 1
    }
    local part
    for part in install.sh html/metadata.json script/plugin_storage.sh; do
        tar -xzOf "$package" "./$part" > "$work/member" &&
            plugin_storage_same "$work/member" "$self/$part" || return 1
    done
    version=$(unset VERSION; . /etc/release && printf '%s' "${VERSION:-}") || return 1
    if [[ "$version" =~ ([0-9]+\.[0-9]+\.[0-9]+) ]] && [ "${BASH_REMATCH[1]}" != 3.7.27 ]; then
        echo "本工具仅适用于 NativeRouting 3.7.27 x64。"
        return 1
    fi
    if [ -e "$web.gz" ] || [ "$(jq -r '.version' "${web%/*}/metadata.json")" != 2.0.5 ]; then
        echo "未找到匹配的 2.0.5 插件市场页面，未修改设置。"
        return 1
    fi
    mkdir -p "$state" && chmod 700 "$state" || return 1
    prepare_file web "$web" && prepare_file store "$store" || return 1
    chmod +x "$self/script/service.sh" && ln -sf ./install.sh "$self/uninstall.sh" || return 1
    if register_link "$self/html" "$html" new_html &&
       register_link "$self/script/service.sh" "$service" new_service && apply_pair; then
        return 0
    fi
    [ ! -f "$work/new_service" ] || remove_link "$self/script/service.sh" "$service"
    [ ! -f "$work/new_html" ] || remove_link "$self/html" "$html"
    return 1
}

[ ! -L "$state" ] || exit 1
if [ "${0##*/}" = uninstall.sh ]; then
    operation=remove
    if [[ "$EXT_PLUGIN_IPK_DIR" == /etc/disk/* ]]; then
        plugin_storage_valid || exit 1
    fi
    [ -f "$state/web.original" ] && [ -f "$state/store.original" ] &&
        prepare_file web "$web" && prepare_file store "$store" && apply_pair || {
        echo "市场文件已变化，未覆盖现有文件。请核对原始备份。"
        exit 1
    }
    if ! rm -f "$package"; then
        replace_file "$work/store.before" "$store"
        replace_file "$work/web.before" "$web"
        replace_file "$work/store.last" "$state/store.applied"
        replace_file "$work/web.last" "$state/web.applied"
        echo "无法删除安装包，请检查原盘是否可写。"
        exit 1
    fi
    remove_link "$self/html" "$html"
    remove_link "$self/script/service.sh" "$service"
    rm -f "$state/web.original" "$state/store.original" "$state/web.applied" "$state/store.applied"
    rmdir "$state" 2>/dev/null || :
    rm -rf "$self"
    exit $?
fi

operation=install
if ! install_ui; then
    echo "扩展存储设置未安装，请核对市场版本、存储空间及页面写入权限。"
    exit 1
fi
echo "请重新打开插件市场，在扩展存储空间下选择分区。"
exit 0
