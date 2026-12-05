"""splash.py -- the small borderless card SPARTA shows while it loads.

Imports tkinter only, so the card can be on screen before numpy and
matplotlib load. app.py decides when to show it (the real program start
only: ``python app.py`` and the packaged launcher; never a plain
``import app``, ``--selftest``, cli.py or the tests). The main window is
built on the root this module creates (withdrawn while the card shows),
and the card closes once that window has painted.

The card carries the top bar's wordmark: the anvil mark, lowercase
"sparta" in the UI face and the accent dot. app.py registers the bundled
Jost for this process before the card is made; without it the card falls
back to Segoe UI.

Every failure here means "no card", never "no program": show() returns
None and leaves no root behind, and close() never raises.

Nhan Ta / Lee Lab, 2026
"""

import tkinter as tk
from tkinter import font as tkfont

# Ground, text, muted text, rule (ac1), dot (ac2) and mark ink, taken from
# the program's light, dark and Black Hole chrome and brand triads; "dark"
# serves every other dark-based theme.
PALETTES = {
    "light": {"bg": "#f1eee6", "fg": "#201b16", "sub": "#5f574e",
              "rule": "#1D3EC0", "dot": "#E4581C", "ink": "#171310"},
    "dark": {"bg": "#23252b", "fg": "#e6e6e6", "sub": "#a9acb4",
             "rule": "#5B78F2", "dot": "#FF7A45", "ink": "#E8E4DA"},
    "black": {"bg": "#000000", "fg": "#e8e8e8", "sub": "#9b9b9b",
              "rule": "#6C86FF", "dot": "#FF8149", "ink": "#EFEBE0"},
}
# the program's themes that sit on a light ground
LIGHT_THEMES = ("light", "white", "colorblind", "forest", "rose")

# first family present wins; the last one is always there on Windows
MARK_FACES = ("Jost SemiBold", "Jost", "Segoe UI")
BODY_FACES = ("Jost", "Segoe UI")
FALLBACK_FACE = "Segoe UI"
# "+x+y" to place the card there instead of centring it on the screen.
# Only the tests and the hidden screenshot probe set it.
PLACE = None


def palette_for(theme):
    """The card's colours for a theme name from the settings file."""
    t = str(theme or "").strip().lower()
    if t in LIGHT_THEMES:
        return PALETTES["light"]
    if t == "black":
        return PALETTES["black"]
    return PALETTES["dark"]


def pick_face(candidates, families):
    """The first of candidates that is installed (case-insensitive)."""
    have = set(f.lower() for f in families)
    for c in candidates:
        if c.lower() in have:
            return c
    return FALLBACK_FACE


def draw_mark(cv, px, ink, dot):
    """The anvil mark, as the top bar draws it: two ink anvils pressing
    the sample (a dot in the accent colour). Same proportions as app.py's
    icon, drawn as canvas polygons, so no image library is needed."""
    s = float(px)
    cv.create_polygon(s * 0.15, s * 0.08, s * 0.85, s * 0.08,
                      s * 0.68, s * 0.36, s * 0.32, s * 0.36,
                      fill=ink, outline="")
    cv.create_polygon(s * 0.32, s * 0.64, s * 0.68, s * 0.64,
                      s * 0.85, s * 0.92, s * 0.15, s * 0.92,
                      fill=ink, outline="")
    r = s * 0.09
    cv.create_oval(s * 0.5 - r, s * 0.5 - r, s * 0.5 + r, s * 0.5 + r,
                   fill=dot, outline="")


class Splash(object):
    """The card. ``root`` is the program's root window, withdrawn until
    the caller reveals it."""

    def __init__(self, name, version="", theme="black", root=None, dot="."):
        self.closed = False
        self.root = root if root is not None else tk.Tk()
        self.root.withdraw()
        pal = palette_for(theme)
        try:
            fams = tkfont.families(self.root)
        except Exception:
            fams = ()
        self.face = pick_face(MARK_FACES, fams)
        body = pick_face(BODY_FACES, fams)
        win = self.win = tk.Toplevel(self.root)
        win.withdraw()
        win.overrideredirect(True)
        win.configure(background=pal["rule"])
        try:
            win.attributes("-topmost", True)
        except tk.TclError:
            pass
        # a 1 px frame in the rule colour, then the card itself
        card = tk.Frame(win, background=pal["bg"], padx=34, pady=22)
        card.pack(padx=1, pady=1)
        head = tk.Frame(card, background=pal["bg"])
        head.pack(anchor="w")
        word_font = tkfont.Font(root=self.root, family=self.face, size=24)
        dot_font = tkfont.Font(root=self.root, family=self.face, size=24,
                               weight="bold")
        # the mark stands on the text's baseline, one ascent tall
        px = max(16, int(word_font.metrics("ascent") * 0.9))
        self.mark = tk.Canvas(head, width=px, height=px, bd=0,
                              highlightthickness=0, background=pal["bg"])
        draw_mark(self.mark, px, pal["ink"], pal["dot"])
        self.mark.pack(side="left", anchor="s", padx=(0, 10),
                       pady=(0, word_font.metrics("descent")))
        # bd/padx 0: the accent dot sits right against the name
        self.word = tk.Label(head, text=name, font=word_font, bd=0, padx=0,
                             background=pal["bg"], foreground=pal["fg"])
        self.word.pack(side="left", anchor="s")
        tk.Label(head, text=dot, font=dot_font, bd=0, padx=0,
                 background=pal["bg"], foreground=pal["dot"]).pack(
                     side="left", anchor="s")
        self._fonts = (word_font, dot_font)     # keep them alive
        self.ver = tk.Label(card, text=version, font=(body, 10), bd=0,
                            padx=0, background=pal["bg"],
                            foreground=pal["sub"])
        self.ver.pack(anchor="w", pady=(2, 0))
        tk.Frame(card, background=pal["rule"], height=2,
                 width=220).pack(anchor="w", fill="x", pady=(12, 10))
        self.note = tk.Label(card, text="Loading…", font=(body, 10),
                             bd=0, padx=0,
                             background=pal["bg"], foreground=pal["fg"])
        self.note.pack(anchor="w")
        win.update_idletasks()
        w, h = win.winfo_reqwidth(), win.winfo_reqheight()
        sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
        where = PLACE or "+%d+%d" % (max(0, (sw - w) // 2),
                                     max(0, (sh - h) // 3))
        win.geometry("%dx%d%s" % (w, h, where))
        win.deiconify()
        # paint now: the imports that follow block the event loop
        win.update()

    def reveal(self):
        """Show the program's main window (built while withdrawn)."""
        self.root.deiconify()

    def close(self):
        """Remove the card. Safe to call twice, never raises."""
        if self.closed:
            return
        self.closed = True
        try:
            self.win.destroy()
        except Exception:
            pass


def show(name, version="", theme="black", dot="."):
    """The card, on screen and painted, or None if anything failed (then
    no window of this module is left standing)."""
    sp = None
    root = None
    try:
        root = tk.Tk()
        sp = Splash(name, version, theme, root=root, dot=dot)
        return sp
    except Exception:
        try:
            if sp is not None:
                sp.close()
            if root is not None:
                root.destroy()
        except Exception:
            pass
        return None
