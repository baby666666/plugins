"""Market installation, manual confirmation and uninstall on an isolated filesystem."""
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
import tempfile
import unittest

import build

ROOT = Path(__file__).resolve().parents[1]
NAME = 'nr_storage_move'
SOURCE = ROOT / 'plugins' / NAME
# Small fixtures for the stock UI and action contracts. A local full source
# overlay can also be supplied to exercise the original installer and boot.
PAGE = """<html><head>
</head><body>
<div>内置存储空间</div>
<div><section>
<el-progress :percentage="explusage.precentage"></el-progress>
<div><el-popover>检测并设置
</el-popover>
</div>
</section></div>
<script>
if (index >= files.length) {
var readyScript = {}; readyScript.textContent="";
}
</script></body></html>
"""
STORE = """#!/bin/bash
PLUGIN_NAME="02.pgstore"
. /etc/mnt/plugins/configs/config.sh
info() {
    if [ -d "$EXT_PLUGIN_IPK_DIR" ] || checkExtStorage; then
        echo ready
    fi
}
__install()
{
    echo installed
}
uninstall()
{
    bash "$EXT_PLUGIN_INSTALL_DIR/$app/uninstall.sh"
}
checkExtStorage()
{
    echo "automatic"
}
"""


class MarketTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir='/tmp')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.etc = self.root / 'etc'
        self.old = self.etc / 'log/plugins'
        self.conf = self.etc / 'mnt/plugins/configs/config.sh'
        self.ui = self.root / 'usr/ikuai/www/plugins'
        self.page = self.ui / '02.pgstore/index.html'
        self.store = self.root / 'usr/ikuai/script/plugin_pgstore.sh'
        self.fn = self.root / 'usr/ikuai/function'
        self.service = self.fn / ('plugin_' + NAME)
        self.runtime = self.root / 'tmp/iktmp/plugins'
        self.package = self.old / (NAME + '.ipk')
        self.upload = self.root / 'tmp/iktmp/import/file'
        self.stubs = self.root / 'stubs'
        self.disk = self.etc / 'disk/sdb1'
        for folder in [self.old, self.conf.parent, self.page.parent, self.store.parent, self.fn,
                       self.runtime, self.upload.parent, self.stubs, self.disk, self.etc/'disk_user']:
            folder.mkdir(parents=True)
        (self.etc / 'disk_user/data').symlink_to(self.disk)
        (self.fn / 'plugin_pgstore').symlink_to(self.store)
        (self.etc / 'release').write_text('ARCH=x86\nSYSBIT=x64\nVERSION=3.7.27\n')
        self.mountinfo = self.root / 'mountinfo'
        self.mountinfo.write_text(f'17 3 8:17 / {self.disk} rw - ext4 /dev/sdb1 rw\n')
        self.original = (f'EXT_PLUGIN_INSTALL_DIR={self.runtime}\nEXT_PLUGIN_RUN_INMEM=yes\n'
                         f'EXT_PLUGIN_IPK_DIR={self.old}\nEXT_PLUGIN_CONFIG_DIR={self.conf.parent}\n')
        self.conf.write_text(self.original)
        self.full = os.environ.get('NR_TEST_BASE')
        if self.full:
            base = Path(self.full) / 'usr/ikuai'
            self.initial_page = (base / 'www/plugins/02.pgstore/index.html').read_text()
            initial_store = (base / 'script/plugin_pgstore.sh').read_text()
            self.boot = self.store.with_name('init_plugins.sh')
            self.boot.write_text(self.remap((base / 'script/init_plugins.sh').read_text()))
        else:
            self.initial_page = PAGE
            initial_store = STORE
        self.initial_store = self.remap(initial_store)
        self.page.write_text(self.initial_page)
        self.page.with_name('metadata.json').write_text('{"version":"2.0.5"}')
        self.store.write_text(self.initial_store)
        self.env = {'PATH': str(self.stubs)+':'+os.environ.get('NR_TEST_PATH','/usr/bin:/bin'),
                    'LC_ALL':'C'}
        for name, body in dict(stat=f'case "$(readlink -f "$3")" in {self.disk}|{self.disk}/*) echo 202;; *) echo 101;; esac',
                               sync=':', pidof='exit 1', uname='echo x86_64').items():
            cmd = self.stubs / name
            cmd.write_text('#!/bin/bash\n' + body + '\n')
            cmd.chmod(0o755)
        entry = build.build_plugin(str(SOURCE), str(self.root))
        self.assertEqual(entry['compatibility'], ['x86_64'])
        self.assertEqual(entry['name'], NAME)
        filename = f"plugin-{NAME}-x86_64-v{entry['version']}-Build{entry['build']}.ipk"
        original = Path(os.environ.get('NR_TEST_IPK', self.root / filename))
        self.ipk = self.root / 'test.ipk'
        with tarfile.open(original) as src, tarfile.open(self.ipk,'w:gz') as target:
            for info in src:
                body = src.extractfile(info).read()
                if info.name.endswith('.sh'):
                    self.assertEqual(info.mode, 0o755)
                    self.assertEqual(body, (SOURCE / info.name).read_bytes())
                    body = self.remap(body.decode()).encode()
                info.size = len(body)
                target.addfile(info,io.BytesIO(body))

    def remap(self, text):
        return re.sub(r'/etc/|/tmp/|/usr/ikuai/|/proc/self/mountinfo',
                      lambda m: str(self.mountinfo) if m.group() == '/proc/self/mountinfo'
                      else str(self.root)+m.group(), text)

    def run_bash(self, *args, ok=True):
        result = subprocess.run(['bash', *args], env=self.env, cwd=self.root, timeout=15,
                                text=True, capture_output=True)
        self.assertEqual(result.returncode == 0, ok, f'{result.stdout}\n{result.stderr}')
        return result.stdout

    def action(self, source, instruction, ok=True):
        return self.run_bash('-c', '. "$1"\n'+instruction, 'bash', str(source), ok=ok)

    def install(self, ok=True):
        if self.full:
            shutil.copyfile(self.ipk,self.upload)
            self.action(self.store,'install',ok)
        else:
            shutil.copyfile(self.ipk,self.package)
            plugin = self.runtime / NAME
            plugin.mkdir(exist_ok=True)
            self.run_bash('-c','tar -xzf "$1" -C "$2"','bash',self.ipk,plugin)
            self.run_bash(plugin/'install.sh','new',ok=ok)

    def test_install_and_reboot_never_change_disk(self):
        self.install()
        self.assertEqual(self.conf.read_text(), self.original)
        self.assertTrue(self.package.exists())
        self.assertTrue(self.service.is_file())
        self.assertIn('内置存储空间',self.page.read_text())
        self.assertNotIn('检测并设置', self.page.read_text().split('<script>')[0])
        self.assertIn('<nr-storage-picker ', self.page.read_text())
        self.assertIn('点击这里设置', self.page.read_text())
        self.assertIn('更换分区',self.page.read_text())
        self.assertNotIn('|| checkExtStorage',self.store.read_text())
        self.action(self.store,'checkExtStorage',False)
        self.install()
        self.run_bash(self.runtime / NAME / 'install.sh','boot')
        self.assertEqual(self.page.read_text().count('<nr-storage-picker '),1)
        self.assertEqual(self.conf.read_text(),self.original)
        self.assertFalse((self.disk/'ik-plugin-dir').exists())

    def test_only_confirmed_selection_moves_plugin_and_uninstall_restores_market(self):
        self.install()
        data = json.loads(self.action(self.service,'show'))['storage']
        self.assertTrue(data['ready'],data)
        target = data['disks'][0]['id']
        self.action(self.service, f'disk_id={target} save', False)
        self.action(self.service, 'confirm_move=yes save', False)
        self.assertEqual(self.conf.read_text(),self.original)
        self.action(self.service, f'confirm_move=yes disk_id={target} save')
        moved = self.disk / 'ik-plugin-dir' / self.package.name
        self.assertTrue(moved.is_file())
        self.assertFalse(self.package.exists())
        selected = self.conf.read_text()
        self.assertIn(f'EXT_PLUGIN_IPK_DIR={moved.parent}\n',selected)
        if self.full:
            shutil.rmtree(self.runtime / NAME)
            self.page.write_text(self.initial_page)
            self.store.write_text(self.initial_store)
            self.action(self.boot,'boot')
            self.assertTrue(self.service.is_file())
            self.assertIn('<nr-storage-picker ',self.page.read_text())
        self.mountinfo.rename(self.root / 'offline')
        self.action(self.store,'__install new',False)
        self.assertEqual(self.conf.read_text(),selected)
        (self.root / 'offline').rename(self.mountinfo)
        self.action(self.store,f'app={NAME} uninstall')
        self.assertFalse(moved.exists())
        self.assertFalse(self.service.is_symlink())
        self.assertEqual(self.page.read_text(),self.initial_page)
        self.assertEqual(self.store.read_text(),self.initial_store)
        self.assertEqual(self.conf.read_text(),selected)

    def test_unknown_layout_preserved(self):
        self.page.write_text('different version')
        self.install(ok=False)
        self.assertEqual(self.page.read_text(),'different version')
        self.assertEqual(self.store.read_text(),self.initial_store)
        self.assertFalse(self.service.is_symlink())
        self.assertEqual(self.conf.read_text(),self.original)

    def test_changed_market_is_never_overwritten(self):
        self.install()
        self.page.write_text('independent changes')
        self.action(self.store,f'app={NAME} uninstall',False)
        self.assertEqual(self.page.read_text(),'independent changes')
        self.assertTrue(self.service.is_file())
        self.assertTrue(self.package.exists())

    def test_truncated_persistent_copy_leaves_market_intact(self):
        plugin = self.runtime / NAME
        plugin.mkdir()
        self.run_bash('-c','tar -xzf "$1" -C "$2"','bash',self.ipk,plugin)
        self.package.write_bytes(self.ipk.read_bytes()[:200])
        result = self.run_bash(plugin/'install.sh','new',ok=False)
        self.assertIn('未完整保存',result)
        self.assertEqual(self.page.read_text(),self.initial_page)
        self.assertEqual(self.store.read_text(),self.initial_store)
        self.assertFalse(self.service.is_symlink())
