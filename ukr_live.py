"""Точка входу віджета «Живий друк» (Linux X11, Windows; PyInstaller: ukr-live.exe поруч з ukr-layout.exe).

    python ukr_live.py           — віджет (те саме, що python -m uiux.live_widget)
    python ukr_live.py --smoke   — відкрити, підписатися на клавіатуру, закрити через 3 с;
                                   код виходу 1, якщо клавіатуру читати не вдалося (CI)

Без мережі.
"""

import sys

from uiux.live_widget import main

if __name__ == "__main__":
    sys.exit(main())
