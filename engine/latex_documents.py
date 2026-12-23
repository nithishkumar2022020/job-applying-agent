"""Cover letters in the candidate's reviewed LaTeX typography, compiled locally."""
import io
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from pypdf import PdfReader


PREAMBLE = r'''\documentclass[10pt,a4paper]{article}

\usepackage[a4paper,left=0.5in,right=0.5in,top=0.45in,bottom=0.45in]{geometry}
\usepackage[T1]{fontenc}
\usepackage{lmodern}
\usepackage{enumitem}
\usepackage[hidelinks]{hyperref}
\usepackage{titlesec}

\pagestyle{empty}
\setlength{\parindent}{0pt}
\setlength{\parskip}{0pt}

\setlist[itemize]{leftmargin=1.2em, itemsep=1pt, topsep=2pt, parsep=0pt}

\titleformat{\section}{\large\bfseries\scshape}{}{0em}{}[\titlerule]
\titlespacing*{\section}{0pt}{7pt}{3pt}
'''


def escape_tex(value):
    if not isinstance(value, str) or any(ord(character) < 32 and character != '\n' for character in value):
        raise ValueError('LaTeX content must be plain text without control characters')
    replacements = {'\\': r'\textbackslash{}', '{': r'\{', '}': r'\}', '$': r'\$',
                    '&': r'\&', '#': r'\#', '%': r'\%', '_': r'\_',
                    '~': r'\textasciitilde{}', '^': r'\textasciicircum{}',
                    '·': r'\textbullet{}', '•': r'\textbullet{}', '–': '--', '—': '---',
                    '’': "'", '‘': '`', '“': '``', '”': "''", '\u00a0': '~'}
    return ''.join(replacements.get(character, character) for character in value)


def cover_letter_source(document, resume_source):
    source = resume_source.decode('utf-8')
    prefix, separator, _body = source.partition(r'\begin{document}')
    if not separator or prefix.strip() != PREAMBLE.strip():
        raise ValueError('The LaTeX master preamble changed; review the template adapter. No alternative layout was used.')
    lines = [PREAMBLE, r'\begin{document}', r'\begin{center}',
             r'{\LARGE\bfseries '+escape_tex(document['name'].upper())+r'}\\[3pt]',
             r'{\large Cover Letter}\\[3pt]']
    contacts = document['contact']
    for offset in range(0, len(contacts), 3):
        lines.append(r'{\small '+' | '.join(escape_tex(item) for item in contacts[offset:offset+3])+r'}\\[1pt]')
    lines.append(r'\end{center}')
    for section in document['sections']:
        if section['heading']:
            lines.append(r'\section*{'+escape_tex(section['heading'])+'}')
        for entry in section['entries']:
            for text in (entry['heading'], entry['subtitle'], *entry['bullets']):
                if text:
                    lines.append(escape_tex(text)+r'\par\vspace{6pt}')
    lines.append(r'\end{document}')
    return ('\n'.join(lines)+'\n').encode('utf-8')


def compile_source(source, *, compiler=None, maximum_pages=1):
    executable = compiler or os.environ.get('ROLEATLAS_TECTONIC') or shutil.which('tectonic')
    if not executable:
        bundled = Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies/bin/override/tectonic'
        executable = str(bundled) if bundled.is_file() else None
    if not executable:
        raise ValueError('Local Tectonic compiler is unavailable. Configure ROLEATLAS_TECTONIC; no generic PDF fallback was used.')
    with tempfile.TemporaryDirectory(prefix='roleatlas-letter-') as directory:
        root = Path(directory)
        (root/'cover_letter.tex').write_bytes(source)
        try:
            subprocess.run([executable, '--only-cached', '--untrusted', '--keep-logs', '--outdir', str(root), str(root/'cover_letter.tex')],
                           cwd=root, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30, check=True)
            content = (root/'cover_letter.pdf').read_bytes()
            log = (root/'cover_letter.log').read_text(errors='replace')
            if 'Overfull' in log or not 1 <= len(PdfReader(io.BytesIO(content)).pages) <= maximum_pages:
                raise ValueError('Document exceeds the readable page limit; review content, not smaller fonts or margins.')
        except (OSError, subprocess.SubprocessError):
            raise ValueError('Local LaTeX compilation failed or timed out. Install/cache the required packages; no network or generic-layout fallback was used.') from None
    return content, source


def render_cover_letter(document, resume_source, compiler=None):
    return compile_source(cover_letter_source(document, resume_source), compiler=compiler)


def order_resume_bullets(source, alignment):
    patterns = [re.compile(r'(?<!\w)' + re.escape(item['skill']) + r'(?!\w)', re.I)
                for item in alignment if item['status'] == 'supported']
    if not patterns:
        return source, 0
    lines = source.decode('utf-8').splitlines(keepends=True)
    changed = 0
    section = ''
    for index, line in enumerate(lines):
        if line.strip().startswith(r'\section'):
            section = line.strip()
        if section not in (r'\section*{Work Experience}', r'\section*{Projects}') or line.strip() != r'\begin{itemize}':
            continue
        end = index + 1
        while end < len(lines) and re.fullmatch(r'[ \t]*\\item[ \t]+[^\r\n]+(?:\r?\n)', lines[end]):
            end += 1
        if end >= len(lines) or lines[end].strip() != r'\end{itemize}':
            continue
        original = lines[index + 1:end]
        if any(re.search(r'(?<!\\)[{}%]|\\(?:begin|end|item|newcommand)\b', bullet.lstrip()[5:]) or
               bullet.count('$') % 2 for bullet in original):
            continue
        ordered = sorted(original, key=lambda bullet: -sum(bool(pattern.search(bullet)) for pattern in patterns))
        if ordered != original:
            lines[index + 1:end] = ordered
            changed += 1
    return ''.join(lines).encode('utf-8'), changed


def render_resume(source, compiler=None):
    text = source.decode('utf-8')
    prefix, separator, body = text.partition(r'\begin{document}')
    allowed = {'LARGE', 'begin', 'bfseries', 'end', 'hfill', 'href', 'item', 'large', 'newcommand',
               'noindent', 'par', 'proj', 'role', 'rolesingle', 'section', 'sim', 'small',
               'textbf', 'textbullet', 'textit', 'times', 'vspace'}
    if (not separator or prefix.strip() != PREAMBLE.strip()
            or set(re.findall(r'\\([A-Za-z]+)', body)) - allowed
            or set(re.findall(r'\\(?:begin|end)\{([^}]+)\}', body)) - {'document', 'center', 'itemize'}
            or set(re.findall(r'\\newcommand\{\\([A-Za-z]+)\}', body)) - {'role', 'rolesingle', 'proj'}):
        raise ValueError('Resume template contains unsupported layout or commands; review it before compiling. No generic fallback was used.')
    return compile_source(source, compiler=compiler, maximum_pages=2)
