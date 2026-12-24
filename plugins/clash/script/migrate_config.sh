#!/bin/sh
# Migrate only persisted ShellCrash settings; do not run upstream init.sh,
# which also edits the host's users, services and shell profiles.
set -eu
config_dir=$1
bin_dir=$2
config_file="$config_dir/ShellCrash.cfg"
[ -f "$config_file" ] || exit 0

if [ ! -f "$config_dir/.shellcrash-1.9.4" ]; then
    cp -p "$config_file" "$config_file.before-1.9.4"
    if [ -f "$config_dir/command.env" ]; then
        cp -p "$config_dir/command.env" "$config_dir/command.env.before-1.9.4"
    fi
    sed -i \
        -e 's/^clashcore=/crashcore=/' \
        -e 's/^clash_v=/core_v=/' \
        -e 's/^crashcore=clash.meta$/crashcore=meta/' \
        -e 's/^cpucore=armv8$/cpucore=arm64/' \
        -e 's/^redir_mod=Nft基础$/redir_mod=Redir模式/' \
        -e 's/^redir_mod=Nft混合$/redir_mod=Tproxy模式/' \
        -e 's/^redir_mod=Tproxy混合$/redir_mod=Tproxy模式/' \
        -e 's/^redir_mod=纯净模式$/firewall_area=4/' \
        -e 's/=\(已启用\|已开启\)$/=ON/' \
        -e 's/=\(未启用\|未开启\)$/=OFF/' \
        "$config_file"
    grep -q '^firewall_area=' "$config_file" || printf '\nfirewall_area=1\n' >> "$config_file"
    touch "$config_dir/.shellcrash-1.9.4"
fi

if grep -q '^versionsh_l=' "$config_file"; then
    sed -i 's/^versionsh_l=.*/versionsh_l=1.9.4release/' "$config_file"
else
    printf '\nversionsh_l=1.9.4release\n' >> "$config_file"
fi
if grep -q '^crashcore=meta$' "$config_file"; then
    if grep -q '^core_v=' "$config_file"; then
        sed -i 's/^core_v=.*/core_v=v1.19.36/' "$config_file"
    else
        printf 'core_v=v1.19.36\n' >> "$config_file"
    fi
fi

if [ -f "$config_dir/command.env" ]; then
    # BINDIR must be set before COMMAND expands it when command.env is sourced.
    # Keep an explicitly selected data directory instead of resetting it.
    bindir_line=$(sed -n '/^BINDIR=/{p;q;}' "$config_dir/command.env")
    case "$bindir_line" in
        ''|BINDIR=|"BINDIR=''"|'BINDIR=""')
            bindir_line="BINDIR='$bin_dir'"
            ;;
    esac
    temp_file="$config_dir/command.env.migrate.$$"
    cp -p "$config_dir/command.env" "$temp_file"
    {
        printf '%s\n' "$bindir_line"
        sed '/^BINDIR=/d' "$config_dir/command.env"
    } > "$temp_file"
    mv "$temp_file" "$config_dir/command.env"
fi
