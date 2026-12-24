#!/bin/bash
# The market calls plugin_storage_list for display and runs
# plugin_storage_locked plugin_storage_prepare "$id" only on confirmation.
plugin_storage_device() {
    stat -c '%d' "$1" 2>/dev/null
}

plugin_storage_capacity_kib() {
    { df -Pk "$1" 2>/dev/null || df -k "$1" 2>/dev/null; } |
        awk 'NR>1 && NF>=5 {total=$(NF-4); free=$(NF-2)}
            END {if (total ~ /^[0-9]+$/ && free ~ /^[0-9]+$/) print total, free}'
}

# Identify the mount, not the display name or the order of disk_user links.
# The list can show a mounted but ineligible partition with a disabled action.
plugin_storage_mount_id() {
    local disk="$1" boot=""
    [[ "$disk" == /etc/disk/* && "$disk" =~ ^/[a-zA-Z0-9_./-]+$ ]] || return 1
    if [ -r /proc/sys/kernel/random/boot_id ]; then
        read -r boot < /proc/sys/kernel/random/boot_id || return 1
        [[ "$boot" =~ ^[0-9a-f-]{36}$ ]] || return 1
        boot="-$boot"
    fi
    awk -v target="$disk" -v boot="$boot" -v mode="${2:-}" '
        $5==target {
            id=$1 "-" $3
            sub(/:/, "-", id)
            ok=0
            for(i=7;i<=NF;i++) if($i=="-") {
                ok=($4=="/" && $6 ~ /(^|,)rw(,|$)/ && $(i+1) ~ /^(ext[234]|xfs|btrfs|f2fs)$/ &&
                    $(i+2) ~ /^\/dev\// && $(i+3) ~ /(^|,)rw(,|$)/)
                break
            }
        }
        END {
            if (id !~ /^[0-9]+-[0-9]+-[0-9]+$/ || (!ok && mode!="list")) exit 1
            print "disk-" id boot
        }
    ' /proc/self/mountinfo
}

plugin_storage_mount_ok() {
    local disk="$1" id dev system sysdev
    id=$(plugin_storage_mount_id "$disk") || return 1
    [ -z "${2:-}" ] || [ "$id" = "$2" ] || return 1
    [ "$(readlink -f "$disk")" = "$disk" ] && [ -d "$disk" ] && [ -w "$disk" ] || return 1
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

plugin_storage_valid() {
    local dir="${1:-$EXT_PLUGIN_IPK_DIR}" marker="${2-${EXT_PLUGIN_STORAGE_ID:-}}" link disk dev diskdev
    [[ "$dir" == /etc/disk/*/ik-plugin-dir && "$dir" =~ ^/[a-zA-Z0-9_./-]+$ ]] || return 1
    [ -d "$dir" ] && [ "$(readlink -f "$dir")" = "$dir" ] || return 1
    for link in /etc/disk_user/*; do
        [ -L "$link" ] || continue
        disk=$(readlink -f "$link") || continue
        [[ "$dir" == "$disk"/* ]] || continue
        plugin_storage_mount_ok "$disk" "${3:-}" || continue
        dev=$(plugin_storage_device "$dir") && diskdev=$(plugin_storage_device "$disk") || continue
        [ -n "$dev" ] && [ "$dev" = "$diskdev" ] || continue
        # An existing externally configured location can predate the marker.
        if [ -n "$marker" ]; then
            [ -f "$dir/.storage-id" ] && [ ! -L "$dir/.storage-id" ] &&
                [ "$(cat "$dir/.storage-id")" = "$marker" ] || continue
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

# Populate the caller's local migration plan. Listing and confirmation use
# the same checks. A saved path alone cannot identify an external volume.
plugin_storage_scan() {
    local cfg=/etc/mnt/plugins/configs/config.sh old file size
    unset EXT_PLUGIN_IPK_DIR EXT_PLUGIN_STORAGE_ID EXT_PLUGIN_RUN_INMEM
    problem="无法读取插件配置。"
    [ -f "$cfg" ] && [ ! -L "$cfg" ] && . "$cfg" || return 1
    [ "$(grep -c '^EXT_PLUGIN_IPK_DIR=' "$cfg")" = 1 ] || return 1
    problem="仅支持默认的内存运行模式。"
    [ "$EXT_PLUGIN_RUN_INMEM" = yes ] || return 1
    old="$EXT_PLUGIN_IPK_DIR"
    old_mount=""
    problem="原插件路径异常或原数据盘未就绪。"
    [ ! -L "$old" ] && { [ ! -e "$old" ] || [ -d "$old" ]; } || return 1
    case "$old" in
        /etc/log/plugins|/etc/mnt/plugins)
            [ -z "${EXT_PLUGIN_STORAGE_ID:-}" ] || return 1 ;;
        /etc/disk/*/ik-plugin-dir)
            problem="原外置目录没有磁盘标记，无法确认原盘。"
            [ -n "${EXT_PLUGIN_STORAGE_ID:-}" ] || return 1
            problem="原数据盘未就绪或磁盘标记不一致。"
            old_mount=$(plugin_storage_mount_id "${old%/*}") &&
                plugin_storage_valid "$old" "$EXT_PLUGIN_STORAGE_ID" "$old_mount" || return 1 ;;
        *) return 1 ;;
    esac
    problem="AList 数据目录冲突或异常，请先备份并确认有效副本。"
    alist_dir=$(plugin_storage_alist_source "$old" 2>/dev/null) || return 1
    if [ -d "$alist_dir" ] || [ -f "$old/alist.ipk" ]; then
        problem="请先在插件管理中停止 AList，再迁移其数据库。"
        command -v pidof >/dev/null && ! pidof alist >/dev/null 2>&1 || return 1
    fi
    problem="原插件文件异常或无法统计空间。"
    need=16384
    payload=()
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
    problem=""
}

# With no selection emit one JSON record per mount. With an explicit ID emit
# only the corresponding path, and only if that same mount is still eligible.
plugin_storage_disks() {
    local chosen="${1:-}" link disk id dest total free active reason seen=" "
    for link in /etc/disk_user/*; do
        [ -L "$link" ] && [ -d "$link" ] || continue
        disk=$(readlink -f "$link") || continue
        id=$(plugin_storage_mount_id "$disk" list) || continue
        [ -z "$chosen" ] || [ "$chosen" = "$id" ] || continue
        [[ "$seen" != *" $id "* ]] || continue
        seen="$seen$id "
        dest="$disk/ik-plugin-dir"
        active=false
        [[ "${EXT_PLUGIN_IPK_DIR:-}" == "$disk"/* ]] && active=true
        read -r total free <<< "$(plugin_storage_capacity_kib "$disk")"
        if ! [[ "$total" =~ ^[0-9]+$ && "$free" =~ ^[0-9]+$ ]]; then
            total=0
            free=0
        fi
        reason="$problem"
        if [ -z "$reason" ]; then
            if [ "$active" = true ]; then
                reason="当前正在使用此分区。"
            elif ! plugin_storage_mount_ok "$disk" "$id"; then
                reason="需要可写且受支持的独立数据分区。"
            elif [ -L "$dest" ] || { [ -e "$dest" ] &&
                    { [ ! -d "$dest" ] || [ ! -w "$dest" ] || [ ! -r "$dest" ] ||
                      [ ! -x "$dest" ] || ! plugin_storage_empty "$dest"; }; }; then
                reason="ik-plugin-dir 必须是可读写的普通空目录。"
            elif ((total == 0 || free < need)); then
                reason="分区空间不足，迁移后需至少保留 16 MiB。"
            fi
        fi
        if [ -n "$chosen" ]; then
            [ -z "$reason" ] || { echo "$reason" >&2; return 1; }
            printf '%s\n' "$disk"
            return 0
        fi
        jq -c -n --arg id "$id" --arg display "${link##*/}" --arg path "$disk" \
            --arg total "$total" --arg free "$free" --arg active "$active" --arg reason "$reason" \
            '{id:$id,label:$display,path:$path,total:($total|tonumber),free:($free|tonumber),
              active:($active=="true"),selectable:($reason==""),reason:$reason}' || return 1
    done
    if [ -n "$chosen" ]; then
        echo "所选分区未挂载或选择已过期，请刷新后重选。" >&2
        return 1
    fi
    return 0
}

plugin_storage_list() (
    local need alist_dir old_mount problem disks ready=true
    local -a payload
    plugin_storage_scan >/dev/null 2>&1 || ready=false
    disks=$(plugin_storage_disks) || return 1
    printf '%s\n' "$disks" | jq -c -s --arg current "${EXT_PLUGIN_IPK_DIR:-}" \
        --arg ready "$ready" --arg reason "$problem" \
        '{current:$current,ready:($ready=="true"),reason:$reason,disks:.}'
)

# Only archive a managed directory after every package was safely copied
# and removed from the source. Data and the old configuration stay together.
plugin_storage_archive() (
    local old="$1" backup=".ik-backup-$2" entry
    cd "${old%/*}" && [ . -ef "${old%/*}" ] || return 1
    [ ! -e "$backup" ] && [ ! -L "$backup" ] || return 1
    for entry in ik-plugin-dir/* ik-plugin-dir/.[!.]* ik-plugin-dir/..?*; do
        [ -e "$entry" ] || [ -L "$entry" ] || continue
        [ ! -L "$entry" ] || return 1
        case "${entry##*/}" in
            alist|.storage-id|.config.before) ;;
            *) return 1 ;;
        esac
    done
    plugin_storage_valid "$old" "$3" "$4" && mv ik-plugin-dir "$backup"
)

plugin_storage_copy() (
    local disk="$1" id="$2" cfg=/etc/mnt/plugins/configs/config.sh
    local old="$EXT_PLUGIN_IPK_DIR" old_id="${EXT_PLUGIN_STORAGE_ID:-}"
    local file dst stage token newcfg="" dev
    umask 077
    plugin_storage_mount_ok "$disk" "$id" || return 1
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
    [ -z "$old_mount" ] || plugin_storage_valid "$old" "$old_id" "$old_mount" || return 1
    plugin_storage_mount_ok "$disk" "$id" && [ "$(plugin_storage_device "$disk")" = "$dev" ] &&
        plugin_storage_same "$cfg" "$stage/.config.before" || return 1
    [ ! -L ik-plugin-dir ] || return 1
    if [ -e ik-plugin-dir ]; then rmdir ik-plugin-dir || return 1; fi
    mv "$stage" ik-plugin-dir || return 1
    stage=""
    [ "$(cat ik-plugin-dir/.storage-id 2>/dev/null)" = "$token" ] || return 1
    sync || return 1
    EXT_PLUGIN_IPK_DIR="$dst"
    EXT_PLUGIN_STORAGE_ID="$token"
    if ! plugin_storage_valid "$dst" "$token" "$id" ||
            { [ -n "$old_mount" ] && ! plugin_storage_valid "$old" "$old_id" "$old_mount"; } ||
            ! plugin_storage_same "$cfg" ik-plugin-dir/.config.before ||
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
        plugin_storage_valid "$dst" "$token" "$id" &&
            { [ -z "$old_mount" ] || plugin_storage_valid "$old" "$old_id" "$old_mount"; } &&
            plugin_storage_same "$file" "$dst/${file##*/}" || {
            echo "已切换路径，旧文件发生变化或磁盘离线，停止清理旧副本。" >&2
            return 0
        }
        rm -f "$file" || echo "旧安装包未能清理，已保留副本。" >&2
    done
    if [ -n "$old_mount" ]; then
        plugin_storage_valid "$dst" "$token" "$id" &&
            plugin_storage_archive "$old" "$token" "$old_id" "$old_mount" ||
            echo "已切换，旧目录保留在原位置，请检查后再切回。" >&2
    fi
    return 0
)

plugin_storage_prepare() {
    local need alist_dir old_mount problem disk
    local -a payload
    if [ "$#" != 1 ] || ! [[ "$1" =~ ^disk-[0-9]+-[0-9]+-[0-9]+(-[0-9a-f-]{36})?$ ]]; then
        echo "请先在分区列表中选择一个有效的数据分区。" >&2
        return 1
    fi
    plugin_storage_scan || { echo "$problem" >&2; return 1; }
    disk=$(plugin_storage_disks "$1") || return 1
    plugin_storage_copy "$disk" "$1" || {
        echo "迁移失败，请检查磁盘、文件和配置状态。" >&2
        return 1
    }
    . /etc/mnt/plugins/configs/config.sh && plugin_storage_valid "$EXT_PLUGIN_IPK_DIR" "$EXT_PLUGIN_STORAGE_ID" "$1" || {
        echo "切换后未能确认目标分区，请检查挂载和配置。" >&2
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
