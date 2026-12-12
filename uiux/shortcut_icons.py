"""Іконки ярликів, створених НАШИМ інсталятором, — під скін (галочка «Іконки програм у стилі скіна»).

Лише оновлює наявні ярлики, нових не створює:
- Linux: ~/.local/share/applications/ukr-*.desktop і ті самі на робочому столі
  (packaging/linux/install-shortcuts.sh) — лише якщо Exec= веде в теку цього проєкту; рядок Icon=
  -> packaging/icons/skins/<скін>/<назва>.png або назад packaging/icons/<назва>.png.
- Windows: .lnk на робочому столі й у «Пуск»\\ukr-layout (packaging/windows/shortcuts.ps1) — лише
  якщо ціль ярлика — exe з цієї теки; іконка -> .ico скіна або сам exe (як ставить інсталятор).
  Через IShellLinkW (як shortcuts.ps1), не WScript.Shell: той ламає кириличні назви ярликів.
Помилки — мовчки (ярлики — не привід ламати програму).
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from config.paths import PROJ_DIR

APPS = ("ukr-layout", "ukr-stats", "ukr-live")
# назви ярликів Windows — як у packaging/windows/shortcuts.ps1
LNK_NAMES = {"ukr-layout": "Оптимізатор розкладки", "ukr-stats": "Статистика текстів", "ukr-live": "Живий друк"}


def icon_file(app: str, skin: str, on: bool, ext: str = "png") -> Path | None:
    """Іконка ярлика: скіна (on і не nostalgia, файл є) або звична."""
    from uiux import theme
    return theme.skin_icon_path(app, skin if on else theme.DEFAULT_SKIN, ext)


# ------------------------------------------------------------------ Linux
def _linux_dirs() -> list[Path]:
    apps = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "applications"
    dirs = [apps]
    try:
        desk = subprocess.run(["xdg-user-dir", "DESKTOP"], capture_output=True, text=True, timeout=3).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        desk = ""
    dirs.append(Path(desk) if desk else Path.home() / "Desktop")
    return dirs


def ours(text: str, root: Path = PROJ_DIR) -> bool:
    """.desktop створений нашим інсталятором для ЦІЄЇ теки: Exec= веде в root (а не в іншу копію)."""
    for line in text.splitlines():
        if line.startswith("Exec="):
            return str(root) + os.sep in line or f'"{root}/' in line
    return False


def rewrite_desktop(text: str, icon: Path) -> str:
    """Той самий .desktop з Icon=icon (рядок замінюється; немає — дописується)."""
    lines = text.splitlines()
    out, done = [], False
    for line in lines:
        if line.startswith("Icon="):
            out.append(f"Icon={icon}")
            done = True
        else:
            out.append(line)
    if not done:
        out.append(f"Icon={icon}")
    return "\n".join(out) + ("\n" if text.endswith("\n") else "")


def update_linux(skin: str, on: bool, dirs: list[Path] | None = None, root: Path = PROJ_DIR) -> list[Path]:
    """Переписати Icon= у наших ukr-*.desktop. -> змінені файли."""
    changed = []
    for d in dirs if dirs is not None else _linux_dirs():
        for app in APPS:
            path = Path(d) / f"{app}.desktop"
            try:
                text = path.read_text(encoding="utf-8")
            except OSError:
                continue
            icon = icon_file(app, skin, on)
            if icon is None or not ours(text, root):
                continue
            new = rewrite_desktop(text, icon)
            if new != text:
                try:
                    path.write_text(new, encoding="utf-8")
                    changed.append(path)
                except OSError:
                    pass
    return changed


# ------------------------------------------------------------------ Windows
def _ps_quote(value: str) -> str:
    return "'" + str(value).replace("'", "''") + "'"


def lnk_paths() -> list[tuple[str, Path]]:
    """[(програма, .lnk)] — де їх кладе shortcuts.ps1 (робочий стіл і «Пуск»\\ukr-layout)."""
    home = Path.home()
    appdata = Path(os.environ.get("APPDATA") or home / "AppData" / "Roaming")
    desk = home / "Desktop"
    try:
        import ctypes
        from ctypes import wintypes
        buf = ctypes.create_unicode_buffer(wintypes.MAX_PATH)
        if ctypes.windll.shell32.SHGetFolderPathW(None, 0x0010, None, 0, buf) == 0:   # CSIDL_DESKTOPDIRECTORY
            desk = Path(buf.value)
    except (AttributeError, OSError, ImportError):
        pass
    menu = appdata / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "ukr-layout"
    return [(app, d / f"{LNK_NAMES[app]}.lnk") for d in (desk, menu) for app in APPS]


# IShellLinkW (Unicode), як у shortcuts.ps1: WScript.Shell працює в ANSI-кодуванні і на
# некириличному Windows ламає кириличні назви ярликів («Оптимізатор розкладки.lnk»)
_CS = r"""
using System;
using System.Runtime.InteropServices;
using System.Runtime.InteropServices.ComTypes;
using System.Text;
namespace UkrLayoutIcons {
    [ComImport, Guid("00021401-0000-0000-C000-000000000046")] class ShellLink {}
    [ComImport, InterfaceType(ComInterfaceType.InterfaceIsIUnknown), Guid("000214F9-0000-0000-C000-000000000046")]
    interface IShellLinkW {
        void GetPath([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder f, int cch, IntPtr pfd, uint flags);
        void GetIDList(out IntPtr ppidl);
        void SetIDList(IntPtr pidl);
        void GetDescription([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder s, int cch);
        void SetDescription([MarshalAs(UnmanagedType.LPWStr)] string s);
        void GetWorkingDirectory([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder s, int cch);
        void SetWorkingDirectory([MarshalAs(UnmanagedType.LPWStr)] string s);
        void GetArguments([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder s, int cch);
        void SetArguments([MarshalAs(UnmanagedType.LPWStr)] string s);
        void GetHotkey(out short key);
        void SetHotkey(short key);
        void GetShowCmd(out int cmd);
        void SetShowCmd(int cmd);
        void GetIconLocation([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder s, int cch, out int i);
        void SetIconLocation([MarshalAs(UnmanagedType.LPWStr)] string s, int i);
        void SetRelativePath([MarshalAs(UnmanagedType.LPWStr)] string s, uint reserved);
        void Resolve(IntPtr hwnd, uint flags);
        void SetPath([MarshalAs(UnmanagedType.LPWStr)] string s);
    }
    public static class Lnk {
        // лише наявний ярлик, що веде на target: іконка -> icon
        public static void SetIcon(string lnk, string target, string icon) {
            if (!System.IO.File.Exists(lnk)) return;
            var link = (IShellLinkW)new ShellLink();
            ((IPersistFile)link).Load(lnk, 2);
            var sb = new StringBuilder(1024);
            link.GetPath(sb, sb.Capacity, IntPtr.Zero, 0);
            if (!String.Equals(sb.ToString(), target, StringComparison.OrdinalIgnoreCase)) return;
            link.SetIconLocation(icon, 0);
            ((IPersistFile)link).Save(lnk, true);
        }
    }
}
"""


def windows_script(items: list[tuple[Path, Path, Path]]) -> str:
    """PowerShell: для кожного (lnk, exe, icon) — якщо ярлик є і веде на exe, іконка = icon."""
    lines = ['Add-Type -TypeDefinition @"', _CS.strip(), '"@']
    for lnk, exe, icon in items:
        lines.append(f"[UkrLayoutIcons.Lnk]::SetIcon({_ps_quote(lnk)}, {_ps_quote(exe)}, {_ps_quote(icon)})")
    return "\n".join(lines)


def update_windows(skin: str, on: bool, run=None) -> str | None:
    """Оновити наші .lnk (лише наявні, лише ті, що ведуть на exe цієї теки). -> скрипт або None.
    run(script) — виконати (тести підміняють; типово — powershell без вікна)."""
    if not getattr(sys, "frozen", False):
        return None                    # ярлики ставить лише zip з exe
    exe_dir = Path(sys.executable).parent
    items = []
    for app, lnk in lnk_paths():
        if not lnk.exists():
            continue
        exe = exe_dir / f"{app}.exe"
        ico = icon_file(app, skin, on, "ico") if on else None
        items.append((lnk, exe, ico if ico is not None and on else exe))
    if not items:
        return None
    script = windows_script(items)
    (run or _run_powershell)(script)
    return script


def _run_powershell(script: str) -> None:
    try:
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                        "-Command", script], capture_output=True, timeout=20,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        pass


def update(skin: str, on: bool) -> None:
    """Галочка / скін змінились — іконки наших ярликів за ними."""
    if sys.platform == "win32":
        update_windows(skin, on)
    elif sys.platform.startswith("linux"):
        update_linux(skin, on)


if __name__ == "__main__":
    # packaging/linux/install-shortcuts.sh: щойно створені ярлики — одразу під вибраний скін
    from uiux import theme
    update(theme.chosen_skin(), theme.skin_icons_on())
