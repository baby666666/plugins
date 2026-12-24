#!/bin/bash /etc/ikcommon
. /tmp/iktmp/plugins/nr_storage_move/script/plugin_storage.sh || exit 1

show()
{
    local storage
    storage=$(plugin_storage_list) || {
        echo "无法读取存储配置，请检查磁盘管理。"
        return 1
    }
    printf '{"storage":%s}\n' "$storage"
}

save()
{
    local detail message
    if [ "${confirm_move:-}" != yes ] || ! [[ "${disk_id:-}" =~ ^[a-zA-Z0-9_-]{1,160}$ ]]; then
        echo "请先选择目标分区并确认切换。"
        return 1
    fi
    detail=$(plugin_storage_locked plugin_storage_prepare "$disk_id" 2>&1) && return 0
    # func_api embeds stdout inside a JSON string for failed actions.
    message=$(printf '%s' "$detail" | tail -n 1 | tr -d '[:cntrl:]"\\')
    echo "${message:-切换未完成，请刷新后检查原分区与目标分区。}"
    return 1
}
