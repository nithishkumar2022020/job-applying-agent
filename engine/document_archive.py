"""Local-only, immutable resume and cover-letter archive snapshots."""

import fcntl
import hashlib
import json
import os
import re
import stat
import unicodedata
import uuid
from contextlib import contextmanager
from collections.abc import Mapping
from pathlib import Path


ARCHIVE_NAME = 'job application documents'
DIRECTORY_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW


class ArchiveConflictError(ValueError):
    """An existing snapshot does not exactly match this request."""


def _label(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError('Company, role and draft ID must be non-empty strings')
    readable = unicodedata.normalize('NFKC', value)
    readable = re.sub(r'[^\w -]', '-', readable, flags=re.UNICODE)
    readable = re.sub(r'[-\s_]+', '-', readable).strip('-')[:64] or 'unnamed'
    return readable + '--' + hashlib.sha256(value.encode('utf-8')).hexdigest()


def _company_label(value):
    fallback = _label(value)
    if (unicodedata.normalize('NFKC', value) == value
            and re.fullmatch(r"\w[\w .&()'-]*", value, flags=re.UNICODE)
            and value[-1] not in (' ', '.') and '..' not in value
            and len(value.encode('utf-8')) <= 180
            and not re.search(r'--[0-9a-f]{64}$', value)
            and value.split('.')[0].upper() not in {
                'CON', 'PRN', 'AUX', 'NUL',
                *(f'COM{number}' for number in range(1, 10)),
                *(f'LPT{number}' for number in range(1, 10)),
            }):
        return value
    return fallback


@contextmanager
def _directory(parent, name, private=False):
    try:
        os.mkdir(name, mode=0o700, dir_fd=parent)
    except FileExistsError:
        pass
    descriptor = os.open(name, DIRECTORY_FLAGS, dir_fd=parent)
    try:
        if private:
            os.fchmod(descriptor, 0o700)
        yield descriptor
    finally:
        os.close(descriptor)


@contextmanager
def _root(path):
    absolute = Path(os.path.abspath(os.fspath(path)))
    descriptor = os.open(absolute.anchor, DIRECTORY_FLAGS)
    try:
        for component in absolute.parts[1:]:
            try:
                os.mkdir(component, mode=0o700, dir_fd=descriptor)
            except FileExistsError:
                pass
            child = os.open(component, DIRECTORY_FLAGS, dir_fd=descriptor)
            os.close(descriptor)
            descriptor = child
        yield descriptor, absolute
    finally:
        os.close(descriptor)


def _filename(value, extension):
    if (not isinstance(value, str) or not value or value in ('.', '..')
            or '/' in value or '\\' in value
            or any(unicodedata.category(character).startswith('C') for character in value)
            or not value.lower().endswith(extension)):
        raise ValueError('Document filenames must be safe basenames ending in ' + extension)
    return value


def _payload(company, role, draft_id, documents, status):
    if status not in ('draft', 'approved'):
        raise ValueError('Archive status must be draft or approved, never submitted')
    if not isinstance(documents, dict) or set(documents) != {'resume', 'cover_letter'}:
        raise ValueError('Provide exactly resume and cover_letter variants')
    files = {}
    variants = {}
    for variant in ('resume', 'cover_letter'):
        document = documents[variant]
        if not isinstance(document, dict):
            raise ValueError('Each variant must be a document mapping')
        metadata = {}
        for field, name_key, suffix in (('document', 'filename', ''),
                                        ('source_tex', 'source_filename', '.tex')):
            content = document.get(field)
            if not isinstance(content, bytes) or not content:
                raise ValueError('Document and source_tex must be non-empty bytes')
            filename = _filename(document.get(name_key), suffix)
            stored_name = variant + '--' + filename
            files[stored_name] = content
            metadata[field] = {'filename': filename, 'path': stored_name,
                               'sha256': hashlib.sha256(content).hexdigest(), 'size': len(content)}
        variants[variant] = metadata
    manifest = {'schema_version': 1, 'company': company, 'role': role,
                'draft_id': draft_id, 'status': status, 'variants': variants}
    files['manifest.json'] = (json.dumps(manifest, ensure_ascii=True, sort_keys=True,
                                        indent=2) + '\n').encode('utf-8')
    return files


def _matches(parent, name, files):
    descriptor = os.open(name, DIRECTORY_FLAGS, dir_fd=parent)
    try:
        if set(os.listdir(descriptor)) != set(files):
            raise ArchiveConflictError('Existing archive snapshot differs')
        for filename, expected in files.items():
            file_descriptor = os.open(filename, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                                      dir_fd=descriptor)
            with os.fdopen(file_descriptor, 'rb') as stream:
                details = os.fstat(stream.fileno())
                if (not stat.S_ISREG(details.st_mode) or details.st_nlink != 1
                        or details.st_mode & 0o077 or details.st_size != len(expected)
                        or stream.read(len(expected) + 1) != expected):
                    raise ArchiveConflictError('Existing archive snapshot differs or is unsafe')
        if os.fstat(descriptor).st_mode & 0o077:
            raise ArchiveConflictError('Existing snapshot permissions are not private')
    finally:
        os.close(descriptor)


def archive_document_pair(*, root, company, role, draft_id, documents, status='draft'):
    """Return the local snapshot Path; never upload, submit, or overwrite.

    ``root`` is a configurable parent of ``job application documents``.
    ``documents`` maps both ``resume`` and ``cover_letter`` to dictionaries with
    ``document`` (bytes), ``source_tex`` (bytes), ``filename`` (safe basename),
    and ``source_filename`` (.tex basename). CV means cover letter here.
    ``draft_id`` identifies a version; use a new ID for changed content.
    Draft and explicitly approved snapshots are stored separately. Approval is
    caller-supplied metadata, not an approval decision made by this helper.
    Exact retries return the same path; changed bytes or metadata raise
    ArchiveConflictError. Symlinks in any path component are refused.
    """
    company_folder = _company_label(company)
    _label(draft_id)
    draft_folder = _label(role) + '--' + hashlib.sha256(
        draft_id.encode('utf-8')).hexdigest()
    files = _payload(company, role, draft_id, documents, status)
    with _root(root) as (root_fd, absolute):
        with _directory(root_fd, ARCHIVE_NAME, private=True) as archive_fd:
            with _directory(archive_fd, company_folder, private=True) as company_fd:
                with _directory(company_fd, draft_folder, private=True) as draft_fd:
                    fcntl.flock(draft_fd, fcntl.LOCK_EX)
                    destination = absolute / ARCHIVE_NAME / company_folder / draft_folder / status
                    other_status = 'approved' if status == 'draft' else 'draft'
                    try:
                        os.stat(other_status, dir_fd=draft_fd, follow_symlinks=False)
                    except FileNotFoundError:
                        pass
                    else:
                        _matches(draft_fd, other_status,
                                 _payload(company, role, draft_id, documents, other_status))
                    try:
                        os.stat(status, dir_fd=draft_fd, follow_symlinks=False)
                    except FileNotFoundError:
                        pass
                    else:
                        _matches(draft_fd, status, files)
                        return destination
                    staging = '.pending-' + uuid.uuid4().hex
                    os.mkdir(staging, mode=0o700, dir_fd=draft_fd)
                    staging_fd = os.open(staging, DIRECTORY_FLAGS, dir_fd=draft_fd)
                    published = False
                    try:
                        os.fchmod(staging_fd, 0o700)
                        for filename, content in files.items():
                            descriptor = os.open(filename, os.O_WRONLY | os.O_CREAT | os.O_EXCL
                                                 | os.O_NOFOLLOW, 0o600, dir_fd=staging_fd)
                            with os.fdopen(descriptor, 'wb') as stream:
                                os.fchmod(stream.fileno(), 0o600)
                                stream.write(content)
                                stream.flush()
                                os.fsync(stream.fileno())
                        os.fsync(staging_fd)
                        os.rename(staging, status, src_dir_fd=draft_fd, dst_dir_fd=draft_fd)
                        published = True
                        os.fsync(draft_fd)
                    finally:
                        if not published:
                            for filename in os.listdir(staging_fd):
                                os.unlink(filename, dir_fd=staging_fd)
                        os.close(staging_fd)
                        try:
                            os.rmdir(staging, dir_fd=draft_fd)
                        except FileNotFoundError:
                            pass
                    return destination


def archive_draft(root, company, role, draft_id, variants):
    """Return ``(archive_path: Path, manifest: dict)`` for an immutable draft.

    ``root`` is the archive directory itself, named ``job application documents``;
    for example ``/Users/nithishkumarreddy/Documents/Codex/job application documents``.
    No extra archive directory is appended. ``variants`` maps ``resume`` and
    ``cover_letter`` to ``pdf`` bytes, ``tex`` bytes and a safe PDF ``filename``.
    The source filename is derived by replacing the PDF suffix with ``.tex``.
    Ordinary safe company names are preserved exactly as folder names;
    transformed unsafe names receive a hash suffix to prevent collisions.
    All storage, privacy and retry guarantees of archive_document_pair apply.
    The returned manifest is exactly the metadata published in manifest.json.
    This entry point records drafts only, never approval or submission.
    """
    archive_root = Path(os.path.abspath(os.fspath(root)))
    if archive_root.name != ARCHIVE_NAME:
        raise ValueError('root must be the directory named ' + ARCHIVE_NAME)
    if not isinstance(variants, Mapping) or set(variants) != {'resume', 'cover_letter'}:
        raise ValueError('Provide exactly resume and cover_letter variants')
    documents = {}
    for variant, values in variants.items():
        if not isinstance(values, Mapping):
            raise ValueError('Each variant must be a document mapping')
        filename = _filename(values.get('filename'), '.pdf')
        documents[variant] = {'document': values.get('pdf'), 'source_tex': values.get('tex'),
                              'filename': filename,
                              'source_filename': filename[:-4] + '.tex'}
    manifest = json.loads(_payload(company, role, draft_id, documents, 'draft')['manifest.json'])
    destination = archive_document_pair(root=archive_root.parent, company=company, role=role,
                                        draft_id=draft_id, documents=documents)
    return destination, manifest
