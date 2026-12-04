"""Country-scoped saved-fact authorization proposals with mandatory fresh review."""
import re


AUTHORIZATION=re.compile(r'\bauthori[sz](?:ed|ation)\b|\bright[ -]+to[ -]+work\b|\bsponsor\w*\b|\bvisa\b|\bwork permit\b|\bable\s+to\s+legally\s+work\b',re.I)
UNSAFE=re.compile(r'\b(?:not|no|never|without|unless|except|unable|ineligible|disabil\w*|consent|agree|criminal|convict\w*|citizen\w*|relocat\w*|spouse|visa type|visa status)\b|n[’\x27]t\b',re.I)
COUNTRIES={
    'india':'india', 'us':'united states', 'usa':'united states',
    'united states':'united states', 'united states of america':'united states',
    'uk':'united kingdom', 'united kingdom':'united kingdom',
    'canada':'canada', 'australia':'australia', 'singapore':'singapore',
}
PLACEHOLDERS={'','Select','Please select','Select an option'}


def normalized(text):
    return ' '.join(re.findall(r'[a-z0-9]+',text.lower().replace('.','')))


def country_name(value):
    name=normalized(value)
    return COUNTRIES.get(name,name)


def saved_authorization(profile):
    saved=profile.get('work_authorization',{})
    if not isinstance(saved,dict):return {}
    result={}
    for scope,keys in [('authorized_countries',('authorized_to_work',)),('sponsorship_scope_countries',('requires_sponsorship_now','requires_sponsorship_future'))]:
        countries=saved.get(scope)
        if not isinstance(countries,list) or not 1<=len(countries)<=20 or not all(isinstance(country,str) and re.fullmatch(r'[a-zA-Z. ]{1,100}',country) and normalized(country) for country in countries):continue
        result[scope]=list(countries)
        for key in keys:
            if type(saved.get(key)) is bool:result[key]=saved[key]
    return result


def authorization_facts(saved):
    facts=[]
    for key,value in saved.items():
        if type(value) is not bool:continue
        scope='authorized_countries' if key=='authorized_to_work' else 'sponsorship_scope_countries'
        facts.append(dict(id='profile:work_authorization.'+key,kind='work_authorization',text='Candidate-saved '+key+': '+('Yes' if value else 'No')+'; country scope: '+', '.join(saved[scope])+'.',source=dict(kind='saved_profile',key='work_authorization.'+key)))
    for scope in ('authorized_countries','sponsorship_scope_countries'):
        if scope in saved:
            facts.append(dict(id='profile:work_authorization.'+scope,kind='work_authorization',text='Candidate-saved '+scope+': '+', '.join(saved[scope])+'.',source=dict(kind='saved_profile',key='work_authorization.'+scope)))
    return facts


def yes_no_options(field):
    options=field.get('options',[])
    return options.count('Yes')==1 and options.count('No')==1 and all(option in PLACEHOLDERS or option in ('Yes','No') for option in options)


def validate_authorization_answer(field,answer):
    if field.get('type','text') not in ('text','select','radio') or answer not in ('Yes','No'):
        raise ValueError('Authorization requires an explicit Yes or No answer on a supported control')
    if field.get('type') in ('select','radio') and (not yes_no_options(field) or field.get('options',[]).count(answer)!=1):
        raise ValueError('Choose an exact unique Yes/No authorization option')


def compose_authorization(field,context):
    text=field['label']+' '+field.get('context','')
    if not AUTHORIZATION.search(text):return None
    result=dict(state='missing',answer=None,reason='An explicit matching country scope and candidate-saved boolean facts are required',question='Please confirm the country-scoped Yes/No answer for: '+field['label'],fact_ids=[],job_evidence_ids=[],review_required=True,requires_fresh_review=True,answer_kind='work_authorization')
    def manual():
        return dict(result,state='manual',reason='Ambiguous, compound, sensitive or unsupported authorization question: complete on the employer page')
    kind=field.get('type','text')
    if UNSAFE.search(text):return manual()
    if kind not in ('text','select','radio') or (kind=='text' and field.get('options')):return manual()
    saved=context['work_authorization'];aliases=dict(COUNTRIES)
    for scope in ('authorized_countries','sponsorship_scope_countries'):
        for country in saved.get(scope,[]):aliases[normalized(country)]=country_name(country)
    pattern=r'\b(?:'+'|'.join(re.escape(alias) for alias in sorted(aliases,key=len,reverse=True))+r')\b'
    countries={aliases[match.group()] for match in re.finditer(pattern,normalized(text))}
    label=normalized(field['label']);details=normalized(field.get('context',''))
    label=re.sub(pattern,'country',label);details=re.sub(pattern,'country',details)
    label=re.sub(r'\b(?:in|for) (?:the )?country\b','',label)
    label=re.sub(r'\bcountry\b','',label);label=' '.join(label.split())
    if details and not re.fullmatch(r'(?:(?:work country|country|location|to work in|in|for) )?country',details):return manual()
    authorization=bool(re.fullmatch(r'(?:are you )?(?:currently )?(?:legally )?authori[sz]ed to work|do you have (?:the )?(?:legal )?right to work|(?:legal )?right to work|work authori[sz]ation|are you able to legally work(?: in the region you are applying for)?',label))
    now=bool(re.search(r'\b(?:now|currently)\b',label));future=bool(re.search(r'\bfuture\b',label))
    sponsor=re.sub(r'\b(?:now|currently) (?:and or|or|and) (?:in (?:the )?)?future\b','',label)
    sponsor=re.sub(r'\bin (?:the )?future\b|\b(?:now|currently)\b','',sponsor)
    sponsor=' '.join(sponsor.split())
    sponsorship=bool(re.fullmatch(r'(?:do you|will you) (?:require|need) (?:an? |any )?(?:(?:visa|employer|employment|work visa|employer visa) )?sponsorship(?: (?:to work|for employment))?',sponsor))
    if not authorization and not sponsorship:return manual()
    if len(countries)!=1:return result
    country=next(iter(countries))
    scope='authorized_countries' if authorization else 'sponsorship_scope_countries'
    if country not in {country_name(value) for value in saved.get(scope,[])}:return result
    if authorization:keys=['authorized_to_work']
    elif now and future:keys=['requires_sponsorship_now','requires_sponsorship_future']
    elif future or (not now and sponsor.startswith('will you')):keys=['requires_sponsorship_future']
    else:keys=['requires_sponsorship_now']
    values=[saved.get(key) for key in keys]
    if not all(type(value) is bool for value in values) or len(set(values))!=1:return result
    answer='Yes' if values[0] else 'No'
    if kind in ('select','radio') and not yes_no_options(field):
        return dict(result,reason='Native control needs unique exact Yes and No options; no euphemism matching')
    if len(answer)>field.get('max_length',2000):return result
    result.update(state='proposed',answer=answer,fact_ids=['profile:work_authorization.'+key for key in keys+[scope]],reason='Explicit candidate-saved '+', '.join(keys)+' for '+country+'; fresh factual review required')
    result.pop('question',None)
    return result
