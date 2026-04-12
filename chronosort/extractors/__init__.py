# Imports triggent l'auto-enregistrement via @register
from chronosort.extractors import (  # noqa: F401
    exif,
    filename,
    filesystem,
    office,
    pdf,
    quarantine,
    sidecar,
    video,
)
from chronosort.extractors.base import EXTRACTOR_REGISTRY, DateExtractor, register

__all__ = ["DateExtractor", "EXTRACTOR_REGISTRY", "register"]
