#!/usr/bin/env python3
"""Play local music selected in Strata, including music outside MPD's library."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys

AUDIO = set("""
aac ac3 aif aiff alac ape au dff dsf dts flac it m4a m4b mid midi mka mod
mp2 mp3 mpc oga ogg opus s3m spx tak tta wav wave wma wv xm
""".split())


def natural_key(path):
    return [int(s) if s.isdecimal() else s for s in re.split(r'(\d+)', str(path).casefold())]


def tracks(paths):
    seen = set()
    for path in paths:
        files = path.rglob('*') if path.is_dir() else [path]
        music = (p for p in files if p.suffix[1:].lower() in AUDIO and p.is_file()
                 and not any(c in str(p) for c in '\r\n') and os.access(p, os.R_OK))
        for song in sorted(music, key=natural_key):
            if song not in seen:
                seen.add(song)
                yield song


def play(songs, socket):
    if not songs:
        sys.exit("В выделении нет доступных аудиофайлов.")
    # MPD only accepts absolute local filenames over its Unix socket.
    def rmpc(*args):
        return subprocess.check_output(['rmpc', '-a', socket, *args])

    start = json.loads(rmpc('status'))['playlistlength']
    for pos in range(0, len(songs), 100):
        rmpc('add', '--skip-ext-check', '--', *songs[pos:pos + 100])
    if json.loads(rmpc('status'))['playlistlength'] <= start:
        sys.exit("MPD не добавил треки в очередь.")
    rmpc('play', str(start))


def show_player():
    # Keep the terminal independent of the short-lived Strata job.
    subprocess.run(['systemd-run', '--user', '--quiet', '--collect', '--property=ExitType=cgroup',
                    'omarchy', 'launch', 'or', 'focus', 'tui', 'rmpc'], check=True)


if __name__ == '__main__':
    data = Path(os.environ['STRATA_ACTION_PATHS']).read_bytes()
    paths = [Path(os.fsdecode(p)) for p in data.split(b'\0') if p]
    try:
        play(list(tracks(paths)), Path(os.environ['XDG_RUNTIME_DIR']) / 'mpd/socket')
        show_player()
    except (OSError, subprocess.CalledProcessError) as error:
        sys.exit(f"Ошибка запуска rmpc: {error}")
