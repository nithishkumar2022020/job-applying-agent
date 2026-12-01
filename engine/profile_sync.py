"""Explicit local extension pairing; persistent credentials, never profile copies."""
import hashlib
import hmac
import json
import re
import secrets
import time

from engine.apply_profile import export_apply_profile


def extension_origin(origin):
    return isinstance(origin, str) and re.fullmatch(r'chrome-extension://[a-p]{32}', origin) is not None


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def client_origin(origin, declared_id):
    declared = 'chrome-extension://' + declared_id if isinstance(declared_id, str) else None
    if origin:
        return origin if extension_origin(origin) and (not declared or declared == origin) else None
    return declared if extension_origin(declared) else None


class ProfileSync:
    def __init__(self, store, clock=time.time):
        self.store, self.clock = store, clock
        with store.connect() as connection:
            connection.executescript('''
                CREATE TABLE IF NOT EXISTS extension_pairing (
                    id INTEGER PRIMARY KEY, hash TEXT NOT NULL, expires REAL NOT NULL, failures INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS extension_clients (
                    origin TEXT PRIMARY KEY, hash TEXT NOT NULL, paired_at REAL NOT NULL);
            ''')

    def challenge(self):
        code = secrets.token_urlsafe(24)
        with self.store.connect() as connection:
            connection.execute('INSERT OR REPLACE INTO extension_pairing VALUES (1,?,?,0)', (digest(code), self.clock() + 300))
        return dict(code=code, expires_in=300)

    def pair(self, origin, code):
        if not extension_origin(origin) or not isinstance(code, str) or not 20 <= len(code) <= 100:
            raise ValueError('Invalid extension or connection code')
        token = secrets.token_urlsafe(32)
        accepted = False
        with self.store.connect() as connection:
            connection.execute('BEGIN IMMEDIATE')
            row = connection.execute('SELECT hash, expires, failures FROM extension_pairing WHERE id=1').fetchone()
            if row and row[1] > self.clock() and row[2] < 10:
                accepted = hmac.compare_digest(row[0], digest(code))
                if accepted:
                    connection.execute('DELETE FROM extension_pairing')
                    connection.execute('INSERT OR REPLACE INTO extension_clients VALUES (?,?,?)', (origin, digest(token), self.clock()))
                else:
                    connection.execute('UPDATE extension_pairing SET failures=failures+1 WHERE id=1')
        if not accepted:
            raise ValueError('Connection code expired, used or incorrect. Generate a new code in the local dashboard.')
        return dict(token=token)

    def authorised(self, origin, authorization):
        if not extension_origin(origin) or not isinstance(authorization, str) or not re.fullmatch(r'Bearer [A-Za-z0-9_-]{30,100}', authorization):
            return False
        with self.store.connect() as connection:
            row = connection.execute('SELECT hash FROM extension_clients WHERE origin=?', (origin,)).fetchone()
        return bool(row and hmac.compare_digest(row[0], digest(authorization[7:])))

    def revoke(self):
        with self.store.connect() as connection:
            connection.execute('DELETE FROM extension_clients')
            connection.execute('DELETE FROM extension_pairing')

    def clients(self):
        with self.store.connect() as connection:
            return [dict(origin=row[0], paired_at=row[1]) for row in connection.execute('SELECT origin,paired_at FROM extension_clients')]


def synced_profile(profile):
    result = export_apply_profile(profile)
    return dict(profile=result, revision=digest(json.dumps(result, sort_keys=True, separators=(',', ':'))))
