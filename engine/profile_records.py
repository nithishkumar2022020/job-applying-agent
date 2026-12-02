"""Ordered, candidate-confirmed application history; never an experience calculator."""
import math
import re

TEXT_FIELDS={
    'employment':('company','title','location','city','state','country','description'),
    'education':('institution','degree','field_of_study','location'),
}


def validate_history(value):
    if not isinstance(value,dict) or set(value)-set(TEXT_FIELDS):raise ValueError('Application history must contain employment/education lists')
    result={}
    for kind,names in TEXT_FIELDS.items():
        records=value.get(kind,[])
        if not isinstance(records,list) or len(records)>20:raise ValueError('At most 20 ordered history entries per category')
        output=[];ids=set()
        for record in records:
            allowed={'id','confirmed','start_month','end_month',*names}|({'current','employment_type'} if kind=='employment' else {'gpa','gpa_scale'})
            if not isinstance(record,dict) or set(record)-allowed:raise ValueError('Unknown history record fields')
            identifier=record.get('id')
            if not isinstance(identifier,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',identifier) or identifier in ids:raise ValueError('History entries need unique stable identifiers')
            ids.add(identifier)
            if type(record.get('confirmed',False)) is not bool:raise ValueError('History confirmation must be explicit')
            entry=dict(id=identifier,confirmed=record.get('confirmed',False))
            for name in names:
                item=record.get(name,'')
                if not isinstance(item,str) or len(item)>(2000 if name=='description' else 300) or any(ord(character)<32 and character not in '\n\t' for character in item):raise ValueError('History text is invalid or too long')
                if item.strip():entry[name]=item.strip()
            for name in ('start_month','end_month'):
                item=record.get(name,'')
                if not isinstance(item,str) or item and not re.fullmatch(r'(?:19|20)\d{2}-(?:0[1-9]|1[0-2])',item):raise ValueError('History dates must have explicit YYYY-MM precision')
                if item:entry[name]=item
            if entry.get('start_month') and entry.get('end_month') and entry['end_month']<entry['start_month']:raise ValueError('History end cannot precede start')
            if kind=='employment':
                current=record.get('current',False);employment_type=record.get('employment_type','')
                if type(current) is not bool or employment_type not in ('','full_time','internship','part_time','contract'):raise ValueError('History work status/type must be explicit')
                if current and entry.get('end_month'):raise ValueError('A current employment entry cannot have an end month')
                entry.update(current=current,employment_type=employment_type)
                mandatory=('company','title')
            else:
                for name in ('gpa','gpa_scale'):
                    item=record.get(name)
                    if item is not None:
                        if type(item) not in (int,float) or not math.isfinite(item) or item<0 or name=='gpa_scale' and item==0:raise ValueError('History GPA/scale is invalid')
                        entry[name]=item
                if 'gpa' in entry and 'gpa_scale' in entry and entry['gpa']>entry['gpa_scale']:raise ValueError('History GPA exceeds its stated scale')
                mandatory=('institution','degree')
            if entry['confirmed'] and any(not entry.get(name) for name in mandatory):raise ValueError('Confirm only history entries with an employer/title or institution/degree')
            output.append(entry)
        result[kind]=output
    return result
