"""Windows frozen launcher."""
from pathlib import Path
import os
import sys
import tempfile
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
        import tkinter as tk
        configure_dpi()
        with tempfile.TemporaryDirectory() as d:
            root=tk.Tk()
            view=Dashboard(root,Engine(d))
            view.preview()
            root.update()
            if view.reviewed!="list files":
                raise RuntimeError("Frozen dashboard preview failed.")
            root.destroy()
    else:
        launch(Engine(Path.home()/".wens-operator"))


if __name__=="__main__":
    main()
