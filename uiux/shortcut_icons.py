"""Іконки ярликів, створених НАШИМ інсталятором, — під скін (галочка «Іконки програм у стилі скіна»).

Лише оновлює наявні ярлики, нових не створює:
- Linux: ~/.local/share/applications/ukr-*.desktop і ті самі на робочому столі
  (packaging/linux/install-shortcuts.sh) — лише якщо Exec= веде в теку цього проєкту; рядок Icon=
  -> packaging/icons/skins/<скін>/<назва>.png або назад packaging/icons/<назва>.png.
  Ще ukr-student.desktop — «Учень» (окремий репозиторій ../layout_student, свій ярлик): наш, якщо Exec=
  запускає ukr_student.py з будь-якої теки.
- Windows: .lnk на робочому столі й у «Пуск»\\ukr-layout (packaging/windows/shortcuts.ps1) — лише
  якщо ціль ярлика — exe з цієї теки; іконка -> .ico скіна або сам exe (як ставить інсталятор).
  Через IShellLinkW (як shortcuts.ps1), не WScript.Shell: той ламає кириличні назви ярликів.
Помилки — мовчки (ярлики — не привід ламати програму).
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading
from pathlib import Path

from config.paths import PROJ_DIR

APPS = ("ukr-layout", "ukr-stats", "ukr-live")
# Linux: ще «Учень» — окремий репозиторій, Exec= веде не в цю теку (див. ours)
STUDENT = "ukr-student"
LINUX_APPS = APPS + (STUDENT,)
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


def ours(text: str, root: Path = PROJ_DIR, app: str | None = None) -> bool:
    """.desktop створений нашим інсталятором для ЦІЄЇ теки: Exec= веде в root (а не в іншу копію).
    «Учень» (app == STUDENT) живе в іншому репозиторії: досить, що Exec= запускає ukr_student.py."""
    for line in text.splitlines():
        if line.startswith("Exec="):
            if app == STUDENT:
                return "/ukr_student.py" in line or f"{os.sep}ukr_student.py" in line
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
        for app in LINUX_APPS:
            path = Path(d) / f"{app}.desktop"
            try:
                text = path.read_text(encoding="utf-8")
            except OSError:
                continue
            icon = icon_file(app, skin, on)
            if icon is None or not ours(text, root, app):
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


ENV_PREFIX = "UKR_SHORTCUT_"


def windows_script(count: int) -> str:
    """PowerShell без жодного шляху в тексті: шляхи — у змінних середовища (windows_env), бо
    лапки ’ ‘ ‚ ‛ ' у назві теки PowerShell вважає лапками рядка (ін'єкція / зламаний скрипт)."""
    lines = ['Add-Type -TypeDefinition @"', _CS.strip(), '"@']
    lines.append(f"for ($i = 0; $i -lt {int(count)}; $i++) {{")
    lines.append(f"  $l = [Environment]::GetEnvironmentVariable(\"{ENV_PREFIX}LNK_$i\")")
    lines.append(f"  $t = [Environment]::GetEnvironmentVariable(\"{ENV_PREFIX}EXE_$i\")")
    lines.append(f"  $c = [Environment]::GetEnvironmentVariable(\"{ENV_PREFIX}ICO_$i\")")
    lines.append("  if ($l -and $t -and $c) { [UkrLayoutIcons.Lnk]::SetIcon($l, $t, $c) }")
    lines.append("}")
    return "\n".join(lines)


def windows_env(items: list[tuple[Path, Path, Path]]) -> dict[str, str]:
    """Змінні середовища для windows_script: UKR_SHORTCUT_{LNK,EXE,ICO}_<i>."""
    env = {}
    for i, (lnk, exe, icon) in enumerate(items):
        env[f"{ENV_PREFIX}LNK_{i}"] = str(lnk)
        env[f"{ENV_PREFIX}EXE_{i}"] = str(exe)
        env[f"{ENV_PREFIX}ICO_{i}"] = str(icon)
    return env


def encoded(script: str) -> str:
    """-EncodedCommand: base64 від UTF-16LE (кирилиця й лапки — без перекодувань консолі)."""
    import base64
    return base64.b64encode(script.encode("utf-16-le")).decode("ascii")


def update_windows(skin: str, on: bool, run=None) -> tuple[str, dict] | None:
    """Оновити наші .lnk (лише наявні, лише ті, що ведуть на exe цієї теки). -> (скрипт, env) або None.
    run(script, env) — виконати (тести підміняють; типово — powershell без вікна)."""
    if not getattr(sys, "frozen", False):
        return None                    # ярлики ставить лише zip з exe
    exe_dir = Path(sys.executable).parent
    items = []
    for app, lnk in lnk_paths():
        if not lnk.exists():
            continue
        exe = exe_dir / f"{app}.exe"
        ico = icon_file(app, skin, on, "ico") if on else None
        items.append((lnk, exe, ico if ico is not None else exe))
    if not items:
        return None
    script, env = windows_script(len(items)), windows_env(items)
    (run or _run_powershell)(script, env)
    return script, env


def _run_powershell(script: str, env: dict) -> None:
    try:
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                        "-EncodedCommand", encoded(script)], capture_output=True, timeout=20,
                       env={**os.environ, **env}, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        pass


# Фонове оновлення (PowerShell на Windows — до кількох секунд): вікно не чекає. Одне оновлення
# за раз; нові запити, що прийшли, поки воно йде, зливаються в один — найсвіжіший.
_lock = threading.Lock()
_pending: tuple[str, bool] | None = None
_worker: threading.Thread | None = None


def request(skin: str, on: bool) -> threading.Thread:
    """update(skin, on) у фоновому потоці (без Tk). Уже йде — лише замінює наступний запит."""
    global _pending, _worker
    with _lock:
        _pending = (skin, on)
        if _worker is None:
            _worker = threading.Thread(target=_drain, name="shortcut-icons", daemon=True)
            _worker.start()
        return _worker


def _drain() -> None:
    global _pending, _worker
    while True:
        with _lock:
            req, _pending = _pending, None
            if req is None:
                _worker = None
                return
        try:
            update(*req)
        except Exception:
            pass      # ярлики — не привід падати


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
