"""Windows frozen launcher."""
from pathlib import Path
import os
import sys
import tempfile
import traceback
from operator_core.core import Engine
from operator_core.desktop import configure_dpi
from operator_core.gui import Dashboard, launch


def main():
    if sys.stderr is None:
        sys.stderr=open(os.devnull,"w")
    if sys.stdout is None:
        sys.stdout=open(os.devnull,"w")
    if os.name=="nt":
        tess=Path(os.environ.get("ProgramFiles",r"C:\Program Files"))/"Tesseract-OCR"
        if (tess/"tesseract.exe").is_file():
            os.environ["PATH"]=str(tess)+os.pathsep+os.environ.get("PATH","")
    if "--self-test" in sys.argv:
        report=Path(sys.executable).resolve().with_name("self-test.txt") if getattr(sys,"frozen",False) else Path.cwd()/"self-test.txt"
        try:
            import tkinter as tk
            configure_dpi()
            with tempfile.TemporaryDirectory() as d:
                root=tk.Tk()
                try:
                    view=Dashboard(root,Engine(d))
                    # Exercise startup preview before pending Tk events are drained.
                    view.preview()
                    root.update()
                    if view.reviewed!="list files" or view.run_button["state"]!="normal":
                        raise RuntimeError("Frozen dashboard preview failed.")
                    view.editor.insert("end","\nlist files")
                    root.update()
                    if view.reviewed is not None or view.run_button["state"]!="disabled":
                        raise RuntimeError("Frozen dashboard edit did not invalidate preview.")
                finally:
                    root.destroy()
            report.write_text("PASS: frozen startup preview and edit invalidation.\n",encoding="utf-8")
        except Exception:
            report.write_text(traceback.format_exc(),encoding="utf-8")
            return 1
    else:
        launch(Engine(Path.home()/".wens-operator"))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
