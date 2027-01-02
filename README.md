# wav-doctor 🩺

Zero-dependency quality checks for generated speech WAV files.

TTS and voice-cloning models fail in ways that are tedious to catch by ear:
multi-second dead silences mid-sentence, clipping, DC offset, takes that are
far too quiet. `wav-doctor` measures them in milliseconds and gives you a
**pass / warn / fail** verdict you can gate a generation pipeline or CI job on.

No dependencies. Python 3.10+ standard library only.

## Install

```bash
pip install wav-doctor   # coming soon; for now:
pip install git+https://github.com/Kacute123/wav-doctor
```

## Usage

```bash
wav-doctor check narration.wav
wav-doctor check take1.wav take2.wav take3.wav   # batch
wav-doctor check --json narration.wav            # machine-readable
wav-doctor check --fail-on-warn narration.wav    # strict CI gate
```

Example — a real generated take with the classic long-silence failure:

```
[FAIL] narration-t10.wav
  duration 85.31s  44100 Hz  1ch  peak -3.3 dBFS  RMS -22.4 dBFS
  longest internal silence 5.62s  silence 24%  clipping 0.00%  leading 0.00s  trailing 0.08s
  silence 54.50s -> 60.12s (5.62s)
  ! long silence 5.62s (>= 2.00s)
```

Exit codes: `0` pass, `1` fail (or warn with `--fail-on-warn`), `2` unreadable file.

## What it checks

| Check | Warn | Fail |
|---|---|---|
| Longest internal silence span | ≥ 1.0 s | ≥ 2.0 s |
| Leading/trailing silence | > 3.0 s | — |
| Clipping (samples ≥ 0.999 FS) | > 0.1% | > 1% |
| Peak level | < −20 dBFS | — |
| DC offset | > 0.01 | — |
| Mostly silent | > 60% of frames | — |

The verdict uses the longest *internal* silence: leading/trailing silence
(such as a reverb tail decaying below the threshold at the end of a music
render) is reported separately and only warns past 3.0 s.

Silence = 10 ms frame RMS below −45 dBFS (tunable with `--silence-dbfs`).
Supports 8/16/24/32-bit PCM and float32 WAV, mono or multichannel.

## Library use

```python
from wav_doctor import analyze

report = analyze("narration.wav")
print(report.verdict, report.longest_silence)
print(report.to_dict())
```

## Why

Built while running local voice-cloning experiments (GGUF TTS models on CPU),
where every parameter sweep produced takes that had to be measured for long
silences before anyone listened to them. The thresholds above come from those
measurements: healthy takes stay under ~0.8 s of silence; broken ones jump to
5 s or more.

## Development

```bash
pip install -e .
pip install pytest
pytest
```

Issues and pull requests welcome — especially sample files (or descriptions)
of generation failures this tool should catch.

## License

MIT. Developed with AI assistance; measurements and thresholds validated
against real generated audio.
