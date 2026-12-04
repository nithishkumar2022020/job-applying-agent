"""Private, pinned candidate resume snapshots; never execute supplied LaTeX."""
import hashlib
import io
import json
from pathlib import Path

from pypdf import PdfReader
from pypdf.errors import PdfReadError


def preserved_resume(base, directory=None):
    base = Path(base).resolve()
    configuration = Path(directory) / 'resume-format.json' if directory is not None else base / 'data/resume-format.json'
    if not configuration.exists():
        return None
    try:
        if not configuration.resolve().is_relative_to(base) or configuration.stat().st_size > 16000:
            raise ValueError
        raw = configuration.read_bytes()
        settings = json.loads(raw)
        if settings.get('resume_mode') != 'preserve_supplied_master':
            raise ValueError
        contents = {}
        for key, limit in (('editable_source', 250000), ('baseline_pdf', 4000000)):
            relative = Path(settings[key])
            path = (base / relative).resolve()
            if relative.is_absolute() or '..' in relative.parts or not path.is_relative_to(base) or not path.is_file() or path.stat().st_size > limit:
                raise ValueError
            contents[key] = path.read_bytes()
        source_hash = hashlib.sha256(contents['editable_source']).hexdigest()
        pdf_hash = hashlib.sha256(contents['baseline_pdf']).hexdigest()
        if source_hash != settings['source_sha256'] or pdf_hash != settings['pdf_sha256']:
            raise ValueError
        content = contents['baseline_pdf']
        if not content.startswith(b'%PDF-'):
            raise ValueError
        reader = PdfReader(io.BytesIO(content))
        if reader.is_encrypted or not 1 <= len(reader.pages) <= 2:
            raise ValueError
        if any(abs(float(page.mediabox.width) - 595.28) > 1 or abs(float(page.mediabox.height) - 841.89) > 1 or not page.extract_text().strip() for page in reader.pages):
            raise ValueError
        return content, dict(kind='candidate_supplied_resume', source_sha256=source_hash,
                             pdf_sha256=pdf_hash, configuration_sha256=hashlib.sha256(raw).hexdigest(),
                             pages=len(reader.pages), tailored=False, facts_reconciled=False), contents['editable_source'], settings
    except (OSError, ValueError, TypeError, KeyError, AttributeError, PdfReadError):
        raise ValueError('Pinned resume source or PDF changed, is missing or invalid. Rebuild and review its private format snapshot; no generic-layout fallback was used.') from None
