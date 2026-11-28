import unittest
import json
from pathlib import Path

from engine.geography import locate_cities


class GeographyTests(unittest.TestCase):
    def test_aliases_and_provenance(self):
        places = locate_cities('Bangalore, India')
        self.assertEqual(places[0]['city'], 'Bengaluru')
        self.assertEqual(places[0]['precision'], 'city_centroid')
        self.assertEqual(places[0]['evidence'], 'listing_location')

    def test_specific_names_do_not_duplicate_parent_city(self):
        for location, expected in [('Navi Mumbai, India', 'Navi Mumbai'), ('Greater Noida, India', 'Greater Noida')]:
            self.assertEqual([place['city'] for place in locate_cities(location)], [expected])

    def test_multi_location_and_alias_deduplication(self):
        places = locate_cities('Bangalore / Bengaluru; Pune; Gurgaon, India')
        self.assertEqual([place['city'] for place in places], ['Bengaluru', 'Gurugram', 'Pune'])

    def test_no_state_or_india_centroid_guess(self):
        for location in ['India', 'Karnataka', 'Anywhere', '', 'Noidashire', 'San Francisco, USA', 'Hyderabad, Pakistan']:
            self.assertEqual(locate_cities(location), [])

    def test_remote_jobs_have_no_office_pin(self):
        self.assertEqual(locate_cities('Bangalore, India', 'remote'), [])

    def test_street_name_is_not_a_second_city(self):
        self.assertEqual([place['city'] for place in locate_cities('Hosur road Bangalore, India')], ['Bengaluru'])

    def test_bundled_state_boundaries_cover_all_current_state_names(self):
        from engine.discovery import STATES
        path = Path(__file__).resolve().parent.parent / 'web/data/india-states.geojson'
        data = json.loads(path.read_text())
        self.assertEqual(len(data['features']), 36)
        self.assertEqual({feature['properties']['name'] for feature in data['features']}, set(STATES))


if __name__ == '__main__':
    unittest.main()
