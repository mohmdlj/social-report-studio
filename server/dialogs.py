"""Native Windows file/folder picker dialogs and safe shell-open helpers."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Optional

from config import LOGOS_DIR
import shutil


def pick_folder(initial_dir: str = "") -> Optional[str]:
    """Open native Windows folder browser dialog."""
    try:
        import tkinter as tk
        from tkinter import filedialog

        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        folder = filedialog.askdirectory(initialdir=initial_dir or str(Path.home() / "Documents"))
        root.destroy()
        return folder or None
    except Exception:
        return None


def pick_logo_image() -> Optional[str]:
    """Open native file dialog for PNG/JPG logo and copy safely into AppData/logos."""
    try:
        import tkinter as tk
        from tkinter import filedialog

        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        chosen = filedialog.askopenfilename(
            title="Select Organization Logo",
            filetypes=[("Image files", "*.png *.jpg *.jpeg *.webp"), ("All files", "*.*")],
        )
        root.destroy()
        if not chosen:
            return None
        src = Path(chosen)
        if not src.exists():
            return None
        dest = LOGOS_DIR / f"logo_{src.name}"
        shutil.copy2(src, dest)
        return str(dest)
    except Exception:
        return None


def open_path_in_os(target: str) -> bool:
    """Open an exported file or folder in the default Windows application."""
    p = Path(target)
    if not p.exists():
        return False
    try:
        if os.name == "nt":
            os.startfile(str(p))  # type: ignore[attr-defined]
        else:
            subprocess.Popen(["xdg-open", str(p)])
        return True
    except Exception:
        return False
