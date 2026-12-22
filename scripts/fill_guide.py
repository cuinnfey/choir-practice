#!/usr/bin/env python3
"""Fill the three owner-only values from docs/guide_values.txt into the install guide.

    fill_guide.py <values file> <guide template> <output>

values file: three lines, `help=...` (who she calls and the phone number), `gave=...` (who gave her the
app), `photo=...` (who gets a phone photo). A value that is empty or still contains `____` is a blank.
A blank stops the build (exit 1) unless ALLOW_BLANKS=1, which is for rehearsal builds only: the guide
then keeps a line of underscores to write on by hand.
"""
import os
import sys

KEYS = ("help", "gave", "photo")


def read_values(path):
    vals = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                vals[k.strip()] = v.strip()
    return vals


def fill(text, vals, allow_blanks):
    blanks = [k for k in KEYS if not vals.get(k) or "____" in vals[k]]
    if blanks and not allow_blanks:
        raise SystemExit("Release build refused: fill in " + ", ".join(blanks) +
                         " in docs/guide_values.txt (or set ALLOW_BLANKS=1 for a rehearsal build).")
    for k in KEYS:
        v = "____________________" if k in blanks else vals[k]
        text = text.replace("{{" + k.upper() + "}}", v.replace("&", "&amp;").replace("<", "&lt;"))
    if "{{" in text:
        raise SystemExit("The guide still has an unfilled {{...}} marker.")
    return text, blanks


def main(argv):
    values, template, out = argv[1:4]
    with open(template, encoding="utf-8") as f:
        text, blanks = fill(f.read(), read_values(values), os.environ.get("ALLOW_BLANKS") == "1")
    with open(out, "w", encoding="utf-8") as f:
        f.write(text)
    print("guide written:", out, "(BLANK values left: " + ", ".join(blanks) + ")" if blanks else "(all 3 values filled)")


if __name__ == "__main__":
    main(sys.argv)
