# Changelog

## 0.1.1 — 2027-01-02

- Verdict now uses the longest *internal* silence. Leading/trailing silence
  (e.g. a reverb tail at the end of a music render) no longer triggers
  warn/fail; it is reported separately and only warns past 3.0 s.
- New `longest_internal_silence` field in reports and JSON; CLI line renamed
  accordingly. Found by checking physically-modeled music renders the same
  day as the first release.

## 0.1.0 — 2027-01-02

- First release.
- `wav-doctor check` CLI: duration, peak/RMS dBFS, DC offset, clipping ratio,
  silence spans with timestamps, leading/trailing silence, pass/warn/fail verdict.
- Batch checking, `--json` output, `--fail-on-warn` CI gate, tunable silence
  threshold (`--silence-dbfs`) and minimum reported span (`--min-silence`).
- 8/16/24/32-bit PCM and float32 WAV, mono/multichannel. Zero dependencies.
- Thresholds calibrated on real generated-speech takes (healthy ≤ ~0.8 s
  longest silence; broken takes ≥ 5 s).
