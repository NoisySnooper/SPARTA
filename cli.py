"""SPARTA from the command line: the same engine, the same files, the same
figures as the program.

    python cli.py reduce FOLDER [--out DIR] [-v]
    python cli.py export FOLDER --out DIR [--columns a,b,c] [--crop LO,HI]
                         [--notes | --no-notes]
    python cli.py figure FOLDER --out FILE.(png|pdf|svg) [--preset FILE]
                         [--size WxH] [--dpi N]

``reduce`` runs ``engine.run`` and never imports tkinter or matplotlib.
``export`` and ``figure`` build the program itself, withdrawn and never
shown, so they need a desktop session (Tk). They use a throwaway settings
file in a temporary folder: the user's settings, sessions and logs are
never read or written.

Exit codes: 0 ok, 1 failure (one line on stderr), 2 usage error.
"""
import argparse
import os
import shutil
import sys
import tempfile

EXIT_OK, EXIT_FAIL, EXIT_USAGE = 0, 1, 2
PROG = "cli.py"
FIGURE_EXTS = ("png", "pdf", "svg")
COLUMN_NAMES = ("absorbance", "defringed", "smoothed", "formula",
                "cd_tagged")
TOOL_DIR = os.path.dirname(os.path.abspath(__file__))


class CliError(Exception):
    """A failure to report on stderr as one line, exit code 1."""


# ---------------------------------------------------------------- shared ---
def _need_folder(folder):
    if not os.path.isdir(folder):
        raise CliError("not a folder: %s" % folder)
    return os.path.abspath(folder)


def _has_processed_csvs(folder):
    for n in os.listdir(folder):
        low = n.lower()
        if low.endswith("_absorbance.csv") \
                and not low.endswith("_absorbance_notch.csv"):
            return True
    return False


def _default_dest(in_dir):
    """Where a Run would write: <parent>/<name>_absorbance, with a time
    stamp when that folder already holds files (the program's own rule)."""
    import datetime
    parent = os.path.dirname(os.path.normpath(in_dir))
    base = os.path.basename(os.path.normpath(in_dir)) or "run"
    dest = os.path.join(parent, base + "_absorbance")
    if os.path.isdir(dest) and os.listdir(dest):
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M")
        dest = os.path.join(parent, base + "_absorbance_" + stamp)
    return dest


def _print_skipped(skipped):
    for sk in skipped:
        print("  skipped: %s  (%s)" % (sk.get("raw", "?"),
                                       sk.get("reason", "")))


# ---------------------------------------------------------------- reduce ---
def cmd_reduce(args):
    if TOOL_DIR not in sys.path:
        sys.path.insert(0, TOOL_DIR)
    import engine
    in_dir = _need_folder(args.folder)
    dest = os.path.abspath(args.out) if args.out else _default_dest(in_dir)
    log = print if args.verbose else (lambda msg: None)
    results, skipped = engine.run(in_dir, dest, log=log)
    print("Reduced %d trace%s from %s -> %s; %d file%s skipped."
          % (len(results), "" if len(results) == 1 else "s", in_dir, dest,
             len(skipped), "" if len(skipped) == 1 else "s"))
    _print_skipped(skipped)
    if not results:
        raise CliError("no spectra could be reduced in %s" % in_dir)
    return EXIT_OK


# ------------------------------------------------- the withdrawn program ---
class _Headless(object):
    """The program, built withdrawn with every window kept unmapped, its
    settings and logs pointed into a temporary folder, and every native
    message box and file dialog answered without being shown."""

    def __init__(self):
        self.tmp = tempfile.mkdtemp(prefix="sparta_cli_")
        self.errors = []          # (title, message) of every error box
        self.save_as = ""         # what a save-file dialog answers
        self.open_file = ""       # what an open-file dialog answers
        self.root = None
        self.app = None

    # -- windows: nothing is ever mapped --------------------------------
    def _hide_tk(self, tk):
        def park(win):
            try:
                win.wm_withdraw()
            except Exception:
                pass
            try:
                win.wm_attributes("-alpha", 0.0)
            except Exception:
                pass
            try:
                win.wm_geometry("+3200+100")
            except Exception:
                pass

        tk_init, tl_init = tk.Tk.__init__, tk.Toplevel.__init__

        def root_init(w, *a, **k):
            tk_init(w, *a, **k)
            park(w)

        def top_init(w, *a, **k):
            tl_init(w, *a, **k)
            park(w)

        def never(*a, **k):
            return ""

        tk.Tk.__init__ = root_init
        tk.Toplevel.__init__ = top_init
        for cls in (tk.Tk, tk.Toplevel):
            cls.deiconify = never
            cls.wm_deiconify = never

    def _quiet_dialogs(self):
        import tkinter.filedialog as fd
        import tkinter.messagebox as mb
        import tkinter.simpledialog as sd
        errors = self.errors

        def record(kind, value):
            def box(title="", message="", *a, **k):
                if kind in ("error", "warning"):
                    errors.append((kind, str(title), str(message)))
                return value
            return box

        mb.showinfo = record("info", "ok")
        mb.showwarning = record("warning", "ok")
        mb.showerror = record("error", "ok")
        for n in ("askyesno", "askokcancel", "askretrycancel"):
            setattr(mb, n, record("ask", False))
        mb.askyesnocancel = record("ask", None)
        mb.askquestion = record("ask", "no")
        fd.asksaveasfilename = lambda *a, **k: self.save_as
        fd.askopenfilename = lambda *a, **k: self.open_file
        fd.askopenfilenames = lambda *a, **k: ()
        fd.askdirectory = lambda *a, **k: ""
        sd.askstring = lambda *a, **k: None

    def build(self):
        if TOOL_DIR not in sys.path:
            sys.path.insert(0, TOOL_DIR)
        import json
        try:
            import tkinter as tk
        except ImportError as e:
            raise CliError("export and figure need Tk: %s" % e)
        self._hide_tk(tk)
        self._quiet_dialogs()
        try:
            self.root = tk.Tk()
        except tk.TclError as e:
            raise CliError("export and figure need a desktop session (Tk): "
                           "%s" % e)
        self.root.withdraw()
        import app
        import guide_tour
        settings = os.path.join(self.tmp, "settings.json")
        with open(settings, "w", encoding="utf-8") as f:
            json.dump({"theme": "light", "plot_theme_bg": False,
                       "welcome_seen": True, "tour_done": True,
                       "reduce_motion": True}, f)
        log = os.path.join(self.tmp, "sparta_errors.log")
        app.SETTINGS_PATH = settings
        app.ERROR_LOG_PATH = log
        app.App._error_log_path = log
        app.App._logpath = lambda _self: os.path.join(self.tmp,
                                                      "beamline_tool.log")
        app.App._attach_drop_target = lambda _self: None
        app.App._toast = lambda _self, *a, **k: None
        guide_tour.maybe_show_welcome = lambda *a, **k: None
        self.app = app.App(self.root)
        self._quiesce()
        return self.app

    def _quiesce(self):
        a = self.app
        for attr in ("_redraw_after", "_snap_after"):
            job = getattr(a, attr, None)
            if job:
                try:
                    a.root.after_cancel(job)
                except Exception:
                    pass
                setattr(a, attr, None)
        for name in ("_settle_cancel", "_draft_cancel", "_cancel_auto_rescan"):
            try:
                getattr(a, name)()
            except Exception:
                pass

    def load(self, folder):
        """Put FOLDER's traces into the program: a processed folder is
        read as it is (viewer mode); a raw folder is reduced into the
        temporary folder first. Returns the number of traces."""
        import engine
        a = self.app
        if _has_processed_csvs(folder):
            results, skipped = engine.load_processed_folder(folder), []
            dest = folder
        else:
            dest = os.path.join(self.tmp, "reduced")
            results, skipped = engine.run(
                folder, dest, log=lambda m: None,
                profile=a._active_profile(),
                overrides=a._overrides_for(folder))
        if not results:
            raise CliError("no spectra found in %s" % folder)
        a.in_var.set(folder)
        a._finish_run(results, skipped, dest, wrote_reduction=None)
        self._quiesce()
        return len(results)

    def problems(self):
        """Log lines that report a failure or a skipped product."""
        try:
            text = self.app.log.get("1.0", "end-1c")
        except Exception:
            return []
        keys = ("FAIL", "  ! ", "skipped: no formula")
        return [ln.strip() for ln in text.splitlines()
                if any(k in ln for k in keys)]

    def close(self):
        try:
            if self.root is not None:
                self.root.destroy()
        except Exception:
            pass
        shutil.rmtree(self.tmp, ignore_errors=True)


# ---------------------------------------------------------------- export ---
def _parse_columns(text):
    names = [c.strip().lower() for c in text.split(",") if c.strip()]
    bad = [c for c in names if c not in COLUMN_NAMES]
    if bad:
        raise argparse.ArgumentTypeError(
            "unknown column(s) %s; choose from %s"
            % (", ".join(bad), ", ".join(COLUMN_NAMES)))
    return names


def _parse_crop(text):
    try:
        lo, hi = [float(v) for v in text.split(",")]
    except ValueError:
        raise argparse.ArgumentTypeError("--crop wants LO,HI in nm")
    if lo == hi:
        raise argparse.ArgumentTypeError("--crop needs LO and HI to differ")
    return lo, hi


def cmd_export(args):
    in_dir = _need_folder(args.folder)
    out = os.path.abspath(args.out)
    h = _Headless()
    try:
        a = h.build()
        n = h.load(in_dir)
        import tkinter as tk
        if args.columns is not None:
            for k, v in a.export_products.items():
                v.set(k in args.columns)
        if args.crop is not None:
            a.crop_min.set(repr(args.crop[0]))
            a.crop_max.set(repr(args.crop[1]))
            a.crop_on.set(True)
        else:
            a.crop_on.set(False)
        # the Export dialog's destination box, then its Export button
        a._export_dest = tk.StringVar(master=h.root, value=out)
        # the dialog's "Include notes file": on when the notes hold text
        want_notes = getattr(args, "notes", None)
        if want_notes is None:
            want_notes = bool(a._notes_have_text())
        a.exp_notes = tk.BooleanVar(master=h.root, value=bool(want_notes))
        res = a._export_dialog_write()
        for p in h.problems():
            sys.stderr.write("note: %s\n" % p)
        if res is None:
            raise CliError("export wrote nothing to %s" % out)
        cols = res["columns"]
        print("Exported %d CSV(s) from %d trace(s)%s%s -> %s"
              % (len(res["paths"]), n,
                 (" with " + ", ".join(cols)) if cols else "",
                 " + notes" if res.get("notes") else "", out))
    finally:
        h.close()
    return EXIT_OK


# ---------------------------------------------------------------- figure ---
def _parse_size(text):
    try:
        w, hh = [float(v) for v in text.lower().split("x")]
    except ValueError:
        raise argparse.ArgumentTypeError("--size wants WxH in inches, "
                                         "for example 7x5")
    if w <= 0 or hh <= 0:
        raise argparse.ArgumentTypeError("--size needs positive numbers")
    return w, hh


def _positive_int(text):
    try:
        v = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError("--dpi wants a whole number")
    if v <= 0:
        raise argparse.ArgumentTypeError("--dpi must be above 0")
    return v


def cmd_figure(args):
    in_dir = _need_folder(args.folder)
    out = os.path.abspath(args.out)
    if not os.path.isdir(os.path.dirname(out)):
        raise CliError("no such folder for --out: %s" % os.path.dirname(out))
    if args.preset and not os.path.isfile(args.preset):
        raise CliError("no such preset file: %s" % args.preset)
    h = _Headless()
    try:
        a = h.build()
        h.load(in_dir)
        if args.preset:
            # the program's own Load session path
            h.open_file = os.path.abspath(args.preset)
            a._load_session()
            if h.errors:
                raise CliError("preset not applied: %s"
                               % " ".join(h.errors[-1][2].split()))
        if args.size is not None:
            a.fig_w.set("%g" % args.size[0])
            a.fig_h.set("%g" % args.size[1])
        if args.dpi is not None:
            a.dpi.set(args.dpi)
        # exactly one file, and nothing opened afterwards
        for name in ("exp_also_png", "exp_also_pdf", "exp_also_svg",
                     "exp_also_tif", "exp_gray", "exp_open"):
            v = getattr(a, name, None)
            if v is not None:
                v.set(False)
        a._redraw_now()
        a._settle_flush()
        h.save_as = out
        del h.errors[:]
        if os.path.exists(out):
            os.remove(out)
        a._save_plot()
        h._quiesce()
        if h.errors:
            raise CliError("figure not saved: %s"
                           % " ".join(h.errors[-1][2].split()))
        if not os.path.isfile(out):
            raise CliError("figure not saved: %s" % out)
        for p in h.problems():
            sys.stderr.write("note: %s\n" % p)
        print("Saved figure -> %s" % out)
    finally:
        h.close()
    return EXIT_OK


# ------------------------------------------------------------------ main ---
def build_parser():
    p = argparse.ArgumentParser(
        prog=PROG,
        description="SPARTA from the command line. 'reduce' needs no "
                    "display. 'export' and 'figure' build the program "
                    "itself, withdrawn and never shown, so they need a "
                    "desktop session (Tk). None of them reads or writes "
                    "your SPARTA settings.",
        epilog="Exit codes: 0 ok, 1 failure, 2 usage error.")
    sub = p.add_subparsers(dest="command", metavar="COMMAND")

    r = sub.add_parser(
        "reduce", help="reduce a raw folder to absorbance CSVs (no display "
                       "needed)",
        description="Run the reduction on FOLDER and write one absorbance "
                    "CSV per trace. Prints one summary line and the "
                    "skipped files. Needs no display.")
    r.add_argument("folder", metavar="FOLDER")
    r.add_argument("--out", metavar="DIR",
                   help="output folder (default: FOLDER_absorbance beside "
                        "FOLDER, time-stamped if that one holds files)")
    r.add_argument("-v", "--verbose", action="store_true",
                   help="print the reduction log as well")
    r.set_defaults(func=cmd_reduce)

    e = sub.add_parser(
        "export", help="write the per-trace CSVs the Export dialog writes "
                       "(needs a desktop session)",
        description="Load FOLDER (raw: reduced first; processed: read as "
                    "it is) and write the per-trace CSVs through the same "
                    "writer as the Export dialog. Needs a desktop "
                    "session (Tk).")
    e.add_argument("folder", metavar="FOLDER")
    e.add_argument("--out", metavar="DIR", required=True,
                   help="destination folder")
    e.add_argument("--columns", type=_parse_columns, metavar="a,b,c",
                   help="data products to tick, from %s (default: the "
                        "program's shipped ticks)" % ",".join(COLUMN_NAMES))
    e.add_argument("--crop", type=_parse_crop, metavar="LO,HI",
                   help="keep only rows between LO and HI nm")
    nt = e.add_mutually_exclusive_group()
    nt.add_argument("--notes", dest="notes", action="store_true",
                    default=None,
                    help="copy FOLDER's notes file (SPARTA_notes.txt) into "
                         "the destination (default: when it holds notes)")
    nt.add_argument("--no-notes", dest="notes", action="store_false",
                    help="do not copy the notes file")
    e.set_defaults(func=cmd_export)

    f = sub.add_parser(
        "figure", help="save the figure the program shows for FOLDER "
                       "(needs a desktop session)",
        description="Load FOLDER, apply an optional preset or session "
                    "file, and save the figure through the program's own "
                    "Save plot path. Light theme on a white page unless "
                    "the preset says otherwise. Needs a desktop session "
                    "(Tk).")
    f.add_argument("folder", metavar="FOLDER")
    f.add_argument("--out", metavar="FILE", required=True,
                   help="FILE.png, FILE.pdf or FILE.svg")
    f.add_argument("--preset", metavar="FILE",
                   help="a session or preset .json saved by the program")
    f.add_argument("--size", type=_parse_size, metavar="WxH",
                   help="page size in inches, for example 7x5")
    f.add_argument("--dpi", type=_positive_int, metavar="N",
                   help="resolution in dots per inch")
    f.set_defaults(func=cmd_figure)
    return p


def main(argv=None):
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else EXIT_USAGE
    if not getattr(args, "command", None):
        parser.print_usage(sys.stderr)
        sys.stderr.write("%s: error: pick a command: reduce, export or "
                         "figure\n" % PROG)
        return EXIT_USAGE
    if args.command == "figure":
        ext = os.path.splitext(args.out)[1].lstrip(".").lower()
        if ext not in FIGURE_EXTS:
            parser.print_usage(sys.stderr)
            sys.stderr.write("%s: error: --out must end in .png, .pdf or "
                             ".svg\n" % PROG)
            return EXIT_USAGE
    try:
        return args.func(args)
    except CliError as e:
        sys.stderr.write("%s: error: %s\n" % (PROG, e))
        return EXIT_FAIL
    except Exception as e:                   # one line, never a traceback
        msg = " ".join(str(e).split()) or e.__class__.__name__
        sys.stderr.write("%s: error: %s: %s\n"
                         % (PROG, e.__class__.__name__, msg))
        return EXIT_FAIL


if __name__ == "__main__":
    sys.exit(main())
