"""Image preprocessing for StepCheck.

Applies EXIF rotation, converts to RGB, resizes long edge to 1600-2000px,
saves as JPEG. Rejects files over 10MB and unknown types.
"""

from PIL import Image, ImageOps
from pathlib import Path
from typing import Tuple
import io


MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB
MAX_DIMENSION = 2000
MIN_DIMENSION = 1600
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


def validate_image(file_path: Path) -> Tuple[bool, str]:
    """Validate image file type and size."""
    if file_path.suffix.lower() not in ALLOWED_EXTENSIONS:
        return False, f"Unsupported file type: {file_path.suffix}"

    if file_path.stat().st_size > MAX_FILE_SIZE:
        return False, f"File too large: {file_path.stat().st_size / (1024*1024):.1f} MB (max 10 MB)"

    return True, ""


def preprocess_image(file_path: Path, output_dir: Path) -> Path:
    """Preprocess an image for transcription.

    - Applies EXIF rotation
    - Converts to RGB
    - Resizes long edge to 1600-2000px
    - Saves as JPEG in output_dir

    Returns the path to the processed image.
    """
    with Image.open(file_path) as img:
        # Apply EXIF rotation
        img = ImageOps.exif_transpose(img)

        # Convert to RGB (handles RGBA, P, etc.)
        if img.mode != "RGB":
            img = img.convert("RGB")

        # Resize if needed
        width, height = img.size
        max_dim = max(width, height)
        min_dim = min(width, height)

        if max_dim > MAX_DIMENSION:
            # Scale down
            scale = MAX_DIMENSION / max_dim
            new_width = int(width * scale)
            new_height = int(height * scale)
            img = img.resize((new_width, new_height), Image.Resampling.LANCZOS)
        elif max_dim < MIN_DIMENSION and min_dim > 0:
            # Scale up (only if image is small)
            scale = MIN_DIMENSION / max_dim
            new_width = int(width * scale)
            new_height = int(height * scale)
            img = img.resize((new_width, new_height), Image.Resampling.LANCZOS)

        # Save as JPEG
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = output_dir / f"{file_path.stem}_processed.jpg"
        img.save(output_path, "JPEG", quality=85, optimize=True)

        return output_path


def preprocess_image_bytes(image_bytes: bytes, output_dir: Path, filename: str = "image") -> Path:
    """Preprocess image from bytes."""
    with Image.open(io.BytesIO(image_bytes)) as img:
        img = ImageOps.exif_transpose(img)

        if img.mode != "RGB":
            img = img.convert("RGB")

        width, height = img.size
        max_dim = max(width, height)
        min_dim = min(width, height)

        if max_dim > MAX_DIMENSION:
            scale = MAX_DIMENSION / max_dim
            new_width = int(width * scale)
            new_height = int(height * scale)
            img = img.resize((new_width, new_height), Image.Resampling.LANCZOS)
        elif max_dim < MIN_DIMENSION and min_dim > 0:
            scale = MIN_DIMENSION / max_dim
            new_width = int(width * scale)
            new_height = int(height * scale)
            img = img.resize((new_width, new_height), Image.Resampling.LANCZOS)

        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = output_dir / f"{Path(filename).stem}_processed.jpg"
        img.save(output_path, "JPEG", quality=85, optimize=True)

        return output_path