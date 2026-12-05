"""Build the two SPARTA release zips from the portable runtimes.

SPARTA ships as two zips, each with a single top folder ``SPARTA/``:

* ``SPARTA_v<ver>_signed-runtime.zip`` from ``dist_signed/SPARTA``
  (CPython 3.13; SPARTA.exe is the signed python.org pythonw.exe, renamed)
* ``SPARTA_v<ver>_win7.zip`` from ``dist_win7/SPARTA`` (CPython 3.8.10)

Each runtime folder holds the interpreter, ``lib`` (site packages),
``tcl``, ``launch.py``, ``sitecustomize.py``, ``python3*._pth`` and an
``app`` folder with the program itself. This script copies a runtime into
a NEW staging folder, replaces ``app`` with the current sources, drops the
``tests`` / ``testing`` folders from ``lib``, rewrites README_FIRST.txt and
the release notes for the new version, zips the result and prints sha256.

It never writes into ``dist_signed`` or ``dist_win7``.

Usage (from anywhere)::

    python tools/make_release.py 1.5.1            # dry run: print the plan
    python tools/make_release.py 1.5.1 --build    # stage, zip, hash

The release notes are read from ``RELEASE_NOTES_v<ver>.txt`` in the
project folder (or ``--notes FILE``); a real build refuses to run without
them.

Python 3.8 compatible on purpose: the CI byte-compiles it under 3.8.
"""
from __future__ import print_function

import argparse
import ast
import fnmatch
import hashlib
import io
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOP = "SPARTA"                      # the single top folder inside each zip

VARIANTS = (
    # name, runtime folder (relative to ROOT), zip suffix
    ("signed", os.path.join("dist_signed", TOP), "signed-runtime"),
    ("win7", os.path.join("dist_win7", TOP), "win7"),
)

# Top-level *.py files that are NOT part of the shipped program. Anything
# else at the top level is payload, so a new module is picked up without
# editing this script.
EXCLUDE_MODULE_PATTERNS = (
    "*_dev.py",                 # dev working copies
    "_*.py",                    # local scratch
    "test_*.py", "*_test.py", "conftest.py",
    "make_demo_data.py",        # regenerates demo_data/, dev only
    "make_release.py",
    "quickstart_pdf_build.py",  # builds docs/QUICKSTART.pdf, dev only
    "setup.py",
    "thickness_proto.py",
)

# Non-module payload, relative to ROOT: single files, then whole folders.
PAYLOAD_FILES = ("icon.ico", "icon.png", os.path.join("docs", "QUICKSTART.pdf"))
PAYLOAD_DIRS = ("fonts", "demo_data", os.path.join("docs", "guide_content"))

# Files at the package root that are refreshed from the sources.
ROOT_SYNC = (
    ("README.md", "README.md"),
    (os.path.join("docs", "QUICKSTART.pdf"), "QUICKSTART.pdf"),
    ("LICENSE", "LICENSE_SPARTA.txt"),
)

# Kept in the runtime copy from the dist folder (fresh defaults per build;
# the live settings file of the working folder is never read).
APP_KEEP_FROM_DIST = (".sparta_settings.json", ".quicklook_settings.json")

# lib folders named "testing" that runtime code imports. numpy.testing is
# pulled in at import time by scipy (scipy.optimize / scipy.stats on 1.10,
# scipy._lib.array_api_compat on 1.17), so it must stay.
KEEP_TESTING = ("numpy/testing",)

# Runtime droppings that must never be zipped (relative to the package):
# crash logs, the win7 matplotlib cache, and empty leftover wheels in lib.
JUNK_DIRS = ("mplcache",)
JUNK_FILES = ("*.log",)
JUNK_PATHS = ("lib/*.whl",)

SKIP_ALWAYS = ("__pycache__", "*.pyc", "*.pyo", ".DS_Store", "Thumbs.db")


# --------------------------------------------------------------- pure ---

def validate_version(v):
    """Return v if it looks like 1.5.1 / 1.5.1-dev2, else raise ValueError."""
    if not re.match(r"^\d+\.\d+\.\d+(?:[-.][A-Za-z0-9]+)*$", v or ""):
        raise ValueError("bad version string: %r" % (v,))
    return v


def zip_name(version, suffix):
    return "SPARTA_v%s_%s.zip" % (version, suffix)


def notes_name(version):
    return "RELEASE_NOTES_v%s.txt" % version


def is_excluded_module(fname):
    return any(fnmatch.fnmatch(fname, p) for p in EXCLUDE_MODULE_PATTERNS)


def derive_modules(names):
    """Payload modules from a list of top-level file names."""
    return sorted(n for n in names
                  if n.endswith(".py") and not is_excluded_module(n))


def is_skipped_name(name):
    return any(fnmatch.fnmatch(name, p) for p in SKIP_ALWAYS)


def lib_drop_reason(rel_dir):
    """Why a folder under lib/ is dropped, or None to keep it.

    rel_dir is relative to lib, with forward slashes ("scipy/stats/tests").
    """
    parts = rel_dir.split("/")
    last = parts[-1]
    if last == "tests":
        return "tests"
    if last == "testing" and rel_dir not in KEEP_TESTING:
        return "testing"
    return None


def is_junk(rel, is_dir=False):
    """True for runtime droppings (rel is relative to the package root).

    The byte-code caches inside lib/ are part of the runtime and are kept;
    __pycache__ anywhere else (app/, the package root) is a dropping.
    """
    base = rel.split("/")[-1]
    if is_dir:
        if base == "__pycache__":
            return not rel.startswith("lib/")
        return rel in JUNK_DIRS
    return (any(fnmatch.fnmatch(base, p) for p in JUNK_FILES)
            or any(fnmatch.fnmatch(rel, p) for p in JUNK_PATHS))


def detect_version(readme_first_text):
    m = re.search(r"^Version\s+(\S+)", readme_first_text, re.M)
    return m.group(1) if m else None


def rewrite_readme_first(text, old, new, longest=None):
    """Swap the version everywhere; refresh the longest-path figure."""
    out = text.replace(old, new) if old else text
    if longest is not None:
        out = re.sub(r"(longest internal path is )\d+( characters)",
                     r"\g<1>%d\g<2>" % longest, out)
    return out


def check_py38_syntax(src, fname):
    """Return an error string, or None if src parses as Python 3.8.

    Best effort: a newer interpreter's ``feature_version`` misses some 3.9+
    grammar (parenthesized multi-item ``with``). The CI 3.8 job and the
    win7 interpreter compile are the authoritative checks.
    """
    try:
        ast.parse(src, fname, feature_version=(3, 8))
    except SyntaxError as e:
        return "%s:%s: %s" % (fname, e.lineno, e.msg)
    return None


def fmt_mb(n):
    return "%.1f MB" % (n / 1e6)


def is_inside(path, folder):
    path = os.path.normcase(os.path.realpath(path))
    folder = os.path.normcase(os.path.realpath(folder))
    return path == folder or path.startswith(folder.rstrip(os.sep) + os.sep)


# ---------------------------------------------------------------- plan ---

def dist_roots(root=ROOT):
    return [os.path.join(root, d) for d in ("dist_signed", "dist_win7")]


def assert_safe_target(path, root=ROOT, may_hold=False):
    """Refuse a path inside a dist folder, or (unless may_hold) holding one.

    Staging folders may be wiped with --force, so they must neither sit in
    nor contain a dist folder. The zip output folder only must not sit in one.
    """
    for d in dist_roots(root):
        if is_inside(path, d) or (not may_hold and is_inside(d, path)):
            raise SystemExit("refusing: %s overlaps %s" % (path, d))


def tracked_files(root=ROOT):
    try:
        out = subprocess.check_output(["git", "ls-files"], cwd=root,
                                      stderr=subprocess.DEVNULL)
        return set(out.decode("utf-8", "replace").splitlines())
    except Exception:
        return None


def walk_files(base):
    """Yield (relative path with '/', size) under base, skipping caches."""
    for dirpath, dirs, files in os.walk(base):
        dirs[:] = sorted(d for d in dirs if not is_skipped_name(d))
        for f in sorted(files):
            if is_skipped_name(f):
                continue
            p = os.path.join(dirpath, f)
            yield os.path.relpath(p, base).replace(os.sep, "/"), os.path.getsize(p)


def payload(root=ROOT):
    """[(source path, path inside app/)] for the program payload."""
    names = [n for n in os.listdir(root) if os.path.isfile(os.path.join(root, n))]
    items = [(os.path.join(root, m), m) for m in derive_modules(names)]
    for f in PAYLOAD_FILES:
        items.append((os.path.join(root, f), f.replace(os.sep, "/")))
    for d in PAYLOAD_DIRS:
        base = os.path.join(root, d)
        for rel, _ in walk_files(base):
            items.append((os.path.join(base, rel.replace("/", os.sep)),
                          d.replace(os.sep, "/") + "/" + rel))
    return items


def scan_runtime(dist):
    """Walk a runtime folder: kept files, dropped lib folders, junk."""
    keep, dropped, junk = [], {}, []
    for dirpath, dirs, files in os.walk(dist):
        rel_dir = os.path.relpath(dirpath, dist).replace(os.sep, "/")
        rel_dir = "" if rel_dir == "." else rel_dir
        if rel_dir == "app":                  # rebuilt from the sources
            dirs[:] = []
            for f in APP_KEEP_FROM_DIST:
                if f in files:
                    keep.append("app/" + f)
            continue
        kept_dirs = []
        for d in sorted(dirs):
            rel = (rel_dir + "/" + d) if rel_dir else d
            reason = (lib_drop_reason(rel[4:])
                      if rel.startswith("lib/") else None)
            if reason:
                dropped[rel] = (reason, _tree_size(os.path.join(dirpath, d)))
            elif is_junk(rel, is_dir=True):
                junk.append(rel + "/")
            else:
                kept_dirs.append(d)
        dirs[:] = kept_dirs
        for f in sorted(files):
            rel = (rel_dir + "/" + f) if rel_dir else f
            if is_junk(rel):
                junk.append(rel)
            else:
                keep.append(rel)
    return keep, dropped, junk


def _tree_size(path):
    total = 0
    for dirpath, _, files in os.walk(path):
        for f in files:
            total += os.path.getsize(os.path.join(dirpath, f))
    return total


def make_plan(version, variant, root=ROOT, staging=None, out_dir=None,
              notes=None):
    name, dist_rel, suffix = variant
    dist = os.path.join(root, dist_rel)
    staging = staging or os.path.join(root, "build", "release_v" + version)
    out_dir = out_dir or root
    pkg = os.path.join(staging, name, TOP)
    notes = notes or os.path.join(root, notes_name(version))
    assert_safe_target(staging, root)
    assert_safe_target(out_dir, root, may_hold=True)

    keep, dropped, junk = scan_runtime(dist)
    replaced = set(dst for _, dst in ROOT_SYNC)
    replaced.add("README_FIRST.txt")
    old_notes = [k for k in keep if re.match(r"^RELEASE_NOTES_v.*\.txt$", k)]
    replaced.update(old_notes)
    runtime = [k for k in keep if k not in replaced]

    app_items = payload(root)
    dist_app = set(rel for rel, _ in walk_files(os.path.join(dist, "app")))
    new_app = set(dst for _, dst in app_items) | set(APP_KEEP_FROM_DIST)

    readme_old = io.open(os.path.join(dist, "README_FIRST.txt"),
                         encoding="utf-8").read()
    names = ([TOP + "/" + r for r in runtime]
             + [TOP + "/app/" + d for _, d in app_items]
             + [TOP + "/" + d for _, d in ROOT_SYNC]
             + [TOP + "/README_FIRST.txt", TOP + "/" + notes_name(version)])
    return {
        "variant": name, "version": version, "dist": dist, "pkg": pkg,
        "staging": staging,
        "zip": os.path.join(out_dir, zip_name(version, suffix)),
        "runtime": runtime, "dropped": dropped, "junk": junk,
        "old_notes": old_notes, "app_items": app_items,
        "app_added": sorted(new_app - dist_app),
        "app_removed": sorted(dist_app - new_app),
        "readme_old": readme_old,
        "old_version": detect_version(readme_old),
        "notes": notes, "longest": max(len(n) for n in names),
        "runtime_bytes": sum(os.path.getsize(os.path.join(dist, r))
                             for r in runtime),
    }


def print_plan(plan, tracked, modules_printed):
    p = plan
    print("=" * 72)
    print("[%s] %s  ->  %s" % (p["variant"], p["dist"], p["zip"]))
    print("  staging package : %s" % p["pkg"])
    print("  version         : %s -> %s" % (p["old_version"], p["version"]))
    print("  runtime files   : %d copied from dist (%s)"
          % (len(p["runtime"]), fmt_mb(p["runtime_bytes"])))
    tot = sum(s for _, s in p["dropped"].values())
    by = {}
    for r, (why, s) in p["dropped"].items():
        by.setdefault(why, [0, 0])
        by[why][0] += 1
        by[why][1] += s
    print("  lib folders dropped: %d, %s (%s)" % (
        len(p["dropped"]), fmt_mb(tot),
        ", ".join("%s: %d = %s" % (k, v[0], fmt_mb(v[1]))
                  for k, v in sorted(by.items()))))
    for r, (why, s) in sorted(p["dropped"].items(), key=lambda kv: -kv[1][1])[:8]:
        print("      %-44s %9s  [%s]" % (r, fmt_mb(s), why))
    if len(p["dropped"]) > 8:
        print("      ... and %d more" % (len(p["dropped"]) - 8))
    print("  kept on purpose : %s" % ", ".join("lib/" + k for k in KEEP_TESTING))
    print("  junk not shipped: %s" % (", ".join(p["junk"]) or "none"))
    if not modules_printed:
        mods = [d for _, d in p["app_items"] if "/" not in d and d.endswith(".py")]
        print("  app modules (%d, derived):" % len(mods))
        for m in mods:
            flag = "" if tracked is None else (
                "tracked" if m in tracked else "NEW (untracked)")
            print("      %-28s %s" % (m, flag))
    other = len(p["app_items"]) - sum(
        1 for _, d in p["app_items"] if "/" not in d and d.endswith(".py"))
    print("  app other files : %d (icons, fonts/, demo_data/, docs/) + %s from dist"
          % (other, ", ".join(APP_KEEP_FROM_DIST)))
    print("  app vs v%s: added %s; removed %s" % (
        p["old_version"], p["app_added"] or "none", p["app_removed"] or "none"))
    print("  root files synced: %s" % ", ".join(
        "%s <- %s" % (d, s.replace(os.sep, "/")) for s, d in ROOT_SYNC))
    print("  README_FIRST.txt : '%s' -> '%s' (%d occurrences); longest path %d chars"
          % (p["old_version"], p["version"],
             p["readme_old"].count(p["old_version"] or "\0"), p["longest"]))
    have = os.path.isfile(p["notes"])
    print("  release notes   : %s [%s]; replaces %s" % (
        p["notes"], "found" if have else "MISSING", ", ".join(p["old_notes"]) or "none"))
    if os.path.exists(p["zip"]):
        print("  NOTE: %s exists; --build refuses without --force" % p["zip"])


def check_payload(plan):
    errs = []
    for src, dst in plan["app_items"]:
        if dst.endswith(".py"):
            err = check_py38_syntax(io.open(src, encoding="utf-8").read(), dst)
            if err:
                errs.append(err)
    return errs


# --------------------------------------------------------------- build ---

def build(plan, force=False):
    pkg, dist = plan["pkg"], plan["dist"]
    assert_safe_target(pkg)
    if not os.path.isfile(plan["notes"]):
        raise SystemExit("missing release notes: %s" % plan["notes"])
    notes_text = io.open(plan["notes"], encoding="utf-8").read()
    if chr(0x2014) in notes_text:
        raise SystemExit("release notes contain an em dash; fix them first")
    if os.path.exists(plan["zip"]) and not force:
        raise SystemExit("%s exists (use --force)" % plan["zip"])
    if os.path.exists(pkg):
        if not force:
            raise SystemExit("%s exists (use --force)" % pkg)
        shutil.rmtree(pkg)
    os.makedirs(pkg)

    def put(src, rel):
        dst = os.path.join(pkg, rel.replace("/", os.sep))
        d = os.path.dirname(dst)
        if not os.path.isdir(d):
            os.makedirs(d)
        shutil.copy2(src, dst)

    for rel in plan["runtime"]:
        put(os.path.join(dist, rel.replace("/", os.sep)), rel)
    for src, dst in plan["app_items"]:
        put(src, "app/" + dst)
    for src, dst in ROOT_SYNC:
        put(os.path.join(ROOT, src), dst)
    readme = rewrite_readme_first(plan["readme_old"], plan["old_version"],
                                  plan["version"], plan["longest"])
    with io.open(os.path.join(pkg, "README_FIRST.txt"), "w", encoding="utf-8",
                 newline="") as f:
        f.write(readme)
    shutil.copy2(plan["notes"], os.path.join(pkg, notes_name(plan["version"])))

    write_zip(pkg, plan["zip"])
    print("%s  %s" % (sha256(plan["zip"]), os.path.basename(plan["zip"])))


def write_zip(pkg, out):
    """Zip pkg as TOP/..., explicit folder entries stored, files deflated."""
    tmp = out + ".part"
    base = os.path.dirname(pkg)
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zf:
        for dirpath, dirs, files in os.walk(pkg):
            dirs.sort()
            rel = os.path.relpath(dirpath, base).replace(os.sep, "/") + "/"
            zi = zipfile.ZipInfo(rel, time.localtime(os.path.getmtime(dirpath))[:6])
            zi.external_attr = (0o40755 << 16) | 0x10
            zf.writestr(zi, b"")
            for f in sorted(files):
                p = os.path.join(dirpath, f)
                zf.write(p, os.path.relpath(p, base).replace(os.sep, "/"))
    os.replace(tmp, out)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ---------------------------------------------------------------- main ---

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("version", help="release version, e.g. 1.5.1")
    ap.add_argument("--build", action="store_true",
                    help="really stage, zip and hash (default: dry run)")
    ap.add_argument("--variant", choices=("signed", "win7", "both"),
                    default="both")
    ap.add_argument("--staging", help="staging folder "
                    "(default: build/release_v<version>)")
    ap.add_argument("--out", help="folder for the zips (default: project folder)")
    ap.add_argument("--notes", help="release notes file "
                    "(default: RELEASE_NOTES_v<version>.txt)")
    ap.add_argument("--force", action="store_true",
                    help="overwrite an existing staging package or zip")
    a = ap.parse_args(argv)
    try:
        version = validate_version(a.version)
    except ValueError as e:
        raise SystemExit(str(e))
    tracked = tracked_files()
    chosen = [v for v in VARIANTS if a.variant in ("both", v[0])]
    plans = [make_plan(version, v, staging=a.staging, out_dir=a.out,
                       notes=a.notes) for v in chosen]
    print("SPARTA release v%s  (%s)" % (version, "BUILD" if a.build else "dry run"))
    for i, p in enumerate(plans):
        print_plan(p, tracked, modules_printed=i > 0)
    errs = check_payload(plans[0])
    print("=" * 72)
    print("payload Python 3.8 syntax check (best effort): %s"
          % ("; ".join(errs) or "ok"))
    if not a.build:
        print("dry run only: nothing written. Add --build to make the zips.")
        return 0
    if errs:
        raise SystemExit("payload has Python 3.8 syntax errors")
    for p in plans:
        build(p, force=a.force)
    return 0


if __name__ == "__main__":
    sys.exit(main())
