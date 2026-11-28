from __future__ import annotations

import re


CITIES = [
    ('Bengaluru', 'Karnataka', 12.97, 77.59, ['bengaluru', 'bangalore']),
    ('Pune', 'Maharashtra', 18.52, 73.86, ['pune']),
    ('Mumbai', 'Maharashtra', 19.08, 72.88, ['mumbai', 'bombay']),
    ('Navi Mumbai', 'Maharashtra', 19.03, 73.03, ['navi mumbai']),
    ('Thane', 'Maharashtra', 19.22, 72.98, ['thane']),
    ('Nagpur', 'Maharashtra', 21.15, 79.09, ['nagpur']),
    ('Delhi', 'Delhi', 28.61, 77.21, ['new delhi', 'delhi']),
    ('Noida', 'Uttar Pradesh', 28.54, 77.39, ['noida']),
    ('Greater Noida', 'Uttar Pradesh', 28.47, 77.50, ['greater noida']),
    ('Gurugram', 'Haryana', 28.46, 77.03, ['gurugram', 'gurgaon']),
    ('Faridabad', 'Haryana', 28.41, 77.32, ['faridabad']),
    ('Chandigarh', 'Chandigarh', 30.73, 76.78, ['chandigarh']),
    ('Mohali', 'Punjab', 30.70, 76.72, ['mohali', 'sahibzada ajit singh nagar']),
    ('Jaipur', 'Rajasthan', 26.91, 75.79, ['jaipur']),
    ('Lucknow', 'Uttar Pradesh', 26.85, 80.95, ['lucknow']),
    ('Kanpur', 'Uttar Pradesh', 26.45, 80.33, ['kanpur']),
    ('Dehradun', 'Uttarakhand', 30.32, 78.03, ['dehradun']),
    ('Indore', 'Madhya Pradesh', 22.72, 75.86, ['indore']),
    ('Bhopal', 'Madhya Pradesh', 23.26, 77.41, ['bhopal']),
    ('Ahmedabad', 'Gujarat', 23.02, 72.57, ['ahmedabad']),
    ('Gandhinagar', 'Gujarat', 23.22, 72.64, ['gandhinagar']),
    ('Sanand', 'Gujarat', 22.99, 72.38, ['sanand']),
    ('Vadodara', 'Gujarat', 22.31, 73.18, ['vadodara', 'baroda']),
    ('Surat', 'Gujarat', 21.17, 72.83, ['surat']),
    ('Chennai', 'Tamil Nadu', 13.08, 80.27, ['chennai', 'madras']),
    ('Coimbatore', 'Tamil Nadu', 11.02, 76.96, ['coimbatore']),
    ('Hosur', 'Tamil Nadu', 12.74, 77.83, ['hosur']),
    ('Madurai', 'Tamil Nadu', 9.93, 78.12, ['madurai']),
    ('Kochi', 'Kerala', 9.93, 76.27, ['kochi', 'cochin']),
    ('Thiruvananthapuram', 'Kerala', 8.52, 76.94, ['thiruvananthapuram', 'trivandrum']),
    ('Kozhikode', 'Kerala', 11.26, 75.78, ['kozhikode', 'calicut']),
    ('Kolkata', 'West Bengal', 22.57, 88.36, ['kolkata', 'calcutta']),
    ('Bhubaneswar', 'Odisha', 20.30, 85.82, ['bhubaneswar']),
    ('Mysuru', 'Karnataka', 12.30, 76.64, ['mysuru', 'mysore']),
    ('Mangaluru', 'Karnataka', 12.91, 74.86, ['mangaluru', 'mangalore']),
    ('Hyderabad', 'Telangana', 17.39, 78.49, ['hyderabad', 'secunderabad']),
    ('Visakhapatnam', 'Andhra Pradesh', 17.69, 83.22, ['visakhapatnam', 'vizag']),
    ('Vijayawada', 'Andhra Pradesh', 16.51, 80.65, ['vijayawada']),
    ('Tirupati', 'Andhra Pradesh', 13.63, 79.42, ['tirupati']),
    ('Patna', 'Bihar', 25.59, 85.14, ['patna']),
    ('Ranchi', 'Jharkhand', 23.34, 85.31, ['ranchi']),
    ('Guwahati', 'Assam', 26.14, 91.74, ['guwahati']),
    ('Raipur', 'Chhattisgarh', 21.25, 81.63, ['raipur']),
    ('Panaji', 'Goa', 15.49, 73.83, ['panaji', 'panjim']),
]


def locate_cities(location, work_mode=''):
    text = str(location or '').lower()
    if str(work_mode).lower().replace('-', '').replace(' ', '') == 'remote':
        return []
    if re.search(r'\b(pakistan|united states|usa|canada|united kingdom|australia)\b', text) and not re.search(r'\bindia\b', text):
        return []
    candidates = []
    for name, state, latitude, longitude, aliases in CITIES:
        for alias in aliases:
            for match in re.finditer(r'(?<!\w)' + re.escape(alias) + r'(?!\w)', text):
                if re.match(r'\s+(?:road|rd\.?|highway)\b', text[match.end():]):
                    continue
                candidates.append((match.start(), match.end(), name, state, latitude, longitude))
    candidates.sort(key=lambda item: -(item[1] - item[0]))
    accepted, seen, occupied = [], set(), []
    for start, end, name, state, latitude, longitude in candidates:
        if name in seen or any(start < other_end and end > other_start for other_start, other_end in occupied):
            continue
        accepted.append(dict(city=name, state=state, latitude=latitude, longitude=longitude,
                             precision='city_centroid', evidence='listing_location',
                             coordinate_source='Curated approximate city centre; not a verified office address'))
        seen.add(name)
        occupied.append((start, end))
    return sorted(accepted, key=lambda item: item['city'])
