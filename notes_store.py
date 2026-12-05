"""Folder notes: the plain text file SPARTA keeps beside a run's CSVs.

One file per OUTPUT folder, ``SPARTA_notes.txt``, never in the raw data
folder. It is the user's file: a short template on first use (Sample, DAC,
Culet, ...), then a free "Notes:" section, then a run record that the
program rewrites on every run between two marker lines. Everything outside
those two lines belongs to the user and comes back byte for byte, whatever
the program does to the record.

Pure module: no Tk, no import of ``app``. Every function that takes text
returns new text; only ``read`` and ``write`` touch the disk.

Text round trip
    ``read`` decodes UTF-8 with ``surrogateescape`` and no newline
    translation, and ``write`` encodes the same way, so a file written by
    another editor (CRLF or LF line endings, a BOM, even a stray byte that
    is not UTF-8) is written back exactly as it was read.

Typical use (the program's side)::

    text = notes_store.read(out_dir)
    if text is None:
        text = notes_store.template()
    block = notes_store.provenance_block(APP_VERSION, in_dir, now, n, k)
    text = notes_store.set_provenance(text, block)
    notes_store.write(out_dir, text)       # raises OSError on failure
"""
import datetime
import os
import tempfile

#: The notes file's name inside an output folder.
FILENAME = "SPARTA_notes.txt"

#: The two marker lines around the run record. A line counts as a marker
#: when it equals one of these after stripping surrounding whitespace.
BEGIN_MARK = ("----- SPARTA run record: rewritten on every run, "
              "write your notes above this line -----")
END_MARK = "----- end of SPARTA run record -----"

#: The template's fields, in order. "Notes:" follows them.
TEMPLATE_FIELDS = ("Sample", "DAC", "Culet", "Gasket", "Pressure medium",
                   "Pressure scale", "Beamline", "Date", "Operator")
NOTES_HEADING = "Notes:"


# ------------------------------------------------------------- helpers ---
def _nl(text):
    """The line ending the text already uses: CRLF if it has any, else LF."""
    return "\r\n" if text and "\r\n" in text else "\n"


def _as_date(today):
    if today is None:
        return datetime.date.today().isoformat()
    if isinstance(today, (datetime.date, datetime.datetime)):
        return today.strftime("%Y-%m-%d")
    return str(today)


def _as_time(when):
    if when is None:
        when = datetime.datetime.now()
    if isinstance(when, datetime.datetime):
        return when.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(when, datetime.date):
        return when.isoformat()
    return str(when)


def _block_span(text):
    """(start, end) offsets of the run record, markers included, or None.

    The LAST begin marker that has an end marker after it wins. A begin
    marker with no end marker after it (the user deleted one) is ordinary
    user text and is never removed."""
    if not text:
        return None
    lines = text.splitlines(True)
    offs, pos = [], 0
    for ln in lines:
        offs.append(pos)
        pos += len(ln)
    span = None
    begin = None
    for i, ln in enumerate(lines):
        s = ln.strip()
        if s == BEGIN_MARK:
            begin = i
        elif s == END_MARK and begin is not None:
            span = (offs[begin], offs[i] + len(ln))
            begin = None
    return span


# ------------------------------------------------------------ the text ---
def template(today=None):
    """The text of a new notes file. ``today`` (a date, a datetime or a
    string; None for today) fills the Date field; every other field is
    left blank for the user."""
    lines = []
    for f in TEMPLATE_FIELDS:
        lines.append("Date: " + _as_date(today) if f == "Date" else f + ":")
    lines += ["", NOTES_HEADING, ""]
    return "\n".join(lines)


def provenance_block(version, source, when, n_traces, n_skipped):
    """The run record, both marker lines included, LF line endings, ending
    in a newline. ``when`` is a datetime, a date or a string (None: now)."""
    lines = [BEGIN_MARK,
             "SPARTA version: %s" % (version,),
             "Source folder: %s" % (source,),
             "Run time: %s" % _as_time(when),
             "Traces loaded: %s" % (n_traces,),
             "Files skipped: %s" % (n_skipped,),
             END_MARK]
    return "\n".join(lines) + "\n"


def _fit_block(block, nl):
    body = (block or "").replace("\r\n", "\n").replace("\r", "\n")
    if not body.endswith("\n"):
        body += "\n"
    return body.replace("\n", nl)


def set_provenance(text, block):
    """Put ``block`` in as the run record.

    With a record already present (begin and end marker), exactly the
    characters from the start of the begin line to the end of the end line
    are replaced. Without one, the block is added at the end, after one
    blank line. Either way every character outside the record is returned
    unchanged. The block takes the text's own line ending."""
    text = text or ""
    nl = _nl(text)
    blk = _fit_block(block, nl)
    span = _block_span(text)
    if span is not None:
        return text[:span[0]] + blk + text[span[1]:]
    if not text:
        return blk
    sep = "" if text.endswith(("\n", "\r")) else nl
    return text + sep + nl + blk


def strip_provenance(text):
    """The text with the run record (markers included) removed."""
    text = text or ""
    span = _block_span(text)
    if span is None:
        return text
    return text[:span[0]] + text[span[1]:]


def append_line(text, line):
    """Add one line at the end of the free notes, above the run record.

    The line goes after the last non-blank line before the record, so the
    blank line that separates the notes from the record stays where it is.
    With no record it goes at the end. Nothing else changes."""
    text = text or ""
    nl = _nl(text)
    line = str(line).replace("\r\n", " ").replace("\n", " ").replace("\r", " ")
    span = _block_span(text)
    cut = span[0] if span is not None else len(text)
    head, tail = text[:cut], text[cut:]
    lines = head.splitlines(True)
    gap = []
    if span is not None:
        # step back over the blank lines just above the record
        while lines and not lines[-1].strip():
            gap.insert(0, lines.pop())
    body, gap = "".join(lines), "".join(gap)
    if body and not body.endswith(("\n", "\r")):
        body += nl
    return body + line + nl + gap + tail


def dated(line, when=None):
    """``line`` prefixed with a date and time stamp, ready for append_line."""
    return "%s  %s" % (_as_time(when)[:16], line)


def is_empty(text):
    """True for a missing file (None), blank text, or a template nobody
    has filled in yet (the Date field and the run record do not count)."""
    if text is None:
        return True
    body = strip_provenance(text).replace("﻿", "")
    for ln in body.splitlines():
        s = ln.strip()
        if not s or s == NOTES_HEADING:
            continue
        key, colon, val = s.partition(":")
        if colon and key.strip() in TEMPLATE_FIELDS:
            if key.strip() == "Date" or not val.strip():
                continue
        return False
    return True


# ------------------------------------------------------------ the disk ---
def path_for(folder):
    return os.path.join(folder, FILENAME)


def read(folder):
    """The notes text of ``folder``, or None when it has no notes file.

    No newline translation and ``surrogateescape``: ``write`` gives back the
    same bytes. Other read errors (permissions, a directory in the way)
    raise OSError."""
    p = path_for(folder)
    try:
        with open(p, "r", encoding="utf-8", errors="surrogateescape",
                  newline="") as f:
            return f.read()
    except FileNotFoundError:
        return None


def write(folder, text):
    """Write the notes file atomically and return its path.

    The text goes to a temporary file in the same folder, is flushed to
    disk, then replaces the old file in one ``os.replace``. Any failure
    raises OSError and leaves the old file exactly as it was, with no
    temporary file behind. Line endings are written as given."""
    try:
        data = (text or "").encode("utf-8", "surrogateescape")
    except UnicodeError as e:
        raise OSError("notes text cannot be written as UTF-8: %s" % e)
    target = path_for(folder)
    fd, tmp = tempfile.mkstemp(prefix="." + FILENAME + ".", suffix=".tmp",
                               dir=folder)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            try:
                os.fsync(f.fileno())
            except OSError:
                pass
        os.replace(tmp, target)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    return target
