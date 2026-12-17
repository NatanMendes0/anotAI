import stat
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
from anotai import updater


class MacUpdateTests(unittest.TestCase):
    def test_mac_asset_matches_platform_and_published_digest(self):
        tag = 'v9.0.0'
        name = 'AnotAI-macOS-arm64-' + tag + '.zip'
        asset = dict(name=name, browser_download_url=updater.REPO + '/releases/download/' + tag + '/' + name,
                     digest='sha256:' + 'a' * 64, size=42)
        release = dict(tag_name=tag, draft=False, prerelease=False, assets=[asset])
        with patch.object(updater.sys, 'platform', 'darwin'), patch.object(updater.platform, 'machine', return_value='arm64'):
            self.assertEqual(updater.verified_asset(release, tag).size, 42)
            asset['digest'] = None
            with self.assertRaises(updater.UpdateError):
                updater.verified_asset(release, tag)

    def test_mac_zip_links_stay_inside_bundle(self):
        with tempfile.TemporaryDirectory() as folder:
            archive = Path(folder) / 'app.zip'
            for target, valid in [('MacOS/anotAI', True), ('../../../../outside', False)]:
                with zipfile.ZipFile(archive, 'w') as z:
                    z.writestr('anotAI.app/Contents/MacOS/anotAI', b'probe')
                    info = zipfile.ZipInfo('anotAI.app/Contents/link')
                    info.create_system = 3
                    info.external_attr = (stat.S_IFLNK | 0o777) << 16
                    z.writestr(info, target)
                if valid:
                    updater.validate_mac_archive(archive)
                else:
                    with self.assertRaises(updater.UpdateError):
                        updater.validate_mac_archive(archive)
