"""Light and dark theme: every colour exists in both, text stays readable, CSP unchanged."""

import re
from pathlib import Path

import pytest

CSS = (Path(__file__).parent.parent / "app/static/style.css").read_text()
NOT_A_COLOUR = {"--radius-s", "--radius-m", "--font"}


def tokens(selector: str) -> dict[str, str]:
    block = CSS[CSS.index(selector + " {") :]
    return dict(re.findall(r"(--[\w-]+):\s*([^;]+);", block[: block.index("}")]))


LIGHT = tokens(":root")
DARK = tokens(':root[data-theme="dark"]')


def luminance(colour: str) -> float:
    channels = [int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(one: str, two: str) -> float:
    """The WCAG contrast ratio, from 1 to 21."""
    high, low = sorted((luminance(one), luminance(two)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def test_dark_theme_gives_every_colour_a_value():
    assert set(DARK) == set(LIGHT) - NOT_A_COLOUR


@pytest.mark.parametrize("theme", [LIGHT, DARK], ids=["light", "dark"])
def test_text_is_readable_in_both_themes(theme):
    """WCAG AA: at least 4.5:1."""
    plain = ("--surface", "--canvas", "--quiet", "--empty", "--hover")
    pairs = [(text, back) for text in ("--ink", "--ink-2", "--slate") for back in plain]
    pairs += [("--cobalt", back) for back in ("--surface", "--canvas", "--quiet", "--empty")]
    pairs += [(f"--{s}", f"--{s}-tint") for s in ("pass", "fail", "wait", "none")]
    pairs += [("--cobalt", "--cobalt-tint"), ("--slate", "--none-tint"), ("--fail", "--surface"),
              ("--pass-ink", "--pass-tint"), ("--wait-ink", "--wait-tint"),
              ("--placeholder", "--surface")]  # fmt: skip
    low = {p: round(contrast(theme[p[0]], theme[p[1]]), 2) for p in pairs
           if contrast(theme[p[0]], theme[p[1]]) < 4.5}  # fmt: skip
    for fill in ("--button", "--button-hover", "--danger", "--danger-hover", "--closed"):
        if contrast("#ffffff", theme[fill]) < 4.5:
            low[fill] = round(contrast("#ffffff", theme[fill]), 2)
    assert low == {}


def test_dark_status_bars_stand_out():
    for fill in ("--pass-fill", "--fail-fill", "--wait-fill", "--none-fill"):
        assert contrast(DARK[fill], DARK["--surface"]) >= 3, fill


def test_rules_take_their_colours_from_the_theme():
    """A fixed colour in a rule would look the same in both themes, so only these may stay."""
    rules = CSS[CSS.index("* { box-sizing") :]
    fixed = set(re.findall(r"#[0-9a-fA-F]{3,8}\b|rgba?\([^)]*\)", rules))
    # white on filled buttons, the logo, and the "low priority" square
    assert fixed == {"#fff", "#3446c8", "#7b8bd8"}
    used = set(re.findall(r"var\((--[\w-]+)", CSS))
    assert used <= set(LIGHT), "undefined names"


@pytest.mark.parametrize("path", ["/", "/unlock", "/projects/999"])
def test_theme_is_set_before_the_page_is_drawn(app, path):
    client = app.test_client()  # a visitor: in Edit Mode /unlock only redirects
    response = client.get(path)
    html = response.get_data(as_text=True)
    script = re.search(r'<script src="/static/theme\.js"[^>]*>', html)
    assert script and "defer" not in script[0] and "async" not in script[0]
    assert script.start() < html.index('rel="stylesheet"')
    assert html.count("data-theme-toggle") == 1
    assert 'type="button" class="theme-toggle"' in html  # must never send a form
    assert response.headers["Content-Security-Policy"] == (
        "default-src 'self'; frame-ancestors 'none'"
    )
    assert client.get("/static/theme.js").status_code == 200
