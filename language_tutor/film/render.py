"""Choose the picture backend. The scene plan stays the same either way."""

from __future__ import annotations


def render_frame(scene: dict, time: float, **kwargs):
    # Both backends are drawn and animated. The saved character pictures are
    # single poses, so they cannot turn, lean, or talk.
    from language_tutor.film.paint import render_frame as draw

    return draw(scene, time, **kwargs)
