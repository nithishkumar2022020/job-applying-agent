import hashlib
import io
import unicodedata
from functools import partial
from pathlib import Path
from threading import RLock
from xml.sax.saxutils import escape

from pypdf import PdfReader, PdfWriter
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph, SimpleDocTemplate
from reportlab.platypus.doctemplate import LayoutError


FONT_PATH = Path(__file__).resolve().parent.parent / 'web/fonts/publicsans-latin.ttf'
RENDER_LOCK = RLock()


class DocumentLayoutError(ValueError):
    """A document validation or rendering failure with a privacy-safe message."""


def _text(value, label, required=False):
    if not isinstance(value, str) or (required and not value.strip()):
        raise DocumentLayoutError(label + ' must be ' + ('a non-empty string' if required else 'a string'))
    if any(unicodedata.category(character) in ('Cc', 'Cs', 'Cf') and character != '\n'
           for character in value):
        raise DocumentLayoutError(label + ' contains unsupported control characters')
    return value


def _validate(document):
    if not isinstance(document, dict):
        raise DocumentLayoutError('Document must be an object')
    texts = [_text(document.get('name'), 'Name', required=True)]
    contact = document.get('contact')
    sections = document.get('sections')
    if not isinstance(contact, list) or not isinstance(sections, list) or not sections:
        raise DocumentLayoutError('Contact must be a list and sections must be a non-empty list')
    texts.extend(_text(value, 'Contact', required=True) for value in contact)
    for section in sections:
        if not isinstance(section, dict):
            raise DocumentLayoutError('Section must be an object')
        texts.append(_text(section.get('heading'), 'Section heading'))
        entries = section.get('entries')
        if not isinstance(entries, list) or not entries:
            raise DocumentLayoutError('Section entries must be a non-empty list')
        for entry in entries:
            if not isinstance(entry, dict):
                raise DocumentLayoutError('Entry must be an object')
            heading = _text(entry.get('heading'), 'Entry heading')
            subtitle = _text(entry.get('subtitle'), 'Entry subtitle')
            bullets = entry.get('bullets')
            if not isinstance(bullets, list):
                raise DocumentLayoutError('Entry bullets must be a list')
            texts.extend([heading, subtitle])
            texts.extend(_text(value, 'Entry text', required=True) for value in bullets)
            if not heading.strip() and not subtitle.strip() and not bullets:
                raise DocumentLayoutError('Entry must contain text')
    if sum(map(len, texts)) > 100000:
        raise DocumentLayoutError('Document exceeds the supported text limit')
    return texts


def _font(texts, variant):
    try:
        from fontTools.ttLib import TTFont as VariableFont
        from fontTools.varLib.instancer import instantiateVariableFont

        font_bytes = FONT_PATH.read_bytes()
        digest = hashlib.sha256(font_bytes).hexdigest()
        names = tuple('ApplicationPublicSans-' + str(weight) + '-' + digest for weight in (400, 600))
        if any(name not in pdfmetrics.getRegisteredFontNames() for name in names):
            with VariableFont(io.BytesIO(font_bytes), recalcTimestamp=False) as source:
                for weight, name in zip((400, 600), names):
                    if name in pdfmetrics.getRegisteredFontNames():
                        continue
                    instance = instantiateVariableFont(source, {'wght': weight}, inplace=False,
                                                       updateFontNames=True)
                    try:
                        if 'fvar' in instance or instance['OS/2'].usWeightClass != weight:
                            raise ValueError('Static font weight is unavailable')
                        buffer = io.BytesIO()
                        instance.save(buffer)
                        buffer.seek(0)
                        pdfmetrics.registerFont(TTFont(name, buffer))
                    finally:
                        instance.close()
        fonts = [pdfmetrics.getFont(name) for name in names]
    except Exception:
        raise DocumentLayoutError('Required Public Sans font is unavailable or invalid; PDF was not rendered') from None
    characters = set(''.join(texts).replace('\n', ''))
    if variant == 'resume':
        characters.add('\u2022')
    missing = sorted(ord(character) for character in characters
                     if any(not font.face.charToGlyph.get(ord(character)) for font in fonts))
    if missing:
        codes = ', '.join('U+' + format(code, '04X') for code in missing[:8])
        raise DocumentLayoutError('Required font glyphs are unavailable (' + codes + '); PDF was not rendered')
    return names


class _PageLimitedCanvas(Canvas):
    def __init__(self, *args, max_pages, **kwargs):
        kwargs['invariant'] = 1
        super().__init__(*args, **kwargs)
        self.max_pages = max_pages

    def showPage(self):
        if self.getPageNumber() > self.max_pages:
            raise DocumentLayoutError('Document exceeds the maximum of ' + str(self.max_pages) + ' pages at readable font sizes; shorten source facts manually and reconfirm. Nothing was truncated.')
        super().showPage()


def _render_document(document: dict, variant: str) -> bytes:
    """Render supplied strings only; approval and factual verification belong to the caller.

    Resume output allows two pages; cover letters allow one. Invalid input,
    unavailable glyphs and content that cannot fit at readable sizes raise DocumentLayoutError.
    No input strings are interpreted as markup or used as PDF metadata.
    """
    if variant not in ('resume', 'cover_letter'):
        raise DocumentLayoutError('Variant must be resume or cover_letter')
    texts = _validate(document)
    max_pages = 2 if variant == 'resume' else 1
    with RENDER_LOCK:
        font_name, heading_font = _font(texts, variant)
        base = dict(fontName=font_name, fontSize=10.5, leading=14, alignment=TA_LEFT,
                    textColor='#111111', spaceAfter=4, splitLongWords=True,
                    allowWidows=0, allowOrphans=0, keepWithNext=False)
        if variant == 'cover_letter':
            base.update(fontSize=11, leading=15.5, spaceAfter=8)
        styles = {
            'body': ParagraphStyle('body', **base),
            'name': ParagraphStyle('name', **{**base, 'fontName': heading_font, 'fontSize': 20, 'leading': 25,
                                            'spaceAfter': 7, 'keepWithNext': True}),
            'contact': ParagraphStyle('contact', **{**base, 'fontSize': 9.5, 'leading': 13,
                                                  'spaceAfter': 3, 'keepWithNext': True}),
            'section': ParagraphStyle('section', **{**base, 'fontName': heading_font, 'fontSize': 12, 'leading': 16,
                                                  'spaceBefore': 9, 'spaceAfter': 5,
                                                  'keepWithNext': True}),
            'heading': ParagraphStyle('heading', **{**base, 'fontName': heading_font, 'fontSize': 11, 'leading': 15,
                                                  'spaceBefore': 4}),
            'subtitle': ParagraphStyle('subtitle', **{**base, 'fontSize': 10, 'leading': 14}),
            'bullet': ParagraphStyle('bullet', **{**base, 'leftIndent': 12, 'bulletIndent': 0,
                                                'bulletFontName': font_name, 'bulletFontSize': 10.5}),
        }
        story = []

        def add(value, style, keep=False, bullet=None):
            if value.strip():
                paragraph_style = ParagraphStyle(style + '-item', parent=styles[style],
                                                 keepWithNext=keep or styles[style].keepWithNext)
                story.append(Paragraph(escape(value).replace('\n', '<br/>'), paragraph_style,
                                       bulletText=bullet))

        add(document['name'], 'name')
        add(' | '.join(document['contact']), 'contact')
        for section in document['sections']:
            add(section['heading'], 'section')
            for entry in section['entries']:
                add(entry['heading'], 'heading', keep=bool(entry['subtitle'].strip() or entry['bullets']))
                add(entry['subtitle'], 'subtitle', keep=bool(entry['bullets']))
                for value in entry['bullets']:
                    add(value, 'bullet' if variant == 'resume' else 'body',
                        bullet='\u2022' if variant == 'resume' else None)
        buffer = io.BytesIO()
        template = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=42, rightMargin=42,
                                     topMargin=36, bottomMargin=36, title='', author='',
                                     subject='', creator='', pageCompression=1)
        try:
            template.build(story, canvasmaker=partial(_PageLimitedCanvas, max_pages=max_pages))
        except LayoutError:
            raise DocumentLayoutError('Document cannot fit within the page limit at readable font sizes; edit the source facts into concise, accurate statements and reconfirm them. Nothing was truncated.') from None
        reader = PdfReader(io.BytesIO(buffer.getvalue()))
        if not 1 <= len(reader.pages) <= max_pages:
            raise DocumentLayoutError('Document exceeds the page limit')
        writer = PdfWriter()
        writer.append_pages_from_reader(reader)
        writer.metadata = None
        output = io.BytesIO()
        writer.write(output)
        return output.getvalue()


def render_document(document: dict, variant: str) -> bytes:
    """Return resume/cover_letter PDF bytes or a privacy-safe DocumentLayoutError.

    The caller owns approval and fact verification. Renderer errors never echo
    candidate strings or raw dependency errors and remain catchable as ValueError.
    """
    try:
        return _render_document(document, variant)
    except DocumentLayoutError:
        raise
    except Exception:
        raise DocumentLayoutError('PDF rendering failed; check document layout and local font availability') from None
