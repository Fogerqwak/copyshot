#!/usr/bin/env bash
# copyshot installer for GNOME (Wayland). No sudo: it only tells you what to install.
#   ./install.sh               install for this user, hotkey Super+Shift+T
#   COPYSHOT_KEY='<Ctrl><Alt>c' ./install.sh   another hotkey
#   ./install.sh --uninstall
set -euo pipefail

BIN="$HOME/.local/bin/copyshot"
DBUS="$HOME/.local/share/dbus-1/services/io.github.copyshot.service"
AUTO="$HOME/.config/autostart/copyshot.desktop"
KEY="${COPYSHOT_KEY:-<Super><Shift>t}"
CMD="gdbus call --session --dest io.github.copyshot --object-path /io/github/copyshot --method org.freedesktop.Application.Activate {}"
GS=/usr/bin/gsettings  # the system one: a Homebrew gsettings would miss GNOME's schemas
MK=org.gnome.settings-daemon.plugins.media-keys
KB=/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings

our_slot() {  # path of the custom shortcut that runs copyshot, if any
  for p in $($GS get $MK custom-keybindings | tr -d "[],'"); do
    [[ "$($GS get $MK.custom-keybinding:$p command)" == *io.github.copyshot* ]] && echo "$p" && return
  done
  return 0
}

if [[ "${1:-}" == "--uninstall" ]]; then
  pkill -f "^/usr/bin/python3 $BIN --daemon" || true
  rm -f "$BIN" "$DBUS" "$AUTO"
  slot=$(our_slot)
  if [[ -n "$slot" ]]; then
    list=$($GS get $MK custom-keybindings | sed "s#, *'$slot'##; s#'$slot', *##; s#'$slot'##")
    $GS set $MK custom-keybindings "$list"
    $GS reset-recursively $MK.custom-keybinding:$slot
  fi
  BL=/org/gnome/shell/extensions/blur-my-shell/applications/blacklist
  cur=$(dconf read $BL 2>/dev/null || true)
  [[ "$cur" == *io.github.copyshot* ]] && dconf write $BL "$(echo "$cur" | sed "s/, 'io.github.copyshot'//")"
  echo "copyshot removed."
  exit 0
fi

# --- dependencies
missing=()
command -v tesseract >/dev/null || missing+=("tesseract")
command -v wl-copy   >/dev/null || missing+=("wl-clipboard")
/usr/bin/python3 -c 'import gi; gi.require_version("Gtk","4.0")' 2>/dev/null || missing+=("GTK 4 for Python")
/usr/bin/python3 -c 'import PIL' 2>/dev/null || missing+=("Pillow")
if ((${#missing[@]})); then
  echo "Missing: ${missing[*]}"
  echo "  Fedora: sudo dnf install tesseract wl-clipboard python3-gobject gtk4 python3-pillow python3-zxing-cpp"
  echo "  Ubuntu: sudo apt install tesseract-ocr wl-clipboard python3-gi gir1.2-gtk-4.0 python3-pil"
  exit 1
fi
/usr/bin/python3 -c 'import zxingcpp' 2>/dev/null || echo "Tip: install python3-zxing-cpp (or pip zxing-cpp) to read QR codes."
command -v claude >/dev/null || echo "Tip: install Claude Code (claude.com/claude-code) to get Translate and Ask AI buttons."

# --- files
install -Dm755 "$(dirname "$0")/copyshot.py" "$BIN"
mkdir -p "$(dirname "$DBUS")" "$(dirname "$AUTO")"
printf '[D-BUS Service]\nName=io.github.copyshot\nExec=%s --daemon\n' "$BIN" > "$DBUS"
printf '[Desktop Entry]\nType=Application\nName=copyshot (background)\nExec=%s --daemon\nNoDisplay=true\nX-GNOME-Autostart-enabled=true\n' "$BIN" > "$AUTO"

# --- hotkey
slot=$(our_slot)
if [[ -z "$slot" ]]; then
  list=$($GS get $MK custom-keybindings)
  i=0; while [[ "$list" == *"custom$i/"* ]]; do i=$((i+1)); done
  slot="$KB/custom$i/"
  if [[ "$list" == "@as []" || "$list" == "[]" ]]; then list="['$slot']"; else list="${list%]}, '$slot']"; fi
  $GS set $MK custom-keybindings "$list"
fi
$GS set $MK.custom-keybinding:$slot name "copyshot"
$GS set $MK.custom-keybinding:$slot command "$CMD"
$GS set $MK.custom-keybinding:$slot binding "$KEY"

# --- Blur my Shell blurs transparent windows: keep the box see-through
BL=/org/gnome/shell/extensions/blur-my-shell/applications/blacklist
cur=$(dconf read $BL 2>/dev/null || true)
if [[ -n "$cur" && "$cur" != *io.github.copyshot* ]]; then
  dconf write $BL "${cur%]}, 'io.github.copyshot']"
fi

# --- start the warm service now
pkill -f "^/usr/bin/python3 $BIN --daemon" || true
setsid -f "$BIN" --daemon >/dev/null 2>&1
echo "copyshot installed. Press $KEY and draw a box."
