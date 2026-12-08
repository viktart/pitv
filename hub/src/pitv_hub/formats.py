"""yt-dlp format selection string (architecture.md §5.2, FR-PLAY-04)."""

from __future__ import annotations

from collections.abc import Sequence

_VIDEO_CLAUSE = {
    "avc1": "bv*[height<={h}][vcodec^=avc1]+ba[acodec^=mp4a]",
    "vp9": "bv*[height<={h}][vcodec~='^vp0?9']+ba",
    "av01": "bv*[height<={h}][vcodec^=av01]+ba",
}


def build_ytdl_format(max_height: int, codec_preference: Sequence[str], tv_height: int | None = None) -> str:
    """Best stream not taller than the TV output and ``max_height``, codecs in preference order.

    Default preference ``[avc1, vp9, av01]`` yields
    ``bv*[height<=H][vcodec^=avc1]+ba[acodec^=mp4a]/bv*[height<=H][vcodec~='^vp0?9']+ba/``
    ``bv*[height<=H][vcodec^=av01]+ba/bv*[height<=H]+ba/b[height<=H]/b``.
    """
    h = min(max_height, tv_height) if tv_height else max_height
    clauses = [_VIDEO_CLAUSE[c].format(h=h) for c in codec_preference if c in _VIDEO_CLAUSE]
    clauses += [f"bv*[height<={h}]+ba", f"b[height<={h}]", "b"]
    return "/".join(clauses)
