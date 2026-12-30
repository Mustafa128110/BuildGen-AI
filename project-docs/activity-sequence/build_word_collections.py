"""Create separate Word collections from the current diagram manifest and PNGs."""
from pathlib import Path
import json

from PIL import Image
from docx import Document
from docx.enum.section import WD_SECTION_START, WD_ORIENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

ROOT = Path(__file__).resolve().parent
MANIFEST = json.loads((ROOT / 'diagram-manifest.json').read_text(encoding='utf-8'))


def set_font(style, size, bold=False):
    style.font.name = 'Times New Roman'
    style.font.size = Pt(size)
    style.font.bold = bold
    style.font.color.rgb = RGBColor(0, 0, 0)
    rpr = style.element.get_or_add_rPr()
    fonts = rpr.find(qn('w:rFonts'))
    if fonts is None:
        fonts = OxmlElement('w:rFonts')
        rpr.insert(0, fonts)
    for key in list(fonts.attrib):
        if key.endswith('Theme'):
            del fonts.attrib[key]
    for key in ['ascii', 'hAnsi', 'eastAsia', 'cs']:
        fonts.set(qn('w:' + key), 'Times New Roman')


def build(prefix, kind):
    selected = [d for d in MANIFEST if d['id'].startswith(prefix)]
    doc = Document()
    for name, size, bold in [('Normal', 12, False), ('Heading 1', 15, True),
                             ('Header', 12, True), ('Footer', 10, False),
                             ('Caption', 10, False)]:
        set_font(doc.styles[name], size, bold)
    normal = doc.styles['Normal'].paragraph_format
    normal.line_spacing = 1.1
    normal.space_after = Pt(6)
    normal.space_before = Pt(0)
    heading = doc.styles['Heading 1'].paragraph_format
    heading.space_before = Pt(0)
    heading.space_after = Pt(6)
    heading.keep_with_next = True

    doc.core_properties.title = f'BuildGen {kind} Diagrams'
    doc.core_properties.subject = f'All {len(selected)} current {kind.lower()} diagrams'
    doc.core_properties.author = 'BuildGen project documentation'
    doc.core_properties.comments = 'Diagrams follow the updated SRS and proposal baseline. Embedded images; titles and captions are editable.'
    records = []
    for index, d in enumerate(selected):
        section = doc.sections[0] if index == 0 else doc.add_section(WD_SECTION_START.NEW_PAGE)
        path = ROOT / 'png' / (d['stem'] + '.png')
        with Image.open(path) as im:
            pixels_w, pixels_h = im.size
        logical_w, logical_h = pixels_w / 1.875, pixels_h / 1.875
        # Word limits each page dimension to 22 inches. Keep a margin below it,
        # retain aspect ratio, and reserve space for editable text and section marks.
        maximum = 21.5 * 72
        scale = min(0.80, (maximum - 144) / logical_w,
                    (maximum - 144 - 120) / logical_h)
        image_w, image_h = logical_w * scale, logical_h * scale
        page_w = max(11.7 * 72, image_w + 144)
        page_h = max(8.3 * 72, image_h + 144 + 120)
        section.orientation = WD_ORIENT.LANDSCAPE if page_w > page_h else WD_ORIENT.PORTRAIT
        section.page_width, section.page_height = Pt(page_w), Pt(page_h)
        section.left_margin = section.right_margin = Inches(1)
        section.top_margin = section.bottom_margin = Inches(1)
        section.header_distance = section.footer_distance = Inches(0.45)
        if index == 0:
            header = section.header.paragraphs[0]
            header.text = f'BuildGen {kind} Diagrams'
            header.style = doc.styles['Header']
            footer = section.footer.paragraphs[0]
            footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
            field = OxmlElement('w:fldSimple')
            field.set(qn('w:instr'), 'PAGE')
            footer._p.append(field)
        doc.add_paragraph(f"{d['id']}  {d['title']}", style='Heading 1')
        meta = doc.add_paragraph()
        meta.paragraph_format.keep_with_next = True
        run = meta.add_run(f"{d['ucs']}. {d['scope']}. Planned design.")
        run.font.size = Pt(10)
        image_p = doc.add_paragraph()
        image_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        image_p.paragraph_format.line_spacing = 1.0
        image_p.paragraph_format.space_before = Pt(0)
        image_p.paragraph_format.space_after = Pt(6)
        image_p.paragraph_format.keep_with_next = True
        shape = image_p.add_run().add_picture(str(path), width=Pt(image_w), height=Pt(image_h))
        shape._inline.docPr.set('descr', f"{d['id']}: {d['title']}. {d['caption']}")
        caption = doc.add_paragraph(d['caption'], style='Caption')
        caption.paragraph_format.keep_with_next = False
        caption.paragraph_format.space_after = Pt(0)
        records.append({'id': d['id'], 'page_width_pt': page_w,
                        'page_height_pt': page_h, 'image_width_pt': image_w,
                        'image_height_pt': image_h})
    output = ROOT / f'BuildGen_{kind}_Diagrams.docx'
    doc.save(output)
    reopened = Document(output)
    assert len(reopened.inline_shapes) == len(selected)
    assert len(reopened.sections) == len(selected)
    assert all(s.page_width.inches <= 22 and s.page_height.inches <= 22 for s in reopened.sections)
    print(f'Created {output.name}: {len(selected)} diagrams', flush=True)
    return records


if __name__ == '__main__':
    report = {'activity': build('A', 'Activity'), 'sequence': build('S', 'Sequence')}
    folder = ROOT / '_build' / 'word-review'
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'layout.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
