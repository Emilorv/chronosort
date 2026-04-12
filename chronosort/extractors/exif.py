from datetime import datetime

from chronosort.core.clock import Clock
from chronosort.core.models import Confidence, DateResult, DateSource, MediaFile
from chronosort.extractors.base import DateExtractor, is_valid_date, register


@register
class ExifExtractor(DateExtractor):
    name = "exif"
    priority = 10
    supported_extensions = {".jpg", ".jpeg", ".tiff", ".tif", ".heic", ".heif", ".png", ".webp"}

    def extract(self, file: MediaFile, clock: Clock) -> DateResult | None:
        try:
            from PIL import Image
        except ImportError:
            return None

        try:
            with Image.open(file.path) as img:
                exif_data = img.getexif()
                if not exif_data:
                    return None
                for tag_id in (36867, 36868, 306):
                    date_str = exif_data.get(tag_id)
                    if date_str:
                        try:
                            dt = datetime.strptime(str(date_str), "%Y:%m:%d %H:%M:%S")
                        except ValueError:
                            continue
                        if is_valid_date(dt, clock):
                            return DateResult(dt=dt, source=DateSource.EXIF,
                                              confidence=Confidence.HIGH)
        except Exception:
            return None
        return None
