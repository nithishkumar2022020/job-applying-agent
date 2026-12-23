"""Private local Gemini setup; never enables AI or exports credentials."""
import getpass
import json
import logging
import os
import re
import stat
import uuid
import warnings
from contextlib import contextmanager
from pathlib import Path
from engine.gemini_credentials import normalize_key_input, valid_gemini_key


FILENAME = 'gemini.json'
DIRECTORY_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW


class CredentialError(ValueError):
    pass


@contextmanager
def credential_directory(base, create=False):
    descriptor = os.open(Path(base).resolve(), DIRECTORY_FLAGS)
    try:
        for component in ('data', 'private-credentials'):
            if create:
                try:
                    os.mkdir(component, mode=0o700, dir_fd=descriptor)
                except FileExistsError:
                    pass
            child = os.open(component, DIRECTORY_FLAGS, dir_fd=descriptor)
            os.close(descriptor)
            descriptor = child
            details = os.fstat(descriptor)
            if details.st_uid != os.getuid() or details.st_mode & (0o077 if component == 'private-credentials' else 0o022):
                raise CredentialError('Local credential directory must be owned by you and private (mode 700).')
        yield descriptor
    finally:
        os.close(descriptor)


def validate(key, model):
    if not isinstance(key, str) or not key:
        raise CredentialError('Key input was empty. Paste the actual AI Studio key value; no value was saved.')
    if len(key) < 20:
        raise CredentialError('Key input is too short. Paste the actual key value, not the name GEMINI_API_KEY; no value was saved.')
    if not valid_gemini_key(key, minimum=20):
        raise CredentialError('Key contains internal whitespace/unsupported characters or is too long. Paste only the key value; no value was saved.')
    if not isinstance(model, str) or not re.fullmatch(r'gemini-[A-Za-z0-9][A-Za-z0-9._-]{0,99}', model):
        raise CredentialError('Enter the exact Gemini model ID, beginning with gemini-.')


def read_credentials(base):
    try:
        with credential_directory(base) as directory:
            descriptor = os.open(FILENAME, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
            with os.fdopen(descriptor, 'rb') as stream:
                details = os.fstat(stream.fileno())
                if (not stat.S_ISREG(details.st_mode) or details.st_uid != os.getuid()
                        or details.st_mode & 0o077 or details.st_nlink != 1 or details.st_size > 8192):
                    raise CredentialError('Local credential file must be a private, owner-only regular file (mode 600).')
                value = json.loads(stream.read(8193))
        if not isinstance(value, dict) or set(value) != {'version', 'gemini_api_key', 'gemini_model'} or value['version'] != 1:
            raise CredentialError('Local credential file has an invalid format; run credentials setup again.')
        validate(value['gemini_api_key'], value['gemini_model'])
        return value
    except FileNotFoundError:
        return None
    except CredentialError:
        raise
    except (OSError, ValueError, TypeError):
        raise CredentialError('Local credential file is unreadable or unsafe; no credentials were loaded.') from None


def save_credentials(base, key, model):
    validate(key, model)
    read_credentials(base)
    content = (json.dumps(dict(version=1, gemini_api_key=key, gemini_model=model))+'\n').encode()
    temporary = '.pending-'+uuid.uuid4().hex
    try:
        with credential_directory(base, create=True) as directory:
            descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=directory)
            try:
                with os.fdopen(descriptor, 'wb') as stream:
                    os.fchmod(stream.fileno(), 0o600)
                    stream.write(content)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(temporary, FILENAME, src_dir_fd=directory, dst_dir_fd=directory)
                os.fsync(directory)
            finally:
                try:
                    os.unlink(temporary, dir_fd=directory)
                except FileNotFoundError:
                    pass
    except OSError:
        raise CredentialError('Could not save the local credential file privately; no key was printed.') from None
    return dict(saved=True, model=model, ai_enabled=False,
                path=str(Path(base).resolve()/'data/private-credentials'/FILENAME))


def load_local_credentials(base, env=None):
    env = os.environ if env is None else env
    try:
        value = read_credentials(base)
    except CredentialError:
        logging.getLogger(__name__).warning('Private Gemini credentials were not loaded: unsafe file or permissions. Run credentials status/setup locally.')
        return dict(loaded=False, error='unsafe_local_credentials')
    if value is None:
        return dict(loaded=False, error=None)
    env.setdefault('GEMINI_API_KEY', value['gemini_api_key'])
    env.setdefault('GEMINI_MODEL', value['gemini_model'])
    return dict(loaded=True, error=None)


def credential_status(base):
    value = read_credentials(base)
    return dict(stored=value is not None, model=value['gemini_model'] if value else None,
                environment_key_present=bool(os.environ.get('GEMINI_API_KEY')), ai_enabled_by_setup=False)


def clear_credentials(base):
    if read_credentials(base) is None:
        return dict(removed=False)
    with credential_directory(base) as directory:
        os.unlink(FILENAME, dir_fd=directory)
        os.fsync(directory)
    return dict(removed=True, note='Restart running processes to clear keys already loaded in memory. Explicit environment variables are unchanged.')


def setup_credentials(base, default_model='', *, ask=input, secret_reader=None):
    reader = secret_reader or getpass.getpass
    try:
        model = ask('Exact Gemini model ID'+(' ['+default_model+']' if default_model else '')+': ').strip() or default_model
    except EOFError:
        raise CredentialError('Run credentials setup in your own interactive Terminal; no value was saved.') from None
    if not re.fullmatch(r'gemini-[A-Za-z0-9][A-Za-z0-9._-]{0,99}', model) or model.startswith('gemini-2.0-'):
        raise CredentialError('Choose a current Gemini model ID before entering a key. Gemini 2.0 is retired; no key was read or saved.')
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', getpass.GetPassWarning)
            key = normalize_key_input(reader('Paste Gemini API key (hidden; never printed): '))
            repeated = normalize_key_input(reader('Paste again to confirm (hidden): '))
    except (getpass.GetPassWarning, EOFError, OSError):
        raise CredentialError('A hidden terminal prompt is required. Run credentials setup in your own interactive Terminal; do not paste the key into chat.') from None
    if key != repeated:
        raise CredentialError('Keys did not match; no value was saved.')
    return save_credentials(base, key, model)
