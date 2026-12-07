"""Prints the window id of the first on-screen window whose title contains argv[1] (for screencapture -l)."""
import sys

import Quartz

for w in Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly, Quartz.kCGNullWindowID):
    if sys.argv[1] in (w.get("kCGWindowName") or "") and w.get("kCGWindowLayer") == 0:
        print(w["kCGWindowNumber"])
        break
