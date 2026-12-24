import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
MIGRATE = ROOT / 'plugins/clash/script/migrate_config.sh'


class PluginUpdateTests(unittest.TestCase):
    def test_shell_syntax(self):
        for script in ROOT.glob('plugins/**/*.sh'):
            with self.subTest(script=str(script.relative_to(ROOT))):
                subprocess.run(['bash', '-n', str(script)], check=True, capture_output=True)

    def migrate(self, config, command):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        folder = Path(temp.name)
        (folder / 'ShellCrash.cfg').write_text(config)
        (folder / 'command.env').write_text(command)
        args = ['sh', str(MIGRATE), str(folder), '/etc/mnt/plugins/clash/bin']
        subprocess.run(args, check=True)
        return folder, args

    def test_migration_preserves_settings_and_command_expansion(self):
        original = "start_old=已开启\ncrashcore=meta\ncore_v=v1.19.3\nversionsh_l=1.9.2beta3\nquic_rj=已启用\nipv6_redir=未开启\nUrl='https://example.invalid/sub?a=1&b=2'\nsecret='keep-this-value'\n"
        command = 'TMPDIR=/tmp/ShellCrash\nBINDIR=/old\nCOMMAND="$TMPDIR/CrashCore -d $BINDIR -f $TMPDIR/config.yaml"\n'
        folder, args = self.migrate(original, command)
        result = (folder / 'ShellCrash.cfg').read_text()
        self.assertEqual((folder / 'ShellCrash.cfg.before-1.9.4').read_text(), original)
        self.assertEqual((folder / 'command.env.before-1.9.4').read_text(), command)
        self.assertIn('start_old=ON\n', result)
        self.assertIn('quic_rj=ON\n', result)
        self.assertIn('ipv6_redir=OFF\n', result)
        self.assertIn('firewall_area=1\n', result)
        self.assertIn("Url='https://example.invalid/sub?a=1&b=2'\n", result)
        self.assertIn("secret='keep-this-value'\n", result)
        output = subprocess.check_output(
            ['sh', '-c', '. "$1"; printf "%s" "$COMMAND"', 'sh', str(folder / 'command.env')], text=True)
        self.assertIn('-d /old -f', output)
        state = {p.name: p.read_bytes() for p in folder.iterdir()}
        subprocess.run(args, check=True)
        self.assertEqual(state, {p.name: p.read_bytes() for p in folder.iterdir()})

    def test_pure_mode_and_custom_core_are_preserved(self):
        folder, _ = self.migrate('redir_mod=纯净模式\ncrashcore=singbox\ncore_v=custom\n', 'BINDIR=/old\n')
        config = (folder / 'ShellCrash.cfg').read_text()
        self.assertIn('firewall_area=4\n', config)
        self.assertNotIn('firewall_area=1\n', config)
        self.assertIn('core_v=custom\n', config)

    def test_existing_firewall_scope_is_preserved(self):
        folder, _ = self.migrate('firewall_area=3\nstart_old=ON\n', 'BINDIR=/old\n')
        self.assertIn('firewall_area=3\n', (folder / 'ShellCrash.cfg').read_text())

    def test_missing_bindir_uses_install_directory(self):
        folder, _ = self.migrate('crashcore=meta\n', 'BINDIR=""\nCOMMAND="core -d $BINDIR"\n')
        output = subprocess.check_output(
            ['sh', '-c', '. "$1"; printf "%s" "$COMMAND"', 'sh', str(folder / 'command.env')], text=True)
        self.assertEqual(output, 'core -d /etc/mnt/plugins/clash/bin')

    def test_subscription_entry_point_delegates_to_new_module(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            (folder / 'libs').mkdir()
            (folder / 'starts').mkdir()
            for name in ['get_config', 'set_config', 'set_cron', 'check_cmd', 'compare', 'logger', 'web_save']:
                (folder / 'libs' / (name + '.sh')).write_text('')
            (folder / 'starts/core_config.sh').write_text('get_core_config() { printf "subscription-module-called"; }\n')
            output = subprocess.check_output(
                ['sh', str(ROOT / 'plugins/clash/bin/start.sh'), 'get_core_config'],
                env={**os.environ, 'CRASHDIR': str(folder)}, text=True)
            self.assertEqual(output, 'subscription-module-called')

    def test_ddnsto_packages_match_install_paths(self):
        metadata = json.loads((ROOT / 'plugins/ddnsgo/metadata.json').read_text())
        for arch in metadata['arch']:
            self.assertEqual(set(metadata['bin'][arch].values()), {'bin/ddnstod', 'bin/ddwebdav'})
            for source in metadata['bin'][arch]:
                self.assertTrue((ROOT / 'plugins/ddnsgo' / source).is_file())


if __name__ == '__main__':
    unittest.main()
