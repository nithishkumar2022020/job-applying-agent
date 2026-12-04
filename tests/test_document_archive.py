import copy
import json
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from engine.document_archive import (
    ARCHIVE_NAME, ArchiveConflictError, archive_document_pair, archive_draft,
)


class DocumentArchiveTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        self.documents = {
            variant: {'document': b'%PDF synthetic ' + variant.encode(),
                      'source_tex': b'\\documentclass{article}',
                      'filename': variant + '.pdf', 'source_filename': variant + '.tex'}
            for variant in ('resume', 'cover_letter')
        }

    def save(self, **changes):
        arguments = dict(root=self.root, company='Synthetic Company', role='Engineer',
                         draft_id='draft-1', documents=self.documents)
        arguments.update(changes)
        return archive_document_pair(**arguments)

    def test_pair_manifest_and_private_permissions(self):
        destination = self.save()
        self.assertEqual(destination.relative_to(self.root).parts[0], ARCHIVE_NAME)
        self.assertEqual(destination.parent.parent.name, 'Synthetic Company')
        manifest = json.loads((destination / 'manifest.json').read_text())
        self.assertEqual(manifest['status'], 'draft')
        self.assertNotIn('submitted', manifest)
        for variant, metadata in manifest['variants'].items():
            self.assertEqual(metadata['document']['filename'], variant + '.pdf')
            self.assertEqual((destination / metadata['document']['path']).read_bytes(),
                             self.documents[variant]['document'])
            self.assertEqual((destination / metadata['source_tex']['path']).read_bytes(),
                             self.documents[variant]['source_tex'])
        for path in (self.root / ARCHIVE_NAME).rglob('*'):
            self.assertEqual(path.stat().st_mode & 0o777, 0o700 if path.is_dir() else 0o600)

    def test_retry_is_idempotent_without_rewriting(self):
        destination = self.save()
        before = {path.name: (path.stat().st_ino, path.stat().st_mtime_ns)
                  for path in destination.iterdir()}
        self.assertEqual(self.save(), destination)
        self.assertEqual(before, {path.name: (path.stat().st_ino, path.stat().st_mtime_ns)
                                  for path in destination.iterdir()})

    def test_differing_bytes_sources_and_metadata_are_refused(self):
        destination = self.save()
        for key, value in (('document', b'changed PDF'), ('source_tex', b'changed tex'),
                           ('filename', 'renamed.pdf')):
            changed = copy.deepcopy(self.documents)
            changed['resume'][key] = value
            with self.subTest(key=key), self.assertRaises(ArchiveConflictError):
                self.save(documents=changed)
        self.assertEqual(len(list(destination.iterdir())), 5)

    def test_versions_and_approval_are_separate_and_immutable(self):
        draft = self.save()
        approved = self.save(status='approved')
        self.assertNotEqual(draft, approved)
        self.assertEqual(json.loads((draft / 'manifest.json').read_text())['status'], 'draft')
        self.assertEqual(json.loads((approved / 'manifest.json').read_text())['status'], 'approved')
        changed = copy.deepcopy(self.documents)
        changed['cover_letter']['document'] = b'new cover letter'
        with self.assertRaises(ArchiveConflictError):
            self.save(documents=changed, status='approved')
        version = self.save(draft_id='draft-2', documents=changed)
        self.assertNotEqual(draft.parent, version.parent)
        with self.assertRaises(ValueError):
            self.save(status='submitted')

    def test_approval_cannot_change_an_existing_draft(self):
        self.save()
        changed = copy.deepcopy(self.documents)
        changed['resume']['source_tex'] = b'new source'
        with self.assertRaises(ArchiveConflictError):
            self.save(status='approved', documents=changed)

    def test_traversal_labels_are_readable_safe_and_collision_resistant(self):
        destination = self.save(company='../../ACME\\team/../', role='../Engineer\\role',
                                draft_id='../../draft')
        self.assertTrue(destination.is_relative_to(self.root / ARCHIVE_NAME))
        for component in destination.relative_to(self.root).parts:
            self.assertNotIn('..', component)
            self.assertNotIn('\\', component)
        self.assertNotEqual(self.save(company='ACME/A'), self.save(company='ACME\\A'))

    def test_safe_company_names_are_preserved_exactly(self):
        for company in ('Sarvam', 'Synthetic Company', 'Acme & Co', 'ACME-AI'):
            with self.subTest(company=company):
                destination = self.save(company=company)
                self.assertEqual(destination.parent.parent.name, company)

    def test_transformed_companies_keep_hashes_without_safe_name_collisions(self):
        for company in ('../Sarvam', 'Sarvam/AI', 'Sarvam\\AI', ' Sarvam', 'Sarvam ',
                        'Sarvam.', 'CON', 'ＡＣＭＥ'):
            with self.subTest(company=company):
                folder = self.save(company=company).parent.parent.name
                self.assertRegex(folder, r'--[0-9a-f]{64}$')
                self.assertNotEqual(folder, company)
        unsafe_folder = self.save(company='Sarvam/AI').parent.parent.name
        self.assertNotEqual(self.save(company=unsafe_folder).parent.parent.name, unsafe_folder)
        self.assertNotEqual(self.save(company='Sarvam-AI').parent.parent,
                            self.save(company='Sarvam/AI').parent.parent)

    def test_invalid_input_is_rejected_before_publication(self):
        for filename in ('../resume.pdf', 'a\\resume.pdf', '/resume.pdf', 'bad\x00.pdf', '..'):
            changed = copy.deepcopy(self.documents)
            changed['resume']['filename'] = filename
            with self.subTest(filename=filename), self.assertRaises(ValueError):
                self.save(documents=changed)
        for change in ({'company': ''}, {'role': None}, {'draft_id': ''},
                       {'documents': {}}, {'status': 'uploaded'}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.save(**change)
        self.assertFalse((self.root / ARCHIVE_NAME).exists())

    def test_symlinks_at_root_and_archive_are_refused(self):
        outside = self.root / 'outside'
        outside.mkdir()
        linked = self.root / 'linked'
        linked.symlink_to(outside, target_is_directory=True)
        with self.assertRaises(OSError):
            self.save(root=linked / 'nested')
        (self.root / ARCHIVE_NAME).symlink_to(outside, target_is_directory=True)
        with self.assertRaises(OSError):
            self.save()
        self.assertEqual(list(outside.iterdir()), [])

    def test_symlinks_at_company_role_and_snapshot_are_refused(self):
        for depth in (0, 1, 2):
            with self.subTest(depth=depth), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary).resolve()
                destination = self.save(root=root)
                selected = [destination.parent.parent, destination.parent, destination][depth]
                moved = root / 'moved'
                selected.rename(moved)
                selected.symlink_to(moved, target_is_directory=True)
                with self.assertRaises(OSError):
                    self.save(root=root)

    def test_symlink_files_and_corruption_are_refused(self):
        destination = self.save()
        document = destination / 'resume--resume.pdf'
        document.unlink()
        outside = self.root / 'outside.pdf'
        outside.write_bytes(self.documents['resume']['document'])
        document.symlink_to(outside)
        with self.assertRaises(OSError):
            self.save()
        document.unlink()
        document.write_bytes(b'corrupt')
        document.chmod(0o600)
        with self.assertRaises(ArchiveConflictError):
            self.save()

    def test_failed_publication_leaves_no_partial_snapshot(self):
        with patch('engine.document_archive.os.rename', side_effect=OSError('synthetic failure')):
            with self.assertRaises(OSError):
                self.save()
        archive = self.root / ARCHIVE_NAME
        self.assertFalse(list(archive.rglob('manifest.json')))
        self.assertFalse(list(archive.rglob('.pending-*')))
        self.assertTrue(self.save().is_dir())

    def test_publication_contains_all_files_before_becoming_visible(self):
        rename = os.rename

        def inspect(source, target, **kwargs):
            descriptor = os.open(source, os.O_RDONLY | os.O_DIRECTORY,
                                 dir_fd=kwargs['src_dir_fd'])
            try:
                self.assertEqual(len(os.listdir(descriptor)), 5)
                self.assertIn('manifest.json', os.listdir(descriptor))
                with self.assertRaises(FileNotFoundError):
                    os.stat(target, dir_fd=kwargs['dst_dir_fd'])
            finally:
                os.close(descriptor)
            return rename(source, target, **kwargs)

        with patch('engine.document_archive.os.rename', side_effect=inspect):
            self.save()

    def test_concurrent_retries_publish_once(self):
        with ThreadPoolExecutor(max_workers=4) as executor:
            paths = list(executor.map(lambda unused: self.save(), range(8)))
        self.assertEqual(len(set(paths)), 1)
        self.assertEqual(len(list(paths[0].iterdir())), 5)

    def test_non_pdf_document_bytes_and_tex_filename_validation(self):
        documents = copy.deepcopy(self.documents)
        documents['resume']['filename'] = 'resume.docx'
        destination = self.save(documents=documents)
        self.assertEqual((destination / 'resume--resume.docx').read_bytes(),
                         documents['resume']['document'])
        documents['resume']['source_filename'] = '../unsafe.tex'
        with self.assertRaises(ValueError):
            self.save(draft_id='another', documents=documents)

    def test_write_failure_cleans_staging_without_publishing(self):
        with patch('engine.document_archive.os.fsync', side_effect=OSError('disk full')):
            with self.assertRaises(OSError):
                self.save()
        self.assertFalse(list(self.root.rglob('manifest.json')))
        self.assertFalse(list(self.root.rglob('.pending-*')))

    def test_broad_file_permissions_or_hardlinks_are_refused(self):
        destination = self.save()
        document = destination / 'resume--resume.pdf'
        document.chmod(0o644)
        with self.assertRaises(ArchiveConflictError):
            self.save()
        document.chmod(0o600)
        os.link(document, self.root / 'hardlink')
        with self.assertRaises(ArchiveConflictError):
            self.save()

    def test_archive_draft_returns_path_and_exact_published_manifest(self):
        variants = {variant: {'pdf': values['document'], 'tex': values['source_tex'],
                              'filename': 'Candidate.' + variant + '.pdf'}
                    for variant, values in self.documents.items()}
        root = self.root / ARCHIVE_NAME
        path, manifest = archive_draft(root, 'Synthetic Company', 'Engineer', 'draft-1', variants)
        self.assertEqual(path.relative_to(root).parts[-1], 'draft')
        self.assertEqual(len(path.relative_to(root).parts), 3)
        self.assertEqual(manifest, json.loads((path / 'manifest.json').read_bytes()))
        self.assertEqual(manifest['status'], 'draft')
        self.assertEqual(manifest['variants']['resume']['source_tex']['filename'],
                         'Candidate.resume.tex')
        self.assertEqual((path / manifest['variants']['resume']['document']['path']).read_bytes(),
                         variants['resume']['pdf'])
        self.assertEqual(archive_draft(root, 'Synthetic Company', 'Engineer', 'draft-1', variants),
                         (path, manifest))
        variants['resume']['tex'] = b'changed source'
        with self.assertRaises(ArchiveConflictError):
            archive_draft(root, 'Synthetic Company', 'Engineer', 'draft-1', variants)

    def test_archive_draft_rejects_bad_root_and_payload_without_writes(self):
        variants = {variant: {'pdf': values['document'], 'tex': values['source_tex'],
                              'filename': values['filename']}
                    for variant, values in self.documents.items()}
        with self.assertRaises(ValueError):
            archive_draft(self.root, 'Company', 'Role', 'draft', variants)
        for values in ({}, {'pdf': b'pdf', 'tex': b'tex', 'filename': '../bad.pdf'},
                       {'pdf': 'not bytes', 'tex': b'tex', 'filename': 'safe.pdf'}):
            changed = dict(variants, resume=values)
            with self.assertRaises(ValueError):
                archive_draft(self.root / ARCHIVE_NAME, 'Company', 'Role', 'draft', changed)
        self.assertFalse((self.root / ARCHIVE_NAME).exists())

    def test_archive_draft_refuses_symlink_archive_root(self):
        outside = self.root / 'outside'
        outside.mkdir()
        root = self.root / ARCHIVE_NAME
        root.symlink_to(outside, target_is_directory=True)
        variants = {variant: {'pdf': values['document'], 'tex': values['source_tex'],
                              'filename': values['filename']}
                    for variant, values in self.documents.items()}
        with self.assertRaises(OSError):
            archive_draft(root, 'Company', 'Role', 'draft', variants)
        self.assertEqual(list(outside.iterdir()), [])


if __name__ == '__main__':
    unittest.main()
