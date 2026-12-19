"""Per-user Windows setup. Refuses an existing target. No administrator privileges."""
from pathlib import Path
import os
import shutil
import sys
import tempfile
import tkinter as tk
from tkinter import messagebox
import zipfile


def install():
    base=Path(os.environ["LOCALAPPDATA"])/"WENSLink"/"WENS Operator"
    dest=base/"1.1.10"
    if dest.exists():
        raise FileExistsError(f"Installation already exists: {dest}")
    base.mkdir(parents=True,exist_ok=True)
    payload=Path(__file__).resolve().with_name("payload.zip")
    with tempfile.TemporaryDirectory(dir=base) as work:
        staging=Path(work)/"app"
        staging.mkdir()
        with zipfile.ZipFile(payload) as archive:
            # This archive is bundled at build time, never downloaded.
            for info in archive.infolist():
                target=(staging/info.filename).resolve()
                if not target.is_relative_to(staging.resolve()):
                    raise ValueError("Invalid installer member.")
            archive.extractall(staging)
        if not (staging/"WENS-Operator.exe").is_file():
            raise ValueError("Installer payload is incomplete.")
        staging.rename(dest)
    return dest


def main():
    root=tk.Tk()
    root.withdraw()
    if not messagebox.askyesno("WENS Operator setup","Install WENS Operator v1.1.10 for the current Windows user?"):
        root.destroy()
        return
    try:
        dest=install()
        if messagebox.askyesno("Installed",f"Installed at {dest}\n\nOpen installation folder?"):
            os.startfile(str(dest))
    except Exception as exc:
        messagebox.showerror("Setup failed",str(exc))
    finally:
        root.destroy()


if __name__=="__main__":
    main()
