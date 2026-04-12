from chronosort.extractors.base import DateExtractor, EXTRACTOR_REGISTRY, register

# Imports triggent l'auto-enregistrement via @register
from chronosort.extractors import (  # noqa: F401
    exif,
    filename,
    filesystem,
    office,
    pdf,
    quarantine,
    video,
)

__all__ = ["DateExtractor", "EXTRACTOR_REGISTRY", "register"]
