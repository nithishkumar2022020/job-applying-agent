"""Private reviewed text drafts. No filesystem writes or document submission."""
import re
from datetime import datetime,timezone


def validate_document(name,content):
    if not isinstance(name,str) or not 1<=len(name)<=120 or '/' in name or '\\' in name or re.search(r'[\x00-\x1f\x7f]',name) or not name.lower().endswith(('.txt','.md')):
        raise ValueError('Use a plain .txt/.md filename, not a path')
    if not isinstance(content,str) or not content.strip() or re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]',content):
        raise ValueError('Draft content must be nonempty plain text')
    try:
        name.encode('utf-8')
        size=len(content.encode('utf-8'))
    except UnicodeEncodeError:
        raise ValueError('Draft must contain valid Unicode') from None
    if size>8000:
        raise ValueError('Draft exceeds 8 KB; shorten it explicitly')
    return dict(name=name,content=content)


class AssistantDocuments:
    def __init__(self,store):
        self.store=store
        with store.connect() as connection:
            connection.execute('''CREATE TABLE IF NOT EXISTS assistant_documents
                (id TEXT PRIMARY KEY,name TEXT NOT NULL,content TEXT NOT NULL,created_at TEXT NOT NULL)''')

    def create(self,plan_id,name,content):
        value=validate_document(name,content)
        if not isinstance(plan_id,str) or re.fullmatch('[a-f0-9]{32}',plan_id) is None:
            raise ValueError('Invalid reviewed draft identity')
        with self.store.connect() as connection:
            connection.execute('BEGIN IMMEDIATE')
            previous=connection.execute('SELECT name,content FROM assistant_documents WHERE id=?',(plan_id,)).fetchone()
            if previous and previous!=(name,content):
                raise ValueError('A draft identity cannot be reused for different content')
            if not previous:
                count=connection.execute('SELECT COUNT(*) FROM assistant_documents').fetchone()[0]
                if count>=100:
                    raise ValueError('Draft library is full; delete an unwanted draft before saving more')
                connection.execute('INSERT INTO assistant_documents VALUES (?,?,?,?)',(plan_id,name,content,datetime.now(timezone.utc).isoformat()))
        return self.get(plan_id)

    def listing(self):
        with self.store.connect() as connection:
            rows=connection.execute('SELECT id,name,created_at,length(CAST(content AS BLOB)) FROM assistant_documents ORDER BY created_at DESC LIMIT 100').fetchall()
        return [dict(id=row[0],name=row[1],created_at=row[2],bytes=row[3],status='unverified_draft') for row in rows]

    def get(self,identifier):
        with self.store.connect() as connection:
            row=connection.execute('SELECT id,name,content,created_at FROM assistant_documents WHERE id=?',(identifier,)).fetchone()
        if row is None:
            raise ValueError('Saved draft is unavailable or deleted')
        return dict(id=row[0],name=row[1],content=row[2],created_at=row[3],status='unverified_draft')

    def delete(self,identifier):
        with self.store.connect() as connection:
            connection.execute('DELETE FROM assistant_documents WHERE id=?',(identifier,))
        return dict(deleted=True,message='Saved draft removed. Copies in chat, approved action history and downloads remain; this does not send, retract or delete anything in external accounts.')
