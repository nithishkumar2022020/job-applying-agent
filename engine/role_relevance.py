"""Role-family screening before incidental tool names can influence ranking."""
import re

COMMERCIAL = re.compile(r'\b(sales|pre[- ]?sales|business development|business analyst|financial analyst|executive|account (?:executive|manager)|customer success|marketing|recruiter|recruitment|human resources|talent acquisition)\b', re.I)
SUPPORT = re.compile(r'\b(support|help[- ]?desk|service[- ]?desk|technical services|customer service|call cent(?:er|re))\b', re.I)
UNRELATED = re.compile(r'\b(mechanical|mechanics|manufacturing|pjm|project management|civil|cad|order management|production planning|procurement|supply chain|dmpk|bioanalysis|biochemistry|microbiology|pharmacology|chemist|chemical|field service|finance system administrator)\b', re.I)
SOFTWARE = re.compile(r'\b(software|developer|programmer|python|full[- ]?stack|back[- ]?end|front[- ]?end|devops|sde|data (?:engineer(?:ing)?|scientist|science|analyst)|decision science|computational science|machine learning|artificial intelligence|genai|generative ai|ai[/ -]ml|ai engineer|firmware|embedded software|wlan|electronics|semiconductor|test automation|automation engineer|technology analyst|application development)\b', re.I)
CONTEXTUAL_SKILLS = frozenset(('aws', 'azure', 'azure container apps', 'docker'))
ECE = re.compile(r'\b(hil|hardware[- ]in[- ](?:the[- ])?loop|ecu|firmware|embedded (?:sw|software)|wlan|electronics|semiconductor|ethernet validation)\b', re.I)
ECE_DUTIES = re.compile(r'\b(hil|hardware[- ]in[- ](?:the[- ])?loop|ecu|firmware|embedded (?:sw|software)|wlan|ethernet validation)\b', re.I)
BACKEND = re.compile(r'\b(back[- ]?end|full[- ]?stack|rest\s*apis?|fastapi|django|flask|data (?:pipelines?|engineering))\b', re.I)
THERMAL = re.compile(r'\b(thermal management|refrigeration|heat pump|vehicle energy flow)\b', re.I)
AI_SOLUTIONS = re.compile(r'\b(?:ai|genai|generative ai|voice ai|llm)\s+solutions? engineer\b', re.I)
SPECIALIST_STACKS = (
    ('.NET', r'(?<!\w)(?:\.net(?:\s+core)?|dot[ -]?net|asp\.?net|c\#)(?!\w)'),
    ('Angular', r'\bangular(?:js)?\b'),
    ('React', r'\breact(?:js|\.js)?\b'),
    ('Java', r'\bjava\b|\bspring\s*boot\b'),
    ('PHP', r'\bphp\b|\blaravel\b'),
    ('Ruby', r'\bruby\b|\bruby on rails\b'),
    ('SAP', r'\bsap\b|\babap\b'),
    ('Salesforce', r'\bsalesforce\b'),
    ('front-end development', r'\bfront[- ]?end\b'),
    ('network/WAN/WLAN engineering', r'\b(?:wan|wlan|sd[- ]?wan|lan|noc|network(?:ing)? engineer|network administrator|network operations|routing and switching)\b'),
)


def specialist_mismatch(title, sections, profile_skills):
    saved = ' ; '.join(profile_skills)
    ai_or_ml_title = bool(re.search(r'\b(ai|genai|generative ai|llm|machine learning|ml|rag|agentic)\b', title, re.I))
    for label, pattern in SPECIALIST_STACKS:
        if re.search(pattern, saved, re.I):
            continue
        if label == 'React' and re.search(r'\b(?:next\.?js|react)\b', saved, re.I):
            continue
        if label == 'front-end development' and re.search(r'\b(?:angular|react|next\.?js|vue|javascript|typescript)\b', saved, re.I):
            continue
        if re.search(pattern, title, re.I) and not (ai_or_ml_title and label in ('React', 'front-end development')):
            return f'Specialist stack mismatch: {label} role; this specialisation is not in the saved profile'
        if ai_or_ml_title and label in ('React', 'front-end development', 'Java'):
            continue
        for section in sections:
            if section['kind'] in ('company', 'preferred'):
                continue
            for statement in re.split(r'[;\n]|(?<=[.!?])\s+', section['text']):
                if not re.search(pattern, statement, re.I):
                    continue
                if re.search(r'\b(?:preferred|optional|nice to have|good to have|not required|not mandatory|or|(?:any|at least) one of|such as|for example)\b|\be\.g\.', statement, re.I):
                    continue
                if re.search(r'\b(?:must|required|mandatory|essential)\b', section['heading'] + ' ' + statement, re.I):
                    return f'Specialist stack mismatch: employer requires {label}, which is not in the saved profile'
    return None


def screening_title(title, company=''):
    if company:
        title = re.split(r'\s*(?:,|\||\s[-–—]\s|\s+at\s+)\s*' + re.escape(company) + r'(?=$|\s|[,|])', title, maxsplit=1, flags=re.I)[0]
    primary, separator, suffix = title.partition(',')
    if separator and SOFTWARE.search(primary) and re.search(r'\buniversity talent acquisition\b', suffix, re.I):
        return primary.strip()
    return title.strip()


def ece_role(title, role_text):
    return bool(ECE.search(title) or ECE_DUTIES.search(role_text))


def solution_duty(title, role_text):
    if AI_SOLUTIONS.search(title):
        return re.search(r'(?:^|[.!?:]\s+|[-•]\s+)(?:write|design|build|develop|test|iterate|deploy|red[- ]team)\b[^.!?]{0,120}\b(?:system prompts?|agent flows?|conversation flows?|(?:voice|llm|ai) agents?|backend services?|(?:rest )?apis?)\b', role_text, re.I)
    return None


def role_relevance(title, role_text, matched_skills, ai_title):
    role_title = title.split(',', 1)[0]
    commercial_title = role_title if SOFTWARE.search(role_title) else title
    if COMMERCIAL.search(commercial_title):
        return False, False, 'Sales/commercial/recruiting role rather than the requested engineering/GenAI track'
    if SUPPORT.search(title):
        return False, False, 'Support/helpdesk/service role rather than software development or GenAI engineering'
    if UNRELATED.search(title):
        return False, False, 'Unrelated engineering, operations or laboratory discipline; not a software/GenAI or ECE technical opening'
    if THERMAL.search(role_text) and (re.search(r'model[- ]?based|model(?:ling|ing)|simulation', title, re.I) or not SOFTWARE.search(title)) and not (ai_title or BACKEND.search(title)):
        return False, False, 'Vehicle-energy/thermal modelling duties, not a GenAI/backend or ECE software opening; incidental Python scripting is insufficient'
    strong = [skill for skill in matched_skills if skill.lower() not in CONTEXTUAL_SKILLS]
    solution_duties = bool(solution_duty(title, role_text))
    if AI_SOLUTIONS.search(title):
        if re.search(r'\b(?:carry|meet|achieve|own)\b[^.!?]{0,35}\b(?:sales|revenue) (?:quotas?|targets?)\b|\bclose (?:sales|deals)\b|\bpre[- ]?sales (?:role|position)\b', role_text, re.I):
            return False, False, 'Sales/commercial solutions duties rather than hands-on AI deployment engineering'
        if not solution_duties:
            return False, False, 'AI solutions title without verified hands-on prompt, agent or software implementation duties'
    ece_fit = ece_role(title, role_text)
    technical = bool(ai_title or solution_duties or SOFTWARE.search(title) or ece_fit or (
        re.search(r'\b(engineer|scientist)\b', title, re.I)
        and (SOFTWARE.search(role_text) or strong)))
    explicit_ai_duty = re.search(r'\b(?:mandatory|required)\s+skills?\s*:\s*(?:AI Native|Agentic AI|Generative AI|GenAI)\b', role_text, re.I)
    stack_fit = bool(ai_title or solution_duties or strong or (technical and explicit_ai_duty))
    if ece_fit and not (ai_title or explicit_ai_duty or BACKEND.search(title + ' ' + role_text) or any(skill.lower() not in ('python', 'c', 'c++', 'c#') for skill in strong)):
        stack_fit = False
    return technical, stack_fit, None
