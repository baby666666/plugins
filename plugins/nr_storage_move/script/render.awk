# Extend only the known market layout. Output is staged and checked before
# either live file is touched. The stock left-hand card is unchanged.
function includeAsset(file,    line,status) {
    while ((status = getline line < file) > 0) print line
    close(file)
    if (status < 0) failed = 1
}
/nr-storage-market/ { failed = 1 }
mode == "web" {
    if (index($0, "name=\"viewport\"")) viewport++
    if ($0 ~ /<\/head>/) {
        if (!viewport) print "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
        print "<style>/* nr-storage-market */"
        includeAsset(base "/html/storage.css")
        print "</style>"
        styles++
    }
    if (index($0, ":percentage=\"explusage.precentage\"")) {
        print "                            <nr-storage-picker @changed=\"loadInitData\"></nr-storage-picker>"
        card++
        skip = 1
        next
    }
    if (skip) {
        if (index($0, "</el-popover>")) {
            if ((getline) <= 0 || $0 !~ /^[ \t]*<\/div>[ \t]*$/) failed = 1
            skip = 0
        }
        next
    }
    if (index($0, "if (index >= files.length) {")) {
        print
        includeAsset(base "/html/storage.js")
        loader++
        next
    }
    if (index($0, "readyScript.textContent=")) app++
    print
    next
}
mode == "store" {
    if (index($0, "if [ -d \"$EXT_PLUGIN_IPK_DIR\" ] || checkExtStorage; then")) {
        print "        if [ -d \"$EXT_PLUGIN_IPK_DIR\" ]; then"
        readonly++
        next
    }
    if ($0 == "__install()") { print "__nr_original_install()"; installs++; next }
    if ($0 == "uninstall()") { print "__nr_original_uninstall()"; removals++; next }
    if ($0 ~ /^[ \t]+bash .*EXT_PLUGIN_INSTALL_DIR.*\/uninstall.sh"$/) {
        print $0 " || return 1"
        next
    }
    if ($0 == "checkExtStorage()") {
        skip = 1
        guard++
        next
    }
    if (skip) {
        if ($0 == "}") {
            skip = 0
            includeAsset(base "/script/market-actions.sh")
        }
        next
    }
    print
}
END {
    if (failed || skip) exit 1
    if (mode == "web" && styles == 1 && card == 1 && loader == 1 && app == 1) exit 0
    if (mode == "store" && readonly == 1 && guard == 1 && installs == 1 && removals == 1) exit 0
    exit 1
}
