"""Core analysis for wav-doctor.

Zero-dependency WAV quality checks aimed at generated speech (TTS / voice
cloning output): long silences, clipping, loudness, DC offset and a simple
pass/warn/fail verdict you can gate a generation pipeline on.
"""

from __future__ import annotations

import math
import struct
import wave
from dataclasses import dataclass, field
from pathlib import Path

__all__ = ["Report", "SilenceSpan", "analyze", "analyze_samples"]


@dataclass
class SilenceSpan:
    start: float  # seconds
    end: float  # seconds

    @property
    def duration(self) -> float:
        return self.end - self.start


@dataclass
class Report:
    path: str
    sample_rate: int
    channels: int
    sample_width: int  # bytes
    duration: float  # seconds
    peak_dbfs: float
    rms_dbfs: float
    dc_offset: float  # -1.0 .. 1.0
    clipping_ratio: float  # fraction of samples at/near full scale
    silence_ratio: float  # fraction of frames below the silence threshold
    longest_silence: float  # seconds, anywhere including edges
    longest_internal_silence: float = 0.0  # seconds, excluding leading/trailing
    silences: list[SilenceSpan] = field(default_factory=list)
    leading_silence: float = 0.0
    trailing_silence: float = 0.0
    verdict: str = "pass"  # pass | warn | fail
    issues: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "path": self.path,
            "sample_rate": self.sample_rate,
            "channels": self.channels,
            "sample_width": self.sample_width,
            "duration": round(self.duration, 3),
            "peak_dbfs": round(self.peak_dbfs, 2),
            "rms_dbfs": round(self.rms_dbfs, 2),
            "dc_offset": round(self.dc_offset, 6),
            "clipping_ratio": round(self.clipping_ratio, 6),
            "silence_ratio": round(self.silence_ratio, 4),
            "longest_silence": round(self.longest_silence, 3),
            "longest_internal_silence": round(self.longest_internal_silence, 3),
            "leading_silence": round(self.leading_silence, 3),
            "trailing_silence": round(self.trailing_silence, 3),
            "silences": [
                {
                    "start": round(s.start, 3),
                    "end": round(s.end, 3),
                    "duration": round(s.duration, 3),
                }
                for s in self.silences
            ],
            "verdict": self.verdict,
            "issues": self.issues,
        }


def _decode(raw: bytes, sample_width: int) -> list[float]:
    """Decode interleaved PCM (8/16/24/32-bit int) or 32-bit float to [-1, 1]."""
    if sample_width == 1:
        return [(b - 128) / 128.0 for b in raw]
    if sample_width == 2:
        n = len(raw) // 2
        return [v / 32768.0 for v in struct.unpack(f"<{n}h", raw[: n * 2])]
    if sample_width == 3:
        out = []
        for i in range(0, len(raw) - 2, 3):
            v = raw[i] | (raw[i + 1] << 8) | (raw[i + 2] << 16)
            if v & 0x800000:
                v -= 0x1000000
            out.append(v / 8388608.0)
        return out
    if sample_width == 4:
        # Ambiguous: int32 PCM vs float32. Generated-speech tools almost
        # always write int16; treat 4-byte as int32 unless values look float.
        n = len(raw) // 4
        ints = struct.unpack(f"<{n}i", raw[: n * 4])
        floats = struct.unpack(f"<{n}f", raw[: n * 4])
        if floats and all(math.isfinite(f) and abs(f) <= 1.5 for f in floats[: min(n, 4096)]):
            # Heuristic: tiny int32 values would also pass; prefer float only
            # when the int interpretation is implausibly quiet.
            if max(abs(v) for v in ints[: min(n, 4096)]) < 2**24:
                return list(floats)
        return [v / 2147483648.0 for v in ints]
    raise ValueError(f"unsupported sample width: {sample_width} bytes")


def analyze_samples(
    samples: list[float],
    sample_rate: int,
    channels: int = 1,
    *,
    silence_dbfs: float = -45.0,
    frame_ms: float = 10.0,
    min_silence: float = 0.30,
    path: str = "<samples>",
    sample_width: int = 2,
) -> Report:
    if sample_rate <= 0:
        raise ValueError("sample_rate must be positive")
    if channels <= 0:
        raise ValueError("channels must be positive")
    frames = len(samples) // channels
    duration = frames / sample_rate if frames else 0.0

    if not samples:
        return Report(
            path=path, sample_rate=sample_rate, channels=channels,
            sample_width=sample_width, duration=0.0, peak_dbfs=-math.inf,
            rms_dbfs=-math.inf, dc_offset=0.0, clipping_ratio=0.0,
            silence_ratio=1.0, longest_silence=0.0,
            verdict="fail", issues=["empty audio"],
        )

    peak = max(abs(s) for s in samples)
    peak_dbfs = 20 * math.log10(peak) if peak > 0 else -math.inf
    mean = sum(samples) / len(samples)
    rms = math.sqrt(sum(s * s for s in samples) / len(samples))
    rms_dbfs = 20 * math.log10(rms) if rms > 0 else -math.inf
    clipping = sum(1 for s in samples if abs(s) >= 0.999) / len(samples)

    # Per-frame RMS (mono mixdown by max channel energy) for silence spans.
    frame_len = max(1, int(sample_rate * frame_ms / 1000.0))
    threshold = 10 ** (silence_dbfs / 20.0)
    silent_flags: list[bool] = []
    for start in range(0, frames, frame_len):
        end = min(frames, start + frame_len)
        acc = 0.0
        count = 0
        for f in range(start, end):
            base = f * channels
            v = max(abs(samples[base + c]) for c in range(channels))
            acc += v * v
            count += 1
        frame_rms = math.sqrt(acc / count) if count else 0.0
        silent_flags.append(frame_rms < threshold)

    frame_dur = frame_len / sample_rate
    spans: list[SilenceSpan] = []
    run_start: int | None = None
    for i, flag in enumerate(silent_flags):
        if flag and run_start is None:
            run_start = i
        elif not flag and run_start is not None:
            spans.append(SilenceSpan(run_start * frame_dur, i * frame_dur))
            run_start = None
    if run_start is not None:
        spans.append(SilenceSpan(run_start * frame_dur, duration))

    long_spans = [s for s in spans if s.duration >= min_silence]
    longest = max((s.duration for s in spans), default=0.0)
    leading = spans[0].duration if spans and spans[0].start == 0.0 else 0.0
    trailing = (
        spans[-1].duration
        if spans and abs(spans[-1].end - duration) < frame_dur
        else 0.0
    )
    silence_ratio = (
        sum(silent_flags) / len(silent_flags) if silent_flags else 1.0
    )
    # Internal spans touch neither edge. Leading/trailing silence (e.g. a
    # reverb tail decaying below the threshold) is reported separately and
    # must not drive the verdict the way a mid-take dead gap does.
    internal_spans = [
        s for s in spans
        if s.start > 0.0 and abs(s.end - duration) >= frame_dur
    ]
    longest_internal = max((s.duration for s in internal_spans), default=0.0)

    issues: list[str] = []
    verdict = "pass"
    if longest_internal >= 2.0:
        verdict = "fail"
        issues.append(f"long silence {longest_internal:.2f}s (>= 2.00s)")
    elif longest_internal >= 1.0:
        verdict = "warn"
        issues.append(f"noticeable silence {longest_internal:.2f}s (>= 1.00s)")
    if leading > 3.0 or trailing > 3.0:
        verdict = "warn" if verdict == "pass" else verdict
        edge, value = ("leading", leading) if leading >= trailing else ("trailing", trailing)
        issues.append(f"excessive {edge} silence {value:.2f}s (> 3.00s)")
    if clipping > 0.001:
        verdict = "fail" if clipping > 0.01 else ("warn" if verdict == "pass" else verdict)
        issues.append(f"clipping {clipping:.2%} of samples")
    if peak_dbfs < -20.0:
        verdict = "warn" if verdict == "pass" else verdict
        issues.append(f"very quiet peak {peak_dbfs:.1f} dBFS")
    if abs(mean) > 0.01:
        verdict = "warn" if verdict == "pass" else verdict
        issues.append(f"DC offset {mean:+.4f}")
    if silence_ratio > 0.60 and duration > 1.0:
        verdict = "warn" if verdict == "pass" else verdict
        issues.append(f"mostly silent ({silence_ratio:.0%} of frames)")

    return Report(
        path=path, sample_rate=sample_rate, channels=channels,
        sample_width=sample_width, duration=duration, peak_dbfs=peak_dbfs,
        rms_dbfs=rms_dbfs, dc_offset=mean, clipping_ratio=clipping,
        silence_ratio=silence_ratio, longest_silence=longest,
        longest_internal_silence=longest_internal,
        silences=long_spans, leading_silence=leading,
        trailing_silence=trailing, verdict=verdict, issues=issues,
    )


def analyze(path: str | Path, **kwargs) -> Report:
    p = Path(path)
    with wave.open(str(p), "rb") as wf:
        channels = wf.getnchannels()
        sample_width = wf.getsampwidth()
        sample_rate = wf.getframerate()
        raw = wf.readframes(wf.getnframes())
    samples = _decode(raw, sample_width)
    return analyze_samples(
        samples, sample_rate, channels,
        path=str(p), sample_width=sample_width, **kwargs,
    )
