"""ffmpeg / ffprobe helpers. All processing is local subprocess work."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".mkv", ".avi", ".webm", ".mpg", ".mpeg",
              ".mts", ".m2ts", ".ts", ".wmv", ".flv", ".3gp"}

MP4_VIDEO_CODECS = {"h264", "hevc", "av1", "mpeg4", "vp9"}
MP4_AUDIO_CODECS = {"aac", "mp3", "ac3", "eac3", "alac"}


class FFmpegMissing(RuntimeError):
    pass


class Cancelled(Exception):
    pass


def _find(name: str) -> Optional[str]:
    for cand in (shutil.which(name), f"/opt/homebrew/bin/{name}", f"/usr/local/bin/{name}"):
        if cand and os.path.exists(cand):
            return cand
    return None


def ffmpeg_bin() -> str:
    b = _find("ffmpeg")
    if not b:
        raise FFmpegMissing("ffmpeg was not found. Install it with:  brew install ffmpeg")
    return b


def ffprobe_bin() -> str:
    b = _find("ffprobe")
    if not b:
        raise FFmpegMissing("ffprobe was not found. Install it with:  brew install ffmpeg")
    return b


@dataclass
class MediaInfo:
    path: Path
    duration: float
    width: int
    height: int
    fps: float
    video_codec: str
    audio_codec: Optional[str]
    video_bitrate: Optional[int]

    @property
    def has_audio(self) -> bool:
        return self.audio_codec is not None


def probe(path: Path) -> MediaInfo:
    out = subprocess.run(
        [ffprobe_bin(), "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
        capture_output=True, text=True, check=True,
    ).stdout
    data = json.loads(out)
    fmt = data.get("format", {})
    streams = data.get("streams", [])
    v = next((s for s in streams if s.get("codec_type") == "video"), None)
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if v is None:
        raise ValueError("No video stream found in this file.")
    fps = 30.0
    try:
        num, den = v.get("avg_frame_rate", "30/1").split("/")
        if float(den) > 0:
            fps = float(num) / float(den)
    except Exception:
        pass
    duration = float(fmt.get("duration") or v.get("duration") or 0.0)
    vbr = v.get("bit_rate") or fmt.get("bit_rate")
    return MediaInfo(
        path=Path(path),
        duration=duration,
        width=int(v.get("width", 0)),
        height=int(v.get("height", 0)),
        fps=fps,
        video_codec=v.get("codec_name", "unknown"),
        audio_codec=a.get("codec_name") if a else None,
        video_bitrate=int(vbr) if vbr else None,
    )


def extract_audio(src: Path, dst_wav: Path) -> None:
    subprocess.run(
        [ffmpeg_bin(), "-y", "-hide_banner", "-loglevel", "error", "-i", str(src),
         "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(dst_wav)],
        check=True, capture_output=True, text=True,
    )


def _run_with_progress(cmd: list[str], duration: float, cwd: Optional[Path],
                       progress: Callable[[float], None],
                       is_cancelled: Callable[[], bool]) -> subprocess.CompletedProcess:
    """Run ffmpeg with -progress pipe:1 and report fraction complete."""
    proc = subprocess.Popen(cmd, cwd=str(cwd) if cwd else None, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True)
    assert proc.stdout is not None
    try:
        for line in proc.stdout:
            if is_cancelled():
                proc.kill()
                raise Cancelled()
            line = line.strip()
            if line.startswith("out_time_us=") and duration > 0:
                try:
                    us = int(line.split("=", 1)[1])
                    progress(max(0.0, min(1.0, us / 1e6 / duration)))
                except ValueError:
                    pass
        proc.wait()
    finally:
        if proc.poll() is None:
            proc.kill()
    stderr = proc.stderr.read() if proc.stderr else ""
    return subprocess.CompletedProcess(cmd, proc.returncode, "", stderr)


def _audio_args(info: MediaInfo) -> list[str]:
    if not info.has_audio:
        return ["-an"]
    if info.audio_codec in MP4_AUDIO_CODECS:
        return ["-c:a", "copy"]
    return ["-c:a", "aac", "-b:a", "192k"]


def _target_bitrate(info: MediaInfo) -> int:
    if info.video_bitrate and info.video_bitrate > 0:
        return max(int(info.video_bitrate), 1_500_000)
    pixels = info.width * info.height
    if pixels >= 3840 * 2160:
        return 25_000_000
    if pixels >= 1920 * 1080:
        return 8_000_000
    if pixels >= 1280 * 720:
        return 4_000_000
    return 2_000_000


def burn_subtitles(info: MediaInfo, ass_path: Path, out_path: Path,
                   progress: Callable[[float], None],
                   is_cancelled: Callable[[], bool],
                   log: Callable[[str], None]) -> None:
    """Re-encode the video with the ASS subtitles rendered into the picture."""
    # The filter graph is given a relative filename (cwd = the ASS file's folder)
    # so no filter-escaping of the path is needed.
    vf = f"ass={ass_path.name}"
    base = [ffmpeg_bin(), "-y", "-hide_banner", "-loglevel", "error", "-nostats",
            "-progress", "pipe:1", "-i", str(info.path), "-vf", vf,
            "-map", "0:v:0"] + (["-map", "0:a:0?"] if info.has_audio else []) + \
           ["-pix_fmt", "yuv420p", "-movflags", "+faststart"]
    audio = _audio_args(info)

    hw = base + ["-c:v", "h264_videotoolbox", "-b:v", str(_target_bitrate(info)),
                 "-allow_sw", "1"] + audio + [str(out_path)]
    log("Encoding with Apple VideoToolbox (hardware H.264)…")
    res = _run_with_progress(hw, info.duration, ass_path.parent, progress, is_cancelled)
    if res.returncode == 0:
        return
    log("Hardware encoder unavailable, falling back to libx264 (slower).")
    if res.stderr.strip():
        log(res.stderr.strip().splitlines()[-1])
    sw = base + ["-c:v", "libx264", "-preset", "medium", "-crf", "20"] + audio + [str(out_path)]
    res = _run_with_progress(sw, info.duration, ass_path.parent, progress, is_cancelled)
    if res.returncode != 0:
        raise RuntimeError("ffmpeg failed while burning subtitles:\n" + res.stderr.strip()[-2000:])


def mux_soft_subtitles(info: MediaInfo, srt_path: Path, out_path: Path,
                       progress: Callable[[float], None],
                       is_cancelled: Callable[[], bool],
                       log: Callable[[str], None],
                       lang_code: str = "ukr", title: str = "Українська") -> None:
    """Add the subtitles as a selectable track (no re-encode when codecs allow)."""
    if info.video_codec in MP4_VIDEO_CODECS:
        vargs = ["-c:v", "copy"]
    else:
        log(f"Video codec {info.video_codec} cannot be stored in MP4 as-is; re-encoding video.")
        vargs = ["-c:v", "h264_videotoolbox", "-b:v", str(_target_bitrate(info)), "-allow_sw", "1",
                 "-pix_fmt", "yuv420p"]
    cmd = [ffmpeg_bin(), "-y", "-hide_banner", "-loglevel", "error", "-nostats",
           "-progress", "pipe:1", "-i", str(info.path), "-i", str(srt_path),
           "-map", "0:v:0"] + (["-map", "0:a:0?"] if info.has_audio else []) + \
          ["-map", "1:0"] + vargs + _audio_args(info) + \
          ["-c:s", "mov_text", "-metadata:s:s:0", f"language={lang_code}",
           "-metadata:s:s:0", f"title={title}", "-disposition:s:0", "default",
           "-movflags", "+faststart", str(out_path)]
    res = _run_with_progress(cmd, info.duration, None, progress, is_cancelled)
    if res.returncode != 0:
        raise RuntimeError("ffmpeg failed while adding the subtitle track:\n" + res.stderr.strip()[-2000:])


def extract_frame(video: Path, at_seconds: float, out_png: Path) -> None:
    subprocess.run(
        [ffmpeg_bin(), "-y", "-hide_banner", "-loglevel", "error", "-ss", f"{at_seconds:.3f}",
         "-i", str(video), "-frames:v", "1", str(out_png)],
        check=True, capture_output=True, text=True,
    )
