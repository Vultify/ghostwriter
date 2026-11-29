"""The files the Arch package (packaging/arch/PKGBUILD) puts outside its own folder: the ghostwriter-dictation command,
Omarchy's dictation commands, the launcher entry, and the icons. They're written while the package is built, with
the paths it installs to rather than the build's own:

    python -m ghostwriter.linux.package_files <pkgdir> <install folder> <its python>
"""

import sys
from pathlib import Path

from ghostwriter.linux import omarchy_dictation, shortcuts

COMMAND = "ghostwriter-dictation"  # not `ghostwriter`, which Arch's Markdown editor of that name already installs


def write(root: Path, project: Path, python: Path) -> list[Path]:
    """Write the package's system files under root, for a package that installs to project and runs python."""
    written = []
    commands = root / "usr" / "bin"
    commands.mkdir(parents=True, exist_ok=True)
    for name, text in omarchy_dictation.command_files(COMMAND, project, python).items():
        path = commands / name
        path.write_text(text, encoding="utf-8")
        path.chmod(0o755)
        written.append(path)
    entry = root / "usr" / "share" / "applications" / shortcuts.ENTRY_NAME
    entry.parent.mkdir(parents=True, exist_ok=True)
    entry.write_text(shortcuts.entry_text([COMMAND]), encoding="utf-8")
    written.append(entry)
    shortcuts.save_icons(root / "usr" / "share" / "icons" / "hicolor")
    return written


if __name__ == "__main__":
    root, project, python = (Path(argument) for argument in sys.argv[1:4])
    for path in write(root, project, python):
        print(f"Wrote {path.relative_to(root)}")
