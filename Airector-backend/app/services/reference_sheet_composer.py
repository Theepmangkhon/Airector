import io
from typing import Dict, Optional, Tuple

from PIL import Image, ImageDraw, ImageOps

# Fixed 3 columns x 2 rows layout order:
#   Top row:    front | three_quarter | side
#   Bottom row: back  | three_quarter_back | face
SHEET_VIEW_ORDER = (
    "front",
    "three_quarter",
    "side",
    "back",
    "three_quarter_back",
    "face",
)

VIEW_KEY_TO_ASSET_ROLE: Dict[str, str] = {
    "front": "character_reference_front",
    "three_quarter": "character_reference_three_quarter",
    "side": "character_reference_side",
    "back": "character_reference_back",
    "three_quarter_back": "character_reference_three_quarter_back",
    "face": "character_reference_face",
}

VIEW_KEY_TO_LABEL: Dict[str, str] = {
    "front": "Front",
    "three_quarter": "Three-Quarter Front",
    "side": "Side Profile",
    "back": "Back",
    "three_quarter_back": "Three-Quarter Back",
    "face": "Face Close-Up",
}


def compose_reference_sheet(
    view_images: Dict[str, Optional[bytes]],
    *,
    cell_width: int = 512,
    cell_height: int = 768,
    padding: int = 24,
    inner_margin: int = 16,
    bg_color: Tuple[int, int, int] = (232, 234, 237),
    cell_bg_color: Tuple[int, int, int] = (242, 243, 245),
    border_color: Tuple[int, int, int] = (209, 213, 219),
) -> bytes:
    """
    Programmatically compose the 6 individual character reference views into a clean
    3 columns x 2 rows PNG sheet using Pillow.

    Layout:
      Top row:    Front | Three-quarter front | Side
      Bottom row: Back  | Three-quarter back  | Face close-up

    Guarantees:
    - Equal-sized cells on a neutral light-gray background
    - Clean spacing with no overlapping images
    - Preserves aspect ratio so heads and feet are never cropped
    - No text, watermarks, decorative elements, or background sketches
    """
    cols = 3
    rows = 2
    canvas_width = cols * cell_width + (cols + 1) * padding
    canvas_height = rows * cell_height + (rows + 1) * padding

    canvas = Image.new("RGB", (canvas_width, canvas_height), color=bg_color)
    draw = ImageDraw.Draw(canvas)

    avail_w = max(1, cell_width - 2 * inner_margin)
    avail_h = max(1, cell_height - 2 * inner_margin)

    for idx, view_key in enumerate(SHEET_VIEW_ORDER):
        col = idx % cols
        row = idx // cols
        cell_x = padding + col * (cell_width + padding)
        cell_y = padding + row * (cell_height + padding)

        # Clean flat cell rectangle with hairline border
        draw.rectangle(
            [cell_x, cell_y, cell_x + cell_width - 1, cell_y + cell_height - 1],
            fill=cell_bg_color,
            outline=border_color,
            width=1,
        )

        raw = view_images.get(view_key)
        if not raw:
            continue

        try:
            with Image.open(io.BytesIO(raw)) as src:
                img = ImageOps.exif_transpose(src)
                if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
                    rgba = img.convert("RGBA")
                    bg_layer = Image.new("RGBA", rgba.size, (*cell_bg_color, 255))
                    composed = Image.alpha_composite(bg_layer, rgba).convert("RGB")
                else:
                    composed = img.convert("RGB")

                # Contain inside cell preserving full aspect ratio (no head/feet cropping)
                fitted = ImageOps.contain(
                    composed,
                    (avail_w, avail_h),
                    method=Image.Resampling.LANCZOS,
                )
                paste_x = cell_x + (cell_width - fitted.width) // 2
                # Bottom-align full-body views for consistent ground line; center face close-up
                if view_key == "face":
                    paste_y = cell_y + (cell_height - fitted.height) // 2
                else:
                    paste_y = cell_y + cell_height - inner_margin - fitted.height
                canvas.paste(fitted, (paste_x, paste_y))
        except Exception:
            # Leave cell neutral if a single image buffer cannot be decoded
            continue

    out = io.BytesIO()
    canvas.save(out, format="PNG", optimize=True)
    return out.getvalue()
