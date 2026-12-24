#!/usr/bin/env bash
# One-time setup for hold-Ctrl+Alt dictation. Run it like this:
#     sudo bash setup-permissions.sh      (in the voice-tools folder)
#
# Dictation needs to (1) see when Ctrl+Alt is held and (2) type the words, so
# it reads the keyboard and uses the virtual-keyboard device (/dev/uinput).
# This rule gives that access to whoever is logged in at the screen (not to
# other accounts or remote logins). That is the same "uaccess" mechanism GNOME
# uses for webcams and game controllers. Takes effect at once; no logout needed.
#
# To undo:  sudo rm /etc/udev/rules.d/71-voice-tools-dictation.rules
#           sudo udevadm trigger --subsystem-match=input --action=change
set -euo pipefail

if [ "$(id -u)" -ne 0 ]; then
    echo "Please run with sudo:  sudo bash $0"
    exit 1
fi

RULE=/etc/udev/rules.d/71-voice-tools-dictation.rules
cat > "$RULE" <<'EOF'
# voice-tools dictation: the user at the screen may read keyboards and use uinput.
SUBSYSTEM=="input", KERNEL=="event*", ENV{ID_INPUT_KEYBOARD}=="1", TAG+="uaccess"
KERNEL=="uinput", SUBSYSTEM=="misc", TAG+="uaccess", OPTIONS+="static_node=uinput"
EOF

udevadm control --reload-rules
udevadm trigger --subsystem-match=input --action=change
udevadm trigger --subsystem-match=misc --sysname-match=uinput --action=change
udevadm settle
echo "Done: wrote $RULE. Keyboard access is ready; no need to log out."
