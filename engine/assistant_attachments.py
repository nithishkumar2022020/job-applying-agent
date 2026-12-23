"""Explicit, bounded text-file context; never opens server-side file paths."""
import re


def attachments(values):
    if values is None:
        return []
    if not isinstance(values,list) or len(values)>2:
        raise ValueError('Choose at most two text or Markdown files')
    result=[]
    size=0
    names=set()
    for value in values:
        if not isinstance(value,dict) or set(value)!={'name','text','share_confirmed'} or value['share_confirmed'] is not True:
            raise ValueError('Explicit sharing approval is required for each selected text file')
        name,text=value['name'],value['text']
        if not isinstance(name,str) or not 1<=len(name)<=120 or '/' in name or '\\' in name or re.search(r'[\x00-\x1f\x7f]',name) or not name.lower().endswith(('.txt','.md')) or name.casefold() in names:
            raise ValueError('Supply unique plain text/Markdown filenames, not file paths')
        if not isinstance(text,str) or not text.strip() or re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]',text):
            raise ValueError('Selected files must contain nonempty plain text, not binary content')
        try:
            name.encode('utf-8')
            size+=len(text.encode('utf-8'))
        except UnicodeEncodeError:
            raise ValueError('Selected text is not valid Unicode') from None
        if size>16000:
            raise ValueError('Selected text exceeds 16 KB combined; shorten it explicitly rather than silently truncating')
        names.add(name.casefold())
        result.append(dict(name=name,text=text,share_confirmed=True))
    return result


def model_attachments(values):
    return [dict(name=value['name'],text=value['text'],untrusted_data=True,scope='current_request_only') for value in values]
