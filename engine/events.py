import json
import logging
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit, urlunsplit

LEVELS = ('debug', 'info', 'success', 'warning', 'error')


def redact(value):
    text = re.sub(r'\x1b\[[0-9;]*m', '', str(value or ''))
    if re.search(r'profile\.yaml|while parsing a block|mapping values are not allowed', text, re.I):
        return 'Private configuration error details omitted; check the local profile YAML format.'
    def safe_url(match):
        try:
            parts = urlsplit(match.group())
            return urlunsplit((parts.scheme, parts.hostname or '', parts.path, '', ''))
        except ValueError:
            return '[redacted URL]'
    text = re.sub(r'https?://[^\s<>]+', safe_url, text)
    text = re.sub(r'(?i)\bauthorization\s*[:=]\s*(?:Bearer\s+)?[^\s,;]+', '[redacted credential]', text)
    text = re.sub(r'(?i)\b(?:api[_-]?key|password|secret|token|email|phone)\s*[:=]\s*[^\s,;]+', '[redacted credential]', text)
    text = re.sub(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b', '[redacted email]', text)
    text = re.sub(r'(?<!\d)(?:\+91[ -]?)?[6-9]\d{9}(?!\d)', '[redacted phone]', text)
    text = re.sub(r'\b(?:AIza[\w-]{25,}|ghp_[\w]{20,}|gsk_[\w]{20,}|sk-[\w-]{20,})', '[redacted key]', text)
    return text[:1600]


class EventLog:
    def __init__(self, store):
        self.store = store
        with store.connect() as connection:
            connection.executescript('''
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL,
                    level TEXT NOT NULL, category TEXT NOT NULL, source TEXT NOT NULL,
                    run_id TEXT NOT NULL, message TEXT NOT NULL, details TEXT NOT NULL);
                CREATE INDEX IF NOT EXISTS events_created ON events(created_at);
                CREATE INDEX IF NOT EXISTS events_level ON events(level,id);
            ''')

    def write(self, message, level='info', category='service', source='', run_id='', details=None, clock=None):
        clock = (clock or datetime.now(timezone.utc)).astimezone(timezone.utc)
        details = {key: value for key, value in (details or {}).items() if key in ('status', 'fetched', 'details', 'deferred', 'completed', 'total', 'failed', 'candidates', 'excluded', 'duration_seconds', 'count', 'next_scan', 'last_checked') and isinstance(value, (str, int, float, bool, type(None)))}
        details = {key: redact(value) if isinstance(value, str) else value for key, value in details.items()}
        entry = dict(created_at=clock.isoformat(), level=level if level in LEVELS else 'info', category=redact(category)[:40],
                     source=redact(source)[:200], run_id=redact(run_id)[:80], message=redact(message), details=details)
        try:
            with self.store.connect() as connection:
                result = connection.execute('INSERT INTO events(created_at,level,category,source,run_id,message,details) VALUES (?,?,?,?,?,?,?)',
                                            tuple(entry[key] for key in ('created_at', 'level', 'category', 'source', 'run_id', 'message')) + (json.dumps(details),))
                entry['id'] = result.lastrowid
                connection.execute('DELETE FROM events WHERE created_at<? OR id<=(SELECT COALESCE(MAX(id),0)-20000 FROM events)', ((clock-timedelta(days=14)).isoformat(),))
            return entry
        except Exception as error:
            logging.getLogger('roleatlas.events').error('Persistent log write failed: %s', redact(error))
            return dict(entry, id=None)

    def listing(self, after=0, before=None, level='', category='', source='', query='', limit=200):
        conditions, values = ['id>?'], [after]
        if before is not None:
            conditions.append('id<?')
            values.append(before)
        for column, value in [('level', level), ('category', category)]:
            if value:
                conditions.append(column + '=?')
                values.append(value)
        for column, value in [('source', source), ('message', query)]:
            if value:
                conditions.append('instr(lower(' + column + '),lower(?))>0')
                values.append(value)
        limit = max(1, min(20000, limit))
        ascending = bool(after)
        with self.store.connect() as connection:
            connection.execute('BEGIN')
            rows = connection.execute('SELECT id,created_at,level,category,source,run_id,message,details FROM events WHERE ' + ' AND '.join(conditions) + ' ORDER BY id ' + ('ASC' if ascending else 'DESC') + ' LIMIT ?', (*values, limit)).fetchall()
            bounds = connection.execute('SELECT MIN(id),MAX(id),COUNT(*) FROM events').fetchone()
        if not ascending:
            rows.reverse()
        keys = ('id', 'created_at', 'level', 'category', 'source', 'run_id', 'message', 'details')
        items = [dict(zip(keys, row)) for row in rows]
        for item in items:
            item['details'] = json.loads(item['details'])
        return dict(items=items, oldest_id=bounds[0], latest_id=bounds[1] or 0, retained=bounds[2],
                    next_before=items[0]['id'] if len(items) == limit else None,
                    next_after=items[-1]['id'] if ascending and len(items) == limit else bounds[1] or 0,
                    retention_days=14, retention_limit=20000)
