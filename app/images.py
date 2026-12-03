"""제출된 그림 검사 (AI를 부르기 전에 걸러서 비용을 아낀다)."""

import base64
import binascii
import hashlib
import io
from dataclasses import dataclass

from PIL import Image, UnidentifiedImageError

from app.errors import ApiError

MAX_BYTES = 1024 * 1024        # 1 MB
MAX_SIDE = 1024                # 1024 × 1024
MIN_INK_PIXELS = 30            # 이보다 적게 그렸으면 빈 캔버스로 본다
INK_THRESHOLD = 235            # 이 밝기보다 어두우면 "그린 픽셀"

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


@dataclass(frozen=True)
class CheckedImage:
    png_bytes: bytes
    sha256: str
    width: int
    height: int


def decode_image(image_base64: str) -> bytes:
    """data:image/png;base64,... 형식과 순수 base64를 모두 받는다."""
    if not isinstance(image_base64, str) or not image_base64:
        raise ApiError(400, "invalid_image", "그림 데이터가 없습니다.")

    data = image_base64
    if data.startswith("data:"):
        header, _, data = data.partition(",")
        if "image/png" not in header:
            raise ApiError(400, "invalid_image", "PNG 그림만 제출할 수 있습니다.")

    # base64는 원본보다 약 4/3 크므로 디코딩 전에 크기부터 막는다
    if len(data) > MAX_BYTES * 4 // 3 + 16:
        raise ApiError(400, "image_too_large", "그림 파일이 너무 큽니다 (최대 1MB).")

    try:
        return base64.b64decode(data, validate=True)
    except (binascii.Error, ValueError):
        raise ApiError(400, "invalid_image", "그림 데이터를 읽을 수 없습니다.") from None


def check_image(image_base64: str) -> CheckedImage:
    png_bytes = decode_image(image_base64)

    if len(png_bytes) > MAX_BYTES:
        raise ApiError(400, "image_too_large", "그림 파일이 너무 큽니다 (최대 1MB).")

    if not png_bytes.startswith(PNG_SIGNATURE):
        raise ApiError(400, "invalid_image", "PNG 그림만 제출할 수 있습니다.")

    try:
        image = Image.open(io.BytesIO(png_bytes))
        width, height = image.size
        if width > MAX_SIDE or height > MAX_SIDE:
            raise ApiError(400, "image_too_large", "그림 크기가 너무 큽니다 (최대 1024×1024).")
        image.load()
    except ApiError:
        raise
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        raise ApiError(400, "invalid_image", "그림 파일이 손상되었습니다.") from None

    # 투명한 부분은 흰색으로 보고 흑백으로 바꿔 "그린 픽셀" 수를 센다
    if image.mode in ("RGBA", "LA") or (image.mode == "P" and "transparency" in image.info):
        background = Image.new("RGBA", image.size, (255, 255, 255, 255))
        background.alpha_composite(image.convert("RGBA"))
        image = background

    histogram = image.convert("L").histogram()
    ink_pixels = sum(histogram[:INK_THRESHOLD])

    if ink_pixels < MIN_INK_PIXELS:
        raise ApiError(400, "empty_canvas", "빈 캔버스는 제출할 수 없습니다. 그림을 그려주세요.")

    return CheckedImage(
        png_bytes=png_bytes,
        sha256=hashlib.sha256(png_bytes).hexdigest(),
        width=width,
        height=height,
    )
