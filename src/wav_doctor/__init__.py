"""wav-doctor: zero-dependency quality checks for generated speech WAVs."""

from .core import Report, SilenceSpan, analyze, analyze_samples

__version__ = "0.1.0"
__all__ = ["Report", "SilenceSpan", "analyze", "analyze_samples", "__version__"]
