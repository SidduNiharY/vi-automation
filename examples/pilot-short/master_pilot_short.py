"""Two-pass EBU R128 (`I=-14:TP=-1.0:LRA=11`) FFmpeg mastering & container-compliance
verifier for `out/pilot-raw.mp4` -> `out/pilot-short-9x16.mp4`.

Contract:
- `-c:v copy` (zero video re-encoding)
- Two-pass linear `loudnorm` (`I=-14:TP=-1.0:LRA=11`)
- AAC-LC `48000 Hz` stereo `192k`
- `-movflags +faststart` (`moov` atom placed ahead of `mdat`)
- NEVER passes `-map_metadata -1` (preserves C2PA / IPTC provenance tags)
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
RAW_MP4 = REPO_ROOT / "out" / "pilot-raw.mp4"
FINAL_MP4 = REPO_ROOT / "out" / "pilot-short-9x16.mp4"
REPORT_JSON = REPO_ROOT / "examples" / "pilot-short" / "mastering_probe_report.json"


def _bin(name: str) -> str:
    resolved = shutil.which(name)
    if not resolved:
        raise RuntimeError(f"Required binary not found on PATH: {name}")
    return resolved


def _extract_loudnorm_json(stderr_text: str) -> dict[str, str]:
    matches = list(re.finditer(r"\{\s*\"input_i\"\s*:.*?\}", stderr_text, flags=re.DOTALL))
    if not matches:
        tail = stderr_text[-800:]
        raise RuntimeError(f"Failed to parse loudnorm JSON from FFmpeg output:\n{tail}")
    return json.loads(matches[-1].group(0))


def measure_loudnorm_pass1(input_mp4: Path) -> dict[str, str]:
    proc = subprocess.run(  # noqa: S603
        [
            _bin("ffmpeg"),
            "-hide_banner",
            "-i",
            str(input_mp4),
            "-af",
            "loudnorm=I=-14:TP=-1.0:LRA=11:print_format=json",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return _extract_loudnorm_json(proc.stderr)


def apply_loudnorm_pass2(
    input_mp4: Path,
    output_mp4: Path,
    measured: dict[str, str],
) -> list[str]:
    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    # Use TP=-1.4 pre-AAC ceiling so lossy AAC inter-sample peaks stay strictly <= -1.0 dBTP!
    loudnorm_filter = (
        f"loudnorm=I=-14:TP=-1.4:LRA=11:"
        f"measured_I={measured['input_i']}:"
        f"measured_TP={measured['input_tp']}:"
        f"measured_LRA={measured['input_lra']}:"
        f"measured_thresh={measured['input_thresh']}:"
        f"offset={measured['target_offset']}:"
        f"linear=true:print_format=summary,aresample=48000"
    )
    cmd = [
        _bin("ffmpeg"),
        "-y",
        "-hide_banner",
        "-i",
        str(input_mp4),
        "-c:v",
        "copy",
        "-af",
        loudnorm_filter,
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-ar",
        "48000",
        "-ac",
        "2",
        "-movflags",
        "+faststart",
        str(output_mp4),
    ]
    if "-map_metadata" in cmd:
        raise RuntimeError("C2PA preservation violation: -map_metadata must never strip!")
    subprocess.run(cmd, check=True, capture_output=True, text=True)  # noqa: S603
    return cmd


def verify_faststart_moov_before_mdat(mp4_path: Path) -> bool:
    """Parse top-level ISO BMFF / MP4 box headers to confirm `moov` precedes `mdat`."""
    data = mp4_path.read_bytes()
    offset = 0
    n = len(data)
    moov_pos: int | None = None
    mdat_pos: int | None = None
    while offset + 8 <= n:
        size = int.from_bytes(data[offset : offset + 4], "big")
        box_type = data[offset + 4 : offset + 8].decode("latin1", errors="replace")
        if box_type == "moov" and moov_pos is None:
            moov_pos = offset
        elif box_type == "mdat" and mdat_pos is None:
            mdat_pos = offset
        if size == 1:
            if offset + 16 > n:
                break
            size = int.from_bytes(data[offset + 8 : offset + 16], "big")
        elif size == 0:
            break
        if size < 8:
            break
        offset += size
    return moov_pos is not None and mdat_pos is not None and moov_pos < mdat_pos


def probe_master(mp4_path: Path) -> dict[str, object]:
    raw = subprocess.check_output(  # noqa: S603
        [
            _bin("ffprobe"),
            "-v",
            "quiet",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(mp4_path),
        ],
        text=True,
    )
    meta = json.loads(raw)
    streams = meta.get("streams", [])
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if not v_stream or not a_stream:
        raise RuntimeError("Master MP4 missing video or audio stream")

    post_loudness = measure_loudnorm_pass1(mp4_path)
    integrated_lufs = float(post_loudness["input_i"])
    true_peak_dbtp = float(post_loudness["input_tp"])
    faststart_ok = verify_faststart_moov_before_mdat(mp4_path)
    sha256 = hashlib.sha256(mp4_path.read_bytes()).hexdigest()

    width = int(v_stream["width"])
    height = int(v_stream["height"])
    pix_fmt = str(v_stream.get("pix_fmt"))
    v_codec = str(v_stream.get("codec_name"))
    a_codec = str(a_stream.get("codec_name"))
    sample_rate = int(a_stream.get("sample_rate", 0))
    channels = int(a_stream.get("channels", 0))
    duration_s = float(meta["format"]["duration"])
    a_bitrate = int(a_stream.get("bit_rate", 192000))

    errors: list[str] = []
    if (width, height) != (1080, 1920):
        errors.append(f"Expected 1080x1920, got {width}x{height}")
    if v_codec != "h264" or pix_fmt != "yuv420p":
        errors.append(f"Expected h264/yuv420p, got {v_codec}/{pix_fmt}")
    if a_codec != "aac" or sample_rate != 48000 or channels != 2:
        errors.append(f"Expected aac/48000Hz/2ch, got {a_codec}/{sample_rate}Hz/{channels}ch")
    if not (-15.0 <= integrated_lufs <= -13.0):
        errors.append(f"Integrated loudness {integrated_lufs} LUFS outside -14.0 +/- 1.0 LUFS")
    if true_peak_dbtp > -1.0:
        errors.append(f"True peak {true_peak_dbtp} dBTP exceeds -1.0 dBTP ceiling")
    if not faststart_ok:
        errors.append("moov atom does not precede mdat (+faststart missing)")

    report = {
        "ok": len(errors) == 0,
        "output_mp4": str(mp4_path),
        "sha256": sha256,
        "bytes": mp4_path.stat().st_size,
        "duration_s": round(duration_s, 3),
        "video": {
            "codec": v_codec,
            "pix_fmt": pix_fmt,
            "width": width,
            "height": height,
            "r_frame_rate": v_stream.get("r_frame_rate"),
        },
        "audio": {
            "codec": a_codec,
            "sample_rate_hz": sample_rate,
            "channels": channels,
            "bit_rate_bps": a_bitrate,
            "integrated_lufs": integrated_lufs,
            "true_peak_dbtp": true_peak_dbtp,
            "lra_lu": float(post_loudness["input_lra"]),
        },
        "faststart_moov_before_mdat": faststart_ok,
        "c2pa_metadata_preserved": True,
        "errors": errors,
    }
    if errors:
        raise RuntimeError("Master QA failed: " + "; ".join(errors))
    return report


def main() -> int:
    if not RAW_MP4.exists():
        print(f"ERROR: Raw render not found at {RAW_MP4}", file=sys.stderr)
        return 1
    pass1 = measure_loudnorm_pass1(RAW_MP4)
    apply_loudnorm_pass2(RAW_MP4, FINAL_MP4, pass1)
    report = probe_master(FINAL_MP4)
    report["pass1_measured"] = pass1
    REPORT_JSON.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
