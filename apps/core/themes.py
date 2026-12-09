"""Theme defaults, presets and colour helpers for the Appearance module."""

FONT_STACKS = {
    "inter": '"Inter", system-ui, -apple-system, "Segoe UI", Roboto, sans-serif',
    "system": 'system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif',
    "serif": 'Georgia, Cambria, "Times New Roman", Times, serif',
    "mono": '"JetBrains Mono", ui-monospace, "Cascadia Code", Consolas, monospace',
}

COLOR_KEYS = ("bg", "surface", "text", "text_secondary", "border", "accent")

DEFAULT_COLORS = {
    "dark": {
        "bg": "#0a192f",
        "surface": "#112240",
        "text": "#e6f1ff",
        "text_secondary": "#a8b2d1",
        "border": "#233554",
        "accent": "#64ffda",
    },
    "light": {
        "bg": "#f8fafc",
        "surface": "#ffffff",
        "text": "#0f172a",
        "text_secondary": "#334155",
        "border": "#d6dee8",
        "accent": "#0d7c66",
    },
}

# Accent presets: (label, dark-mode accent, light-mode accent). Light accents
# are darker so they keep readable contrast on a pale background.
ACCENT_PRESETS = [
    ("Mint", "#64ffda", "#0d7c66"),
    ("Sky", "#57cbff", "#0b6aa2"),
    ("Violet", "#c3a6ff", "#6d3fd1"),
    ("Amber", "#ffc56b", "#9a5b00"),
    ("Rose", "#ff8fab", "#b4234f"),
    ("Lime", "#b8f35f", "#4d7c0f"),
]

# Full palette presets for the dark theme background family.
BACKGROUND_PRESETS = [
    ("Navy", {"bg": "#0a192f", "surface": "#112240", "border": "#233554",
              "text": "#e6f1ff", "text_secondary": "#a8b2d1"}),
    ("Charcoal", {"bg": "#111315", "surface": "#1a1d21", "border": "#2b3037",
                  "text": "#f1f3f5", "text_secondary": "#adb5bd"}),
    ("Midnight", {"bg": "#0b1020", "surface": "#131a2e", "border": "#27304a",
                  "text": "#e8ecf8", "text_secondary": "#a3acc7"}),
]

STATUS_COLORS = {
    "dark": {"danger": "#ff6b81", "success": "#64ffda", "warning": "#ffd166"},
    "light": {"danger": "#c0263e", "success": "#0d7c66", "warning": "#9a6700"},
}


def hex_to_rgb(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def rgb_to_hex(rgb) -> str:
    return "#" + "".join(f"{max(0, min(255, round(c))):02x}" for c in rgb)


def blend(color_a: str, color_b: str, weight_a: float) -> str:
    a, b = hex_to_rgb(color_a), hex_to_rgb(color_b)
    return rgb_to_hex(tuple(a[i] * weight_a + b[i] * (1 - weight_a) for i in range(3)))


def relative_luminance(color: str) -> float:
    def channel(c: int) -> float:
        c = c / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = hex_to_rgb(color)
    return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)


def contrast_ratio(a: str, b: str) -> float:
    la, lb = relative_luminance(a), relative_luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def readable_on(color: str, dark: str = "#0b1220", light: str = "#ffffff") -> str:
    """Pick dark or light text, whichever contrasts better with `color`."""
    return dark if contrast_ratio(color, dark) >= contrast_ratio(color, light) else light


def rgba(color: str, alpha: float) -> str:
    r, g, b = hex_to_rgb(color)
    return f"rgba({r}, {g}, {b}, {alpha})"


def build_palette(colors: dict, mode: str) -> dict[str, str]:
    """Full CSS custom-property map for one mode from the six editable colours."""
    palette = {
        "--color-bg": colors["bg"],
        "--color-surface": colors["surface"],
        "--color-surface-2": blend(colors["surface"], colors["text"], 0.94),
        "--color-text": colors["text"],
        "--color-text-secondary": colors["text_secondary"],
        "--color-text-muted": blend(colors["text_secondary"], colors["bg"], 0.78),
        "--color-border": colors["border"],
        "--color-accent": colors["accent"],
        "--color-accent-contrast": readable_on(colors["accent"]),
        "--color-accent-tint": rgba(colors["accent"], 0.1),
        "--color-header-bg": rgba(colors["bg"], 0.86),
    }
    for key, value in STATUS_COLORS[mode].items():
        palette[f"--color-{key}"] = value
    return palette
