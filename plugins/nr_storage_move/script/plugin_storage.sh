#!/bin/bash
# Shared by the firmware's plugin manager and the offline migration utility.
# All public operations run in a subshell holding the storage lock.
plugin_storage_device() {
    stat -c '%d' "$1" 2>/dev/null
}

plugin_storage_free_kib() {
    { df -Pk "$1" 2>/dev/null || df -k "$1" 2>/dev/null; } |
        awk 'NR>1 && NF>=5 {free=$(NF-2)} END {if (free ~ /^[0-9]+$/) print free}'
}

plugin_storage_mount_ok() {
    local disk="$1" dev system sysdev
    # Only Linux data volumes explicitly mounted by iKuai. Bind mounts,
    # stale directories, and aliases of the root/config/log volumes are excluded.
    [[ "$disk" == /etc/disk/* && "$disk" =~ ^/[a-zA-Z0-9_./-]+$ ]] || return 1
    [ "$(readlink -f "$disk")" = "$disk" ] && [ -d "$disk" ] && [ -w "$disk" ] || return 1
    awk -v target="$disk" '
        $5==target {
            ok=0
            for(i=7;i<=NF;i++) if($i=="-") {
                ok=($4=="/" && $6 ~ /(^|,)rw(,|$)/ && $(i+1) ~ /^(ext[234]|xfs|btrfs|f2fs)$/ &&
                    $(i+2) ~ /^\/dev\// && $(i+3) ~ /(^|,)rw(,|$)/)
                break
            }
        }
        END { exit !ok }
    ' /proc/self/mountinfo || return 1
    dev=$(plugin_storage_device "$disk") || return 1
    [ -n "$dev" ] || return 1
    for system in / /etc/mnt /etc/log /tmp /boot; do
        [ -d "$system" ] || continue
        sysdev=$(plugin_storage_device "$system") || return 1
        [ "$dev" != "$sysdev" ] || return 1
    done
}

plugin_storage_empty() {
    local entry
    for entry in "$1"/* "$1"/.[!.]* "$1"/..?*; do
        if [ -e "$entry" ] || [ -L "$entry" ]; then return 1; fi
    done
    return 0
}

plugin_storage_pick() {
    local link disk dest free marked best="" best_free=-1 best_mark=-1
    for link in /etc/disk_user/*; do
        [ -L "$link" ] && [ -d "$link" ] || continue
        disk=$(readlink -f "$link") || continue
        plugin_storage_mount_ok "$disk" || continue
        dest="$disk/ik-plugin-dir"
        [ ! -L "$dest" ] || continue
        marked=0
        if [ -e "$dest" ]; then
            [ -d "$dest" ] && plugin_storage_empty "$dest" || continue
            marked=1
        fi
        free=$(plugin_storage_free_kib "$disk")
        [[ "$free" =~ ^[0-9]+$ ]] && ((free >= $1)) || continue
        if ((marked > best_mark || (marked == best_mark && free > best_free))); then
            best=$disk
            best_free=$free
            best_mark=$marked
        fi
    done
    [ -n "$best" ] || return 1
    printf '%s\n' "$best"
}

plugin_storage_valid() {
    local dir="$EXT_PLUGIN_IPK_DIR" link disk dev diskdev
    [[ "$dir" == /etc/disk/*/ik-plugin-dir && "$dir" =~ ^/[a-zA-Z0-9_./-]+$ ]] || return 1
    [ -d "$dir" ] && [ "$(readlink -f "$dir")" = "$dir" ] || return 1
    for link in /etc/disk_user/*; do
        [ -L "$link" ] || continue
        disk=$(readlink -f "$link") || continue
        [[ "$dir" == "$disk"/* ]] || continue
        plugin_storage_mount_ok "$disk" || continue
        dev=$(plugin_storage_device "$dir") && diskdev=$(plugin_storage_device "$disk") || continue
        [ -n "$dev" ] && [ "$dev" = "$diskdev" ] || continue
        # An existing externally configured location can predate the marker.
        if [ -n "${EXT_PLUGIN_STORAGE_ID:-}" ]; then
            [ -f "$dir/.storage-id" ] && [ ! -L "$dir/.storage-id" ] &&
                [ "$(cat "$dir/.storage-id")" = "$EXT_PLUGIN_STORAGE_ID" ] || continue
        fi
        return 0
    done
    return 1
}

plugin_storage_same() {
    local src="$1" dst="$2" file sum_a sum_b
    if [ -L "$src" ]; then
        [ -L "$dst" ] && [ "$(readlink "$src")" = "$(readlink "$dst")" ]
    elif [ -L "$dst" ]; then
        return 1
    elif [ -f "$src" ] && [ -f "$dst" ]; then
        if command -v cmp >/dev/null 2>&1; then
            cmp -s "$src" "$dst"
        else
            sum_a=$(sha256sum < "$src") && sum_b=$(sha256sum < "$dst") &&
                [ -n "$sum_a" ] && [ "$sum_a" = "$sum_b" ]
        fi
    elif [ -d "$src" ] && [ -d "$dst" ]; then
        for file in "$src"/* "$src"/.[!.]* "$src"/..?*; do
            [ -e "$file" ] || [ -L "$file" ] || continue
            plugin_storage_same "$file" "$dst/${file##*/}" || return 1
        done
        return 0
    else
        return 1
    fi
}

# In the stock build AList can see a private directory under its chroot
# while its autostart flag is stored on the host. Never guess between DBs.
plugin_storage_alist_source() {
    local host="$1/alist" jailed="/tmp/iktmp/chroot$1/alist" entry
    [ ! -L "$host" ] && [ ! -L "$jailed" ] || return 1
    if [ -d "$jailed" ] && ! plugin_storage_empty "$jailed"; then
        if [ -d "$host" ] && [ ! "$host" -ef "$jailed" ]; then
            for entry in "$host"/* "$host"/.[!.]* "$host"/..?*; do
                [ -e "$entry" ] || [ -L "$entry" ] || continue
                if [ "$entry" != "$host/autostart" ] || [ ! -f "$entry" ] || [ -L "$entry" ]; then
                    echo "检测到两份 AList 数据，请先备份并确认有效副本，未迁移。" >&2
                    return 1
                fi
            done
        fi
        printf '%s\n' "$jailed"
    else
        printf '%s\n' "$host"
    fi
}

plugin_storage_choose_and_copy() (
    local cfg=/etc/mnt/plugins/configs/config.sh old="$EXT_PLUGIN_IPK_DIR"
    local file size need=16384 disk dst stage token newcfg="" dev incoming="${1:-0}"
    local -a payload=()
    local alist_dir
    [[ "$incoming" =~ ^[0-9]+$ ]] || return 1
    need=$((need + incoming))
    umask 077
    [ ! -L "$old" ] && [ -f "$cfg" ] && [ ! -L "$cfg" ] || return 1
    [ "$(grep -c '^EXT_PLUGIN_IPK_DIR=' "$cfg")" = 1 ] || return 1
    alist_dir=$(plugin_storage_alist_source "$old") || return 1
    if [ -d "$alist_dir" ] || [ -f "$old/alist.ipk" ]; then
        if ! command -v pidof >/dev/null || pidof alist >/dev/null 2>&1; then
            echo "请先在插件管理中停止 AList，再迁移其数据库。" >&2
            return 1
        fi
    fi
    for file in "$old"/*.ipk "$alist_dir"; do
        [ ! -L "$file" ] || return 1
        [ -e "$file" ] || continue
        if [ "$file" = "$alist_dir" ]; then
            [ -d "$file" ] || return 1
        else
            [ -f "$file" ] || return 1
        fi
        size=$(du -sk "$file") || return 1
        size=${size%%[[:space:]]*}
        [[ "$size" =~ ^[0-9]+$ ]] || return 1
        need=$((need + size))
        payload+=("$file")
    done
    disk=$(plugin_storage_pick "$need") || {
        echo "未找到已挂载且空间足够的独立数据分区。请检查磁盘管理和 ik-plugin-dir 目录。" >&2
        return 1
    }
    dev=$(plugin_storage_device "$disk") || return 1
    # Hold a reference to the selected filesystem throughout the copy.
    cd "$disk" && [ "$(plugin_storage_device .)" = "$dev" ] || return 1
    dst="$disk/ik-plugin-dir"
    token=$(cat /proc/sys/kernel/random/uuid) || return 1
    [[ "$token" =~ ^[0-9a-f-]{36}$ ]] || return 1
    stage=".ik-plugins-$token"
    mkdir -m 700 "$stage" || return 1
    trap 'if [ -n "$newcfg" ]; then rm -f "$newcfg"; fi
          if [ -n "$stage" ]; then rm -rf "$stage"; fi' EXIT
    printf '%s\n' "$token" > "$stage/.storage-id" || return 1
    cp -p "$cfg" "$stage/.config.before" || return 1
    for file in "${payload[@]}"; do
        cp -a "$file" "$stage/" && plugin_storage_same "$file" "$stage/${file##*/}" || {
            echo "迁移文件校验失败，保留原路径。" >&2
            return 1
        }
    done
    if [ "$alist_dir" != "$old/alist" ] && [ -f "$old/alist/autostart" ]; then
        [ ! -L "$stage/alist/autostart" ] && [ ! -L "$old/alist/autostart" ] || return 1
        if [ ! -e "$stage/alist/autostart" ]; then
            cp -p "$old/alist/autostart" "$stage/alist/autostart" || return 1
        fi
        plugin_storage_same "$old/alist/autostart" "$stage/alist/autostart" || return 1
    fi
    if [ -d "$alist_dir" ] && pidof alist >/dev/null 2>&1; then
        echo "AList 已重新启动，取消迁移。" >&2
        return 1
    fi
    newcfg=$(mktemp "$cfg.XXXXXX") || return 1
    sed -e "s|^EXT_PLUGIN_IPK_DIR=.*|EXT_PLUGIN_IPK_DIR=$dst|" \
        -e '/^EXT_PLUGIN_STORAGE_ID=/d' "$cfg" > "$newcfg" || return 1
    printf '\nEXT_PLUGIN_STORAGE_ID=%s\n' "$token" >> "$newcfg" || return 1
    bash -n "$newcfg" && grep -Fxq "EXT_PLUGIN_IPK_DIR=$dst" "$newcfg" || return 1
    plugin_storage_mount_ok "$disk" && [ "$(plugin_storage_device "$disk")" = "$dev" ] &&
        plugin_storage_same "$cfg" "$stage/.config.before" || return 1
    [ ! -L ik-plugin-dir ] || return 1
    if [ -e ik-plugin-dir ]; then rmdir ik-plugin-dir || return 1; fi
    mv "$stage" ik-plugin-dir || return 1
    stage=""
    [ "$(cat ik-plugin-dir/.storage-id 2>/dev/null)" = "$token" ] || return 1
    sync || return 1
    EXT_PLUGIN_IPK_DIR="$dst"
    EXT_PLUGIN_STORAGE_ID="$token"
    if ! plugin_storage_valid || ! plugin_storage_same "$cfg" ik-plugin-dir/.config.before ||
            ! mv -f "$newcfg" "$cfg"; then
        # Roll back only our own staging tree, never another disk's contents.
        if [ "$(cat ik-plugin-dir/.storage-id 2>/dev/null)" = "$token" ]; then
            mv ik-plugin-dir ".ik-incomplete-$token"
        fi
        return 1
    fi
    newcfg=""
    sync || return 1
    # Only release redundant package bytes. Keep the old AList data as a backup.
    for file in "${payload[@]}"; do
        [ -f "$file" ] && [ ! -L "$file" ] || continue
        plugin_storage_valid && plugin_storage_same "$file" "$dst/${file##*/}" || {
            echo "已切换路径，旧文件发生变化或磁盘离线，停止清理旧副本。" >&2
            break
        }
        rm -f "$file" || echo "旧安装包未能清理，已保留副本。" >&2
    done
    return 0
)

plugin_storage_prepare() {
    local cfg=/etc/mnt/plugins/configs/config.sh
    unset EXT_PLUGIN_STORAGE_ID
    . "$cfg" || return 1
    if [ "$EXT_PLUGIN_RUN_INMEM" != yes ]; then
        echo "检测到自定义运行模式，保留原设置。" >&2
        return 1
    fi
    case "$EXT_PLUGIN_IPK_DIR" in
        /etc/log/plugins|/etc/mnt/plugins)
            if [ -n "${EXT_PLUGIN_STORAGE_ID:-}" ]; then
                echo "检测到原数据盘记录，当前路径已变化。请核对原数据盘及备份。" >&2
                return 1
            fi
            plugin_storage_choose_and_copy "${1:-0}" || return 1
            . "$cfg" || return 1 ;;
    esac
    plugin_storage_valid || {
        echo "原插件数据盘未就绪，请挂载原分区。没有切换到系统盘。" >&2
        return 1
    }
}

plugin_storage_locked() (
    local lock=/tmp/iktmp/.plugin-storage.lock
    mkdir "$lock" 2>/dev/null || {
        echo "插件存储正在使用，请稍后重试。" >&2
        return 1
    }
    trap 'rmdir "$lock" 2>/dev/null || :' EXIT
    "$@"
)
