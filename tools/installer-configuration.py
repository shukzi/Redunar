"""Preview or remove the current user's Redunar configuration."""

import errno
import os
from pathlib import Path
import re
import stat
import sys


APP_ID = "com.redunar.Redunar"
REPLAY_DIRECTORY = "Redunar Replays"
LEGACY_REPLAY_DIRECTORY = "replays-v1"
DIRECTORY_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
STATE_ENTRIES = (
    r"app-preferences-v1\.txt|replay-preferences-v1\.txt|games-v1\.txt|session-history-v1\.tsv"
    r"|diagnostics\.log(?:\.1)?|replay-clip-games-v1\.tsv|\.replay-clip-games-v1\.tsv\.pending"
    r"|backend-owner-v1\.lock|desktop-activation-v1\.sock|replay-control-v1\.sock|replay-spool-v1"
    r"|\.(?:app-preferences-v1\.txt|replay-preferences-v1\.txt|games-v1\.txt"
    r"|session-history-v1\.tsv)\.[0-9]+[.-][0-9]+\.tmp"
)


def xdg_path(variable, fallback):
    value = Path(os.environ.get(variable, ""))
    return value if value.is_absolute() else fallback


def replay_folder(state, home):
    # All eight supported preference formats put the hex-encoded parent in
    # the second line. Unrecognized or unsafe state must stop config removal.
    preferences = state / "replay-preferences-v1.txt"
    try:
        fd = os.open(preferences, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return "default", home / "Videos" / REPLAY_DIRECTORY
    with os.fdopen(fd, "rb") as file:
        if not stat.S_ISREG(os.fstat(file.fileno()).st_mode):
            raise ValueError("Replay preferences are not a regular file.")
        lines = file.read(8193).split(b"\n", 2)
    if len(lines) != 3 or sum(map(len, lines)) + 2 > 8192:
        raise ValueError("Replay preferences have an unexpected size or format.")
    header, entry, _ = lines
    if not re.fullmatch(rb"redunar-replay-preferences-v[1-8]\r?", header):
        raise ValueError("Replay preferences use an unsupported format.")
    if not entry.startswith(b"save-parent="):
        raise ValueError("The replay folder could not be determined.")
    parent = entry.removesuffix(b"\r").split(b"=", 1)[1]
    if parent == b"default":
        return "default", home / "Videos" / REPLAY_DIRECTORY
    if not re.fullmatch(rb"(?:[a-fA-F0-9]{2}){1,4096}", parent):
        raise ValueError("The saved replay folder is invalid.")
    path = bytes.fromhex(parent.decode("ascii"))
    if not path.startswith(b"/") or b"\0" in path:
        raise ValueError("The saved replay folder is invalid.")
    return "custom", Path(os.fsdecode(path)) / REPLAY_DIRECTORY


def mount_points():
    # Includes bind mounts, which can share a device number with their parent.
    with open("/proc/self/mountinfo", "rb") as file:
        return {
            Path(os.fsdecode(re.sub(rb"\\([0-7]{3})", unescape_mount_byte, line.split()[4])))
            for line in file
        }


def unescape_mount_byte(match):
    return bytes([int(match[1], 8)])


def safely_display(path):
    return "".join(
        char if char.isprintable() and char != "\\" else ascii(char)[1:-1]
        for char in str(path)
    )


class Configuration:
    def __init__(self):
        if os.getuid() == 0 or os.geteuid() != os.getuid():
            raise ValueError("Run the installer as the user whose configuration you want to delete.")
        home = Path(os.environ.get("HOME", ""))
        if not home.is_absolute() or home.resolve() == Path("/"):
            raise ValueError("Could not determine the current user's home directory.")
        state = xdg_path("XDG_STATE_HOME", home / ".local/state").resolve() / "redunar"
        data = xdg_path("XDG_DATA_HOME", home / ".local/share").resolve()
        cache = xdg_path("XDG_CACHE_HOME", home / ".cache").resolve()
        config = xdg_path("XDG_CONFIG_HOME", home / ".config").resolve()
        # A custom XDG base can share a directory with other user data. The
        # legacy project-name directories have narrower ownership than APP_ID.
        self.owned_entries = {}
        for root, pattern in ((state, STATE_ENTRIES), (data / "redunar", r"artwork-v1"),
                              (cache / "redunar", r"updates")):
            self.owned_entries.setdefault(root, []).append(pattern)
        runtime = Path(os.environ.get("XDG_RUNTIME_DIR", ""))
        if runtime.is_absolute():
            runtime_entries = (
                r"(?:replay-control|steam-session|steam-launch)-v1\.sock|capture-[0-9a-f]{32}"
            )
            self.owned_entries.setdefault(runtime.resolve() / "redunar", []).append(runtime_entries)
        self.roots = set(self.owned_entries) | {data / APP_ID, cache / APP_ID, config / APP_ID}
        for root in self.roots:
            if home.resolve().is_relative_to(root):
                raise ValueError("An app directory overlaps the home directory.")
            if root.is_symlink():
                raise ValueError(f"An app directory is a symbolic link: {safely_display(root)}")

        kind, replay = replay_folder(state, home)
        default = home / "Videos" / REPLAY_DIRECTORY
        legacy = state / LEGACY_REPLAY_DIRECTORY
        self.protected = {path for folder in (replay, default, legacy)
                          for path in (folder, folder.resolve())}
        target = replay.resolve()
        self.preview = f"Replay folder to keep ({kind})\n  {safely_display(replay)}"
        if target != replay:
            self.preview += f"\n  Resolves to {safely_display(target)}"
        self.mounts = mount_points()

    def walk(self, path, parent, delete):
        if any(path.is_relative_to(folder) for folder in self.protected):
            return False
        owned_entries = self.owned_entries.get(path.parent)
        if owned_entries and not any(re.fullmatch(pattern, path.name) for pattern in owned_entries):
            return False
        try:
            metadata = os.stat(path.name, dir_fd=parent, follow_symlinks=False)
        except FileNotFoundError:
            return True

        # Preserve recordings moved into an app directory, along with replay
        # folders left behind after the user chose a different location.
        if path.name in (REPLAY_DIRECTORY, LEGACY_REPLAY_DIRECTORY):
            self.protected.update((path, path.resolve()))
            return False
        if path.suffix.lower() in (".mkv", ".mp4") and not stat.S_ISDIR(metadata.st_mode):
            self.protected.add(path)
            return False
        if metadata.st_uid != os.getuid() or path in self.mounts:
            raise ValueError(f"An app path is not a removable user path: {safely_display(path)}")

        if not stat.S_ISDIR(metadata.st_mode):
            # Never follow a symlink during removal. A link on the way to a
            # protected folder is itself needed to keep that folder accessible.
            if any(folder.is_relative_to(path) for folder in self.protected):
                return False
            if delete:
                os.unlink(path.name, dir_fd=parent)
            return True

        directory = os.open(path.name, DIRECTORY_FLAGS, dir_fd=parent)
        try:
            all_paths_removed = True
            for name in os.listdir(directory):
                if not self.walk(path / name, directory, delete):
                    all_paths_removed = False
            removable = all_paths_removed and not any(
                folder.is_relative_to(path) for folder in self.protected if folder.exists()
            )
        finally:
            os.close(directory)
        if delete and removable:
            os.rmdir(path.name, dir_fd=parent)
        return removable

    def run(self, delete):
        for root in sorted(self.roots):
            try:
                parent = os.open(root.parent, DIRECTORY_FLAGS)
            except OSError as error:
                if error.errno == errno.ENOENT:
                    continue
                raise
            try:
                self.walk(root, parent, delete)
            finally:
                os.close(parent)
        if not delete and any(
            root.is_relative_to(folder) for root in self.roots for folder in self.protected
        ):
            raise ValueError("A replay folder contains an app data directory. Configuration cannot be deleted safely.")


def main():
    try:
        configuration = Configuration()
        configuration.run(delete=False)
        if len(sys.argv) == 1:
            print(configuration.preview)
        elif sys.argv[1] == configuration.preview:
            configuration.run(delete=True)
        else:
            raise ValueError("The replay folder changed after confirmation.")
    except (OSError, RuntimeError, ValueError) as error:
        print(f"redunar-install: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
