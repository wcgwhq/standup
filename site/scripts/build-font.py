# /// script
# requires-python = ">=3.9"
# dependencies = ["fonttools==4.69.1", "brotli==1.2.1"]
# ///
"""Builds Standup's brand face from Allo (SIL Open Font License, https://allo.joshpuckett.me).

    uv run site/scripts/build-font.py path/to/Allo-1.2.4/fonts/webfonts/AlloVariable.woff2

Writes the same file to the site and to the plugin, so every surface draws the same letters:
site/src/fonts/allo.woff2 and plugin/skills/standup/app/fonts/allo.woff2.

The setting is baked into the glyphs, not left to CSS: canvas text (page-on-glass.ts, the Wrapped
posters' measurements) cannot use font-feature-settings. Optical size stays a live axis.
"""
import io
import os
import sys

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

ROUNDNESS = 25  # 0 sharp, 50 Allo's default, 100 round
WEIGHTS = (300, 800)
FEATURES = ("ss01", "ss03", "ss05")  # single-story a; open 4, 6, 9; round dots
LATIN = (
    "U+0000-024F,U+0259,U+02B0-02FF,U+1E00-1EFF,U+2000-206F,U+20A0-20CF,U+2100-214F,"
    "U+2190-21FF,U+2200-22FF,U+2300-23FF,U+25A0-25FF,U+2600-27BF,U+FEFF,U+FFFD"
)
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = ("site/src/fonts/allo.woff2", "plugin/skills/standup/app/fonts/allo.woff2")


def single(st):
    return getattr(getattr(st, "ExtSubTable", st), "mapping", None)


def bake(font):
    """Points the cmap at each feature's alternates, and teaches the other single
    substitutions (tabular figures, case, superscripts) the alternates too."""
    gsub = font["GSUB"].table
    alt, used = {}, set()
    for rec in gsub.FeatureList.FeatureRecord:
        if rec.FeatureTag in FEATURES:
            for i in rec.Feature.LookupListIndex:
                used.add(i)
                for st in gsub.LookupList.Lookup[i].SubTable:
                    alt.update(single(st) or {})
    for i, lookup in enumerate(gsub.LookupList.Lookup):
        if i not in used:
            for st in lookup.SubTable:
                m = single(st)
                for k, v in list((m or {}).items()):
                    if k in alt and alt[k] not in m:
                        m[alt[k]] = alt.get(v, v)
    for table in font["cmap"].tables:
        for cp, name in list(table.cmap.items()):
            if name in alt:
                table.cmap[cp] = alt[name]


def main(src):
    font = instancer.instantiateVariableFont(TTFont(src, lazy=False, recalcTimestamp=False), {"ROND": ROUNDNESS, "wght": WEIGHTS})
    buf = io.BytesIO()
    font.flavor = None
    font.save(buf)
    buf.seek(0)
    font = TTFont(buf, lazy=False, recalcTimestamp=False)  # reloaded: the subsetter trips on the instancer's lazy tables
    bake(font)
    opts = subset.Options()
    opts.flavor = "woff2"
    opts.layout_features = ["*"]
    opts.name_IDs = ["*"]
    opts.notdef_outline = True
    sub = subset.Subsetter(opts)
    sub.populate(unicodes=subset.parse_unicodes(LATIN))
    sub.subset(font)
    font.flavor = "woff2"
    out = io.BytesIO()
    font.save(out)
    for rel in OUT:
        with open(os.path.join(ROOT, rel), "wb") as fh:
            fh.write(out.getvalue())
        print(rel, len(out.getvalue()) // 1024, "KB")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
