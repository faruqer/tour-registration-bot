from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from config import CARD_TEMPLATE, CARDS_DIR, CONTACT_PHONE_1, CONTACT_PHONE_2

BRAND_BLUE = (41, 112, 166)
BRAND_BLUE_DARK = (30, 85, 130)


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = []
    if bold:
        candidates = [
            "C:/Windows/Fonts/segoeuib.ttf",
            "C:/Windows/Fonts/arialbd.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ]
    else:
        candidates = [
            "C:/Windows/Fonts/segoeui.ttf",
            "C:/Windows/Fonts/arial.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ]

    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size)

    return ImageFont.load_default()


def _wrap_text(text: str, font: ImageFont.FreeTypeFont | ImageFont.ImageFont, max_width: int) -> list[str]:
    words = text.split()
    if not words:
        return [text]

    lines: list[str] = []
    current = words[0]
    dummy = Image.new("RGB", (1, 1))
    draw = ImageDraw.Draw(dummy)

    for word in words[1:]:
        test = f"{current} {word}"
        if draw.textlength(test, font=font) <= max_width:
            current = test
        else:
            lines.append(current)
            current = word
    lines.append(current)
    return lines


def _draw_centered_text(
    draw: ImageDraw.ImageDraw,
    y: int,
    text: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    fill: tuple[int, int, int],
    canvas_width: int,
) -> None:
    text_width = draw.textlength(text, font=font)
    draw.text(((canvas_width - text_width) / 2, y), text, fill=fill, font=font)


def _draw_left_block(
    draw: ImageDraw.ImageDraw,
    x: int,
    start_y: int,
    lines: list[str],
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    fill: tuple[int, int, int],
    line_spacing: int,
) -> None:
    y = start_y
    for line in lines:
        draw.text((x, y), line, fill=fill, font=font)
        y += line_spacing


def _draw_right_block(
    draw: ImageDraw.ImageDraw,
    right_x: int,
    start_y: int,
    lines: list[str],
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    fill: tuple[int, int, int],
    line_spacing: int,
) -> None:
    y = start_y
    for line in lines:
        text_width = draw.textlength(line, font=font)
        draw.text((right_x - text_width, y), line, fill=fill, font=font)
        y += line_spacing


def generate_registration_card(
    registration_id: str,
    *,
    full_name: str,
    seat_number: int,
    destination: str = "",
) -> Path:
    if not CARD_TEMPLATE.exists():
        raise FileNotFoundError(f"Card template not found: {CARD_TEMPLATE}")

    CARDS_DIR.mkdir(parents=True, exist_ok=True)

    image = Image.open(CARD_TEMPLATE).convert("RGBA")
    width, height = image.size
    draw = ImageDraw.Draw(image)

    name_font = _load_font(52, bold=True)
    side_label_font = _load_font(24)
    side_value_font = _load_font(28, bold=True)
    seat_label_font = _load_font(30)
    seat_font = _load_font(96, bold=True)

    top_bar_height = 130
    side_margin = 48
    side_max_width = 300
    side_label_y = top_bar_height + 20
    side_value_y = top_bar_height + 54

    draw.rectangle((0, 0, width, top_bar_height), fill=(253, 249, 233, 210))

    name_lines = _wrap_text(full_name.upper(), name_font, width - 120)
    name_block_height = min(len(name_lines), 2) * 58
    name_y = max(28, (top_bar_height - name_block_height) // 2)
    for index, line in enumerate(name_lines[:2]):
        line_width = draw.textlength(line, font=name_font)
        draw.text(
            ((width - line_width) / 2, name_y + index * 58),
            line,
            fill=BRAND_BLUE_DARK,
            font=name_font,
        )

    if destination:
        dest_lines = _wrap_text(destination.upper(), side_value_font, side_max_width)

        _draw_left_block(
            draw,
            side_margin,
            side_label_y,
            ["DESTINATION"],
            side_label_font,
            BRAND_BLUE,
            30,
        )
        _draw_left_block(
            draw,
            side_margin,
            side_value_y,
            dest_lines[:3],
            side_value_font,
            BRAND_BLUE_DARK,
            34,
        )

    phone_lines = [phone for phone in (CONTACT_PHONE_1, CONTACT_PHONE_2) if phone.strip()]
    if phone_lines:
        _draw_right_block(
            draw,
            width - side_margin,
            side_label_y,
            ["CONTACT"],
            side_label_font,
            BRAND_BLUE,
            30,
        )
        _draw_right_block(
            draw,
            width - side_margin,
            side_value_y,
            phone_lines,
            side_value_font,
            BRAND_BLUE_DARK,
            34,
        )

    seat_text = str(seat_number)
    seat_label_y = height - 195
    seat_number_y = height - 138

    draw.rectangle(
        (0, seat_label_y - 20, width, height),
        fill=(253, 249, 233, 210),
    )
    _draw_centered_text(draw, seat_label_y, "SEAT NUMBER", seat_label_font, BRAND_BLUE, width)
    seat_width = draw.textlength(seat_text, font=seat_font)
    draw.text(
        ((width - seat_width) / 2, seat_number_y),
        seat_text,
        fill=BRAND_BLUE_DARK,
        font=seat_font,
    )

    output_path = CARDS_DIR / f"{registration_id}.png"
    image.convert("RGB").save(output_path, "PNG")
    return output_path
