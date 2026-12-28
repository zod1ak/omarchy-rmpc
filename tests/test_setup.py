from pathlib import Path
import runpy
import tempfile
import tomllib
import unittest
from unittest.mock import patch, call

import manage

action = runpy.run_path(str(manage.SOURCE / "strata/actions/play-rmpc/main.py"))


class SetupTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.root = self.home / ".config"
        self.runtime = self.home / "run/user/31415"

    def install(self):
        return manage.install(self.home, self.runtime, True)

    def test_preview_install_and_restore(self):
        manage.install(self.home, self.runtime, False)
        self.assertEqual(list(self.home.iterdir()), [])
        mpd = self.root / "mpd/mpd.conf"
        mpd.parent.mkdir(parents=True)
        mpd.write_text("original")
        mpd.chmod(0o640)
        backup = self.install()
        cfg = self.root / "rmpc/config.ron"
        self.assertIn(str(self.runtime / 'mpd/socket'), cfg.read_text())
        self.assertNotIn('@RUNTIME_DIR@', cfg.read_text())
        self.assertEqual(cfg.stat().st_mode & 0o777, 0o600)
        self.assertTrue((self.home / ".local/share/mpd/playlists").is_dir())
        self.assertIsNone(self.install())
        manage.restore(self.home, backup)
        self.assertEqual(mpd.read_text(), "original")
        self.assertEqual(mpd.stat().st_mode & 0o777, 0o640)
        self.assertFalse(cfg.exists())

    def test_no_partial_rollback_after_manual_edits(self):
        backup = self.install()
        path = self.root / "rmpc/config.ron"
        path.write_text("my edits")
        with self.assertRaises(ValueError):
            manage.restore(self.home, backup)
        self.assertEqual(path.read_text(), "my edits")
        self.assertTrue((self.root / "mpd/mpd.conf").exists())

    def test_refuse_symlink_before_writing(self):
        path = self.root / "rmpc/config.ron"
        path.parent.mkdir(parents=True)
        path.symlink_to(self.home / 'elsewhere')
        with self.assertRaises(ValueError):
            self.install()
        self.assertFalse((self.root / 'mpd/mpd.conf').exists())

    def test_themes_and_strata_manifest(self):
        self.install()
        cfg = (self.root / 'rmpc/config.ron').read_text()
        for i, style in enumerate(('classic', 'neon', 'fire', 'rain'), 1):
            theme = f'cava-{style}.ron'
            self.assertIn(f'"<Space>{i}"', cfg)
            self.assertIn(theme, cfg)
            self.assertTrue((self.root / 'rmpc/themes' / theme).is_file())
        base = self.root / 'strata/actions/play-rmpc'
        manifest = tomllib.loads((base / 'action.toml').read_text())
        self.assertEqual(manifest['id'], base.name)
        self.assertTrue((base / manifest['run']['entrypoint']).is_file())

    def test_tracks(self):
        album = self.home / "диск 2"
        album.mkdir()
        files = [album / name for name in ('2 track.FLAC', "10 'track'.mp3", 'cover.jpg')]
        for path in files:
            path.touch()
        self.assertEqual(list(action['tracks']([self.home, album, files[1]])), files[:2])

    @patch('subprocess.check_output')
    def test_append_and_play_by_index(self, command):
        command.side_effect = [b'{"playlistlength":4}', b'', b'{"playlistlength":5}', b'']
        song = self.home / 'song.flac'
        socket = self.runtime / 'mpd/socket'
        action['play']([song], socket)
        cmd = ['rmpc', '-a', socket]
        self.assertEqual(command.call_args_list, [
            call(cmd + ['status']), call(cmd + ['add', '--skip-ext-check', '--', song]),
            call(cmd + ['status']), call(cmd + ['play', '4']),
        ])

    @patch('subprocess.check_output')
    def test_empty_selection_does_not_change_playback(self, command):
        with self.assertRaises(SystemExit):
            action['play']([], self.runtime / 'mpd/socket')
        command.assert_not_called()
