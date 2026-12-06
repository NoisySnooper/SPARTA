"""Draw-path helpers for SPARTA: the parts of a fast redraw that need no Tk.

Everything in this module is a way to put a frame on screen sooner
WITHOUT changing the figure that finally settles there:

* ``decimate_minmax`` / ``decimate_indices`` thin a curve to what a row of
  pixel columns can show (the min and the max of every column, so peaks
  and the noise envelope survive).  Only frames drawn DURING an
  interaction use it; the settled figure and every saved file are drawn
  from the full data.

* ``plan_redraw`` is the one place that decides between the fast path and
  the full rebuild.  It is handed two snapshots of the controls and a table
  of rules, and anything it is not sure about is a full rebuild.

* ``draft_lines`` swaps the heavy curves of a figure for their thinned
  copies for the length of one draw and always puts the full data back.

* ``BlitLayer`` keeps the picture of everything that does not move during a
  drag, so each step repaints only what does.

* ``best_legend_offset`` answers matplotlib's loc="best" question with the
  same arithmetic matplotlib uses, on the same inputs, in a fraction of the
  time.  It returns the same position to the last bit or declines.

* ``best_legend_offset_3d`` answers the same question for a 3D axes, by
  the vertex count alone, over the projected points of the data artists.

The module imports numpy only; matplotlib is imported inside the functions
that touch a figure, so the pure parts can be tested on their own.
"""
import contextlib

import numpy as np

__all__ = [
    "decimate_indices", "decimate_minmax", "line_decimated", "draft_lines",
    "pin_legends", "heavy_lines", "Plan", "plan_redraw", "BlitLayer",
    "best_legend_offset", "best_legend_offset_3d", "FULL", "FAST",
]

FULL = "full"
FAST = "fast"

#: a curve shorter than this is never thinned: the draw is already cheap
MIN_POINTS = 600


# ------------------------------------------------------------ decimation ---
def decimate_indices(col, y, gap=None, per_column=2, whole=None):
    """Indices to keep so each run of equal ``col`` shows its min and max.

    col        integer pixel column of every point (any integers; what
               matters is where the value CHANGES along the curve)
    y          the ordinate, same length
    gap        optional boolean mask of points that break the line (a NaN
               in x or y).  One point of every gap is kept, so the thinned
               curve breaks where the full one does.
    per_column 2 keeps the first minimum and the first maximum of every
               run; 4 also keeps its first and last point, which holds
               the entry and exit of each column exactly.
    whole      optional boolean mask of points whose run must keep its
               first and last point whatever per_column says.  Used for
               the stretch of a curve that lies outside the view: its
               last point is where the visible part starts from.

    The points come back in their original order.  A run is a stretch of
    CONSECUTIVE points in one column, so a curve that doubles back over
    the same column keeps a min and a max for every visit.
    """
    y = np.asarray(y, dtype=float)
    n = y.size
    if n == 0:
        return np.zeros(0, dtype=np.intp)
    col = np.asarray(col)
    if col.shape != y.shape:
        raise ValueError("col and y must have the same length")
    if gap is not None:
        gap = np.asarray(gap, dtype=bool)
        if gap.shape != y.shape:
            raise ValueError("gap and y must have the same length")
        if not gap.any():
            gap = None
    if gap is not None:
        # a gap is its own run: a column value no real column can have
        col = np.where(gap, np.iinfo(np.int64).min, col.astype(np.int64))
    starts = np.flatnonzero(col[1:] != col[:-1]) + 1
    starts = np.concatenate((np.zeros(1, dtype=np.intp), starts))
    ends = np.concatenate((starts[1:], np.array([n], dtype=np.intp)))
    lens = ends - starts
    ymin = np.minimum.reduceat(y, starts)
    ymax = np.maximum.reduceat(y, starts)
    run = np.repeat(np.arange(starts.size), lens)

    def first_hit(mask):
        hit = np.flatnonzero(mask)
        if hit.size == 0:
            return hit
        r = run[hit]
        lead = np.empty(hit.size, dtype=bool)
        lead[0] = True
        lead[1:] = r[1:] != r[:-1]
        return hit[lead]

    with np.errstate(invalid="ignore"):
        lo = first_hit(y == np.repeat(ymin, lens))
        hi = first_hit(y == np.repeat(ymax, lens))
    keep = np.zeros(n, dtype=bool)
    keep[lo] = True
    keep[hi] = True
    if gap is not None:
        keep[starts[gap[starts]]] = True
    if per_column >= 4:
        keep[starts] = True
        keep[ends - 1] = True
    elif whole is not None:
        w = np.asarray(whole, dtype=bool)[starts]
        keep[starts[w]] = True
        keep[(ends - 1)[w]] = True
    return np.flatnonzero(keep)


def decimate_minmax(x, y, x0, x1, npx, per_column=2):
    """Thin (x, y) to what ``npx`` pixel columns between x0 and x1 can show.

    x0 and x1 are the two ends of the visible range in data units (x1 may
    be the smaller one: a flipped axis); npx is how many pixel columns
    that range covers.  Points outside the range collapse into one column
    on each side, so the curve still enters and leaves the view where it
    did.  Returns the inputs unchanged (as float arrays) when thinning
    would not remove anything worth the work.
    """
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    if x.shape != y.shape or x.ndim != 1:
        raise ValueError("x and y must be 1-D and the same length")
    try:
        npx = int(npx)
    except (TypeError, ValueError):
        return x, y
    span = float(x1) - float(x0)
    if npx < 1 or not np.isfinite(span) or span == 0.0:
        return x, y
    if x.size <= per_column * (npx + 2):
        return x, y
    gap = ~(np.isfinite(x) & np.isfinite(y))
    with np.errstate(invalid="ignore", over="ignore"):
        pos = (x - float(x0)) / span * npx
    pos = np.where(gap, 0.0, pos)
    col = np.floor(np.clip(pos, -1.0, float(npx))).astype(np.int64)
    idx = decimate_indices(col, y, gap=gap, per_column=per_column,
                           whole=(col < 0) | (col >= npx))
    if idx.size >= x.size:
        return x, y
    return x[idx], y[idx]


def _plain_marker(line):
    m = line.get_marker()
    return m is None or str(m) in ("None", "none", "", " ")


def line_decimated(line, px=1.0, per_column=2, min_points=MIN_POINTS):
    """(x, y) of a Line2D thinned for its CURRENT transform, or None.

    None means: draw the line as it is.  That is the answer for a short
    line, a line with markers (markevery counts points), a stepped line, a
    3D line, a line outside an axes, and whenever the thinning would not
    drop at least a fifth of the points.  The pixel columns are taken from
    the line's own display transform, so log axes, flipped axes and
    stacked offsets all come out right.  ``px`` is the column width in
    pixels: 1 for full quality, more for a coarser, faster frame.
    """
    try:
        if not line.get_visible() or not _plain_marker(line):
            return None
        if line.get_drawstyle() != "default":
            return None
        ax = line.axes
        if ax is None or getattr(ax, "name", "") == "3d":
            return None
        xy = line.get_xydata()
        n = len(xy)
        if n < min_points:
            return None
        px = max(1.0, float(px))
        box = ax.bbox
        lo, hi = float(box.x0), float(box.x1)
        ncol = int(np.ceil((hi - lo) / px))
        if ncol < 1 or n <= per_column * (ncol + 2) * 1.25:
            return None
        with np.errstate(invalid="ignore", over="ignore"):
            disp = line.get_transform().transform(xy)
        gap = ~(np.isfinite(disp).all(axis=1) & np.isfinite(xy).all(axis=1))
        with np.errstate(invalid="ignore", over="ignore"):
            pos = (disp[:, 0] - lo) / px
        pos = np.where(gap, 0.0, pos)
        col = np.floor(np.clip(pos, -1.0, float(ncol))).astype(np.int64)
        idx = decimate_indices(col, xy[:, 1], gap=gap, per_column=per_column,
                               whole=(col < 0) | (col >= ncol))
        if idx.size > 0.8 * n:
            return None
        return xy[idx, 0], xy[idx, 1]
    except Exception:
        return None


@contextlib.contextmanager
def draft_lines(lines, px=1.0, per_column=2, cache=None):
    """Swap the heavy lines for thinned copies while the block draws.

    The full data ALWAYS goes back, whatever happens inside the block, so
    nothing outside it (a save, a copy, a pick, the settled paint) can
    meet thinned data.  ``cache`` (a dict) lets consecutive frames of one
    drag reuse the thinned arrays while the view has not moved.
    Yields the number of lines that were thinned.
    """
    saved = []
    try:
        for ln in lines:
            try:
                dec = None
                key = None
                if cache is not None:
                    key = _line_key(ln, px, per_column)
                    hit = cache.get(id(ln))
                    if hit is not None and key is not None and hit[0] == key:
                        dec = hit[1]
                if dec is None:
                    dec = line_decimated(ln, px, per_column)
                    if cache is not None and key is not None:
                        cache[id(ln)] = (key, dec if dec is not None
                                         else False)
                if dec is None or dec is False:
                    continue
                xo = ln.get_xdata(orig=True)
                yo = ln.get_ydata(orig=True)
                ln.set_data(dec[0], dec[1])
                saved.append((ln, xo, yo))
            except Exception:
                continue
        yield len(saved)
    finally:
        for ln, xo, yo in saved:
            try:
                ln.set_data(xo, yo)
            except Exception:
                pass


def pin_legends(fig, renderer):
    """Make every legend of the figure settle where it sits, NOW.

    A legend decides its place when it is first asked for its extent, and
    under loc="best" that decision counts the points of every curve.  A
    frame drawn from thinned curves must not be the one that asks: the
    legend would be placed by the thinned points.  Call this before such
    a frame, with the full data still in the lines.

    The axes is first brought to the state a draw starts from (pending
    autoscale applied, aspect applied), because that is the state the
    draw would have asked the question in.
    """
    try:
        axes = list(fig.axes)
    except Exception:
        return
    for ax in axes:
        try:
            leg = ax.get_legend()
            if leg is None:
                continue
            ax.get_xlim()
            ax.get_ylim()
            locator = ax.get_axes_locator()
            ax.apply_aspect(locator(ax, renderer) if locator else None)
            leg.get_window_extent(renderer)
        except Exception:
            pass
    for leg in getattr(fig, "legends", ()):
        try:
            leg.get_window_extent(renderer)
        except Exception:
            pass


def _line_key(line, px, per_column):
    """What the thinned copy of a line depends on: its points and where
    three of them land on screen."""
    try:
        xy = line.get_xydata()
        n = len(xy)
        if n == 0:
            return None
        probe = xy[[0, n // 2, n - 1]]
        with np.errstate(invalid="ignore", over="ignore"):
            disp = line.get_transform().transform(probe)
        box = line.axes.bbox if line.axes is not None else None
        return (n, float(px), int(per_column), probe.tobytes(),
                np.round(disp, 3).tobytes(),
                None if box is None else (round(float(box.x0), 3),
                                          round(float(box.x1), 3)))
    except Exception:
        return None


def heavy_lines(fig, min_points=MIN_POINTS):
    """Every 2D line of the figure long enough to be worth thinning."""
    out = []
    try:
        for ax in fig.axes:
            if getattr(ax, "name", "") == "3d":
                continue
            for ln in ax.lines:
                try:
                    if (ln.get_visible() and _plain_marker(ln)
                            and len(ln.get_xdata(orig=False)) >= min_points):
                        out.append(ln)
                except Exception:
                    continue
    except Exception:
        return []
    return out


# ---------------------------------------------------------------- planner ---
class Plan(object):
    """What one redraw request turned out to need.

    kind    FULL or FAST
    keys    the controls that changed (FAST only), sorted
    reason  why it is a full rebuild (FULL only); for logs and tests
    """
    __slots__ = ("kind", "keys", "reason")

    def __init__(self, kind, keys=(), reason=""):
        self.kind = kind
        self.keys = tuple(keys)
        self.reason = reason

    @property
    def fast(self):
        return self.kind == FAST

    def __repr__(self):
        if self.kind == FAST:
            return "Plan(fast, %s)" % ", ".join(self.keys)
        return "Plan(full: %s)" % self.reason


def changed_keys(prev, cur):
    """Sorted keys whose value differs between two snapshots."""
    out = [k for k in cur if k not in prev or prev[k] != cur[k]]
    out.extend(k for k in prev if k not in cur)
    return sorted(set(out))


def plan_redraw(prev, cur, rules, ctx=None):
    """Fast path or full rebuild, from what changed.

    prev, cur  snapshots of every control that draws the figure (dicts);
               prev is the one taken at the last full rebuild
    rules      {control name: rule}.  A rule is called as
               rule(old, new, cur, ctx) and returns None when the change
               can be applied to the standing artists, or a short reason
               when it cannot.  A control with no rule is structural.
    ctx        facts about the standing figure the rules may read

    Any doubt is a full rebuild: no previous snapshot, an unreadable
    snapshot, no change the snapshot can see (so the request came from
    something it does not track), a control without a rule, a rule that
    declines, a rule that raises.
    """
    if prev is None or cur is None:
        return Plan(FULL, reason="no snapshot")
    ctx = ctx or {}
    if not ctx.get("ok", False):
        return Plan(FULL, reason=str(ctx.get("why", "no standing figure")))
    try:
        keys = changed_keys(prev, cur)
    except Exception as exc:
        return Plan(FULL, reason="snapshot not comparable: %r" % (exc,))
    if not keys:
        return Plan(FULL, reason="nothing tracked changed")
    for k in keys:
        rule = rules.get(k)
        if rule is None:
            return Plan(FULL, reason="%s is structural" % k)
        try:
            why = rule(prev.get(k), cur.get(k), cur, ctx)
        except Exception as exc:
            return Plan(FULL, reason="%s: rule failed: %r" % (k, exc))
        if why:
            return Plan(FULL, reason="%s: %s" % (k, why))
    return Plan(FAST, keys=keys)


# ------------------------------------------------------------------ blit ---
def draw_order(ax):
    """The artists of a 2D axes in the order Axes.draw paints them."""
    arts = list(ax.get_children())
    try:
        arts.remove(ax.patch)
    except ValueError:
        pass
    if not (ax.axison and ax.get_frame_on()):
        spines = set(ax.spines.values())
        arts = [a for a in arts if a not in spines]
    if not ax.axison:
        axes_ = set(getattr(ax, "_axis_map", {}).values()) or {ax.xaxis,
                                                               ax.yaxis}
        arts = [a for a in arts if a not in axes_]
    return sorted(arts, key=lambda a: a.get_zorder())


class BlitLayer(object):
    """The still part of a figure, kept as pixels, for one drag.

    ``moving`` are the artists of ``ax`` the drag changes.  The layer
    holds two pictures: everything painted BEFORE the first moving artist
    (the background), and everything painted AFTER it that is not moving
    (the foreground: spines, legend, labels), kept with its transparency
    so it can be laid back over the moving artists.  A frame is then:
    background, the moving artists, foreground, one blit.

    Frames are stand-ins.  They are close to the real figure but the
    layering of an artist that sits BETWEEN two moving ones is not kept,
    and the moving lines are thinned.  The caller always finishes a drag
    with a real draw.
    """

    def __init__(self, canvas, fig, ax, moving):
        self.canvas = canvas
        self.fig = fig
        self.ax = ax
        self.moving = list(moving)
        self.size = None
        self.background = None
        self.foreground = None      # (rgba array, x, y) or None
        self.cache = {}             # thinned-line cache for draft_lines
        self.ok = False

    # -- capture ----------------------------------------------------------
    def capture(self):
        """Render the two still pictures.  Returns True when ready."""
        from matplotlib.backends.backend_agg import (FigureCanvasAgg,
                                                     RendererAgg)
        fig, ax, canvas = self.fig, self.ax, self.canvas
        self.ok = False
        order = draw_order(ax)
        moving = set(self.moving)
        idx = [i for i, a in enumerate(order) if a in moving]
        if not idx or len(idx) != len(moving):
            return False
        self.moving = [order[i] for i in idx]       # paint order
        above = [a for a in order[idx[0]:] if a not in moving]
        fig_order = sorted((a for a in fig.get_children()
                            if a is not fig.patch),
                           key=lambda a: a.get_zorder())
        if ax not in fig_order:
            return False
        later = fig_order[fig_order.index(ax) + 1:]
        hidden = self.moving + above + later
        flags = [(a, a.get_animated()) for a in hidden]
        try:
            for a in hidden:
                a.set_animated(True)
            # the Agg draw only: the Tk canvas's own draw() would also put
            # this half-figure on screen
            FigureCanvasAgg.draw(canvas)
            renderer = canvas.get_renderer()
            self.background = canvas.copy_from_bbox(fig.bbox)
            self.size = (int(renderer.width), int(renderer.height))
        finally:
            for a, was in flags:
                a.set_animated(was)
        self.foreground = None
        if above or later:
            w, h = self.size
            top = RendererAgg(w, h, fig.dpi)
            for a in above + later:
                if a.get_visible():
                    a.draw(top)
            rgba = np.array(top.buffer_rgba())
            alpha = rgba[:, :, 3]
            rows = np.flatnonzero(alpha.any(axis=1))
            cols = np.flatnonzero(alpha.any(axis=0))
            if rows.size and cols.size:
                r0, r1 = int(rows[0]), int(rows[-1]) + 1
                c0, c1 = int(cols[0]), int(cols[-1]) + 1
                # draw_image wants the bottom row first and y from the
                # bottom of the canvas
                crop = np.ascontiguousarray(rgba[r0:r1, c0:c1][::-1])
                self.foreground = (crop, c0, h - r1)
        self.ok = True
        return True

    def capture_screen(self):
        """Take what the canvas already shows as the background.

        For a drag that only ADDS something on top (the zoom box): no
        render at all, and the frame under the box is exactly the frame
        the user was looking at."""
        renderer = self.canvas.get_renderer()
        self.background = self.canvas.copy_from_bbox(self.fig.bbox)
        self.size = (int(renderer.width), int(renderer.height))
        self.foreground = None
        self.ok = True
        return True

    def valid(self):
        if not self.ok or self.background is None:
            return False
        try:
            renderer = self.canvas.get_renderer()
            return self.size == (int(renderer.width), int(renderer.height))
        except Exception:
            return False

    # -- one frame --------------------------------------------------------
    def frame(self, px=1.0, per_column=2, blit=True):
        """Background, moving artists, foreground, blit."""
        canvas = self.canvas
        renderer = canvas.get_renderer()
        canvas.restore_region(self.background)
        lines = [a for a in self.moving if hasattr(a, "get_xydata")]
        with draft_lines(lines, px, per_column, self.cache):
            for a in self.moving:
                if a.get_visible():
                    a.draw(renderer)
        fg = self.foreground
        if fg is not None:
            gc = renderer.new_gc()
            try:
                renderer.draw_image(gc, fg[1], fg[2], fg[0])
            finally:
                gc.restore()
        if blit:
            canvas.blit()


# ---------------------------------------------------------------- legend ---
def _auto_legend_data(legend, renderer):
    try:
        return legend._auto_legend_data(renderer)
    except TypeError:                   # matplotlib < 3.8 takes no renderer
        return legend._auto_legend_data()


def best_legend_offset(legend, width, height, xdescent, ydescent, renderer):
    """matplotlib's answer for a loc="best" legend, computed faster.

    Returns the (x, y) Legend._findoffset would return, or None to say
    "ask matplotlib" (any other loc, anything unexpected).

    The badness of a candidate box is, as in matplotlib, the number of
    line vertices inside it, plus the offsets inside it, plus the boxes
    it overlaps, plus the number of lines that cross it; the first
    candidate with no badness wins, otherwise the lowest badness and then
    the lowest location code.  What differs is only how the same numbers
    are reached:

    * the vertex count is taken over all lines at once (one comparison
      per candidate instead of one per candidate per line);
    * a line's crossing test is run on the stretch of the line that can
      reach the box (its vertices are sorted along x for a spectrum, so
      that stretch is one slice), through matplotlib's own
      path_intersects_rectangle.

    Both are the same arithmetic on the same numbers, so the result is
    the same position, not a close one.
    """
    try:
        if legend._loc != 0:
            return None
        from matplotlib.path import Path
        from matplotlib.transforms import Bbox
        bboxes, lines, offsets = _auto_legend_data(legend, renderer)
        box = Bbox.from_bounds(0, 0, width, height)
        anchor = legend.get_bbox_to_anchor()
        verts = [np.asarray(ln.vertices, dtype=float) for ln in lines]
        for ln in lines:
            if ln.codes is not None:
                # a curved or compound path: matplotlib flattens it inside
                # the crossing test, which the slice below does not model
                return None
        if verts:
            allv = np.concatenate(verts) if len(verts) > 1 else verts[0]
            ax_, ay_ = allv[:, 0], allv[:, 1]
        else:
            ax_ = ay_ = np.zeros(0)
        # per line: the finite vertices (what the crossing test walks) and,
        # when they are sorted along x, that fact
        prepared = []
        for v in verts:
            fin = v[np.isfinite(v).all(axis=1)] if v.size else v
            mono = 0
            if len(fin) > 64:
                d = np.diff(fin[:, 0])
                if (d >= 0).all():
                    mono = 1
                elif (d <= 0).all():
                    mono = -1
            prepared.append((fin, mono))
        candidates = []
        for idx in range(1, len(legend.codes)):
            l, b = legend._get_anchored_bbox(idx, box, anchor, renderer)
            lbox = Bbox.from_bounds(l, b, width, height)
            (x0, y0), (x1, y1) = lbox.min, lbox.max
            with np.errstate(invalid="ignore"):
                inside = int(((x0 < ax_) & (ax_ < x1)
                              & (y0 < ay_) & (ay_ < y1)).sum())
            badness = (inside + lbox.count_contains(offsets)
                       + lbox.count_overlaps(bboxes))
            for (fin, mono), ln in zip(prepared, lines):
                badness += _crosses(ln, fin, mono, lbox, x0, x1, Path)
            if badness == 0:
                return l + xdescent, b + ydescent
            candidates.append((badness, idx, (l, b)))
        _, _, (l, b) = min(candidates)
        return l + xdescent, b + ydescent
    except Exception:
        return None


def _vertices_3d(ax):
    """Display-space (N, 2) points of the visible data artists of a 3D axes.

    The data artists are the axes' own lines, collections and patches: the
    panes, axis lines, grid and tick labels belong to the axis objects and
    texts are not walked, so none of them counts.  A line, a patch and a
    collection without per-point offsets give their path vertices as last
    projected; a scatter (a PathCollection) gives its offsets.  Before the
    first draw a 3D artist has no projected path yet and gives nothing.
    """
    from matplotlib.collections import Collection, PathCollection
    chunks = []
    for art in (list(ax.collections) + list(ax.lines)
                + list(ax.patches)):
        try:
            if not art.get_visible():
                continue
            if isinstance(art, PathCollection):
                pts = np.asarray(art.get_offsets(), dtype=float)
                if pts.ndim != 2 or pts.shape[0] == 0:
                    continue
                tr = art.get_offset_transform()
            elif isinstance(art, Collection):
                paths = art.get_paths()
                if not paths:
                    continue
                vs = [pp.vertices for pp in paths]
                pts = np.concatenate(vs) if len(vs) > 1 else vs[0]
                pts = np.asarray(pts, dtype=float)
                tr = art.get_transform()
            else:
                pts = np.asarray(art.get_path().vertices, dtype=float)
                tr = art.get_transform()
            if pts.ndim != 2 or pts.shape[0] == 0 or pts.shape[1] != 2:
                continue
            chunks.append(np.asarray(tr.transform(pts), dtype=float))
        except Exception:
            continue
    if not chunks:
        return np.zeros((0, 2))
    return np.concatenate(chunks) if len(chunks) > 1 else chunks[0]


def best_legend_offset_3d(legend, width, height, xdescent, ydescent,
                          renderer):
    """A loc="best" spot for a legend on a 3D axes.

    Returns the (x, y) Legend._findoffset would return for the chosen
    candidate, or None to say "ask matplotlib" (a 2D axes, any other loc,
    anything unexpected).

    The candidates are matplotlib's own nine boxes (location codes 1 to
    10, placed by Legend._get_anchored_bbox) and the choice rule is
    matplotlib's: the first candidate with no badness in code order,
    otherwise the lowest badness, ties to the lowest code.  The badness
    of a box is the number of projected data vertices strictly inside
    it.  The nine boxes stand in three columns and three rows, so the x
    test is made once per column and the y test once per row, and each
    box is one AND of the two and a sum.  matplotlib's own
    search also walks every surface polygon as a path, which on a 3D
    shape of a few thousand cells costs about a second per placement and
    scores collections differently from one matplotlib version to the
    next; the count here is the same on every version.

    Cost, measured on a 19-trace 3D shape (91,000 vertices): about 1.4 ms
    to gather the points and 1 ms to score them, so a placement can
    follow the camera on every orbit frame.
    """
    try:
        if legend._loc != 0:
            return None
        ax = legend.parent
        if getattr(ax, "name", "") != "3d":
            return None
        from matplotlib.transforms import Bbox
        pts = _vertices_3d(ax)
        px, py = pts[:, 0], pts[:, 1]
        box = Bbox.from_bounds(0, 0, width, height)
        anchor = legend.get_bbox_to_anchor()
        best = None
        xin, yin = {}, {}
        for idx in range(1, len(legend.codes)):
            l, b = legend._get_anchored_bbox(idx, box, anchor, renderer)
            x0, y0, x1, y1 = l, b, l + width, b + height
            with np.errstate(invalid="ignore"):
                mx = xin.get((x0, x1))
                if mx is None:
                    mx = xin[(x0, x1)] = (x0 < px) & (px < x1)
                my = yin.get((y0, y1))
                if my is None:
                    my = yin[(y0, y1)] = (y0 < py) & (py < y1)
                bad = int(np.count_nonzero(mx & my))
            if bad == 0:
                return l + xdescent, b + ydescent
            if best is None or bad < best[0]:
                best = (bad, l, b)
        if best is None:
            return None
        return best[1] + xdescent, best[2] + ydescent
    except Exception:
        return None


def _crosses(line, fin, mono, lbox, x0, x1, Path):
    """Does the line cross the box?  matplotlib's own test, on the slice
    of the line that can reach the box when the line runs along x."""
    if not mono or len(fin) < 2:
        return int(line.intersects_bbox(lbox, filled=False))
    xs = fin[:, 0]
    # one pixel of slack on each side: the test is strict, so a segment
    # that cannot come within a pixel of the box cannot cross it
    lo, hi = min(x0, x1) - 1.0, max(x0, x1) + 1.0
    if mono > 0:
        i0 = int(np.searchsorted(xs, lo, side="left"))
        i1 = int(np.searchsorted(xs, hi, side="right"))
    else:
        rev = xs[::-1]
        n = len(xs)
        i0 = n - int(np.searchsorted(rev, hi, side="right"))
        i1 = n - int(np.searchsorted(rev, lo, side="left"))
    # the vertex before and after the stretch close its two end segments
    i0 = max(0, i0 - 1)
    i1 = min(len(xs), i1 + 1)
    if i1 - i0 < 2:
        # nothing of the line is near the box.  The whole-path test also
        # answers yes when the FIRST vertex lies inside the box, which a
        # vertex this far away cannot.
        return 0
    if i0 == 0 and i1 == len(xs):
        return int(Path(fin).intersects_bbox(lbox, filled=False))
    return int(Path(fin[i0:i1]).intersects_bbox(lbox, filled=False))
