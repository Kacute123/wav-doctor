# Changelog

## 0.1.0 — 2027-01-02

- First release.
- `wav-doctor check` CLI: duration, peak/RMS dBFS, DC offset, clipping ratio,
  silence spans with timestamps, leading/trailing silence, pass/warn/fail verdict.
- Batch checking, `--json` output, `--fail-on-warn` CI gate, tunable silence
  threshold (`--silence-dbfs`) and minimum reported span (`--min-silence`).
- 8/16/24/32-bit PCM and float32 WAV, mono/multichannel. Zero dependencies.
- Thresholds calibrated on real generated-speech takes (healthy ≤ ~0.8 s
  longest silence; broken takes ≥ 5 s).
