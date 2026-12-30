#!/usr/bin/env python3
"""Make No Mistakes GTM banner: block letters with one colour per line. Python standard library only.

  python3 banner.py [pack] [--plain | --svg]
Packs: core, b2b-services, mobile-apps, innovation"""
import os, shutil, sys

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "glyphs")
FADE = [(255, 196, 140), (255, 166, 98), (247, 134, 62), (224, 98, 26), (186, 78, 20), (140, 60, 20)]
QUIET = (168, 153, 138)
PACKS = {
    "core": ("Go-to-market skills for Claude Code", "/gtm:start your-domain.com"),
    "b2b-services": ("Go-to-market for companies that sell expertise", "/gtm:start your-domain.com"),
    "mobile-apps": ("Go-to-market for consumer apps", "/gtm:start your-domain.com"),
    "innovation": ("Test new ventures inside a large company", '/gtm:start "your idea"'),
}

WORDS = {"core": ["make-no", "mistakes"], "b2b-services": ["b2b", "services"], "mobile-apps": ["mobile", "apps"],
         "innovation": ["innovation"]}


def letters(name):
    rows = open(os.path.join(HERE, name + ".txt"), encoding="utf-8").read().rstrip("\n").split("\n")
    width = max(map(len, rows))
    return [r.ljust(width) for r in rows]


def lines(pack, columns=80):
    """(text, colour or None) per line. Names wider than the terminal fall back to plain capitals."""
    tag, command = PACKS[pack]
    out = [] if pack == "core" else [("MAKE NO MISTAKES GTM", QUIET), ("", None)]
    for word in WORDS[pack]:
        block = letters(word)
        out += list(zip(block, FADE)) if len(block[0]) <= columns else [(word.replace("-", " ").upper(), FADE[3])]
    return out + [("", None), (tag, None), ("by Ryzo, open source", QUIET), ("", None), ("> " + command, FADE[2])]


def render(pack, colour, columns=80):
    paint = lambda t, c: "\x1b[38;2;%d;%d;%dm%s\x1b[0m" % (c + (t,)) if colour and c and t else t
    return "\n".join(paint(t.rstrip(), c) for t, c in lines(pack, columns))


BOX = {"═": "h", "║": "v", "╔": "rb", "╗": "lb", "╚": "rt", "╝": "lt"}


def svg(pack):
    """The same letters as an exact picture for GitHub, where text lines have gaps between them."""
    parts, y, width = [], 0, 0
    for name in WORDS[pack]:
        for row, colour in zip(letters(name), FADE):
            width = max(width, len(row) * 10)
            fill = "#%02x%02x%02x" % colour
            for x, ch in enumerate(row):
                X, Y = x * 10, y
                if ch == "█":
                    parts.append('<rect x="%d" y="%d" width="10" height="20" fill="%s" shape-rendering="crispEdges"/>' % (X, Y, fill))
                elif ch in BOX:
                    k, d = BOX[ch], ""
                    a, b, t, u = X + 3.5, X + 6.5, Y + 8, Y + 12
                    if k == "h": d = "M%g %gH%gM%g %gH%g" % (X, t, X + 10, X, u, X + 10)
                    elif k == "v": d = "M%g %gV%gM%g %gV%g" % (a, Y, Y + 20, b, Y, Y + 20)
                    elif k == "rb": d = "M%g %gH%gV%gM%g %gH%gV%g" % (X + 10, t, a, Y + 20, X + 10, u, b, Y + 20)
                    elif k == "lb": d = "M%g %gH%gV%gM%g %gH%gV%g" % (X, t, b, Y + 20, X, u, a, Y + 20)
                    elif k == "rt": d = "M%g %gV%gH%gM%g %gV%gH%g" % (a, Y, u, X + 10, b, Y, t, X + 10)
                    elif k == "lt": d = "M%g %gV%gH%gM%g %gV%gH%g" % (b, Y, u, X, a, Y, t, X)
                    parts.append('<path d="%s" fill="none" stroke="%s" stroke-width="1.2"/>' % (d, fill))
            y += 20
    label = "Make No Mistakes GTM" + ("" if pack == "core" else ": " + pack.replace("-", " "))
    return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="-30 -30 %d %d" preserveAspectRatio="xMinYMid meet" role="img" aria-label="%s"><rect x="-30" y="-30" width="100%%" height="100%%" rx="14" fill="#1b1816"/>%s</svg>' % (width + 60, y + 60, label, "".join(parts))


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    pack = args[0] if args else "core"
    if pack not in PACKS:
        sys.exit("Unknown pack: %s. Choose from: %s" % (pack, ", ".join(PACKS)))
    if "--svg" in sys.argv:
        print(svg(pack))
    else:
        colour = "--plain" not in sys.argv and sys.stdout.isatty() and "NO_COLOR" not in os.environ
        print("\n" + render(pack, colour, shutil.get_terminal_size().columns) + "\n")
