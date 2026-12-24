"""Exercise the plugin storage policy without real block devices or router paths."""

import json
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import tarfile
import tempfile
import unittest

import build

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "plugins/nr_storage_move/script/plugin_storage.sh"


class StorageTest(unittest.TestCase):
    def setUp(self):
        # The router accepts only simple absolute paths for mount points.
        temp = tempfile.TemporaryDirectory(dir="/tmp")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.etc = self.root / "etc"
        self.disks = self.etc / "disk"
        self.aliases = self.etc / "disk_user"
        self.old = self.etc / "log/plugins"
        self.legacy = self.etc / "mnt/plugins"
        self.configs = self.legacy / "configs"
        self.config = self.configs / "config.sh"
        self.runtime = self.root / "tmp/iktmp/plugins"
        for path in [self.old, self.configs, self.disks, self.aliases, self.runtime / "logs"]:
            path.mkdir(parents=True)
        self.write_config(self.old)
        self.mounts = {}
        self.mountinfo = self.root / "proc/self/mountinfo"
        self.mountinfo.parent.mkdir(parents=True)
        uuid = self.root / "proc/sys/kernel/random/uuid"
        uuid.parent.mkdir(parents=True)
        uuid.write_text("ee436b49-96ba-460d-8a72-dd7014a93256\n")
        self.script = self.root / "plugin_storage.sh"
        # One pass so the /tmp prefix of the scratch directory isn't rewritten again.
        self.script.write_text(self.map_paths(SCRIPT.read_text()))

    def map_paths(self, source):
        return re.sub(
            r"/(?:etc|tmp|boot|proc)\b",
            lambda m: f"{self.root}{m.group()}",
            source,
        )

    def test_store_package_lifecycle(self):
        name = 'nr_storage_move'
        source = ROOT / 'plugins' / name
        entry = build.build_plugin(str(source), str(self.root))
        self.assertEqual(entry['name'], name)
        self.assertEqual(entry['compatibility'], ['x86_64'])
        filename = f"plugin-{name}-x86_64-v{entry['version']}-Build{entry['build']}.ipk"
        package = self.root / filename
        installed = self.runtime / name
        with tarfile.open(package, 'r:gz') as archive:
            self.assertEqual(set(archive.getnames()), {
                './install.sh', './script/plugin_storage.sh', './html/logo.png', './html/metadata.json'
            })
            self.assertEqual(archive.getmember('./install.sh').mode, 0o755)
            for member in archive:
                path = installed / member.name
                path.parent.mkdir(parents=True, exist_ok=True)
                data = archive.extractfile(member).read()
                if path.suffix == '.sh':
                    self.assertEqual(data, (source / member.name).read_bytes())
                    data = self.map_paths(data.decode()).encode()
                path.write_bytes(data)
        self.assertEqual(json.loads((installed / 'html/metadata.json').read_bytes())['name'], name)
        disk = self.add_disk()
        self.mountinfo.write_text(f"10 1 8:17 / {disk.parent} rw - ext4 /dev/sdb1 rw\n")
        original = self.config.read_bytes()
        (self.old / 'app.ipk').write_bytes(b'existing package')
        cached = self.old / f'{name}.ipk'
        shutil.copyfile(package, cached)
        # The stock store saves the IPK before invoking its installer. Use its
        # actual metadata and isolate only the router paths and hardware probes.
        wrapper = f"""
            stat() {{ case "$(readlink -f "$3")" in
                {disk.parent}|{disk.parent}/*) echo 17 ;; *) echo 1 ;; esac; }}
            uname() {{ echo x86_64; }}
            sync() {{ :; }}
            source "$0" "$1"
        """

        def invoke(action, expected=0):
            result = subprocess.run(['bash', '-c', wrapper, str(installed / 'install.sh'), action],
                                    cwd=self.root, capture_output=True, text=True, timeout=12,
                                    env={'PATH': '/usr/bin:/bin', 'LC_ALL': 'C'})
            self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
            self.assertFalse((self.runtime.parent / '.plugin-storage.lock').exists())

        (self.etc / 'release').write_text('VERSION=3.7.27\n')
        invoke('boot')
        self.assertEqual(self.config.read_bytes(), original)
        self.assertTrue(cached.exists())
        (self.etc / 'release').write_text('VERSION=3.7.28\n')
        invoke('new', 1)
        self.assertFalse(disk.exists())
        self.assertEqual(self.config.read_bytes(), original)
        (self.etc / 'release').write_text('VERSION=3.7.27\n')
        shutil.copyfile(package, cached)
        invoke('new')
        self.assertEqual((disk / 'app.ipk').read_bytes(), b'existing package')
        self.assertFalse((self.old / 'app.ipk').exists())
        self.assertFalse(cached.exists())
        self.assertFalse((disk / cached.name).exists())
        self.assertIn(f'EXT_PLUGIN_IPK_DIR={disk}\n', self.config.read_text())
        migrated = self.config.read_bytes()
        shutil.copyfile(package, disk / cached.name)
        invoke('new')
        self.assertFalse((disk / cached.name).exists())
        self.assertEqual(self.config.read_bytes(), migrated)

    def write_config(self, ipk):
        self.config.write_text(
            f"INN_PLUGIN_INSTALL_DIR={self.etc}/mnt/iplugins\n"
            f"EXT_PLUGIN_CONFIG_DIR={self.configs}\n"
            f"EXT_PLUGIN_LOG_DIR={self.runtime}/logs\n"
            f"RMT_PLUGIN_REPOS_DIR={self.configs}/repos\n"
            f"EXT_PLUGIN_IPK_DIR={ipk}\n"
            f"EXT_PLUGIN_INSTALL_DIR={self.runtime}\n"
            "EXT_PLUGIN_RUN_INMEM=yes\n"
            "# existing custom settings\nOTHER_SETTING=keep\n"
        )

    def add_disk(self, name="sdb1", *, minor=17, free=2**21, fs="ext4", access="rw"):
        mount = self.disks / name
        mount.mkdir()
        (self.aliases / name).symlink_to(mount, target_is_directory=True)
        self.mounts[mount] = (minor, free, fs, access)
        return mount / "ik-plugin-dir"

    def prepare(self, *, busy=False, success=True, overrides="", incoming=0):
        lines = ["1 0 8:1 / / rw,relatime - ext4 /dev/sda1 rw"]
        devices, space = [], []
        for number, (mount, (minor, free, fs, access)) in enumerate(self.mounts.items(), 10):
            lines.append(f"{number} 1 8:{minor} / {mount} {access},relatime - "
                         f"{fs} /dev/{mount.name} {access}")
            # All mock partitions share a major number, so the minor is unique.
            devices.append(f"{mount}|{mount}/*) echo {minor} ;;")
            space.append(f"{mount}|{mount}/*) echo {free} ;;")
        self.mountinfo.write_text("\n".join(lines) + "\n")
        command = f"""
            source {shlex.quote(str(self.script))} || exit 90
            plugin_storage_device() {{
                case "$(readlink -f "$1")" in
                    {' '.join(devices)}
                    *) echo 1 ;;
                esac
            }}
            plugin_storage_free_kib() {{
                case "$1" in
                    {' '.join(space)}
                    *) echo 2097152 ;;
                esac
            }}
            pidof() {{ {'echo 99999' if busy else 'return 1'}; }}
            sync() {{ :; }}
            {overrides}
            plugin_storage_prepare {int(incoming)}
            result=$?
            printf '\\nIPK=%s\\n' "$EXT_PLUGIN_IPK_DIR"
            exit "$result"
        """
        result = subprocess.run(
            ["bash", "--noprofile", "--norc", "-c", command],
            cwd=self.root, capture_output=True, text=True, timeout=12,
            env={"PATH": "/usr/bin:/bin", "LC_ALL": "C", "TMPDIR": str(self.root / "tmp")},
        )
        detail = f"exit={result.returncode}\n{result.stdout}\n{result.stderr}"
        self.assertIn("\nIPK=", result.stdout, detail)
        self.assertEqual(result.returncode, 0 if success else 1, detail)
        return result.stdout.split("\nIPK=")[-1].strip()

    def expect_unchanged(self):
        before = self.config.read_bytes()
        (self.old / "app.ipk").write_bytes(b"only copy")
        self.prepare(success=False)
        self.assertEqual(self.config.read_bytes(), before)
        self.assertEqual((self.old / "app.ipk").read_bytes(), b"only copy")

    def test_no_disk(self):
        self.expect_unchanged()
        self.assertFalse(list(self.etc.rglob("ik-plugin-dir")))

    def test_same_device_refused(self):
        target = self.add_disk("sda1", minor=1)
        self.expect_unchanged()
        self.assertFalse(target.exists())

    def test_unmounted_directory_refused(self):
        target = self.add_disk()
        self.mounts.clear()
        self.expect_unchanged()
        self.assertFalse(target.exists())

    def test_readonly_disk_refused(self):
        target = self.add_disk(access="ro")
        self.expect_unchanged()
        self.assertFalse(target.exists())

    def test_unusable_filesystem_refused(self):
        target = self.add_disk(fs="vfat")
        self.expect_unchanged()
        self.assertFalse(target.exists())

    def test_custom_mode_stays_unchanged(self):
        target = self.add_disk()
        self.config.write_text(self.config.read_text().replace("RUN_INMEM=yes", "RUN_INMEM=no"))
        self.expect_unchanged()
        self.assertFalse(target.exists())

    def test_low_space(self):
        self.add_disk(free=0)
        self.expect_unchanged()

    def test_package_conflict(self):
        target = self.add_disk()
        target.mkdir()
        (target / "app.ipk").write_bytes(b"unrelated")
        self.expect_unchanged()
        self.assertEqual((target / "app.ipk").read_bytes(), b"unrelated")

    def test_symlink_does_not_redirect_into_system_partition(self):
        target = self.add_disk()
        target.symlink_to(self.configs, target_is_directory=True)
        self.expect_unchanged()
        self.assertFalse((self.configs / "app.ipk").exists())

    def test_copy_failure_keeps_source_and_configuration(self):
        target = self.add_disk()
        (self.old / "app.ipk").write_bytes(b"keep original")
        before = self.config.read_bytes()
        self.prepare(overrides='cp() { [[ "$2" != *.ipk ]] && command cp "$@"; }', success=False)
        self.assertFalse(target.exists())
        self.assertEqual(list(target.parent.iterdir()), [])
        self.assertEqual(self.config.read_bytes(), before)
        self.assertEqual((self.old / "app.ipk").read_bytes(), b"keep original")

    def test_corrupted_copy_rejected(self):
        self.add_disk()
        (self.old / "app.ipk").write_bytes(b"keep original")
        before = self.config.read_bytes()
        self.prepare(overrides=r"""
            cp() {
                command cp "$@" || return 1
                local destination="${!#}"
                if [[ -d "$destination" ]]; then
                    destination="$destination/app.ipk"
                fi
                if [[ "$destination" == *.ipk && -f "$destination" ]]; then
                    printf 'bad copy' >> "$destination"
                fi
            }
        """, success=False)
        self.assertEqual(self.config.read_bytes(), before)
        self.assertEqual((self.old / "app.ipk").read_bytes(), b"keep original")

    def test_prefer_existing_empty_directory(self):
        larger = self.add_disk(free=2**23)
        marked = self.add_disk("sdc1", minor=33)
        marked.mkdir()
        self.assertEqual(self.prepare(), str(marked))
        self.assertFalse(larger.exists())

    def test_largest_available(self):
        smaller = self.add_disk()
        larger = self.add_disk("sdc1", minor=33, free=2**23)
        self.assertEqual(self.prepare(), str(larger))
        self.assertFalse(smaller.exists())

    def test_new_package_counts_toward_required_space(self):
        small = self.add_disk(free=20 * 1024)
        small.mkdir()
        large = self.add_disk("sdc1", minor=33, free=100 * 1024)
        self.assertEqual(self.prepare(incoming=43 * 1024), str(large))
        self.assertEqual(list(small.iterdir()), [])

    def test_stale_storage_pin_prevents_reassignment(self):
        target = self.add_disk()
        with self.config.open('a') as config:
            config.write('EXT_PLUGIN_STORAGE_ID=lost-volume\n')
        self.expect_unchanged()
        self.assertFalse(target.exists())

    def test_legacy_layout_only_moves_active_packages(self):
        target = self.add_disk()
        self.write_config(self.legacy)
        (self.legacy / "app.ipk").write_bytes(b"active")
        (self.old / "app.ipk").write_bytes(b"stale")
        self.assertEqual(self.prepare(), str(target))
        self.assertEqual((target / "app.ipk").read_bytes(), b"active")
        self.assertEqual((self.old / "app.ipk").read_bytes(), b"stale")
        self.assertTrue(self.config.is_file())

    def test_migrate_and_repeat(self):
        target = self.add_disk()
        (self.old / "alist.ipk").write_bytes(b"alist")
        (self.old / "app.ipk").write_bytes(b"application")
        (self.old / "other.log").write_bytes(b"keep")
        (self.configs / "alist").mkdir()
        (self.configs / "alist/autostart").touch()
        data = self.old / "alist"
        data.mkdir()
        (data / "data.db").write_bytes(b"database")
        (data / "data.db-wal").write_bytes(b"wal")
        (data / ".extra").write_bytes(b"hidden")
        (data / "log").symlink_to(self.runtime / "logs")
        config_before = self.config.read_text()
        self.assertEqual(self.prepare(), str(target))
        self.assertEqual((target / ".config.before").read_text(), config_before)
        config_after = self.config.read_text().splitlines()
        self.assertIn(f"EXT_PLUGIN_IPK_DIR={target}", config_after)
        storage_id = (target / ".storage-id").read_text().strip()
        self.assertIn(f"EXT_PLUGIN_STORAGE_ID={storage_id}", config_after)
        for line in config_before.splitlines():
            if not line.startswith("EXT_PLUGIN_IPK_DIR="):
                self.assertIn(line, config_after)
        self.assertEqual((target / "alist.ipk").read_bytes(), b"alist")
        self.assertEqual((target / "app.ipk").read_bytes(), b"application")
        self.assertFalse((self.old / "app.ipk").exists())
        self.assertFalse((self.old / "alist.ipk").exists())
        self.assertEqual((self.old / "other.log").read_bytes(), b"keep")
        self.assertTrue((self.configs / "alist/autostart").is_file())
        self.assertEqual((target / "alist/data.db").read_bytes(), b"database")
        self.assertEqual((target / "alist/data.db-wal").read_bytes(), b"wal")
        self.assertEqual((target / "alist/.extra").read_bytes(), b"hidden")
        self.assertEqual((target / "alist/log").readlink(), self.runtime / "logs")
        self.assertEqual((data / "data.db").read_bytes(), b"database")
        (target / "alist/data.db").write_bytes(b"updated after migration")
        self.assertEqual(self.prepare(), str(target))
        self.assertEqual(self.config.read_text().splitlines(), config_after)
        self.assertEqual((target / "alist/data.db").read_bytes(), b"updated after migration")

    def test_disk_removal_never_switches_silently(self):
        target = self.add_disk()
        (self.old / "app.ipk").write_bytes(b"original")
        self.assertEqual(self.prepare(), str(target))
        before = self.config.read_bytes()
        self.mounts.clear()
        target.parent.rename(self.root / "offline")
        replacement = self.add_disk("sdc1", minor=33)
        self.prepare(success=False)
        self.assertEqual(self.config.read_bytes(), before)
        self.assertFalse(replacement.exists())
        self.assertFalse(target.exists())

    def test_different_disk_same_mount_rejected(self):
        target = self.add_disk()
        (self.old / "app.ipk").write_bytes(b"original")
        self.assertEqual(self.prepare(), str(target))
        before = self.config.read_bytes()
        target.rename(self.root / "original")
        target.mkdir()
        (target / ".storage-id").write_text("00000000-0000-0000-0000-000000000000\n")
        self.prepare(success=False)
        self.assertEqual(self.config.read_bytes(), before)
        self.assertFalse((target / "app.ipk").exists())

    def test_running_alist_delays_migration(self):
        self.add_disk()
        (self.old / "alist.ipk").write_bytes(b"application")
        data = self.old / "alist"
        data.mkdir()
        (data / "data.db").write_bytes(b"active database")
        before = self.config.read_bytes()
        self.prepare(busy=True, success=False)
        self.assertEqual(self.config.read_bytes(), before)
        self.assertEqual((data / "data.db").read_bytes(), b"active database")
        self.assertEqual((self.old / "alist.ipk").read_bytes(), b"application")

    def test_chroot_alist_preserves_data_and_autostart(self):
        target = self.add_disk()
        host = self.old / 'alist'
        jailed = self.root / 'tmp/iktmp/chroot' / host.relative_to('/')
        jailed.mkdir(parents=True)
        host.mkdir()
        (host / 'autostart').touch()
        (jailed / 'data.db').write_bytes(b'alist database')
        (jailed / 'data.db-wal').write_bytes(b'wal')
        self.assertEqual(self.prepare(), str(target))
        self.assertEqual((target / 'alist/data.db').read_bytes(), b'alist database')
        self.assertEqual((target / 'alist/data.db-wal').read_bytes(), b'wal')
        self.assertTrue((target / 'alist/autostart').exists())
        self.assertTrue((jailed / 'data.db').is_file())

    def test_two_alist_sources_stop_migration(self):
        target = self.add_disk()
        host = self.old / 'alist'
        jailed = self.root / 'tmp/iktmp/chroot' / host.relative_to('/')
        for entry, data in [(jailed, b'one'), (host, b'two')]:
            entry.mkdir(parents=True)
            (entry / 'data.db').write_bytes(data)
        self.expect_unchanged()
        self.assertFalse(target.exists())
        self.assertEqual((jailed / 'data.db').read_bytes(), b'one')
        self.assertEqual((host / 'data.db').read_bytes(), b'two')


if __name__ == "__main__":
    unittest.main(verbosity=2)
