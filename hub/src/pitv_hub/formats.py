"""yt-dlp format selection string (architecture.md §5.2, FR-PLAY-04, ADR-020)."""

from __future__ import annotations

from collections.abc import Sequence

_VCODEC = {
    "avc1": "[vcodec^=avc1]",
    "vp9": "[vcodec~='^vp0?9']",
    "av01": "[vcodec^=av01]",
}
_AUDIO = {"avc1": "ba[acodec^=mp4a]"}  # H.264 goes with AAC; the others take the best audio
_HLS = "[protocol^=m3u8]"


def build_ytdl_format(max_height: int, codec_preference: Sequence[str], tv_height: int | None = None, *, prefer_hls: bool = True) -> str:
    """Best stream not taller than the TV output and ``max_height``, codecs in preference order.

    With ``prefer_hls`` each codec is tried as HLS first, then as a direct (https) stream. mpv 0.40 with FFmpeg 7.1 reads a direct
    YouTube stream with one open-ended request, which googlevideo throttles to about twice the video's bitrate and sometimes
    refuses (403); HLS comes in small segments at full speed (ADR-020). Default preference ``[avc1, vp9, av01]`` yields
    ``bv*[height<=H][vcodec^=avc1][protocol^=m3u8]+ba[protocol^=m3u8]/bv*[height<=H][vcodec^=avc1]+ba[acodec^=mp4a]/``
    ``bv*[height<=H][vcodec~='^vp0?9'][protocol^=m3u8]+ba[protocol^=m3u8]/bv*[height<=H][vcodec~='^vp0?9']+ba/…/``
    ``bv*[height<=H]+ba/b[height<=H]/b``. Without it, the same string with the HLS clauses left out.
    """
    h = min(max_height, tv_height) if tv_height else max_height
    clauses: list[str] = []
    for codec in codec_preference:
        if codec not in _VCODEC:
            continue
        video = f"bv*[height<={h}]{_VCODEC[codec]}"
        if prefer_hls:
            clauses.append(f"{video}{_HLS}+ba{_HLS}")
        clauses.append(f"{video}+{_AUDIO.get(codec, 'ba')}")
    clauses += [f"bv*[height<={h}]+ba", f"b[height<={h}]", "b"]
    return "/".join(clauses)
