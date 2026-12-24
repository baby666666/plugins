# nr-storage-market: a read or a cached page must never change the disk.
checkExtStorage()
{
    echo "请刷新插件市场，在扩展存储空间中手动选择分区。"
    return 1
}

__nr_write()
{
    unset EXT_PLUGIN_STORAGE_ID
    . /etc/mnt/plugins/configs/config.sh || return 1
    if [ -n "$EXT_PLUGIN_STORAGE_ID" ] || [[ "$EXT_PLUGIN_IPK_DIR" == /etc/disk/* ]]; then
        plugin_storage_valid || {
            echo "原插件数据盘未就绪，请先恢复原盘。"
            return 1
        }
    fi
    "$@"
}

__nr_manage()
(
    . /tmp/iktmp/plugins/nr_storage_move/script/plugin_storage.sh || return 1
    plugin_storage_locked __nr_write "$@" 2>&1
)

__install()
{
    __nr_manage __nr_original_install "$@"
}

uninstall()
{
    __nr_manage __nr_original_uninstall "$@"
}
