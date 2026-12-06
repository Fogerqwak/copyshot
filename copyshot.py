#!/usr/bin/python3
"""copyshot: draw a box on your GNOME screen, the text inside is already in your clipboard.

A small action bar shows up next to the box for a moment:
Open (link, email or QR) · Translate · Ask AI · Google.
Hover it to keep it, click anywhere else or press Esc to close.

Speed: a warm background service (D-Bus name io.github.copyshot) waits for the hotkey,
so the box is ready in about 0.15 s instead of starting Python and GTK every time.

Usage:
  copyshot --daemon        run the background service (install.sh sets up autostart)
  copyshot                 open the box (or ask the running service to)
  copyshot --file img.png  try it over a picture instead of the screen
  copyshot --test          run the text clean up self check
"""
import os, re, subprocess, sys, tempfile, threading
from urllib.parse import quote

APP_ID = "io.github.copyshot"
OCR_LANGS = os.environ.get("COPYSHOT_OCR_LANGS", "eng")  # tesseract codes, e.g. "eng+deu+ukr"
TRANSLATE_TO = os.environ.get("COPYSHOT_TRANSLATE_TO", "English")
AI_MODEL = os.environ.get("COPYSHOT_AI_MODEL", "sonnet")
TRANSLATE_MODEL = os.environ.get("COPYSHOT_TRANSLATE_MODEL", "haiku")
UP = 2  # upscale before OCR: small screen fonts read much better
WORK = os.path.expanduser("~/.cache/copyshot")
HIDE_AFTER = 2500  # ms before the action bar hides itself


# ---------- text clean up (pure, no GUI imports, so tests run anywhere)

TLD = r"(?:com|org|net|io|dev|app|ai|eu|uk|ie|de|fr|es|it|pl|cz|sk|ua|me|co|info)"


def clean(text):
    """Fix what OCR usually breaks: links, emails, hyphenation, wrapped lines."""
    text = re.sub(r"\b(https?)\s*:\s*/\s*/\s*", r"\1://", text)       # "https: //"
    text = re.sub(r"\bqithub\b", "github", text)                       # q read instead of g
    text = re.sub(r"(\w),(" + TLD + r")\b", r"\1.\2", text)            # "site,com"
    text = re.sub(r"(\w)\s+@\s+(\w)", r"\1@\2", text)                  # "name @ site.com"
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)                       # hyphenated line break
    # a line that does not end a sentence + next line starting lowercase = same sentence
    text = re.sub(r"(?<=[^\s.!?:;…»\")])\n(?=[a-zа-яёіїєґäöüßàâçéèêëîïôûùüÿñčšžťďňľĺŕáíóúý])", " ", text)
    return text


def first_link(text):
    m = re.search(r"https?://\S+|\b[\w.-]+@[\w-]+\.\w+|\b(?:www\.)?[\w-]+\." + TLD + r"(?:/\S*)?", text)
    if not m:
        return None
    s = m.group(0).rstrip(".,;)»\"")
    if "@" in s and "://" not in s:
        return "mailto:" + s
    return s if "://" in s else "https://" + s


# ---------- recognition

def ocr(img):
    from PIL import Image, ImageOps, ImageStat
    g = img.convert("L")  # grey reads light on dark text better than colour
    if ImageStat.Stat(g).mean[0] < 110:  # dark theme: tesseract prefers dark text on light
        g = ImageOps.invert(g)
    big = g.resize((img.width * UP, img.height * UP), Image.LANCZOS)
    with tempfile.NamedTemporaryFile(suffix=".png") as f:
        big.save(f.name)
        return subprocess.run(["tesseract", f.name, "-", "-l", OCR_LANGS, "--psm", "6"],
                              capture_output=True, text=True).stdout.strip()


def codes(img):
    try:
        import zxingcpp  # optional: QR codes and barcodes
    except ImportError:
        return []
    return [r.text for r in zxingcpp.read_barcodes(img.convert("RGB")) if r.text]


def has_claude():
    from shutil import which
    return which("claude") is not None


def ask_claude(prompt, model, done):
    """Runs Claude Code headless (`claude -p`) in the background, done(text) on the GTK thread."""
    def work():
        os.makedirs(WORK, exist_ok=True)
        try:
            r = subprocess.run(["claude", "-p", prompt, "--model", model, "--allowedTools", "Read"],
                               cwd=WORK, capture_output=True, text=True, timeout=180)
            out = (r.stdout or r.stderr).strip()
        except Exception as e:  # missing CLI, timeout: show it instead of hanging
            out = f"Claude did not answer: {e}"
        GLib.idle_add(done, out)
    threading.Thread(target=work, daemon=True).start()


def capture(callback):
    """Full screen screenshot through the GNOME portal, no picker UI."""
    bus = Gio.bus_get_sync(Gio.BusType.SESSION)
    token = "copyshot%d_%d" % (os.getpid(), GLib.get_monotonic_time())
    sender = bus.get_unique_name()[1:].replace(".", "_")
    handle = f"/org/freedesktop/portal/desktop/request/{sender}/{token}"
    sub = None

    def on_response(conn, snd, path, iface, sig, params, _):
        bus.signal_unsubscribe(sub)  # the service lives long: do not pile up subscriptions
        code, res = params.unpack()
        callback(res.get("uri") if code == 0 else None)

    sub = bus.signal_subscribe("org.freedesktop.portal.Desktop", "org.freedesktop.portal.Request",
                               "Response", handle, None, Gio.DBusSignalFlags.NONE, on_response, None)
    bus.call(  # async: the box does not wait for the screenshot
        "org.freedesktop.portal.Desktop", "/org/freedesktop/portal/desktop",
        "org.freedesktop.portal.Screenshot", "Screenshot",
        GLib.Variant("(sa{sv})", ("", {"interactive": GLib.Variant("b", False),
                                       "handle_token": GLib.Variant("s", token)})),
        None, Gio.DBusCallFlags.NONE, -1, None, None, None)


CSS = b"""
window.copyshot, window.copyshot.background { background: none; background-color: transparent; box-shadow: none; }
.pill { background: rgba(22,24,30,0.94); color: #fff; border-radius: 14px; padding: 8px;
        box-shadow: 0 6px 24px rgba(0,0,0,0.35); }
.pill label.status { font-weight: 600; padding: 0 6px; }
.pill label.preview { color: rgba(255,255,255,0.6); padding: 0 6px; }
.pill label.answer { padding: 6px; }
.pill button { background: rgba(255,255,255,0.10); color: #fff; border-radius: 9px; padding: 4px 10px;
               border: none; box-shadow: none; }
.pill button:hover { background: rgba(80,140,255,0.55); }
.pill entry { background: rgba(255,255,255,0.10); color: #fff; border-radius: 9px; min-width: 320px; }
"""


class Box:
    def __init__(self, gtk_app, file=None):
        from PIL import Image
        self.app, self.img, self.want, self.text, self.crop = gtk_app, None, None, "", None
        self.hide_id = None
        self.sticky = False  # user touched the bar: keep it
        if not file:
            capture(self.got_uri)  # first thing: screenshot runs while the window shows up

        mons = Gdk.Display.get_default().get_monitors()
        geo = [mons.get_item(i).get_geometry() for i in range(mons.get_n_items())]
        self.ox, self.oy = min(g.x for g in geo), min(g.y for g in geo)
        self.w = max(g.x + g.width for g in geo) - self.ox
        if file:
            self.w, self.ox, self.oy = Image.open(file).width, 0, 0
        self.window()
        if file:
            self.got_image(Image.open(file))

    def window(self):
        # Not fullscreen: GNOME paints a transparent fullscreen window black.
        # A maximized window opens on the monitor under the mouse.
        self.win = win = Gtk.Window(application=self.app, decorated=False)
        win.add_css_class("copyshot")
        self.area = area = Gtk.DrawingArea()
        area.set_cursor_from_name("crosshair")
        area.rect = None
        area.set_draw_func(self.draw)
        over = Gtk.Overlay()
        over.set_child(area)
        self.pill = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6,
                            halign=Gtk.Align.START, valign=Gtk.Align.START)
        self.pill.add_css_class("pill")
        self.pill.set_visible(False)
        hover = Gtk.EventControllerMotion()
        hover.connect("enter", lambda *a: self.stick())
        self.pill.add_controller(hover)
        over.add_overlay(self.pill)
        win.set_child(over)

        drag = Gtk.GestureDrag()
        drag.connect("drag-begin", self.begin)
        drag.connect("drag-update", lambda g, dx, dy: self.update(dx, dy))
        drag.connect("drag-end", lambda g, dx, dy: self.release())
        area.add_controller(drag)
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", lambda c, k, *a: k == Gdk.KEY_Escape and self.close())
        win.add_controller(keys)
        win.maximize()
        win.present()

    # --- the box
    def begin(self, g, x, y):
        if self.want:  # already drawn: a click outside the bar closes
            self.close()
            return
        self.area.start = (x, y)

    def update(self, dx, dy):
        if self.want:
            return
        x, y = self.area.start
        self.area.rect = (min(x, x + dx), min(y, y + dy), abs(dx), abs(dy))
        self.area.queue_draw()

    def draw(self, area, cr, w, h):
        cr.set_source_rgba(0, 0, 0, 0.15)  # light dim: you can see the mode is on
        cr.paint()
        if area.rect:
            cr.rectangle(*area.rect)
            cr.set_source_rgba(0.2, 0.5, 1, 0.12)
            cr.fill_preserve()
            cr.set_source_rgba(0.2, 0.5, 1, 0.9)
            cr.set_line_width(1.5)
            cr.stroke()

    def release(self):
        area = self.area
        if self.want:
            return
        if not area.rect or area.rect[2] < 5 or area.rect[3] < 5:
            area.rect = None
            area.queue_draw()
            return
        win = self.win
        g = win.get_display().get_monitor_at_surface(win.get_surface()).get_geometry()
        # Wayland does not tell a window where it is. Assumes the only reserved space is the
        # top bar; a pinned dock on the left or bottom would shift the box.
        dx, dy = g.width - area.get_width(), g.height - area.get_height()
        x, y, w, h = area.rect
        self.want = (g.x - self.ox + dx + x, g.y - self.oy + dy + y, w, h)
        self.show_pill([self.label("Reading…", "status")])
        if self.img:
            self.run()

    # --- screenshot and recognition
    def got_uri(self, uri):
        from PIL import Image
        if not uri:
            subprocess.run(["notify-send", "-a", "copyshot", "Screenshot failed"])
            self.close()
            return
        gf = Gio.File.new_for_uri(uri)
        img = Image.open(gf.get_path())
        img.load()
        try:
            gf.trash(None)  # helper screenshot, do not let it pile up in Pictures
        except GLib.Error:
            pass
        self.got_image(img)

    def got_image(self, img):
        self.img = img
        if self.want:
            self.run()

    def run(self):
        k = self.img.width / self.w  # screenshot pixels per logical pixel
        x, y, w, h = self.want
        # the box outline may be in the screenshot: crop slightly inside
        box = (round((x + 2) * k), round((y + 2) * k), round((x + w - 2) * k), round((y + h - 2) * k))
        self.crop = crop = self.img.crop(box)

        def work():
            qr = codes(crop)
            text = "\n".join(qr) if qr else clean(ocr(crop))
            GLib.idle_add(self.done, text, bool(qr))
        threading.Thread(target=work, daemon=True).start()

    def done(self, text, is_code):
        self.text = text
        if not text:
            self.show_pill([self.label("No text found", "status")])
            self.hide_later()
            return
        subprocess.run(["wl-copy"], input=text, text=True)
        one = text.replace("\n", " ")
        preview = one[:60] + ("…" if len(one) > 60 else "")
        row = Gtk.Box(spacing=6)
        row.append(self.label("✓ " + ("Code copied" if is_code else "Copied"), "status"))
        row.append(self.label(preview, "preview"))
        btns = Gtk.Box(spacing=6)
        link = first_link(text)
        if link:
            btns.append(self.button("Open", lambda: self.open_uri(link)))
        if has_claude():
            btns.append(self.button("Translate", self.translate))
            btns.append(self.button("Ask AI", self.ask))
        btns.append(self.button("Google", lambda: self.open_uri(
            "https://www.google.com/search?q=" + quote(one[:300]))))
        self.show_pill([row, btns])
        self.hide_later()

    # --- action bar
    def label(self, text, cls):
        lb = Gtk.Label(label=text, xalign=0, wrap=True, max_width_chars=80, selectable=cls == "answer")
        lb.add_css_class(cls)
        return lb

    def button(self, text, cb):
        b = Gtk.Button(label=text)
        b.connect("clicked", lambda *a: cb())
        return b

    def show_pill(self, children):
        while (c := self.pill.get_first_child()):
            self.pill.remove(c)
        for c in children:
            self.pill.append(c)
        x, y, w, h = self.area.rect
        W, H = self.area.get_width(), self.area.get_height()
        below = y + h + 10
        self.pill.set_margin_start(int(max(10, min(x, W - 560))))
        self.pill.set_margin_top(int(below if below < H - 160 else max(10, y - 120)))  # below, else above
        self.pill.set_visible(True)

    def stick(self):
        self.sticky = True
        if self.hide_id:
            GLib.source_remove(self.hide_id)
            self.hide_id = None

    def hide_later(self):
        if not self.sticky:
            self.hide_id = GLib.timeout_add(HIDE_AFTER, lambda: (self.close(), False)[1])

    def open_uri(self, uri):
        Gio.AppInfo.launch_default_for_uri(uri, None)
        self.close()

    def translate(self):
        self.stick()
        self.show_pill([self.label("Translating…", "status")])
        ask_claude(f"Translate the text below to {TRANSLATE_TO}. If it is already in {TRANSLATE_TO}, "
                   "translate it to English, or to Spanish if it is English. "
                   "Output only the translation.\n\n" + self.text, TRANSLATE_MODEL,
                   lambda t: self.answer("Translation", t))

    def ask(self):
        self.stick()
        entry = Gtk.Entry(placeholder_text="Your question. Empty + Enter: explain what this is")
        entry.connect("activate", lambda e: self.send_ask(e.get_text()))
        self.show_pill([self.label("Ask AI about this part of the screen", "status"), entry])
        entry.grab_focus()

    def send_ask(self, q):
        os.makedirs(WORK, exist_ok=True)
        path = os.path.join(WORK, "last.png")
        self.crop.save(path)
        self.show_pill([self.label("Thinking…", "status")])
        ask_claude(f"The user boxed a part of their screen: image {path}, OCR text below. "
                   f"Question: {q or 'briefly explain what this is and what to do with it'}. "
                   "Answer short and to the point, in the language of the question. "
                   "Do not install or change anything, only answer.\n\nText:\n" + self.text,
                   AI_MODEL, lambda t: self.answer("AI", t))

    def answer(self, title, text):
        if not self.win.get_visible():
            return
        btns = Gtk.Box(spacing=6)
        btns.append(self.button("Copy", lambda: (subprocess.run(["wl-copy"], input=text, text=True),
                                                 self.close())))
        btns.append(self.button("Close", self.close))
        self.show_pill([self.label(title, "status"), self.label(text, "answer"), btns])

    def close(self):
        if self.hide_id:
            GLib.source_remove(self.hide_id)
            self.hide_id = None
        self.win.destroy()  # the process stays alive when it runs as the service


def self_test():
    assert clean("https: //qithub,com/x") == "https://github.com/x"
    assert clean("mail me: bob @ site.com") == "mail me: bob@site.com"
    assert clean("hyphen-\nated") == "hyphenated"
    assert clean("a long\nsentence goes on") == "a long sentence goes on"
    assert clean("Point one.\nPoint two") == "Point one.\nPoint two"
    assert clean("Title\nBody") == "Title\nBody"
    assert first_link("see example.com/docs today") == "https://example.com/docs"
    assert first_link("bob@site.com") == "mailto:bob@site.com"
    assert first_link("plain text") is None
    print("ok")


def main():
    global Gdk, Gio, GLib, Gtk
    args = sys.argv[1:]
    if "--test" in args:
        self_test()
        return
    import gi
    gi.require_version("Gtk", "4.0")
    gi.require_version("Gdk", "4.0")
    from gi.repository import Gdk, Gio, GLib, Gtk

    file = args[args.index("--file") + 1] if "--file" in args else None
    flags = Gio.ApplicationFlags.NON_UNIQUE if file else Gio.ApplicationFlags.DEFAULT_FLAGS
    if "--daemon" in args:
        flags |= Gio.ApplicationFlags.IS_SERVICE
    app = Gtk.Application(application_id=APP_ID, flags=flags)

    def startup(a):
        css = Gtk.CssProvider()
        css.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css, 800)
        if flags & Gio.ApplicationFlags.IS_SERVICE:
            a.hold()  # forever
            # warm up: the first window of a process sets up graphics (~2 s); do it now, invisibly
            warm = Gtk.Window(decorated=False)
            warm.add_css_class("copyshot")
            warm.set_child(Gtk.DrawingArea())
            warm.set_default_size(1, 1)
            warm.set_opacity(0)
            warm.present()
            GLib.timeout_add(300, lambda: warm.destroy())

    def activate(a):
        a.hold()
        a.box = Box(a, file)
        a.release()
    app.connect("startup", startup)
    app.connect("activate", activate)
    app.run(sys.argv[:1])


if __name__ == "__main__":
    main()
