#!/usr/bin/env python3
"""Preview, install or restore the Omarchy music setup for the current user."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile
import time

SOURCE = Path(__file__).resolve().parent / "config"
FILES = (
    "mpd/mpd.conf",
    "systemd/user/mpd.service.d/strata.conf",
    "systemd/user/mpd-mpris.service.d/local-mpd.conf",
    "strata/actions/play-rmpc/action.toml",
    "strata/actions/play-rmpc/main.py",
    *(f"rmpc/themes/cava-{style}.ron" for style in ("classic", "neon", "fire", "rain")),
    "rmpc/config.ron",
)


def render(name, runtime):
    if name == "rmpc/config.ron":
        template = (SOURCE / (name + ".in")).read_text()
        address = json.dumps(str(runtime / "mpd/socket"), ensure_ascii=False)
        return template.replace('"@RUNTIME_DIR@/mpd/socket"', address).encode()
    return (SOURCE / name).read_bytes()


def write(path, data, mode=0o600):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        try:
            f.write(data)
            f.flush()
            temp.chmod(mode)
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


def check_path(root, name):
    path = root / name
    if path.is_symlink() or not path.resolve().is_relative_to(root.resolve()):
        raise ValueError(f"Ссылка за пределы установки или файл-ссылка: {path}")
    if path.exists() and not path.is_file():
        raise ValueError(f"Ожидался обычный файл: {path}")
    return path


def digest(data):
    return hashlib.sha256(data).hexdigest()


def install(home, runtime, apply):
    root = home / ".config"
    changes = {}
    for name in FILES:
        path = check_path(root, name)
        data = render(name, runtime)
        if path.exists() and path.read_bytes() == data:
            continue
        print("Заменить" if path.exists() else "Создать ", path)
        changes[name] = data
    folders = [home / "Music", home / ".local/share/mpd/playlists"]
    for folder in folders:
        if not folder.is_dir():
            print("Создать ", folder)
    if not apply:
        return
    for folder in folders:
        folder.mkdir(parents=True, exist_ok=True)
    if not changes:
        print("Настройки уже установлены.")
        return

    base = home / ".local/state/omarchy-rmpc"
    base.mkdir(parents=True, exist_ok=True)
    backup = Path(tempfile.mkdtemp(prefix=time.strftime("%Y%m%d-%H%M%S-"), dir=base))
    manifest = {}
    for name, data in changes.items():
        path = root / name
        mode = None
        if path.exists():
            mode = path.stat().st_mode & 0o777
            write(backup / name, path.read_bytes())
        manifest[name] = {"mode": mode, "installed": digest(data)}
    write(backup / "manifest.json", json.dumps(manifest, indent=2).encode())
    print(f"Копия для отката: {backup}")
    for name, data in changes.items():
        write(root / name, data)
    return backup


def restore(home, backup):
    root = home / ".config"
    manifest = json.loads((backup / "manifest.json").read_text())
    changes = []
    for name, entry in manifest.items():
        if name not in FILES:
            raise ValueError(f"Неизвестный путь в копии: {name}")
        path = check_path(root, name)
        mode = entry["mode"]
        old = None if mode is None else (backup / name).read_bytes()
        current = path.read_bytes() if path.exists() else None
        if current == old:
            continue
        if current is None or digest(current) != entry["installed"]:
            raise ValueError(f"Файл изменился после установки. Проверьте вручную: {path}")
        changes.append((path, old, mode))
    for path, old, mode in changes:
        if old is None:
            path.unlink()
        else:
            write(path, old, mode & 0o777)
        print("Откат", path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action")
    commands.add_parser("plan", help="показать изменения")
    commands.add_parser("install", help="скопировать файлы с резервной копией")
    commands.add_parser("restore", help="откатить одну установку").add_argument("backup", type=Path)
    args = parser.parse_args()
    home = Path.home()
    if os.getuid() == 0:
        parser.error("Запустите без sudo.")
    if Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config") != home / ".config":
        parser.error("Поддерживается стандартный каталог ~/.config.")
    os.umask(0o077)
    try:
        if args.action == "restore":
            restore(home, args.backup)
        else:
            runtime = Path(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}")
            install(home, runtime, args.action == "install")
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"Ошибка: {error}\n")


if __name__ == "__main__":
    main()
