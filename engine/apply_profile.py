import io
import zipfile


EXTENSION_FILES = ('manifest.json', 'rules.js', 'autofill.js', 'popup.html', 'popup.css', 'popup.js')


def export_apply_profile(profile):
    personal = profile.get('personal', {})
    social = profile.get('socials', {})
    education = profile.get('education', {})
    fields = {
        'first_name': personal.get('first_name'),
        'last_name': personal.get('last_name'),
        'full_name': personal.get('full_name'),
        'email': personal.get('email'),
        'phone': personal.get('phone'),
        'linkedin': social.get('linkedin'),
        'github': social.get('github'),
        'degree': education.get('degree'),
        'field_of_study': education.get('field_of_study'),
        'graduation_year': education.get('graduation_year'),
        'full_time_years': profile.get('skills_and_experience', {}).get('total_years_experience'),
        'notice_days': profile.get('career_details', {}).get('current_notice_period_days'),
    }
    return {'schema_version': 1, 'fields': {key: str(value) for key, value in fields.items() if value is not None and value != ''}}


def extension_archive(base_dir):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as archive:
        for filename in EXTENSION_FILES:
            archive.writestr('review-and-fill/' + filename, (base_dir / 'extension' / filename).read_bytes())
    return buffer.getvalue()
