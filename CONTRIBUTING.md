# Contributing

Thanks for helping make generated-speech QA less painful.

- **Bug reports**: include the `wav-doctor check --json` output and, if you
  can, a short sample WAV that reproduces the issue (or describe the model /
  settings that produced it).
- **Feature ideas**: describe the generation failure you want caught and how
  you'd measure it. Real measurements beat speculation.
- **Pull requests**: keep the zero-dependency rule (standard library only),
  add tests for new checks, and run `pytest` before submitting.

Development setup:

```bash
pip install -e .
pip install pytest
pytest
```
