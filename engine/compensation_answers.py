"""Explicit opt-in compensation proposals, never reusable salary approval."""
import re
from decimal import Decimal, InvalidOperation, localcontext

from engine.apply_profile import validate_extra_profile


COMPENSATION=re.compile(r'\b(?:ctc|salary|compensation|cost to company)\b',re.I)
ALLOWED_WORDS=set('what is are was were your you please provide enter state indicate specify the a an of in for and current present last previous expected desired expectation expectations minimum maximum min max annual annually yearly year per annum monthly month base gross net take home takehome ctc salary compensation amount total package remuneration currency indian rupees rupee rs inr lpa lakh lakhs lac lacs numeric only required optional'.split())
UNSUITABLE=re.compile(r'\b(?:monthly|month|base|gross|net|take[ -]?home)\b',re.I)
FOREIGN=re.compile(r'[$€£¥]|\b(?:usd|eur|gbp|cad|aud|aed|sgd|dollars?|euros?|pounds?|yen)\b',re.I)
UNIT_WORDS=re.compile(r'\b(?:inr|rs|indian|rupees?|annual|annually|yearly|year|per|annum|lpa|lakhs?|lacs?)\b',re.I)


def number(value):
    text=format(Decimal(str(value)),'f')
    return text.rstrip('0').rstrip('.') if '.' in text else text


def scaled(value,multiplier,divide=False):
    value=Decimal(str(value))
    with localcontext() as precision:
        precision.prec=len(value.as_tuple().digits)+10
        return value/multiplier if divide else value*multiplier


def saved_compensation(profile):
    career=profile.get('career_details',{})
    values={key:career[key] for key in ('current_ctc_inr','expected_ctc_inr','expected_compensation') if career.get(key) is not None}
    validate_extra_profile(dict(career_details=values))
    return values


def compensation_facts(values):
    facts=[]
    for key,value in values.items():
        if key=='expected_compensation':
            statement='Expected compensation: Negotiable; fallback INR '+number(value['fallback_min_inr'])+'–'+number(value['fallback_max_inr'])+' per year; ask candidate for a single amount.'
        else:statement=('Current' if key=='current_ctc_inr' else 'Expected')+' CTC: INR '+number(value)+' per year.'
        facts.append(dict(id='profile:'+key,kind='compensation',text=statement,source=dict(kind='saved_profile',key='career_details.'+key)))
    return facts


def units(text):
    if re.search(r'\blpa\b',text,re.I):return Decimal(100000)
    if not re.search(r'\b(?:inr|rs|indian rupees?)\b|₹',text,re.I):return None
    if not re.search(r'\b(?:annual|annually|yearly|year|annum)\b',text,re.I):return None
    return Decimal(100000) if re.search(r'\b(?:lakhs?|lacs?)\b',text,re.I) else Decimal(1)


def option_amounts(option,question):
    text=option.strip().lower()
    if UNSUITABLE.search(text) or FOREIGN.search(text):return None
    if re.search(r'\b(?:inr|rs|indian rupees?)\b|₹',text,re.I):
        multiplier=units(text)
        if multiplier is None and units(question) is not None:multiplier=units(text+' per year')
    else:multiplier=units(text+' '+question)
    if multiplier is None:return None
    text=UNIT_WORDS.sub('',text).replace('₹','').replace(',','').replace('. ',' ').strip(' .()')
    match=re.fullmatch(r'(\d+(?:\.\d+)?)\s*(?:[-–—]|to)\s*(\d+(?:\.\d+)?)',text)
    if match:return tuple(scaled(value,multiplier) for value in match.groups())
    if re.fullmatch(r'\d+(?:\.\d+)?',text):return (scaled(text,multiplier),)
    return None


def validate_answer(field,answer):
    if field.get('type')=='number':
        try:value=Decimal(answer)
        except InvalidOperation:raise ValueError('Compensation must be a finite non-negative number') from None
        if not value.is_finite() or value<0:raise ValueError('Compensation must be a finite non-negative number')
    if field.get('type')=='select' and field.get('options',[]).count(answer)!=1:
        raise ValueError('Choose an exact unique compensation option')


def compose_compensation(field,context):
    label=field['label'];text=label+' '+field.get('context','')
    if not COMPENSATION.search(text):return None
    result=dict(state='missing',answer=None,reason='Ask the candidate for the exact compensation answer and units',question='Please confirm the compensation answer for: '+label,fact_ids=[],job_evidence_ids=[],review_required=True,requires_fresh_review=True)
    words=set(re.findall(r'[a-z]+',re.sub(r'cost to company','ctc',text,flags=re.I).lower()))
    kind=field.get('type','text')
    if words-ALLOWED_WORDS or UNSUITABLE.search(text) or FOREIGN.search(text) or kind not in ('text','textarea','number','select') or (kind!='select' and field.get('options')):
        result.update(state='manual',reason='Mixed, sensitive or unsupported compensation question: complete on the employer page')
        return result
    current=bool(re.search(r'\b(?:current|present|last|previous)\b',label,re.I))
    expected=bool(re.search(r'\b(?:expected|desired|expectations?)\b',label,re.I))
    if current==expected:return result
    minimum=bool(re.search(r'\b(?:minimum|min)\b',label,re.I))
    maximum=bool(re.search(r'\b(?:maximum|max)\b',label,re.I))
    if minimum and maximum:return result
    values=context['compensation'];preference=values.get('expected_compensation');multiplier=units(text)
    answer=None;key=None
    if current:
        if minimum or maximum:return result
        if not re.search(r'\bctc\b|cost to company',label,re.I):return result
        amount=values.get('current_ctc_inr');key='current_ctc_inr'
        if amount is None:return result
    elif minimum or maximum:
        if not preference or multiplier is None:return result
        amount=preference['fallback_min_inr' if minimum else 'fallback_max_inr'];key='expected_compensation'
    elif preference:
        key='expected_compensation';amount=None
        if kind in ('text','textarea'):answer='Negotiable'
        elif kind=='select':
            options=field.get('options',[])
            negotiable=[option for option in options if option.strip().lower()=='negotiable']
            if len(negotiable)==1:answer=negotiable[0]
            elif not negotiable:
                bounds=tuple(Decimal(str(preference[key])) for key in ('fallback_min_inr','fallback_max_inr'))
                matches=[option for option in options if option_amounts(option,text)==bounds]
                if len(matches)==1:answer=matches[0]
    else:
        amount=values.get('expected_ctc_inr');key='expected_ctc_inr'
        if amount is None:return result
    if answer is None and amount is not None:
        if kind=='number':
            if multiplier is not None:answer=number(scaled(amount,multiplier,divide=True))
        elif kind=='select':
            if current:
                matches=[option for option in field.get('options',[]) if option_amounts(option,text)==(Decimal(str(amount)),)]
                if len(matches)==1:answer=matches[0]
        elif multiplier is not None:answer=number(scaled(amount,multiplier,divide=True))
        else:answer='INR '+number(amount)+' per year'
    if answer is None or len(answer)>field.get('max_length',2000):return result
    validate_answer(field,answer)
    result.update(state='proposed',answer=answer,fact_ids=['profile:'+key],reason='Candidate-saved compensation fact or preference; fresh factual review required')
    result.pop('question',None)
    return result
