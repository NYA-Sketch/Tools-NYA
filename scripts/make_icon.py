from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
MASTER = 1024


def _lerp_color(
    start: tuple[int, int, int], end: tuple[int, int, int], amount: float
) -> tuple[int, int, int]:
    return tuple(round(start[index] + (end[index] - start[index]) * amount) for index in range(3))


def _gradient(size: int, start: tuple[int, int, int], end: tuple[int, int, int]) -> Image.Image:
    work = 512
    small = Image.new("RGB", (work, work))
    pixels = small.load()
    for y in range(work):
        for x in range(work):
            amount = (x + y) / (2 * (work - 1))
            pixels[x, y] = _lerp_color(start, end, amount)
    return small.resize((size, size), Image.Resampling.BICUBIC)


def build_icon() -> Image.Image:
    foreground = (30, 64, 175)
    background = (13, 148, 136)
    icon = Image.new("RGBA", (MASTER, MASTER), (0, 0, 0, 0))
    mask = Image.new("L", (MASTER, MASTER), 0)
    ImageDraw.Draw(mask).rounded_rectangle((36, 36, MASTER - 36, MASTER - 36), radius=222, fill=255)
    base = _gradient(MASTER, foreground, background).convert("RGBA")
    icon.paste(base, (0, 0), mask)
    glow = Image.new("RGBA", (MASTER, MASTER), (0, 0, 0, 0))
    glow_draw = ImageDraw.Draw(glow)
    glow_draw.ellipse((590, -180, 1260, 490), fill=(255, 255, 255, 26))
    glow_draw.ellipse((-260, 610, 360, 1230), fill=(125, 211, 252, 32))
    icon.alpha_composite(glow)
    back_sheet = Image.new("RGBA", (MASTER, MASTER), (0, 0, 0, 0))
    back_draw = ImageDraw.Draw(back_sheet)
    back_draw.rounded_rectangle(
        (354, 138, 820, 720),
        radius=58,
        fill=(255, 255, 255, 76),
        outline=(255, 255, 255, 55),
        width=4,
    )
    back_sheet = back_sheet.rotate(9, resample=Image.Resampling.BICUBIC, center=(580, 430))
    icon.alpha_composite(back_sheet)
    middle_sheet = Image.new("RGBA", (MASTER, MASTER), (0, 0, 0, 0))
    middle_draw = ImageDraw.Draw(middle_sheet)
    middle_draw.rounded_rectangle((300, 166, 756, 754), radius=58, fill=(255, 255, 255, 120))
    middle_sheet = middle_sheet.rotate(4, resample=Image.Resampling.BICUBIC, center=(528, 460))
    icon.alpha_composite(middle_sheet)
    shadow = Image.new("RGBA", (MASTER, MASTER), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle((208, 218, 690, 844), radius=60, fill=(8, 30, 56, 110))
    shadow = shadow.filter(ImageFilter.GaussianBlur(26))
    icon.alpha_composite(shadow)
    card = Image.new("RGBA", (MASTER, MASTER), (0, 0, 0, 0))
    card_draw = ImageDraw.Draw(card)
    card_draw.rounded_rectangle((202, 170, 684, 808), radius=58, fill=(255, 255, 255, 255))
    card_draw.rounded_rectangle((262, 236, 360, 266), radius=15, fill=(37, 99, 235, 255))
    card_draw.ellipse((262, 326, 302, 366), fill=(245, 158, 11, 255))
    card_draw.rounded_rectangle((326, 315, 606, 357), radius=21, fill=(30, 64, 175, 255))
    card_draw.rounded_rectangle((262, 424, 592, 456), radius=16, fill=(191, 219, 254, 255))
    card_draw.rounded_rectangle((262, 504, 502, 536), radius=16, fill=(219, 234, 254, 255))
    card_draw.rounded_rectangle((262, 584, 558, 616), radius=16, fill=(219, 234, 254, 255))
    icon.alpha_composite(card)
    badge_center = (812, 800)
    badge_radius = 180
    badge_shadow = Image.new("RGBA", (MASTER, MASTER), (0, 0, 0, 0))
    ImageDraw.Draw(badge_shadow).ellipse(
        (
            badge_center[0] - badge_radius,
            badge_center[1] - badge_radius + 18,
            badge_center[0] + badge_radius,
            badge_center[1] + badge_radius + 18,
        ),
        fill=(8, 30, 56, 125),
    )
    badge_shadow = badge_shadow.filter(ImageFilter.GaussianBlur(22))
    icon.alpha_composite(badge_shadow)
    badge = Image.new("RGBA", (MASTER, MASTER), (0, 0, 0, 0))
    badge_draw = ImageDraw.Draw(badge)
    badge_draw.ellipse(
        (
            badge_center[0] - badge_radius - 14,
            badge_center[1] - badge_radius - 14,
            badge_center[0] + badge_radius + 14,
            badge_center[1] + badge_radius + 14,
        ),
        fill=(255, 255, 255, 245),
    )
    badge_draw.ellipse(
        (
            badge_center[0] - badge_radius,
            badge_center[1] - badge_radius,
            badge_center[0] + badge_radius,
            badge_center[1] + badge_radius,
        ),
        fill=(245, 158, 11, 255),
    )
    arrow_y = badge_center[1] + 2
    shaft_width = 48
    shaft_left = badge_center[0] - 86
    shaft_right = badge_center[0] + 44
    badge_draw.line(
        (shaft_left, arrow_y, shaft_right, arrow_y), fill=(255, 255, 255, 255), width=shaft_width
    )
    radius = shaft_width // 2
    for point_x in (shaft_left, shaft_right):
        badge_draw.ellipse(
            (point_x - radius, arrow_y - radius, point_x + radius, arrow_y + radius),
            fill=(255, 255, 255, 255),
        )
    badge_draw.polygon(
        [
            (badge_center[0] + 8, arrow_y - 88),
            (badge_center[0] + 112, arrow_y),
            (badge_center[0] + 8, arrow_y + 88),
            (badge_center[0] + 56, arrow_y),
        ],
        fill=(255, 255, 255, 255),
    )
    icon.alpha_composite(badge)
    alpha = ImageChops.multiply(icon.getchannel("A"), mask)
    icon.putalpha(alpha)
    return icon


def main() -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    icon = build_icon()
    icon_512 = icon.resize((512, 512), Image.Resampling.LANCZOS)
    icon_256 = icon.resize((256, 256), Image.Resampling.LANCZOS)
    icon_512.save(ASSETS / "app.png")
    icon.resize((48, 48), Image.Resampling.LANCZOS).save(ASSETS / "logo.png")
    icon_256.save(
        ASSETS / "app.ico",
        format="ICO",
        sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (24, 24), (16, 16)],
    )
    print(f"Wrote {ASSETS / 'app.ico'}")
    print(f"Wrote {ASSETS / 'app.png'}")
    print(f"Wrote {ASSETS / 'logo.png'}")


if __name__ == "__main__":
    main()
