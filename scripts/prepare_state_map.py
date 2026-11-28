import argparse
import hashlib
import json
from pathlib import Path


NAMES = ['Andaman and Nicobar Islands', 'Andhra Pradesh', 'Arunachal Pradesh', 'Assam', 'Bihar',
         'Chandigarh', 'Chhattisgarh', 'Dadra and Nagar Haveli and Daman and Diu', 'Delhi', 'Goa',
         'Gujarat', 'Haryana', 'Himachal Pradesh', 'Jammu and Kashmir', 'Jharkhand', 'Karnataka',
         'Kerala', 'Ladakh', 'Lakshadweep', 'Madhya Pradesh', 'Maharashtra', 'Manipur', 'Meghalaya',
         'Mizoram', 'Nagaland', 'Odisha', 'Puducherry', 'Punjab', 'Rajasthan', 'Sikkim', 'Tamil Nadu',
         'Telangana', 'Tripura', 'Uttar Pradesh', 'Uttarakhand', 'West Bengal']
CODES = ['AN', 'AP', 'AR', 'AS', 'BR', 'CH', 'CT', 'DH', 'DL', 'GA', 'GJ', 'HR', 'HP', 'JK', 'JH',
         'KA', 'KL', 'LA', 'LD', 'MP', 'MH', 'MN', 'ML', 'MZ', 'NL', 'OR', 'PY', 'PB', 'RJ', 'SK',
         'TN', 'TG', 'TR', 'UP', 'UT', 'WB']


def prepare(source):
    data = json.loads(source.read_text())
    names = dict(zip(CODES, NAMES))
    if {feature['properties']['shapeISO'].removeprefix('IN-') for feature in data['features']} != set(CODES):
        raise ValueError('Expected all 36 state/UT geometries')
    def rounded(value):
        return [rounded(item) for item in value] if isinstance(value, list) else round(value, 4)
    for feature in data['features']:
        properties = feature['properties']
        code = properties['shapeISO'].removeprefix('IN-')
        feature['properties'] = dict(name=names[code], iso=properties['shapeISO'])
        feature['geometry']['coordinates'] = rounded(feature['geometry']['coordinates'])
    base = Path(__file__).resolve().parent.parent
    (base / 'web/data/india-states.geojson').write_text(json.dumps(data, separators=(',', ':')))
    print('Prepared 36 state/UT boundaries; names normalised, coordinates rounded to four decimals')
    print('Source SHA256:', hashlib.sha256(source.read_bytes()).hexdigest())


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('source', type=Path)
    prepare(parser.parse_args().source)
