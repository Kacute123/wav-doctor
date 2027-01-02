import math
import struct
import wave

import pytest

from wav_doctor import analyze, analyze_samples
from wav_doctor.cli import main

SR = 16000


def tone(seconds: float, amp: float = 0.5, freq: float = 440.0) -> list[float]:
    return [
        amp * math.sin(2 * math.pi * freq * i / SR)
        for i in range(int(seconds * SR))
    ]


def silence(seconds: float) -> list[float]:
    return [0.0] * int(seconds * SR)


def test_clean_speech_like_passes():
    samples = tone(1.0) + silence(0.4) + tone(1.0)
    r = analyze_samples(samples, SR)
    assert r.verdict == "pass"
    assert r.longest_silence == pytest.approx(0.4, abs=0.05)
    assert r.duration == pytest.approx(2.4, abs=0.01)


def test_long_silence_fails():
    # The classic generated-TTS failure: a multi-second dead gap mid-sentence.
    samples = tone(1.0) + silence(5.6) + tone(1.0)
    r = analyze_samples(samples, SR)
    assert r.verdict == "fail"
    assert r.longest_silence == pytest.approx(5.6, abs=0.05)
    assert len(r.silences) == 1
    assert r.silences[0].start == pytest.approx(1.0, abs=0.05)


def test_noticeable_silence_warns():
    r = analyze_samples(tone(0.5) + silence(1.2) + tone(0.5), SR)
    assert r.verdict == "warn"


def test_clipping_detected():
    samples = [1.0, -1.0] * SR  # full-scale square wave
    r = analyze_samples(samples, SR)
    assert r.clipping_ratio > 0.9
    assert r.verdict == "fail"


def test_quiet_and_dc_offset_warn():
    samples = [0.05 + v for v in tone(1.0, amp=0.01)]
    r = analyze_samples(samples, SR)
    assert r.verdict == "warn"
    assert any("DC offset" in i for i in r.issues)


def test_leading_trailing_silence():
    r = analyze_samples(silence(0.8) + tone(1.0) + silence(0.6), SR)
    assert r.leading_silence == pytest.approx(0.8, abs=0.05)
    assert r.trailing_silence == pytest.approx(0.6, abs=0.05)


def test_trailing_reverb_tail_does_not_warn():
    # Music renders end with a reverb tail decaying below the threshold;
    # that trailing silence is not a defect and must not drive the verdict.
    r = analyze_samples(tone(2.0) + silence(1.7), SR)
    assert r.verdict == "pass"
    assert r.trailing_silence == pytest.approx(1.7, abs=0.05)
    assert r.longest_silence == pytest.approx(1.7, abs=0.05)
    assert r.longest_internal_silence == pytest.approx(0.0, abs=0.05)


def test_leading_silence_does_not_warn():
    r = analyze_samples(silence(1.5) + tone(2.0), SR)
    assert r.verdict == "pass"
    assert r.longest_internal_silence == pytest.approx(0.0, abs=0.05)


def test_internal_gap_still_fails_despite_tail():
    r = analyze_samples(tone(1.0) + silence(3.0) + tone(1.0) + silence(1.7), SR)
    assert r.verdict == "fail"
    assert r.longest_internal_silence == pytest.approx(3.0, abs=0.05)


def test_excessive_trailing_silence_warns():
    r = analyze_samples(tone(2.0) + silence(4.0), SR)
    assert r.verdict == "warn"
    assert any("trailing" in i for i in r.issues)


def test_empty_fails():
    r = analyze_samples([], SR)
    assert r.verdict == "fail"


def test_stereo_mixdown():
    mono = tone(0.5) + silence(2.5) + tone(0.5)
    stereo = [v for s in mono for v in (s, s)]
    r = analyze_samples(stereo, SR, channels=2)
    assert r.verdict == "fail"
    assert r.longest_silence == pytest.approx(2.5, abs=0.05)


def _write_wav(path, samples, channels=1, width=2):
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(width)
        wf.setframerate(SR)
        if width == 2:
            frames = b"".join(
                struct.pack("<h", int(max(-1.0, min(1.0, s)) * 32767))
                for s in samples
            )
        elif width == 1:
            frames = bytes(round((max(-1.0, min(1.0, s)) + 1) * 127.5) for s in samples)
        else:  # 24-bit
            frames = b"".join(
                int(max(-1.0, min(1.0, s)) * 8388607).to_bytes(
                    3, "little", signed=True
                )
                for s in samples
            )
        wf.writeframes(frames)


@pytest.mark.parametrize("width", [1, 2, 3])
def test_wav_file_roundtrip(tmp_path, width):
    path = tmp_path / f"sample{width}.wav"
    _write_wav(path, tone(0.5) + silence(3.0) + tone(0.5), width=width)
    r = analyze(path)
    assert r.verdict == "fail"
    assert r.sample_width == width
    assert r.longest_silence == pytest.approx(3.0, abs=0.1)


def test_cli_exit_codes(tmp_path, capsys):
    good = tmp_path / "good.wav"
    bad = tmp_path / "bad.wav"
    _write_wav(good, tone(1.0))
    _write_wav(bad, tone(0.5) + silence(4.0) + tone(0.5))
    assert main(["check", str(good)]) == 0
    assert main(["check", str(bad)]) == 1
    assert main(["check", str(tmp_path / "missing.wav")]) == 2
    assert main(["check", "--json", str(good)]) == 0
    out = capsys.readouterr().out
    assert '"verdict": "pass"' in out
