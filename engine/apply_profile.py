import io
import zipfile
import math
from datetime import date
from urllib.parse import urlsplit
from engine.profile_records import validate_history


EXTENSION_FILES = ('manifest.json', 'rules.js', 'controls.js', 'profile-sync.js', 'field-learning.js', 'automatic-sites.js', 'form-assistant.js', 'background.js', 'site-access.js', 'CAREER_AGENT_LICENSE.txt', 'THIRD_PARTY_NOTICES.txt', 'autofill.js', 'submission.js', 'attachment.js', 'popup.html', 'popup.css', 'popup-layout.js', 'popup.js',
                   'answer-runtime.js', 'reviewed-choice.js', 'assistant-bridge.js', 'answer-drafts.js', 'answer-drafts.css', 'wizard.js', 'wizard-runner.js', 'wizard-assistant.js', 'document-sync.js', 'document-runner.js', 'icons/compass.svg', 'icons/icon-16.png', 'icons/icon-32.png', 'icons/icon-48.png', 'icons/icon-128.png')


def validate_extra_profile(profile):
    if 'application_history' in profile:validate_history(profile['application_history'])
    career=profile.get('career_details',{})
    if not isinstance(career,dict):raise ValueError('Career preferences must be structured facts')
    for name in ('current_ctc_inr','expected_ctc_inr'):
        value=career.get(name)
        if value is not None and (type(value) not in (int,float) or not math.isfinite(value) or value<0):raise ValueError('CTC amounts must be non-negative finite annual INR values or unknown')
    preference=career.get('expected_compensation')
    if preference is not None:
        allowed={'currency','period','preference','fallback_min_inr','fallback_max_inr','single_amount_policy'}
        if not isinstance(preference,dict) or set(preference)!=allowed or preference.get('currency')!='INR' or preference.get('period')!='year' or preference.get('preference')!='negotiable_then_range' or preference.get('single_amount_policy')!='ask_candidate':raise ValueError('Expected compensation must explicitly describe negotiable-then-range annual INR preferences; exact amounts require candidate input')
        bounds=[preference['fallback_min_inr'],preference['fallback_max_inr']]
        if any(type(value) not in (int,float) or not math.isfinite(value) or value<0 for value in bounds) or bounds[0]>bounds[1]:raise ValueError('Expected compensation range must have finite, ordered annual INR bounds')
        if career.get('expected_ctc_inr') is not None:raise ValueError('Do not combine a fixed expected CTC with negotiable/range preferences')
    authorization=profile.get('work_authorization',{})
    if not isinstance(authorization,dict):raise ValueError('Work authorization must be structured facts')
    for name in ('authorized_to_work','requires_sponsorship_now','requires_sponsorship_future'):
        if name in authorization and type(authorization[name]) is not bool:raise ValueError('Work authorization and sponsorship facts must be explicit booleans')
    for name in ('authorized_countries','sponsorship_scope_countries'):
        if name in authorization and (not isinstance(authorization[name],list) or not 1<=len(authorization[name])<=20 or not all(isinstance(country,str) and country.strip() and len(country)<=100 for country in authorization[name])):raise ValueError('Authorization/sponsorship facts require an explicit country scope')
    for name in ('personal', 'socials', 'education', 'employment'):
        if name in profile and not isinstance(profile[name], dict):
            raise ValueError('Profile sections must be objects')
    personal, education = profile.get('personal', {}), profile.get('education', {})
    employment = profile.get('employment', {})
    for section, keys in ((personal, ('middle_name', 'phone_country_code', 'address_line1', 'address_line2', 'city', 'state', 'country', 'postal_code')),
                          (education, ('degree', 'field_of_study', 'institution')),
                          (employment, ('current_employer', 'current_job_title'))):
        for key in keys:
            value = section.get(key)
            if value is not None and (not isinstance(value, str) or len(value) > 300 or any(ord(character) < 32 for character in value)):
                raise ValueError('Contact, education and employment fields must be text up to 300 characters')
    languages = personal.get('languages', [])
    if not isinstance(languages, list) or not all(isinstance(value, str) and len(value) <= 100 for value in languages) or len(', '.join(languages)) > 300:
        raise ValueError('Languages must be a short list of language names')
    for value in profile.get('socials', {}).values():
        if value:
            try:
                parsed = urlsplit(value)
                if not isinstance(value, str) or len(value) > 300 or parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.username or parsed.password:
                    raise ValueError
            except (TypeError, ValueError, AttributeError):
                raise ValueError('Professional links must be HTTP(S) URLs without embedded credentials') from None
    grade, scale = education.get('gpa'), education.get('gpa_scale')
    for key, value in (('gpa', grade), ('gpa_scale', scale)):
        if value is not None and (type(value) not in (int, float) or not math.isfinite(value) or value < 0 or key == 'gpa_scale' and value == 0):
            raise ValueError('GPA and its scale must be finite, non-negative numbers with a positive scale')
    if grade is not None and scale is not None and grade > scale:
        raise ValueError('GPA cannot exceed its grading scale')
    available = profile.get('career_details', {}).get('available_start_date')
    if available:
        try:
            if not isinstance(available, str) or date.fromisoformat(available).isoformat() != available:
                raise ValueError
        except ValueError:
            raise ValueError('Available start date must be a valid YYYY-MM-DD date') from None
    if employment.get('status', '') not in ('', 'employed', 'not_employed'):
        raise ValueError('Select a valid current employment status')


def export_apply_profile(profile):
    personal = profile.get('personal', {})
    social = profile.get('socials', {})
    education = profile.get('education', {})
    experience = profile.get('skills_and_experience', {})
    employment = profile.get('employment', {})
    months = experience.get('full_time_months')
    years = round(months / 12, 4) if type(months) in (int, float) and math.isfinite(months) and months >= 0 else experience.get('total_years_experience')
    fields = {
        'first_name': personal.get('first_name'),
        'middle_name': personal.get('middle_name'),
        'last_name': personal.get('last_name'),
        'full_name': personal.get('full_name'),
        'email': personal.get('email'),
        'phone': personal.get('phone'),
        'phone_country_code': personal.get('phone_country_code'),
        'city': personal.get('city'),
        'state': personal.get('state'),
        'country': personal.get('country'),
        'address_line1': personal.get('address_line1'),
        'address_line2': personal.get('address_line2'),
        'postal_code': personal.get('postal_code'),
        'linkedin': social.get('linkedin'),
        'github': social.get('github'),
        'portfolio': social.get('portfolio'),
        'degree': education.get('degree'),
        'field_of_study': education.get('field_of_study'),
        'graduation_year': education.get('graduation_year'),
        'institution': education.get('institution'),
        'gpa': education.get('gpa'),
        'gpa_scale': education.get('gpa_scale'),
        'languages': ', '.join(personal.get('languages') or []),
        'current_employer': employment.get('current_employer') if employment.get('status') == 'employed' else None,
        'current_job_title': employment.get('current_job_title') if employment.get('status') == 'employed' else None,
        'available_start_date': profile.get('career_details', {}).get('available_start_date'),
        'full_time_years': years,
        'full_time_months': months,
        'notice_days': profile.get('career_details', {}).get('current_notice_period_days'),
    }
    result={'schema_version': 1, 'fields': {key: str(value) for key, value in fields.items() if value is not None and value != ''}}
    if 'application_history' in profile:result['records']=validate_history(profile['application_history'])
    return result


def extension_archive(base_dir):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as archive:
        for filename in EXTENSION_FILES:
            archive.writestr('review-and-fill/' + filename, (base_dir / 'extension' / filename).read_bytes())
    return buffer.getvalue()
