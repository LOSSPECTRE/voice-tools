# Builds the macOS and Windows app:  pyinstaller packaging/voice-tools.spec
import os
import platform
import re
import sys

from PyInstaller.utils.hooks import collect_all, collect_data_files

ROOT = os.path.dirname(SPECPATH)
VERSION = re.search(r'^VERSION = "([\d.]+)"', open(os.path.join(ROOT, "updates.py"), encoding="utf-8").read(), re.M).group(1)
datas = [(os.path.join(ROOT, "assets", name), "assets") for name in
         ("icon.png", "icon-small.png", "logo.png", "sword-red.png", "sword-violet.png", "glow-red.png", "glow-violet.png",
          *(item + end for item in ("dragon", "book", "whale", "crown", "yinyang", "kabuto", "kaizen") for end in (".png", "-glow.png")))]
datas += [(os.path.join(ROOT, "assets", "fonts"), "assets/fonts"), (os.path.join(ROOT, "assets", "sounds"), "assets/sounds"),
          (os.path.join(ROOT, "assets", "thumbs"), "assets/thumbs"),
          *((os.path.join(ROOT, "assets", name + ".txt"), "assets") for name in ("names", "words", "words-licence"))]
datas += collect_data_files("faster_whisper")
more, binaries, hidden = collect_all("onnx_asr")

a = Analysis([os.path.join(ROOT, "desktop.py")], pathex=[ROOT], datas=datas + more, binaries=binaries, hiddenimports=hidden,
             excludes=["tkinter", "matplotlib", "gi", "PIL", "IPython", "pytest", "torch", "scipy", "pandas"])
exe = EXE(PYZ(a.pure), a.scripts, exclude_binaries=True, name="RagnarokOS", console=False, upx=False,
          icon=os.path.join(ROOT, "assets", "icon.png") if sys.platform in ("win32", "darwin") else None)
folder = COLLECT(exe, a.binaries, a.datas, name="RagnarokOS", upx=False)
if sys.platform == "darwin":
    BUNDLE(folder, name="Ragnarok OS.app", icon=os.path.join(ROOT, "assets", "icon.png"),
           bundle_identifier="com.losspectre.voicetools", version=VERSION,
           info_plist={"LSUIElement": True,  # lives in the menu bar, not in the Dock
                       "LSMinimumSystemVersion": "13.4" if platform.machine() == "x86_64" else "14.0", "NSHighResolutionCapable": True,
                       "NSMicrophoneUsageDescription": "Ragnarok OS writes down what you say. Your voice never leaves this Mac."})
