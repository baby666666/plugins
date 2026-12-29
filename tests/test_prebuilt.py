"""Test opaque IPK publishing with synthetic bytes, never real package contents."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import build


class PrebuiltTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / 'plugins' / 'sample'
        self.source.mkdir(parents=True)
        self.output = self.root / 'output'
        self.output.mkdir()
        self.payload = b'opaque synthetic package\x00\xff\r\n'
        (self.source / 'original.ipk').write_bytes(self.payload)
        (self.source / 'logo.png').write_bytes(b'synthetic external logo')
        self.metadata = dict(name='sample', alias='Sample', manufacturer='',
                             version='1.1.3-1', type='external', description='',
                             arch=['x86_64'], prebuilt={'x86_64': 'original.ipk'})
        self.save_metadata()

    def save_metadata(self):
        (self.source / 'metadata.json').write_text(json.dumps(self.metadata))

    def filename(self, entry):
        arch = entry['compatibility'][0]
        suffix = '' if arch == 'all' else f'-{arch}'
        return f"plugin-sample{suffix}-v{entry['version']}-Build{entry['build']}.ipk"

    def test_publish_preserves_bytes_without_opening_archive(self):
        with patch.object(build.tarfile, 'open', side_effect=AssertionError('archive opened')):
            entry = build.build_plugin(str(self.source), str(self.output))
        self.assertEqual(entry['compatibility'], ['x86_64'])
        self.assertEqual((self.output / self.filename(entry)).read_bytes(), self.payload)
        self.assertEqual((self.source / 'original.ipk').read_bytes(), self.payload)

    def test_architecture_independent_package_uses_market_filename(self):
        self.metadata.pop('arch')
        self.metadata['prebuilt'] = {'all': 'original.ipk'}
        self.save_metadata()
        entry = build.build_plugin(str(self.source), str(self.output))
        self.assertEqual(entry['compatibility'], ['all'])
        self.assertEqual((self.output / self.filename(entry)).read_bytes(), self.payload)

    def test_architecture_mismatch_fails_before_publishing(self):
        self.metadata['arch'].append('arm64')
        self.save_metadata()
        with self.assertRaisesRegex(ValueError, 'architectures'):
            build.build_plugin(str(self.source), str(self.output))
        self.assertEqual(list(self.output.iterdir()), [])

    def test_cli_index_points_to_unchanged_package(self):
        subprocess.run([sys.executable, build.__file__, str(self.source.parent),
                        str(self.output)], check=True, capture_output=True)
        entries = json.loads((self.output / 'plugins.json').read_text())
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]['name'], 'sample')
        self.assertEqual((self.output / 'ipk' / self.filename(entries[0])).read_bytes(),
                         self.payload)
        self.assertTrue((self.output / 'img.tar.gz').is_file())


if __name__ == '__main__':
    unittest.main()
