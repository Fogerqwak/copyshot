<img src="./assets/banner.svg" alt="copyshot: draw a box on your GNOME screen, the text is already in your clipboard" width="100%" />

**copyshot** turns any part of your GNOME screen into text. Press a hotkey, draw a box,
let go. The text is already in your clipboard, ready for Ctrl+V. A QR code becomes its link.
If you have [Claude Code](https://claude.com/claude-code) installed, the same box can be
translated or explained by Claude in a few seconds.

## Why I built it

I struggled with screenshots. Half the time I took one, I did not want a picture at all: I
wanted the text on it. A link in a video, an error in a dialog, a line from a PDF that will
not let you select. I wanted to copy it and paste it straight into my AI operating system
([Mira OS](https://github.com/Fogerqwak/mira-os)), and do it fast, without saving a file,
opening an app and waiting.

The tools I tried either took seconds to open or recognised the whole screen when I only
needed one line. So I built the version I wanted: the box is there the moment you press the
key, and only what you circle gets read.

## What it does

- **Box to clipboard.** Super+Shift+T, draw a box, the text is copied. Nothing to click.
- **Fast.** A small warm service waits in the background, so the box shows up in about
  0.15 s. The screenshot is taken while you are still drawing.
- **Reads screen text well.** The cut out is upscaled and inverted on dark themes before
  [Tesseract](https://github.com/tesseract-ocr/tesseract) reads it.
- **Fixes what OCR breaks.** `https: //qithub,com` becomes `https://github.com`, emails are
  glued back, hyphenated and wrapped lines are joined.
- **QR codes and barcodes.** Box a QR code, get its content.
- **An action bar for a moment.** Next to the box: Open (link, email or QR), Translate,
  Ask AI, Google. It hides by itself after 2.5 s; hover it to keep it.
- **Private.** Recognition runs on your machine. Nothing leaves it unless you press
  Translate, Ask AI or Google.

## Works with your Claude

If the `claude` command (Claude Code) is on your computer, two more buttons appear:

- **Translate** sends the recognised text to Claude and shows the translation (about 10 s).
- **Ask AI** sends the cut out image and its text with your question, or just "what is
  this and what do I do with it" if you press Enter on an empty field (about 15 s).

It uses your existing Claude Code login through `claude -p`, so there is no API key to
set up. Without Claude Code the tool works the same, just without those two buttons.

## Install

Needs GNOME on Wayland (tested on GNOME 50, Fedora 44).

```bash
# Fedora
sudo dnf install tesseract wl-clipboard python3-gobject gtk4 python3-pillow python3-zxing-cpp
# Ubuntu
sudo apt install tesseract-ocr wl-clipboard python3-gi gir1.2-gtk-4.0 python3-pil

git clone https://github.com/Fogerqwak/copyshot && cd copyshot && ./install.sh
```

Add more OCR languages with your package manager (for example `tesseract-langpack-deu`)
and list them in `COPYSHOT_OCR_LANGS`.

The installer puts `copyshot` in `~/.local/bin`, starts it on login, binds Super+Shift+T
and, if you use Blur my Shell, excludes the box from blur so it stays see through. Another
key: `COPYSHOT_KEY='<Ctrl><Alt>c' ./install.sh`. Remove everything: `./install.sh --uninstall`.

## Settings

Environment variables, read by the background service:

| Variable | Default | What it does |
|---|---|---|
| `COPYSHOT_OCR_LANGS` | `eng` | Tesseract languages, e.g. `eng+deu+ukr` |
| `COPYSHOT_TRANSLATE_TO` | `English` | Target language for Translate |
| `COPYSHOT_AI_MODEL` | `sonnet` | Claude model for Ask AI |
| `COPYSHOT_TRANSLATE_MODEL` | `haiku` | Claude model for Translate |

## How it works

GNOME on Wayland does not let apps grab the screen quietly, and a transparent fullscreen
window turns black. So copyshot:

1. keeps one process warm (a D-Bus service), the hotkey only wakes it with `gdbus`;
2. opens a maximized transparent window on the monitor under your mouse;
3. asks the screenshot portal for a still image in the background while you draw;
4. crops your box from it, tries QR first, then Tesseract, cleans the text, copies it with
   `wl-copy`.

One Python file, no pip packages.

## Known limits

- The box covers the monitor under the mouse, not all monitors at once.
- The GNOME top bar cannot be boxed.
- A dock pinned to the left or bottom (not autohide) shifts the box a little.
- The first time, GNOME may ask whether copyshot can take screenshots. Allow it once.

## License

MIT
