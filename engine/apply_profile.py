import io
import zipfile


EXTENSION_FILES = ('manifest.json', 'rules.js', 'autofill.js', 'submission.js', 'popup.html', 'popup.css', 'popup.js',
                   'icons/compass.svg', 'icons/icon-16.png', 'icons/icon-32.png', 'icons/icon-48.png', 'icons/icon-128.png')


def export_apply_profile(profile):
    personal = profile.get('personal', {})
    social = profile.get('socials', {})
    education = profile.get('education', {})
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
        'postal_code': personal.get('postal_code'),
        'linkedin': social.get('linkedin'),
        'github': social.get('github'),
        'portfolio': social.get('portfolio'),
        'degree': education.get('degree'),
        'field_of_study': education.get('field_of_study'),
        'graduation_year': education.get('graduation_year'),
        'institution': education.get('institution'),
        'full_time_years': profile.get('skills_and_experience', {}).get('total_years_experience'),
        'full_time_months': profile.get('skills_and_experience', {}).get('full_time_months'),
        'notice_days': profile.get('career_details', {}).get('current_notice_period_days'),
    }
    return {'schema_version': 1, 'fields': {key: str(value) for key, value in fields.items() if value is not None and value != ''}}


def extension_archive(base_dir):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as archive:
        for filename in EXTENSION_FILES:
            archive.writestr('review-and-fill/' + filename, (base_dir / 'extension' / filename).read_bytes())
    return buffer.getvalue()
