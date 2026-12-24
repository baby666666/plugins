#!/usr/bin/env python3
"""Verify the recorded payload hashes and CPU types without executing them."""
import hashlib
import json
from pathlib import Path
import struct
import tarfile


ROOT = Path(__file__).resolve().parents[1]
MACHINES = {'x86_64': 62, 'arm64': 183, 'mipsle': 8}


def check_elf(header, arch, label):
    if not header.startswith(b'\x7fELF'):
        return False
    assert header[5] == 1, f'{label}: expected little endian'
    machine = struct.unpack_from('<H', header, 18)[0]
    assert machine == MACHINES[arch], f'{label}: wrong CPU {machine} for {arch}'
    assert header[4] == (1 if arch == 'mipsle' else 2), f'{label}: wrong ELF class'
    return True


def main():
    lock = json.loads((ROOT / 'upstream-lock.json').read_text())
    plugin_names = {p.parent.name for p in ROOT.glob('plugins/*/metadata.json')}
    assert {p['directory'] for p in lock['plugins']} == plugin_names
    files = binaries = 0
    for plugin in lock['plugins']:
        metadata = json.loads((ROOT / 'plugins' / plugin['directory'] / 'metadata.json').read_text())
        assert metadata['version'] == plugin['package_version']
        for artifact in plugin['artifacts']:
            path = ROOT / artifact['path']
            with path.open('rb') as stream:
                digest = hashlib.file_digest(stream, 'sha256').hexdigest()
            assert digest == artifact['sha256'], f'{path}: hash mismatch'
            files += 1
            arch = artifact.get('arch')
            if not arch:
                continue
            found = 0
            if path.name.endswith(('.tar.gz', '.tgz')):
                with tarfile.open(path, 'r:gz') as archive:
                    for member in archive:
                        assert not member.name.startswith('/') and '..' not in Path(member.name).parts
                        if member.isfile():
                            with archive.extractfile(member) as stream:
                                found += check_elf(stream.read(20), arch, f'{path}:{member.name}')
            else:
                with path.open('rb') as stream:
                    found = int(check_elf(stream.read(20), arch, path))
            assert found, f'{path}: no ELF payload found'
            binaries += found
    print(f'Verified {len(plugin_names)} plugins, {files} file hashes, {binaries} ELF payloads')


if __name__ == '__main__':
    main()
