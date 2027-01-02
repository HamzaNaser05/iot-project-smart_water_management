"""Build docs/report.docx (Word) from docs/report.md, in the same look as report.pdf.

pandoc does the conversion; this script then sets the styles, tables, page size and page numbers.
Usage:  python3 scripts/build_docx.py        (needs pandoc; standard library only)
"""
import re
import struct
import subprocess
import tempfile
import zipfile
from pathlib import Path

DOCS = Path(__file__).resolve().parent.parent / "docs"
BLUE, GREY = "0B4F6C", "52606D"
TEXT_W = 10091                      # A4 width minus 16 mm margins, in twips (1/1440 inch)
MAX_W_MM, MAX_H_MM = 178, 120       # largest picture, as in print.css

LUA = r"""
local page_break = pandoc.RawBlock('openxml', '<w:p><w:r><w:br w:type="page"/></w:r></w:p>')
function Div(el)
  if (el.attributes.style or ''):match('page%-break%-before') then return page_break end
  if el.classes:includes('cover') then
    return el:walk({ Table = function(t) t.head = pandoc.TableHead({}) return t end })
  end
end
function Span(el)
  if el.classes:includes('todo') then
    return pandoc.RawInline('openxml', '<w:r><w:rPr><w:b/><w:color w:val="8A5A00"/><w:shd w:val="clear" w:color="auto" '
      .. 'w:fill="FFF3C4"/></w:rPr><w:t>' .. pandoc.utils.stringify(el) .. '</w:t></w:r>')
  end
end
"""


def image_width(match):
    """Replace {width=100%} by the width that keeps a tall picture under MAX_H_MM."""
    w, h = struct.unpack(">II", (DOCS / match[1]).read_bytes()[16:24])
    return f"]({match[1]}){{width={min(MAX_W_MM, MAX_H_MM * w / h):.0f}mm}}"


def style(styles, sid, ppr="", rpr="", based="Normal", kind="paragraph"):
    """Replace the formatting of one style; its name and links stay."""
    pattern = re.compile(rf'(<w:style [^>]*w:styleId="{sid}".*?)(</w:style>)', re.S)
    assert pattern.search(styles), sid

    def fix(m):
        head = re.sub(r"<w:(pPr|rPr)>.*?</w:\1>", "", m[1], flags=re.S)
        head = re.sub(r'<w:basedOn w:val="[^"]*" ?/>', f'<w:basedOn w:val="{based}"/>', head) if based else head
        return head + (f"<w:pPr>{ppr}</w:pPr>" if ppr else "") + (f"<w:rPr>{rpr}</w:rPr>" if rpr else "") + m[2]
    return pattern.sub(fix, styles, count=1)


def font(name, pt, extra="", color=None):
    return (f'<w:rFonts w:ascii="{name}" w:hAnsi="{name}" w:eastAsia="{name}" w:cs="{name}"/>{extra}'
            + (f'<w:color w:val="{color}"/>' if color else "") + f'<w:sz w:val="{round(pt * 2)}"/><w:szCs w:val="{round(pt * 2)}"/>')


def space(before, after, line=None):
    return f'<w:spacing w:before="{before}" w:after="{after}"' + (f' w:line="{line}" w:lineRule="auto"' if line else "") + "/>"


def fix_styles(s):
    s = re.sub(r"<w:rPrDefault>.*?</w:rPrDefault>",
               f'<w:rPrDefault><w:rPr>{font("Arial", 10.5)}<w:lang w:val="en-GB"/></w:rPr></w:rPrDefault>', s, flags=re.S)
    s = re.sub(r"<w:tblStylePr.*?</w:tblStylePr>", "", s, flags=re.S)        # header look is set per table
    s = re.sub(r'<w:style [^>]*w:styleId="Abstract(Title)?".*?</w:style>', "", s, flags=re.S)   # unused, malformed in pandoc
    s = style(s, "BodyText", space(80, 80, 264))
    s = style(s, "FirstParagraph", based="BodyText")
    s = style(s, "Compact", space(20, 20, 252), based="BodyText")
    s = style(s, "Title", f'<w:keepNext/>{space(2600, 120)}<w:jc w:val="center"/>', font("Arial", 30, "<w:b/>", BLUE))
    s = style(s, "Subtitle", f'{space(0, 900)}<w:jc w:val="center"/>', font("Arial", 14, color=GREY))
    s = style(s, "Heading1", f'<w:keepNext/><w:keepLines/><w:pBdr><w:bottom w:val="single" w:sz="12" w:space="2" '
              f'w:color="{BLUE}"/></w:pBdr>{space(360, 120)}<w:outlineLvl w:val="0"/>', font("Arial", 16, "<w:b/>", BLUE))
    s = style(s, "Heading2", f'<w:keepNext/><w:keepLines/>{space(240, 80)}<w:outlineLvl w:val="1"/>',
              font("Arial", 12.5, "<w:b/>", BLUE))
    s = style(s, "Figure", f'{space(120, 40)}<w:jc w:val="center"/>')
    s = style(s, "CaptionedFigure", "<w:keepNext/>", based="Figure")
    s = style(s, "ImageCaption", f'{space(0, 160)}<w:jc w:val="center"/>', font("Arial", 9, color=GREY))
    s = style(s, "SourceCode", f'<w:keepLines/><w:pBdr><w:left w:val="single" w:sz="18" w:space="6" w:color="{BLUE}"/></w:pBdr>'
              f'<w:shd w:val="clear" w:color="auto" w:fill="F5F7FA"/>{space(80, 120)}<w:ind w:left="160"/>', font("Courier New", 7.5))
    return style(s, "VerbatimChar", rpr=font("Courier New", 9.5), based="DefaultParagraphFont")


def fix_table(m):
    """Fixed widths (Word, Google Docs and LibreOffice agree), borders, shaded header, rows that do not split."""
    t, cover = m[0], "<w:tblHeader" not in m[0]
    grid = [int(w) for w in re.findall(r'<w:gridCol w:w="(\d+)"', t)]
    total = 7600 if cover else TEXT_W
    widths = [2600, total - 2600] if cover else [round(g * total / sum(grid)) for g in grid]
    if not cover:                       # narrow columns ("#", "Result") must still fit their text
        names = ["".join(re.findall(r"<w:t[ >][^<]*", c)) for c in re.findall(r"<w:tc>.*?</w:tc>", t, re.S)[:len(grid)]]
        small = {i: 540 if n.endswith("#") else 800 for i, n in enumerate(names) if n.endswith(("#", "Result"))}
        rest = sum(g for i, g in enumerate(grid) if i not in small)
        widths = [small.get(i) or round(g * (total - sum(small.values())) / rest) for i, g in enumerate(grid)]
    widest = widths.index(max(widths))
    widths[widest] += total - sum(widths)
    line = 'w:val="nil"' if cover else 'w:val="single" w:sz="4" w:space="0" w:color="CBD2D9"'
    borders = "".join(f"<w:{e} {line}/>" for e in ("top", "left", "bottom", "right", "insideH", "insideV"))
    pad = 120 if cover else 50
    head = (f'<w:tblPr><w:tblStyle w:val="Table"/><w:tblW w:w="{total}" w:type="dxa"/>' + ('<w:jc w:val="center"/>' if cover else "")
            + f'<w:tblBorders>{borders}</w:tblBorders><w:tblLayout w:type="fixed"/><w:tblCellMar>'
            f'<w:top w:w="{pad}" w:type="dxa"/><w:left w:w="100" w:type="dxa"/><w:bottom w:w="{pad}" w:type="dxa"/>'
            f'<w:right w:w="100" w:type="dxa"/></w:tblCellMar><w:tblLook w:val="0020" w:firstRow="1"/></w:tblPr><w:tblGrid>'
            + "".join(f'<w:gridCol w:w="{w}"/>' for w in widths) + "</w:tblGrid>")
    rows = []
    for row in re.findall(r"<w:tr>.*?</w:tr>", t, re.S):
        is_head = "<w:tblHeader" in row
        cells = re.findall(r"<w:tc>.*?</w:tc>", row, re.S)
        assert len(cells) == len(widths), "merged cells are not supported"
        out = "<w:tr><w:trPr><w:cantSplit/>" + ("<w:tblHeader/>" if is_head else "") + "</w:trPr>"
        for cell, w in zip(cells, widths):
            shade = '<w:shd w:val="clear" w:color="auto" w:fill="E4EDF3"/>' if is_head else ""
            cell = re.sub(r"<w:tcPr ?/>|<w:tcPr>.*?</w:tcPr>", "", cell, flags=re.S)
            cell = cell.replace("<w:tc>", f'<w:tc><w:tcPr><w:tcW w:w="{w}" w:type="dxa"/>{shade}</w:tcPr>', 1)
            size = 23 if cover else 17          # half points
            extra = ("<w:b/>" if is_head else "") + f'<w:sz w:val="{size}"/><w:szCs w:val="{size}"/>'

            def run(r):
                inner = (r[2] or "")
                if is_head:
                    inner = inner.replace("<w:b />", "").replace("<w:bCs />", "")
                return f"<w:r><w:rPr>{inner}{extra}</w:rPr>"
            cell = re.sub(r"<w:r>(<w:rPr>(.*?)</w:rPr>)?", run, cell, flags=re.S)
            out += cell
        rows.append(out + "</w:tr>")
    after = '<w:p><w:r><w:br w:type="page"/></w:r></w:p>' if cover else '<w:p><w:pPr><w:spacing w:before="0" w:after="60" w:line="120" w:lineRule="exact"/></w:pPr></w:p>'
    return head.join(["<w:tbl>", ""]) + "".join(rows) + "</w:tbl>" + after


def fix_document(d):
    d = re.sub(r"<w:pPr>((?:(?!</w:pPr>).)+?)(<w:pStyle [^>]*>)", r"<w:pPr>\2\1", d, flags=re.S)   # schema order
    # keep the sentence that introduces a code block on the same page as the code
    parts = re.split(r"(?=<w:p>)", d)
    for i in range(len(parts) - 1):
        if '"SourceCode"' in parts[i + 1][:80] and '"SourceCode"' not in parts[i]:
            parts[i] = re.sub(r"(<w:pStyle [^>]*>)", r"\1<w:keepNext/>", parts[i], count=1)
    d = "".join(parts)
    d = re.sub(r"<w:tbl>.*?</w:tbl>", fix_table, d, flags=re.S)
    section = ('<w:sectPr><w:footerReference w:type="default" r:id="rIdFooter"/><w:pgSz w:w="11906" w:h="16838"/>'
               '<w:pgMar w:top="1021" w:right="907" w:bottom="1021" w:left="907" w:header="567" w:footer="454" w:gutter="0"/>'
               "<w:titlePg/></w:sectPr>")          # titlePg: no page number on the cover
    d, n = re.subn(r"<w:sectPr ?/>|<w:sectPr>.*?</w:sectPr>", section, d, flags=re.S)
    assert n == 1
    return d


FOOTER = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:ftr xmlns:w="http://schemas.openxmlformats.org/'
          'wordprocessingml/2006/main"><w:p><w:pPr><w:jc w:val="right"/></w:pPr><w:r><w:rPr><w:color w:val="52606D"/><w:sz w:val="17"/>'
          '</w:rPr><w:t xml:space="preserve">Smart Water Management  ·  </w:t></w:r><w:r><w:rPr><w:color w:val="52606D"/><w:sz w:val="17"/></w:rPr>'
          '<w:fldChar w:fldCharType="begin"/></w:r><w:r><w:rPr><w:color w:val="52606D"/><w:sz w:val="17"/></w:rPr><w:instrText xml:space="preserve"> PAGE </w:instrText></w:r>'
          '<w:r><w:rPr><w:color w:val="52606D"/><w:sz w:val="17"/></w:rPr><w:fldChar w:fldCharType="separate"/></w:r><w:r><w:rPr><w:color w:val="52606D"/><w:sz w:val="17"/></w:rPr><w:t>2</w:t></w:r>'
          '<w:r><w:fldChar w:fldCharType="end"/></w:r></w:p></w:ftr>')


def main():
    md = re.sub(r"\]\(([^)]+\.png)\)\{width=100%\}", image_width, (DOCS / "report.md").read_text())
    with tempfile.TemporaryDirectory() as tmp:
        lua, raw = Path(tmp, "f.lua"), Path(tmp, "raw.docx")
        lua.write_text(LUA)
        subprocess.run(["pandoc", "-f", "markdown", "--resource-path", str(DOCS), "--lua-filter", str(lua), "-o", str(raw)],
                       input=md.encode(), check=True)
        out = DOCS / "report.docx"
        with zipfile.ZipFile(raw) as zin, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zout:
            for name in (n for n in zin.namelist() if not n.endswith("/")):
                data = zin.read(name)
                if name == "word/document.xml":
                    data = fix_document(data.decode()).encode()
                elif name == "word/styles.xml":
                    data = fix_styles(data.decode()).encode()
                elif name == "word/_rels/document.xml.rels":
                    data = data.replace(b"</Relationships>", b'<Relationship Id="rIdFooter" Type="http://schemas.openxmlformats.org/'
                                        b'officeDocument/2006/relationships/footer" Target="footer1.xml"/></Relationships>')
                elif name == "[Content_Types].xml":
                    data = data.replace(b"</Types>", b'<Default Extension="png" ContentType="image/png"/>'
                                        b'<Override PartName="/word/footer1.xml" ContentType="application/vnd.'
                                        b'openxmlformats-officedocument.wordprocessingml.footer+xml"/></Types>')
                zout.writestr(name, data)
            zout.writestr("word/footer1.xml", FOOTER)
    print(f"report.docx created ({out.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
