"""Fails if any part of the Mac app needs a newer macOS than promised:  python oldest_macos.py APP VERSION"""
import os, platform, re, subprocess, sys
app, promised = sys.argv[1], tuple(int(n) for n in sys.argv[2].split("."))
worst = {}
for folder, _, files in os.walk(app):
    for name in files:
        path = os.path.join(folder, name)
        if os.path.islink(path) or open(path, "rb").read(4) not in (b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe"):
            continue
        out = subprocess.run(["otool", "-arch", platform.machine(), "-l", path], capture_output=True, text=True).stdout
        for v in re.findall(r"minos (\d+(?:\.\d+)*)", out):
            worst.setdefault(tuple(int(n) for n in v.split(".")[:2]), []).append(name)
print("needs macOS:", {".".join(map(str, v)): len(n) for v, n in sorted(worst.items())})
late = [".".join(map(str, v)) + " " + n for v, names in sorted(worst.items(), reverse=True) if v > promised + (0,) * (2 - len(promised)) for n in names]
sys.exit(f"too new for macOS {sys.argv[2]}: {late[:40]}" if late else 0)
