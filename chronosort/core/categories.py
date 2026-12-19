"""Classify files into top-level destination folders by type."""

from pathlib import Path

IMAGES = "images"
VIDEOS = "videos"
DOCUMENTS = "documents"

IMAGE_EXTENSIONS = frozenset({
    ".jpg", ".jpeg", ".jpe", ".jfif", ".png", ".gif", ".bmp", ".tif", ".tiff",
    ".webp", ".heic", ".heif", ".avif", ".svg", ".ico",
    # RAW formats
    ".raw", ".dng", ".cr2", ".cr3", ".nef", ".nrw", ".arw", ".srf", ".sr2",
    ".orf", ".rw2", ".raf", ".pef", ".srw", ".x3f",
})

VIDEO_EXTENSIONS = frozenset({
    ".mp4", ".mov", ".m4v", ".mkv", ".avi", ".webm", ".wmv", ".flv", ".3gp",
    ".3g2", ".mts", ".m2ts", ".ts", ".mpg", ".mpeg", ".vob", ".ogv",
})


def category_for(path: Path) -> str:
    """Return the top-level folder for `path`: images, videos, or documents
    (everything that is neither an image nor a video)."""
    suffix = path.suffix.lower()
    if suffix in IMAGE_EXTENSIONS:
        return IMAGES
    if suffix in VIDEO_EXTENSIONS:
        return VIDEOS
    return DOCUMENTS
