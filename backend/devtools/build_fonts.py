"""Rebuild the static fonts of the PDF reports from the web font of the frontend.

pip install fonttools brotli
python -m devtools.build_fonts
"""

from pathlib import Path

from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

ROOT = Path(__file__).parents[2]
SOURCE = ROOT / "frontend/node_modules/@fontsource-variable/atkinson-hyperlegible-next"
TARGET = ROOT / "backend/app/core/fonts"


def main() -> None:
    for name, weight in (("regular", 400), ("semibold", 600)):
        font = TTFont(SOURCE / "files/atkinson-hyperlegible-next-latin-wght-normal.woff2")
        # PDF text ignores OpenType features, so the aligned digits become the default ones.
        table = font["GSUB"].table
        aligned: dict[str, str] = {}
        for record in table.FeatureList.FeatureRecord:
            if record.FeatureTag == "tnum":
                for index in record.Feature.LookupListIndex:
                    for subtable in table.LookupList.Lookup[index].SubTable:
                        aligned |= getattr(subtable, "ExtSubTable", subtable).mapping
        for cmap in font["cmap"].tables:
            for digit in map(ord, "0123456789"):
                if digit in cmap.cmap:
                    cmap.cmap[digit] = aligned.get(cmap.cmap[digit], cmap.cmap[digit])
        instantiateVariableFont(font, {"wght": weight}, inplace=True)
        # Two fonts with one PostScript name would be taken for the same one inside a PDF.
        font["name"].setName(f"AtkinsonHyperlegibleNext-{name.title()}", 6, 3, 1, 0x409)
        font.flavor = None
        font.save(TARGET / f"{name}.ttf")
    (TARGET / "LICENSE.txt").write_text(
        (SOURCE / "LICENSE").read_text(encoding="utf-8"), encoding="utf-8", newline="\n"
    )


if __name__ == "__main__":
    main()
