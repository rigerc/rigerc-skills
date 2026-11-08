"""Regression tests for the modtool CLI, the validator and the packager.

Run from the skill folder:  python -m unittest discover -s tests -v
"""
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile
import zlib
from pathlib import Path

CLI = Path(__file__).resolve().parents[1] / 'scripts' / 'modtool.py'


def write_png(path, w=4, h=4, color=6):
    """Write a tiny valid PNG (RGBA by default, RGB with color=2)."""
    def chunk(t, d):
        return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    bpp = {6: 4, 2: 3}[color]
    raw = b''.join(b'\x00' + b'\x80' * (w * bpp) for _ in range(h))
    Path(path).write_bytes(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, color, 0, 0, 0))
                           + chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b''))


def write_png_header_only(path, w, h):
    """A PNG whose IHDR claims a size; enough for the validator's size check."""
    def chunk(t, d):
        return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    Path(path).write_bytes(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0)) + chunk(b'IEND', b''))


class Base(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)

    def runcli(self, *args, expected=0):
        proc = subprocess.run([sys.executable, str(CLI), *map(str, args)], capture_output=True, text=True)
        self.assertEqual(proc.returncode, expected, f'{proc.stdout}\n{proc.stderr}')
        return proc

    def make(self, name='test-mod', mid='example.test', kind='files'):
        dest = self.base / name
        self.runcli('init', dest, '--id', mid, '--name', 'Test Mod', '--kind', kind)
        return dest

    def manifest(self, text, name='m'):
        d = self.base / name
        d.mkdir()
        (d / 'mod.toml').write_text(text, encoding='utf-8')
        (d / 'files').mkdir()
        (d / 'files' / 'a.dat').write_bytes(b'x')
        return d


class ScaffoldAndValidate(Base):
    def test_init_and_validate(self):
        mod = self.make(kind='both')
        self.assertTrue((mod / 'textures' / 'pack.toml').exists())
        self.assertTrue((mod / 'files').is_dir())
        self.runcli('validate', mod)

    def test_init_rejects_bad_id(self):
        self.runcli('init', self.base / 'x', '--id', 'Bad Id', '--name', 'n', expected=2)

    def test_init_refuses_overwrite(self):
        mod = self.make()
        self.runcli('init', mod, '--id', 'example.test', '--name', 'n', expected=2)
        self.runcli('init', mod, '--id', 'example.test', '--name', 'n', '--force')

    def test_duplicate_key(self):
        mod = self.make()
        with (mod / 'mod.toml').open('a') as f:
            f.write('\nid = "another.id"\n')
        self.runcli('validate', mod, expected=1)

    def test_duplicate_ids(self):
        self.make('one', 'example.duplicate')
        self.make('two', 'example.duplicate')
        out = self.runcli('validate', self.base, expected=1)
        self.assertIn('also used', out.stdout)

    def test_unsupported_toml_constructs(self):
        cases = {
            'inline': 'extra = { a = 1 }',
            'multiline': 'description = """hi"""',
            'nested': 'tags = [[1, 2], [3]]',
            'aot': '[[things]]\na = 1',
            'dated': 'built = 2026-10-21',
            'nonstr': 'version = 3',
            'nul': 'author = "a\\u0000b"',
        }
        for key, extra in cases.items():
            with self.subTest(key):
                d = self.manifest(f'id = "ex.{key}"\nname = "x"\n{extra}\n', name=key)
                self.runcli('validate', d, expected=1)

    def test_missing_required_keys(self):
        self.runcli('validate', self.manifest('name = "x"\n', 'noid'), expected=1)
        self.runcli('validate', self.manifest('id = "ex.noname"\n', 'noname'), expected=1)

    def test_forward_compatible_manifest_is_accepted(self):
        d = self.manifest('id = "ex.future"\nname = "x"\ntags = ["a", "b"]\n[future]\nk = 1.5\n')
        self.runcli('validate', d)

    def test_manifest_too_large(self):
        d = self.manifest('id = "ex.big"\nname = "x"\n# ' + 'a' * 9000 + '\n')
        self.runcli('validate', d, expected=1)

    def test_name_with_control_character(self):
        d = self.manifest('id = "ex.ctl"\nname = "a\\nb"\n')
        self.runcli('validate', d, expected=1)

    def test_bad_path_names(self):
        mod = self.make()
        for bad in ('bad:name.dat', 'trail.', 'h\u00e9llo.dat', 'star*.dat'):
            with self.subTest(bad):
                f = mod / 'files' / bad
                try:
                    f.write_bytes(b'x')
                except OSError:
                    self.skipTest('file name not creatable on this filesystem')
                self.runcli('validate', mod, expected=1)
                f.unlink()
        self.runcli('validate', mod)

    def test_symlink_in_files_is_error(self):
        mod = self.make()
        target = self.base / 'outside.txt'
        target.write_text('x')
        try:
            (mod / 'files' / 'link.dat').symlink_to(target)
        except (OSError, NotImplementedError):
            self.skipTest('symlinks unavailable')
        self.runcli('validate', mod, expected=1)

    def test_case_colliding_names(self):
        mod = self.make()
        (mod / 'files' / 'Tracks').mkdir()
        try:
            (mod / 'files' / 'tracks').mkdir()
        except FileExistsError:
            self.skipTest('case-insensitive filesystem')
        self.runcli('validate', mod, expected=1)

    def test_files_folder_twice(self):
        mod = self.make()
        try:
            (mod / 'Files').mkdir()
        except FileExistsError:
            self.skipTest('case-insensitive filesystem')
        self.runcli('validate', mod, expected=1)

    def test_png_checks(self):
        mod = self.make(kind='textures')
        tex = mod / 'textures'
        write_png(tex / '7f43ae6699b33558.png')
        write_png(tex / '81ad2f599a7fe2fe-708d8ee4b91dfab8.png', color=2)
        self.runcli('validate', mod)
        write_png_header_only(tex / 'aaaaaaaaaaaaaaaa.png', 8192, 8192)  # over the 8192x4096 area limit
        self.runcli('validate', mod, expected=1)
        (tex / 'aaaaaaaaaaaaaaaa.png').unlink()
        write_png_header_only(tex / 'bbbbbbbbbbbbbbbb.png', 8192, 4096)  # exactly at the limit
        self.runcli('validate', mod)

    def test_png_check_is_structural_only(self):
        """Documented limitation: pixel data is not decoded and CRCs are not verified."""
        mod = self.make(kind='textures')
        good = mod / 'textures' / '7f43ae6699b33558.png'
        write_png(good)
        data = bytearray(good.read_bytes())
        data[-20] ^= 0xFF                      # corrupt compressed pixel data / checksum
        good.write_bytes(bytes(data))
        write_png_header_only(mod / 'textures' / 'bbbbbbbbbbbbbbbb.png', 4, 4)  # header, no pixel data at all
        self.runcli('validate', mod)           # passes: SKILL.md and the README say so

    def test_invalid_png(self):
        mod = self.make(kind='textures')
        (mod / 'textures' / '1234567890abcdef.png').write_bytes(b'not a png')
        self.runcli('validate', mod, expected=1)

    def test_misnamed_png_is_warning_only(self):
        mod = self.make(kind='textures')
        write_png(mod / 'textures' / 'notahash.png')
        out = self.runcli('validate', mod)
        self.assertIn('WARN', out.stdout)


class Package(Base):
    def names(self, zpath):
        with zipfile.ZipFile(zpath) as z:
            return set(z.namelist())

    def test_package_contents(self):
        mod = self.make()
        (mod / 'files' / 'Tracks').mkdir()
        (mod / 'files' / 'Tracks' / 'replacement.dat').write_bytes(b'own data')
        (mod / 'private-notes.txt').write_text('omit this')
        out = self.base / 'share.zip'
        res = self.runcli('package', mod, '--output', out)
        self.assertEqual(self.names(out), {'test-mod/mod.toml', 'test-mod/files/Tracks/replacement.dat'})
        self.assertIn('private-notes.txt', res.stdout)  # reported as left out, not silently dropped
        self.runcli('package', mod, '--output', out, expected=2)
        self.runcli('package', mod, '--output', out, '--force')

    def test_package_case_variant_folders(self):
        """Files/ and Textures/ are accepted by the game and validator, so they must be packaged."""
        mod = self.make(kind='both')
        (mod / 'files').rename(mod / 'Files')
        (mod / 'textures').rename(mod / 'Textures')
        (mod / 'Files' / 'a.dat').write_bytes(b'x')
        write_png(mod / 'Textures' / '7f43ae6699b33558.png')
        out = self.base / 'case.zip'
        self.runcli('package', mod, '--output', out)
        self.assertEqual(self.names(out), {'test-mod/mod.toml', 'test-mod/Files/a.dat',
                                           'test-mod/Textures/pack.toml', 'test-mod/Textures/7f43ae6699b33558.png'})

    def test_package_leaves_out_ignored_textures(self):
        mod = self.make(kind='textures')
        write_png(mod / 'textures' / '7f43ae6699b33558.png')
        (mod / 'textures' / 'readme.txt').write_text('x')
        out = self.base / 'tex.zip'
        res = self.runcli('package', mod, '--output', out)
        self.assertNotIn('test-mod/textures/readme.txt', self.names(out))
        self.assertIn('textures/readme.txt', res.stdout)

    def test_package_rejects_invalid(self):
        mod = self.make()
        (mod / 'mod.toml').write_text('id = "INVALID"\nname = "No"\n')
        self.runcli('package', mod, '--output', self.base / 'bad.zip', expected=2)

    def test_package_rejects_symlink(self):
        mod = self.make()
        target = self.base / 'secret.txt'
        target.write_text('secret')
        try:
            (mod / 'files' / 'secret.txt').symlink_to(target)
        except (OSError, NotImplementedError):
            self.skipTest('symlinks unavailable')
        self.runcli('package', mod, '--output', self.base / 'bad.zip', expected=2)

    def test_package_output_inside_mod_creates_nothing(self):
        mod = self.make()
        self.runcli('package', mod, '--output', mod / 'sub' / 'x.zip', expected=2)
        self.assertFalse((mod / 'sub').exists())

    def test_package_requires_mod_toml(self):
        plain = self.base / 'plain'
        plain.mkdir()
        self.runcli('package', plain, '--output', self.base / 'p.zip', expected=2)


if __name__ == '__main__':
    unittest.main()
