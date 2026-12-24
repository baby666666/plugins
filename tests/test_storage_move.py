"""Exercise the plugin storage policy without real block devices or router paths."""

import json
from pathlib import Path
import re
import shlex
import subprocess
import tempfile
import unittest
import uuid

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
        self.uuid = self.root / "proc/sys/kernel/random/uuid"
        self.uuid.parent.mkdir(parents=True)
        self.boot_id = self.uuid.with_name('boot_id')
        self.boot_id.write_text(f"{uuid.uuid4()}\n")
        self.script = self.root / "plugin_storage.sh"
        # One pass so the /tmp prefix of the scratch directory isn't rewritten again.
        self.script.write_text(self.map_paths(SCRIPT.read_text()))

    def map_paths(self, source):
        return re.sub(
            r"/(?:etc|tmp|boot|proc)\b",
            lambda m: f"{self.root}{m.group()}",
            source,
        )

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

    def add_disk(self, name="sdb1", *, minor=17, free=2**21, label=None):
        mount = self.disks / name
        mount.mkdir()
        (self.aliases / (label or name)).symlink_to(mount, target_is_directory=True)
        self.mounts[mount] = dict(number=10 + len(self.mounts), minor=minor, free=free,
                                  fs="ext4", access="rw", total=2**24)
        return mount / "ik-plugin-dir"

    def call(self, command, *, busy=False, success=True, overrides=""):
        self.uuid.write_text(f"{uuid.uuid4()}\n")
        lines = ["1 0 8:1 / / rw,relatime - ext4 /dev/sda1 rw"]
        devices, space = [], []
        for mount, data in self.mounts.items():
            lines.append(f"{data['number']} 1 8:{data['minor']} / {mount} {data['access']},relatime "
                         f"- {data['fs']} /dev/{mount.name} {data['access']}")
            devices.append(f"{mount}|{mount}/*) echo {data['minor']} ;;")
            space.append(f"{mount}|{mount}/*) echo {data['total']} {data['free']} ;;")
        self.mountinfo.write_text("\n".join(lines) + "\n")
        wrapped = f"""
            source {shlex.quote(str(self.script))} || exit 90
            plugin_storage_device() {{
                case "$(readlink -f "$1")" in
                    {' '.join(devices)}
                    *) echo 1 ;;
                esac
            }}
            plugin_storage_capacity_kib() {{
                case "$(readlink -f "$1")" in
                    {' '.join(space)}
                    *) return 1 ;;
                esac
            }}
            pidof() {{ {'echo 99999' if busy else 'return 1'}; }}
            sync() {{ :; }}
            {overrides}
            {command}
        """
        result = subprocess.run(
            ["bash", "--noprofile", "--norc", "-c", wrapped],
            cwd=self.root, capture_output=True, text=True, timeout=12,
            env={"PATH": "/usr/bin:/bin", "LC_ALL": "C", "TMPDIR": str(self.root / "tmp")},
        )
        detail = f"exit={result.returncode}\n{result.stdout}\n{result.stderr}"
        self.assertEqual(result.returncode, 0 if success else 1, detail)
        self.assertFalse((self.runtime.parent / '.plugin-storage.lock').exists())
        return result.stdout

    def listing(self):
        result = json.loads(self.call('plugin_storage_list'))
        self.assertIsInstance(result['ready'], bool)
        for disk in result['disks']:
            self.assertIsInstance(disk['active'], bool)
            self.assertIsInstance(disk['selectable'], bool)
            if not disk['selectable']:
                self.assertTrue(disk['reason'])
        return result

    def entry(self, target):
        entries = [d for d in self.listing()['disks'] if d['path'] == str(target.parent)]
        self.assertEqual(len(entries), 1)
        return entries[0]

    def prepare(self, choice, **kwargs):
        command = "plugin_storage_locked plugin_storage_prepare"
        if isinstance(choice, Path):
            choice = self.entry(choice)['id']
        if choice is not None:
            command += " " + shlex.quote(choice)
        self.call(command, **kwargs)
        return re.search(r"^EXT_PLUGIN_IPK_DIR=(.*)$", self.config.read_text(), re.M)[1]

    def expect_unchanged(self, choice):
        before = self.config.read_bytes()
        (self.old / "app.ipk").write_bytes(b"only copy")
        self.prepare(choice, success=False)
        self.assertEqual(self.config.read_bytes(), before)
        self.assertEqual((self.old / "app.ipk").read_bytes(), b"only copy")

    def test_no_disk(self):
        self.assertEqual(self.listing()['disks'], [])
        self.expect_unchanged('disk-10-8-17')
        self.assertFalse(list(self.etc.rglob("ik-plugin-dir")))

    def test_list_is_read_only_and_reports_user_label_and_capacity(self):
        label = '数据盘 "A"'
        target = self.add_disk(label=label)
        config = self.config.read_bytes()
        listing = self.listing()
        self.assertEqual(listing['current'], str(self.old))
        self.assertTrue(listing['ready'])
        self.assertEqual(len(listing['disks']), 1)
        item = listing['disks'][0]
        self.assertEqual(item['label'], label)
        self.assertEqual(item['path'], str(target.parent))
        self.assertEqual((item['total'], item['free']), (2**24, 2**21))
        self.assertTrue(item['selectable'])
        self.assertFalse(item['active'])
        self.assertEqual(self.config.read_bytes(), config)
        self.assertEqual(list(target.parent.iterdir()), [])

    def test_no_implicit_destination_or_arbitrary_path(self):
        target = self.add_disk()
        for choice in [None, "", "disk-99-8-99", str(target.parent)]:
            with self.subTest(choice=choice):
                self.expect_unchanged(choice)
                self.assertFalse(target.exists())

    def test_invalid_disks_unavailable(self):
        for name, field, value in [('sda1', 'minor', 1), ('sdb1', 'fs', 'vfat'),
                                   ('sdc1', 'access', 'ro')]:
            with self.subTest(name=name):
                target = self.add_disk(name, minor=17 + len(self.mounts))
                choice = self.entry(target)['id']
                self.mounts[target.parent][field] = value
                self.assertFalse(any(d['selectable'] and d['path'] == str(target.parent)
                                     for d in self.listing()['disks']))
                self.expect_unchanged(choice)
                self.assertFalse(target.exists())

    def test_changed_mount_id_after_listing_refused(self):
        target = self.add_disk()
        choice = self.entry(target)['id']
        self.mounts[target.parent]['number'] += 1
        self.assertNotEqual(self.entry(target)['id'], choice)
        self.expect_unchanged(choice)
        self.assertFalse(target.exists())

    def test_previous_boot_selection_refused(self):
        target = self.add_disk()
        choice = self.entry(target)['id']
        self.boot_id.write_text(f"{uuid.uuid4()}\n")
        self.assertNotEqual(self.entry(target)['id'], choice)
        self.expect_unchanged(choice)
        self.assertFalse(target.exists())

    def test_remount_during_copy_preserves_original(self):
        target = self.add_disk()
        before = self.config.read_bytes()
        (self.old / 'app.ipk').write_bytes(b'original')
        self.prepare(target, overrides=f"""
            cp() {{
                command cp "$@" || return 1
                if [[ "$2" == *.ipk ]]; then
                    sed -i 's/^10 1 8:17 /99 1 8:17 /' {self.mountinfo}
                fi
            }}
        """, success=False)
        self.assertIn('99 1 8:17 ', self.mountinfo.read_text())
        self.assertEqual(self.config.read_bytes(), before)
        self.assertEqual((self.old / 'app.ipk').read_bytes(), b'original')
        self.assertFalse(target.exists())

    def test_unmounted_directory_refused(self):
        target = self.add_disk()
        choice = self.entry(target)['id']
        self.mounts.clear()
        self.expect_unchanged(choice)
        self.assertFalse(target.exists())

    def test_custom_mode_stays_unchanged(self):
        target = self.add_disk()
        choice = self.entry(target)['id']
        self.config.write_text(self.config.read_text().replace("RUN_INMEM=yes", "RUN_INMEM=no"))
        self.expect_unchanged(choice)
        self.assertFalse(target.exists())

    def test_low_space_never_uses_other_disk(self):
        target = self.add_disk()
        other = self.add_disk('sdc1', minor=33)
        choice = self.entry(target)['id']
        self.mounts[target.parent]['free'] = 0
        self.assertFalse(self.entry(target)['selectable'])
        self.expect_unchanged(choice)
        self.assertFalse(target.exists())
        self.assertFalse(other.exists())

    def test_free_space_rechecked_against_pending_packages(self):
        target = self.add_disk(free=16 * 1024 + 64)
        choice = self.entry(target)['id']
        package = self.old / 'new.ipk'
        package.write_bytes(b'A' * (128 * 1024))
        self.expect_unchanged(choice)
        self.assertEqual(package.stat().st_size, 128 * 1024)
        self.assertFalse(target.exists())

    def test_package_conflict(self):
        target = self.add_disk()
        choice = self.entry(target)['id']
        target.mkdir()
        (target / "app.ipk").write_bytes(b"unrelated")
        self.assertFalse(self.entry(target)['selectable'])
        self.expect_unchanged(choice)
        self.assertEqual((target / "app.ipk").read_bytes(), b"unrelated")

    def test_symlink_does_not_redirect_into_system_partition(self):
        target = self.add_disk()
        choice = self.entry(target)['id']
        target.symlink_to(self.configs, target_is_directory=True)
        self.expect_unchanged(choice)
        self.assertFalse((self.configs / "app.ipk").exists())

    def test_copy_failure_keeps_source_and_configuration(self):
        target = self.add_disk()
        (self.old / "app.ipk").write_bytes(b"keep original")
        before = self.config.read_bytes()
        self.prepare(target, overrides='cp() { [[ "$2" != *.ipk ]] && command cp "$@"; }', success=False)
        self.assertFalse(target.exists())
        self.assertEqual(list(target.parent.iterdir()), [])
        self.assertEqual(self.config.read_bytes(), before)
        self.assertEqual((self.old / "app.ipk").read_bytes(), b"keep original")

    def test_corrupted_copy_rejected(self):
        target = self.add_disk()
        (self.old / "app.ipk").write_bytes(b"keep original")
        before = self.config.read_bytes()
        self.prepare(target, overrides=r"""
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

    def test_configuration_write_failure_preserves_old_packages(self):
        target = self.add_disk()
        before = self.config.read_bytes()
        (self.old / 'app.ipk').write_bytes(b'old')
        self.prepare(target, overrides=r"""
            mv() {
                [[ "${!#}" != */configs/config.sh ]] || return 1
                command mv "$@"
            }
        """, success=False)
        self.assertEqual(self.config.read_bytes(), before)
        self.assertEqual((self.old / 'app.ipk').read_bytes(), b'old')
        self.assertEqual(list(self.configs.glob('config.sh.*')), [])
        self.assertFalse(target.exists())

    def test_user_can_choose_smaller_disk_despite_another_empty_marker(self):
        target = self.add_disk()
        larger = self.add_disk("sdc1", minor=33, free=2**23)
        larger.mkdir()
        self.assertEqual(self.prepare(target), str(target))
        self.assertEqual(list(larger.iterdir()), [])
        active = self.entry(target)
        self.assertTrue(active['active'])
        self.assertFalse(active['selectable'])
        self.assertTrue(self.entry(larger)['selectable'])

    def test_move_between_external_disks_and_back(self):
        first = self.add_disk()
        second = self.add_disk("sdc1", minor=33)
        (self.old / 'app.ipk').write_bytes(b'first package')
        self.assertEqual(self.prepare(first), str(first))
        (first / 'alist').mkdir()
        (first / 'alist/data.db').write_bytes(b'first database')
        (first / 'new.ipk').write_bytes(b'installed later')
        self.assertEqual(self.prepare(second), str(second))
        self.assertEqual((second / 'app.ipk').read_bytes(), b'first package')
        self.assertEqual((second / 'new.ipk').read_bytes(), b'installed later')
        self.assertFalse((first / 'new.ipk').exists())
        self.assertTrue(self.entry(first)['selectable'])
        self.assertEqual((second / 'alist/data.db').read_bytes(), b'first database')
        (second / 'alist/data.db').write_bytes(b'updated database')
        (second / 'app.ipk').write_bytes(b'upgraded')
        self.assertEqual(self.prepare(first), str(first))
        self.assertEqual((first / 'app.ipk').read_bytes(), b'upgraded')
        self.assertEqual((first / 'new.ipk').read_bytes(), b'installed later')
        self.assertEqual((first / 'alist/data.db').read_bytes(), b'updated database')
        self.assertFalse((second / 'app.ipk').exists())

    def test_legacy_external_source_without_marker_is_not_moved(self):
        old = self.add_disk()
        old.mkdir()
        (old / 'app.ipk').write_bytes(b'existing')
        self.write_config(old)
        other = self.add_disk('sdc1', minor=33)
        before = self.config.read_bytes()
        self.assertTrue(self.entry(old)['active'])
        self.assertFalse(self.listing()['ready'])
        self.prepare(other, success=False)
        self.assertFalse(other.exists())
        self.assertEqual(self.config.read_bytes(), before)
        self.assertEqual((old / 'app.ipk').read_bytes(), b'existing')

    def test_stale_storage_pin_prevents_reassignment(self):
        target = self.add_disk()
        with self.config.open('a') as config:
            config.write('EXT_PLUGIN_STORAGE_ID=lost-volume\n')
        self.expect_unchanged(target)
        self.assertFalse(target.exists())

    def test_legacy_layout_only_moves_active_packages(self):
        target = self.add_disk()
        self.write_config(self.legacy)
        (self.legacy / "app.ipk").write_bytes(b"active")
        (self.old / "app.ipk").write_bytes(b"stale")
        self.assertEqual(self.prepare(target), str(target))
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
        self.assertEqual(self.prepare(target), str(target))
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
        self.assertEqual(self.prepare(target, success=False), str(target))
        self.assertEqual(self.config.read_text().splitlines(), config_after)
        self.assertEqual((target / "alist/data.db").read_bytes(), b"updated after migration")

    def test_disk_removal_never_switches_silently(self):
        target = self.add_disk()
        (self.old / "app.ipk").write_bytes(b"original")
        self.assertEqual(self.prepare(target), str(target))
        before = self.config.read_bytes()
        self.mounts.clear()
        target.parent.rename(self.root / "offline")
        replacement = self.add_disk("sdc1", minor=33)
        self.assertFalse(self.listing()["ready"])
        self.prepare(replacement, success=False)
        self.assertEqual(self.config.read_bytes(), before)
        self.assertFalse(replacement.exists())
        self.assertFalse(target.exists())

    def test_different_disk_same_mount_rejected(self):
        target = self.add_disk()
        (self.old / "app.ipk").write_bytes(b"original")
        self.assertEqual(self.prepare(target), str(target))
        before = self.config.read_bytes()
        target.rename(self.root / "original")
        target.mkdir()
        (target / ".storage-id").write_text("00000000-0000-0000-0000-000000000000\n")
        other = self.add_disk("sdc1", minor=33)
        self.assertFalse(self.listing()["ready"])
        self.prepare(other, success=False)
        self.assertEqual(self.config.read_bytes(), before)
        self.assertFalse(other.exists())
        self.assertFalse((target / "app.ipk").exists())

    def test_running_alist_delays_migration(self):
        target = self.add_disk()
        (self.old / "alist.ipk").write_bytes(b"application")
        data = self.old / "alist"
        data.mkdir()
        (data / "data.db").write_bytes(b"active database")
        before = self.config.read_bytes()
        self.prepare(target, busy=True, success=False)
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
        self.assertEqual(self.prepare(target), str(target))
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
        self.expect_unchanged(target)
        self.assertFalse(target.exists())
        self.assertEqual((jailed / 'data.db').read_bytes(), b'one')
        self.assertEqual((host / 'data.db').read_bytes(), b'two')


if __name__ == "__main__":
    unittest.main(verbosity=2)
