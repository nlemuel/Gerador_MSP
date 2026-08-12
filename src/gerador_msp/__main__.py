import os
import shutil
import sys
from pathlib import Path


def prepare_bundled_tk_runtime() -> None:
    """Prepare Tcl/Tk before tkinter is imported by the application module."""
    bundle_root = getattr(sys, "_MEIPASS", None)
    if not bundle_root:
        return
    bundle_root = Path(bundle_root)
    # In one-file mode Tcl resolves its default library two levels above the
    # outer executable path after the bootloader restarts from its temp folder.
    support_root = Path(sys.executable).resolve().parent.parent / "lib"
    tcl_target = support_root / "tcl8.6"
    tk_target = support_root / "tk8.6"
    try:
        if not (tcl_target / "init.tcl").exists():
            shutil.copytree(bundle_root / "_tcl_data", tcl_target, dirs_exist_ok=True)
        if not (tk_target / "tk.tcl").exists():
            shutil.copytree(bundle_root / "_tk_data", tk_target, dirs_exist_ok=True)
    except OSError:
        return
    os.environ.pop("TCL_LIBRARY", None)
    os.environ.pop("TK_LIBRARY", None)


def main() -> None:
    prepare_bundled_tk_runtime()
    from gerador_msp.app import MSPApp

    MSPApp().mainloop()


if __name__ == "__main__":
    main()
