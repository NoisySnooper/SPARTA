"""Tour card sizing measured in characters of the active face, with stub fonts."""

import guide_tour
import types


# ---------------------------------------------------------------------------
# item 1 - the tour's boxes are measured in characters of the ACTIVE face
# ---------------------------------------------------------------------------
class _StubFont(object):
    def __init__(self, adv):
        self.adv = adv

    def measure(self, s):
        return int(round(len(s) * self.adv))

    def metrics(self, _k):
        return 20


class _StubApp(object):
    def __init__(self, adv, root_w=1600):
        self._adv = adv
        self._w = root_w
        self.root = types.SimpleNamespace(winfo_width=lambda: self._w)

    def _F(self, _d=0, **kw):
        return _StubFont(self._adv)


def test_tour_box_width_follows_the_prose_face_not_the_digit():
    """A face whose letters run wider gets a wider box, so the LINE
    LENGTH in characters stays put."""
    narrow = _StubApp(7.38)          # Jost
    wide = _StubApp(10.35)           # OpenDyslexic
    wn = guide_tour._box_px(narrow, guide_tour.CARD_CHARS)
    ww = guide_tour._box_px(wide, guide_tour.CARD_CHARS)
    assert ww > wn
    # same characters per line either way (within a character)
    assert abs(wn / 7.38 - ww / 10.35) < 1.0
    assert abs(wn / 7.38 - guide_tour.CARD_CHARS) < 1.0


def test_tour_box_width_is_clamped_to_the_window():
    """A wide face may grow the card, never past a bit over half the
    window - the callout still has to leave its target in view."""
    wide = _StubApp(10.35, root_w=1400)
    assert guide_tour._box_px(wide, guide_tour.WELCOME_CHARS) <= 1400 * 0.55 + 1
    # ... and never below a readable floor, however small the window
    tiny = _StubApp(10.35, root_w=300)
    assert guide_tour._box_px(tiny, guide_tour.CARD_CHARS) == 240


def test_tour_adv_survives_a_faceless_app():
    assert guide_tour._adv(object()) > 0


def test_tour_no_digit_em_geometry_left():
    """The old constants are gone; nothing may size a tour box by '0'."""
    src = open(guide_tour.__file__, encoding="utf-8").read()
    assert "CARD_EM" not in src
    assert "WELCOME_EM" not in src
