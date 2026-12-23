import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from engine.latex_documents import PREAMBLE, cover_letter_source, escape_tex, order_resume_bullets, render_cover_letter, render_resume
from engine.document_pdf import render_document


class LatexDocumentsTests(unittest.TestCase):
    def test_reorder_only_within_supported_role_lists(self):
        source = b'\\section*{Projects}\n\\begin{itemize}\n  \\item Tested SQL.\n  \\item Built Python APIs.\n\\end{itemize}\n'
        skills = [dict(skill='Python', status='supported'), dict(skill='SQL', status='missing')]
        ordered, count = order_resume_bullets(source, skills)
        self.assertEqual(count, 1)
        self.assertEqual(ordered.splitlines()[2:4], source.splitlines()[2:4][::-1])
        for unchanged in (ordered, source.replace(b'Projects', b'Education'), source.replace(b'Tested SQL.', b'Tested\nSQL.')):
            self.assertEqual(order_resume_bullets(unchanged, skills), (unchanged, 0))

    def setUp(self):
        self.document = dict(name='Synthetic Candidate', contact=['candidate@example.invalid'], sections=[
            dict(heading='Application for Engineer', entries=[dict(heading='', subtitle='', bullets=['Dear Hiring Team,', 'Built Python APIs & SQL tools.'])])])
        self.source = (PREAMBLE + '\n\\begin{document}\nOriginal body\n\\end{document}').encode()

    def test_layout_is_preserved_and_body_is_not_executed(self):
        source = cover_letter_source(self.document, self.source).decode()
        self.assertTrue(source.startswith(PREAMBLE))
        self.assertNotIn('Original body', source)
        self.assertIn(r'APIs \& SQL', source)

    def test_untrusted_text_cannot_insert_commands(self):
        value = r'\input{/etc/passwd} % $ & _ # ~ ^'
        escaped = escape_tex(value)
        self.assertNotIn(r'\input{', escaped)
        self.assertIn(r'\textbackslash{}input\{', escaped)
        with self.assertRaises(ValueError): escape_tex('bad\x00text')
        self.assertEqual(escape_tex('full time · 2026–2027'), r'full time \textbullet{} 2026--2027')

    def test_changed_template_fails_without_fallback(self):
        with self.assertRaises(ValueError):
            cover_letter_source(self.document, self.source.replace(b'10pt', b'9pt'))

    def test_resume_rejects_file_access_and_unknown_macros(self):
        for command in (r'\input{/etc/passwd}', r'\csname input\endcsname', r'\usepackage{shellesc}', r'\newcommand{\unknown}{text}'):
            with self.subTest(command=command), self.assertRaises(ValueError):
                render_resume((PREAMBLE + '\n\\begin{document}\n'+command+'\n\\end{document}').encode())

    def test_resume_compiles_exact_source_without_rewriting(self):
        with patch('engine.latex_documents.compile_source', return_value=(b'fixture', self.source)) as compiler:
            render_resume(self.source.replace(b'Original body', b'Known body'))
        self.assertEqual(compiler.call_args.args[0], self.source.replace(b'Original body', b'Known body'))
        self.assertEqual(compiler.call_args.kwargs['maximum_pages'], 2)

    def test_compiler_is_offline_untrusted_bounded_and_preserves_source(self):
        pdf = render_document(self.document, 'cover_letter')
        def compile_fixture(arguments, **options):
            self.assertIn('--only-cached', arguments)
            self.assertIn('--untrusted', arguments)
            self.assertEqual(options['timeout'], 30)
            directory = Path(options['cwd'])
            (directory / 'cover_letter.pdf').write_bytes(pdf)
            (directory / 'cover_letter.log').write_text('No overflow')
        with patch('engine.latex_documents.subprocess.run', side_effect=compile_fixture):
            content, source = render_cover_letter(self.document, self.source, compiler='fixture-compiler')
        self.assertEqual(content, pdf)
        self.assertEqual(source, cover_letter_source(self.document, self.source))

    def test_compiler_failure_never_uses_generic_layout(self):
        with patch('engine.latex_documents.subprocess.run', side_effect=subprocess.TimeoutExpired('compiler', 30)):
            with self.assertRaisesRegex(ValueError, 'no network or generic-layout fallback'):
                render_cover_letter(self.document, self.source, compiler='fixture-compiler')
