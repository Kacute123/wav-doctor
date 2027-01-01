"""Command-line interface: `wav-doctor check file.wav [more.wav ...]`."""

from __future__ import annotations

import argparse
import json
import sys

from . import __version__
from .core import Report, analyze


def _format(report: Report) -> str:
    mark = {"pass": "PASS", "warn": "WARN", "fail": "FAIL"}[report.verdict]
    lines = [
        f"[{mark}] {report.path}",
        f"  duration {report.duration:.2f}s  {report.sample_rate} Hz  "
        f"{report.channels}ch  peak {report.peak_dbfs:.1f} dBFS  "
        f"RMS {report.rms_dbfs:.1f} dBFS",
        f"  longest silence {report.longest_silence:.2f}s  "
        f"silence {report.silence_ratio:.0%}  "
        f"clipping {report.clipping_ratio:.2%}  "
        f"leading {report.leading_silence:.2f}s  "
        f"trailing {report.trailing_silence:.2f}s",
    ]
    for span in report.silences:
        lines.append(
            f"  silence {span.start:.2f}s -> {span.end:.2f}s "
            f"({span.duration:.2f}s)"
        )
    for issue in report.issues:
        lines.append(f"  ! {issue}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="wav-doctor",
        description="Quality-check generated speech WAV files: "
        "long silences, clipping, loudness, DC offset.",
    )
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command")
    check = sub.add_parser("check", help="analyze one or more WAV files")
    check.add_argument("files", nargs="+", help="WAV file(s) to analyze")
    check.add_argument("--json", action="store_true", help="emit JSON")
    check.add_argument(
        "--silence-dbfs", type=float, default=-45.0,
        help="frame RMS below this (dBFS) counts as silence (default -45)",
    )
    check.add_argument(
        "--min-silence", type=float, default=0.30,
        help="only list silence spans at least this long, seconds (default 0.30)",
    )
    check.add_argument(
        "--fail-on-warn", action="store_true",
        help="exit non-zero on WARN as well as FAIL (for CI gates)",
    )
    args = parser.parse_args(argv)
    if args.command != "check":
        parser.print_help()
        return 2

    reports: list[Report] = []
    errors: list[str] = []
    for name in args.files:
        try:
            reports.append(
                analyze(
                    name,
                    silence_dbfs=args.silence_dbfs,
                    min_silence=args.min_silence,
                )
            )
        except Exception as exc:  # unreadable / not a WAV
            errors.append(f"{name}: {exc}")

    if args.json:
        print(json.dumps(
            {"reports": [r.to_dict() for r in reports], "errors": errors},
            ensure_ascii=False, indent=2,
        ))
    else:
        for report in reports:
            print(_format(report))
        for error in errors:
            print(f"[ERROR] {error}", file=sys.stderr)

    if errors:
        return 2
    if any(r.verdict == "fail" for r in reports):
        return 1
    if args.fail_on_warn and any(r.verdict == "warn" for r in reports):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
