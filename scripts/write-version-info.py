"""Generate consistent Windows PE version metadata for the owned executables."""
import re
import sys
from pathlib import Path

def main():
    if len(sys.argv)!=3 or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+",sys.argv[1]):
        raise SystemExit("Expected semantic version and output file path.")
    version=sys.argv[1]
    parts=tuple(map(int,version.split(".")))+(0,)
    if max(parts)>65535:
        raise SystemExit("Version component exceeds PE resource range.")
    resource=f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={parts}, prodvers={parts},
    mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[StringFileInfo([StringTable('040904B0', [
    StringStruct('CompanyName', 'WENSLink Private Limited'),
    StringStruct('FileDescription', 'WENS Operator'),
    StringStruct('FileVersion', '{version}'),
    StringStruct('ProductName', 'WENS Operator'),
    StringStruct('ProductVersion', '{version}')
  ])]), VarFileInfo([VarStruct('Translation', [1033, 1200])])]
)
"""
    Path(sys.argv[2]).write_text(resource,encoding="utf-8")

if __name__=="__main__":
    main()
