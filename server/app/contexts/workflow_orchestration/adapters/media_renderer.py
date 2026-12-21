from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Tuple

from app.config import get_settings
from app.shared_kernel.errors import ValidationError

FONT = "/System/Library/Fonts/PingFang.ttc"


def _t(value: str) -> str:
    return value.replace("\\", "\\\\").replace("'", "\\'").replace(":", "\\:")


def render_timeline(sources: List[Dict[str, Any]], timeline: Dict[str, Any], output: Path, *, max_seconds: int = 180, max_dimension: int = 1920) -> Dict[str, Any]:
    """Real FFmpeg composition. sources items: kind, path, duration, title?, role, volume?, filters?."""
    settings = get_settings()
    fps = int(timeline.get("fps", 30))
    if fps not in {24, 25, 30, 60}:
        raise ValidationError("fps 仅支持 24/25/30/60", code="invalid_render_fps")
    aspect = str(timeline.get("aspect_ratio", "16:9"))
    width = int(timeline.get("width") or {"9:16": 1080, "1:1": 1080, "16:9": 1920}.get(aspect, 1920))
    height = int(timeline.get("height") or {"9:16": 1920, "1:1": 1080, "16:9": 1080}.get(aspect, 1080))
    if width <= 0 or height <= 0 or width > 1920 or height > max_dimension or width % 2 or height % 2:
        raise ValidationError("输出宽高必须为偶数且不超过 1080p 档", code="invalid_render_dimensions")
    visuals = [s for s in sources if s.get("role", "visual") in {"visual", "image", "video"} and s.get("kind") in {"image", "video"}]
    if not visuals:
        raise ValidationError("时间线没有可用画面素材", code="timeline_no_visual")
    total_limit = min(float(max_seconds), float(timeline.get("duration_seconds", max_seconds)))
    planned: List[Dict[str, Any]] = []
    total = 0.0
    for source in visuals:
        duration = float(source.get("duration", timeline.get("shot_duration", 3.0)))
        duration = max(0.1, min(duration, 60.0, total_limit - total))
        if duration <= 0.05:
            break
        planned.append({**source, "duration": round(duration, 3)})
        total += duration
        if total >= total_limit:
            break
    if not planned:
        raise ValidationError("画面总时长必须大于0", code="timeline_empty_duration")
    audio = [s for s in sources if s.get("role") in {"voiceover", "music"} and s.get("kind") == "audio"]
    args: List[str] = [settings.ffmpeg_path, "-hide_banner", "-loglevel", "error", "-y"]
    filters: List[str] = []
    concat_inputs: List[str] = []
    next_input = 0
    for i, shot in enumerate(planned):
        duration = shot["duration"]
        image_index = next_input
        next_input += 1
        matte_index = None
        has_matte = shot["kind"] == "image" and bool(shot.get("matte_path")) and Path(str(shot.get("matte_path"))).is_file()
        if shot["kind"] == "image":
            args += ["-loop", "1", "-framerate", str(fps), "-t", f"{duration:.3f}", "-i", str(shot["path"])]
        else:
            args += ["-t", f"{duration:.3f}", "-i", str(shot["path"])]
        if has_matte:
            matte_index = next_input
            next_input += 1
            args += ["-loop", "1", "-framerate", str(fps), "-t", f"{duration:.3f}", "-i", str(shot["matte_path"])]
        chain = (
            f"[{image_index}:v]trim=duration={duration:.3f},setpts=PTS-STARTPTS,"
            f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=0x071426,setsar=1,fps={fps}"
        )
        filters_cfg = shot.get("filters") or {}
        if filters_cfg:
            eq = []
            for key in ("brightness", "contrast", "saturation"):
                if key in filters_cfg:
                    eq.append(f"{key}={float(filters_cfg[key])}")
            if eq:
                chain += ",eq=" + ":".join(eq)
            if filters_cfg.get("grayscale"):
                chain += ",hue=s=0"
            if float(filters_cfg.get("blur", 0)) > 0:
                chain += f",gblur=sigma={min(20.0, float(filters_cfg['blur']))}"
            if float(filters_cfg.get("sharpen", 0)) > 0:
                chain += ",unsharp=5:5:1.0"
        fade_in = max(0.0, min(duration, float(shot.get("fade_in", 0.0))))
        fade_out = max(0.0, min(duration, float(shot.get("fade_out", 0.0))))
        if fade_in > 0:
            chain += f",fade=t=in:st=0:d={fade_in:.3f}"
        if fade_out > 0:
            chain += f",fade=t=out:st={max(0.0, duration - fade_out):.3f}:d={fade_out:.3f}"
        transform = shot.get("transform") or {}
        scale = float(transform.get("scale", 1.0))
        if 0.2 <= scale <= 4.0 and abs(scale - 1.0) > 0.001:
            chain += f",scale=iw*{scale}:ih*{scale}:eval=frame,crop={width}:{height}"
        rotation = float(transform.get("rotation", 0.0))
        if rotation:
            chain += f",rotate={rotation}*PI/180:fillcolor=black@0"
        title = str(shot.get("title", "")).strip()
        if title:
            raw_color = str(shot.get("text_color", "white")).replace("0x", "").lstrip("#")
            if any(c not in "0123456789abcdefABCDEF" for c in raw_color) or len(raw_color) not in {6, 8}:
                font_color = "white"
            else:
                font_color = "0x" + raw_color
            text = _t(title[:80])
            chain += (
                f",drawtext=fontfile='{FONT}':text='{text}':fontcolor={font_color}:fontsize={max(20, width // 30)}:"
                f"x=(w-text_w)/2:y=h-th-56:borderw=2:bordercolor=black@0.75"
            )
        chain += ",format=yuv420p[" + ("fg" if has_matte else "v") + str(i) + "]"
        filters.append(chain)
        if has_matte:
            background = str(shot.get("matte_background", "0x071426")).lstrip("#")
            if any(c not in "0123456789abcdefABCDEF" for c in background) or len(background) not in {6, 8}:
                background = "071426"
            filters.append(f"[{matte_index}:v]trim=duration={duration:.3f},setpts=PTS-STARTPTS,scale={width}:{height},format=gray[m{i}]")
            filters.append(f"color=c=0x{background}:s={width}x{height}:r={fps}:d={duration:.3f},format=yuv420p[bg{i}]")
            filters.append(f"[bg{i}][fg{i}][m{i}]maskedmerge[v{i}]")
        concat_inputs.append(f"[v{i}]")
    filters.append(f"{''.join(concat_inputs)}concat=n={len(planned)}:v=1:a=0[vcat]")
    subtitle_chain = f"[vcat]trim=duration={total:.3f},setpts=PTS-STARTPTS"
    used_captions: List[Dict[str, Any]] = []
    for sub in (timeline.get("subtitles") or [])[:8]:
        start = max(0.0, min(total, float(sub.get("start", 0.0))))
        end = max(0.0, min(total, float(sub.get("end", 0.0))))
        caption = str(sub.get("text", "")).strip()[:40]
        if end <= start or not caption:
            continue
        subtitle_chain += (
            f",drawtext=fontfile='{FONT}':text='{_t(caption)}':fontcolor=white:fontsize={max(16, width // 22)}:"
            f"x=(w-text_w)/2:y=h-th-118:borderw=2:bordercolor=black@0.85:"
            f"enable='between(t,{start:.3f},{end:.3f})'"
        )
        used_captions.append({"start": round(start, 3), "end": round(end, 3), "text": caption})
    filters.append(subtitle_chain + "[vout]")
    input_index = next_input
    audio_labels: List[str] = []
    voice_labels: List[str] = []
    music_labels: List[str] = []
    for j, track in enumerate(audio[:4]):
        # Loop shorter voice/music tracks and trim to the authoritative visual duration.
        if track.get("loop", track.get("role") == "music"):
            args += ["-stream_loop", "-1", "-i", str(track["path"])]
        else:
            args += ["-i", str(track["path"])]
        volume = max(0.0, min(2.0, float(track.get("volume", 1.0))))
        label = f"a{j}"
        audio_chain = f"[{input_index + j}:a]aresample=48000,aformat=channel_layouts=stereo,volume={volume},apad,atrim=0:{total:.3f},asetpts=PTS-STARTPTS"
        fade_in = max(0.0, min(total, float(track.get("fade_in", 0.0))))
        fade_out = max(0.0, min(total, float(track.get("fade_out", 0.0))))
        if fade_in > 0:
            audio_chain += f",afade=t=in:st=0:d={fade_in:.3f}"
        if fade_out > 0:
            audio_chain += f",afade=t=out:st={max(0.0, total - fade_out):.3f}:d={fade_out:.3f}"
        filters.append(audio_chain + f"[{label}]")
        audio_labels.append(f"[{label}]")
        if track.get("role") == "voiceover":
            voice_labels.append(f"[{label}]")
        elif track.get("role") == "music":
            music_labels.append(f"[{label}]")
    # Automatic music ducking under a single voiceover track. Extra music tracks mix normally.
    if len(voice_labels) == 1 and music_labels:
        voice = voice_labels[0]
        music = music_labels[0]
        filters.append(f"{voice}asplit=2[voicebed][voicekey]")
        filters.append(f"{music}[voicekey]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=400[ducked]")
        normalized: List[str] = []
        used = False
        for label in audio_labels:
            if label == voice:
                normalized.append("[voicebed]")
            elif label == music:
                if not used:
                    normalized.append("[ducked]")
                    used = True
            else:
                normalized.append(label)
        audio_labels = normalized
    if audio_labels:
        if len(audio_labels) == 1:
            filters.append(f"{audio_labels[0]}anull[aout]")
        else:
            filters.append(f"{''.join(audio_labels)}amix=inputs={len(audio_labels)}:duration=longest:normalize=0[aout]")
        map_audio = "[aout]"
    else:
        args += ["-f", "lavfi", "-i", f"anullsrc=r=48000:cl=stereo:d={total:.3f}"]
        filters.append(f"[{len(planned) + len(audio)}:a]anull[aout]")
        map_audio = "[aout]"
    args += ["-filter_complex", ";".join(filters), "-map", "[vout]", "-map", map_audio,
             "-t", f"{total:.3f}", "-r", str(fps), "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
             "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(output)]
    completed = subprocess.run(args, capture_output=True, text=True, timeout=max(30, int(total * 4 + 30)))
    if completed.returncode != 0 or not output.is_file() or output.stat().st_size <= 0:
        raise RuntimeError("ffmpeg_render_failed: " + (completed.stderr or "")[-1500:])
    return {"width": width, "height": height, "fps": fps, "duration_seconds": round(total, 3),
            "shots": len(planned), "audio_tracks": len(audio[:4]), "codec": "h264/aac",
            "captions": used_captions, "subtitle_policy": timeline.get("subtitle_policy", "none")}
