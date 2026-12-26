#!/usr/bin/env bash
# Installs Ragnarok OS on Ubuntu 24.04 (GNOME). Run it in this folder; don't put sudo in front:
#     ./install.sh
# It asks for your password if something from Ubuntu is missing, and to let dictation read the hotkey.
# --no-start: install only. Running it again repairs or updates the installation.
set -euo pipefail
cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")"
DIR="$PWD"

if [ "$(id -u)" -eq 0 ]; then echo "Please run this without sudo:  ./install.sh"; exit 1; fi
if ! command -v apt-get >/dev/null; then echo "This installer is made for Ubuntu 24.04."; exit 1; fi

first=guide  # what the control panel shows: the guide if this is the first time
[ ! -f config.json ] || first=
missing=()
for p in python3-venv python3-gi python3-gi-cairo python3-pil gir1.2-gtk-3.0 pipewire-bin; do
    dpkg-query -W -f='${Status}' "$p" 2>/dev/null | grep -q "ok installed" || missing+=("$p")
done
if [ ${#missing[@]} -gt 0 ]; then
    echo "1/4  Installing from Ubuntu: ${missing[*]}"
    sudo apt-get update -qq && sudo apt-get install -y -qq "${missing[@]}"
else
    echo "1/4  Everything needed from Ubuntu is there"
fi

echo "2/4  Installing the speech programs (a few minutes)"
[ -x venv/bin/python ] || python3 -m venv --system-site-packages venv
venv/bin/python -m pip install --quiet --disable-pip-version-check -r requirements.txt
mkdir -p voices
[ -f voices/en_US-lessac-medium.onnx ] || venv/bin/python -m piper_tts.download_voices --data-dir voices en_US-lessac-medium

echo "3/4  Adding it to the app menu and to startup"
mkdir -p ~/.local/bin ~/.local/share/applications ~/.config/autostart
ln -sfn "$DIR/dictation" ~/.local/bin/dictation
ln -sfn "$DIR/say" ~/.local/bin/say
entry() { # file, name, comment, program, icon, further lines
    printf '[Desktop Entry]\nType=Application\nName=%s\nComment=%s\nExec="%s/venv/bin/python" "%s/%s"\nIcon=%s\nTerminal=false\nCategories=Utility;\n%s' \
        "$2" "$3" "$DIR" "$DIR" "$4" "$5" "${6:-}" > "$1"
}
entry ~/.local/share/applications/voice-tools-panel.desktop "Ragnarok OS" "Control panel for dictation and the voice AI" \
    panel.py "$DIR/assets/icon.png" $'StartupWMClass=voice-tools-panel\n'
entry ~/.local/share/applications/voice-dictation.desktop "Ragnarok OS Dictation" "Hold Right Ctrl and speak" dictate.py "$DIR/assets/icon.png"
entry ~/.config/autostart/voice-dictation.desktop "Ragnarok OS Dictation" "Hold Right Ctrl and speak" dictate.py "$DIR/assets/icon.png" \
    $'X-GNOME-Autostart-enabled=true\nX-GNOME-Autostart-Delay=3\n'

echo "4/4  Letting dictation read the hotkey and type"
[ -f /etc/udev/rules.d/71-voice-tools-dictation.rules ] || sudo bash setup-permissions.sh

if [ "${1:-}" != "--no-start" ]; then
    ./dictation restart
    ./dictation panel $first
fi
echo
echo "Done. Hold Right Ctrl and speak. The first start downloads the speech model (about 620 MB)."
echo "The Guide in the control panel (Ctrl + Alt + P) shows every step, also how to ask Rush questions."
