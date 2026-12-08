from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont


SIZE = 144

WHITE = "#FFFFFF"
MUTED = "#BFC4CC"
DARK = "#292C34"

P1_COLOR = "#193B57"
P2_COLOR = "#5B2936"

P1_DISPLAY = "#102638"
P2_DISPLAY = "#351923"

LOSERS_ACTIVE = "#71501D"
LOSERS_INACTIVE = "#292C34"

ROUND_COLOR = "#244638"

ERROR_COLOR = "#57232A"
CLEAR_COLOR = "#55431E"
SUBMIT_COLOR = "#244C38"


@lru_cache(maxsize=128)
def get_font(size, bold=False):
    candidates = (
        [
            "DejaVuSans-Bold.ttf",
            "LiberationSans-Bold.ttf",
        ]
        if bold
        else [
            "DejaVuSans.ttf",
            "LiberationSans-Regular.ttf",
        ]
    )

    for candidate in candidates:
        try:
            return ImageFont.truetype(
                candidate,
                size,
            )

        except OSError:
            continue

    try:
        return ImageFont.load_default(
            size=size
        )

    except TypeError:
        return ImageFont.load_default()


def canvas(background):
    return Image.new(
        "RGBA",
        (SIZE, SIZE),
        background,
    )


def fit_font(
    draw,
    text,
    max_size,
    min_size,
    max_width,
    bold=False,
):
    for size in range(
        max_size,
        min_size - 1,
        -1,
    ):
        font = get_font(size, bold)

        if draw.textlength(
            text,
            font=font,
        ) <= max_width:
            return font

    return get_font(min_size, bold)


def centered_text(
    draw,
    text,
    y,
    size,
    color=WHITE,
    bold=False,
    min_size=None,
):
    text = str(text or "")

    if not text:
        return

    if min_size is None:
        min_size = size

    font = fit_font(
        draw,
        text,
        size,
        min_size,
        SIZE - 12,
        bold,
    )

    if draw.textlength(
        text,
        font=font,
    ) > SIZE - 12:
        shortened = text

        while shortened and draw.textlength(
            shortened + "…",
            font=font,
        ) > SIZE - 12:
            shortened = shortened[:-1]

        text = shortened + "…"

    draw.text(
        (SIZE / 2, y),
        text,
        fill=color,
        font=font,
        anchor="mm",
    )


def score_adjustment(side, increment):
    background = (
        P1_COLOR if side == "p1"
        else P2_COLOR
    )

    image = canvas(background)
    draw = ImageDraw.Draw(image)

    draw.line(
        (43, 72, 101, 72),
        fill=WHITE,
        width=9,
    )

    if increment:
        draw.line(
            (72, 43, 72, 101),
            fill=WHITE,
            width=9,
        )

    centered_text(
        draw,
        side.upper(),
        127,
        15,
        MUTED,
    )

    return image


def player_display(side, player):
    background = (
        P1_DISPLAY if side == "p1"
        else P2_DISPLAY
    )

    image = canvas(background)
    draw = ImageDraw.Draw(image)

    centered_text(
        draw,
        player.get("teamName", ""),
        18,
        15,
        MUTED,
        min_size=9,
    )

    centered_text(
        draw,
        player.get("playerName", ""),
        45,
        20,
        WHITE,
        bold=True,
        min_size=10,
    )

    score = player.get("score", 0)

    if score is None:
        score = 0

    centered_text(
        draw,
        str(score),
        100,
        62,
        WHITE,
        bold=True,
        min_size=30,
    )

    return image


def losers_display(side, active):
    background = (
        LOSERS_ACTIVE if active
        else LOSERS_INACTIVE
    )

    image = canvas(background)
    draw = ImageDraw.Draw(image)

    accent = (
        "#FFE0A1" if active
        else "#9296A0"
    )

    centered_text(
        draw,
        "L",
        53,
        54,
        accent,
        bold=True,
    )

    centered_text(
        draw,
        f"{side.upper()} Losers",
        105,
        17,
        WHITE,
        min_size=12,
    )

    centered_text(
        draw,
        "ON" if active else "OFF",
        127,
        13,
        accent,
    )

    return image


def round_display(game):
    image = canvas(ROUND_COLOR)
    draw = ImageDraw.Draw(image)

    centered_text(
        draw,
        "ROUND",
        19,
        16,
        "#A9DFBF",
    )

    centered_text(
        draw,
        game.get(
            "round_abbreviation",
            "—",
        ),
        70,
        48,
        WHITE,
        bold=True,
        min_size=16,
    )

    centered_text(
        draw,
        str(
            game.get("id") or ""
        ).upper(),
        123,
        19,
        "#A9DFBF",
        min_size=10,
    )

    return image


def static_button(
    title,
    symbol=None,
    background=DARK,
):
    image = canvas(background)
    draw = ImageDraw.Draw(image)

    if symbol:
        centered_text(
            draw,
            symbol,
            48,
            43,
            WHITE,
            bold=True,
            min_size=22,
        )

        y = 96

    else:
        y = 60

    for line in title.split("\n"):
        centered_text(
            draw,
            line,
            y,
            19,
            WHITE,
            bold=True,
            min_size=12,
        )

        y += 23

    return image


def offline_display():
    image = canvas(ERROR_COLOR)
    draw = ImageDraw.Draw(image)

    centered_text(
        draw,
        "!",
        50,
        55,
        WHITE,
        bold=True,
    )

    centered_text(
        draw,
        "OFFLINE",
        110,
        21,
        WHITE,
        bold=True,
    )

    return image


def loading_display():
    image = canvas(DARK)
    draw = ImageDraw.Draw(image)

    centered_text(
        draw,
        "...",
        55,
        45,
        MUTED,
        bold=True,
    )

    centered_text(
        draw,
        "Loading",
        107,
        18,
        MUTED,
    )

    return image