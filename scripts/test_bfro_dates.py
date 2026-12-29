"""Check uncertainty-preserving normalization with no network or file writes."""
import unittest

from review_bfro_dates import normalize, effective_date


class DateReviewTests(unittest.TestCase):
    def test_unresolved_context_never_falls_back_to_exact_candidate(self):
        candidate = normalize({'year': '2015', 'month': 'September', 'date': '30'})
        candidate['contextual_decision'] = {'reported_value': None, 'precision': 'unresolved'}
        self.assertIsNone(effective_date(candidate)['value'])
        self.assertEqual(effective_date(candidate)['precision'], 'unresolved')

    def test_context_reduces_precision(self):
        candidate = normalize({'year': '2004', 'month': 'October', 'date': '22'})
        candidate['contextual_decision'] = {'reported_value': '2004-10', 'precision': 'month'}
        self.assertEqual(effective_date(candidate)['value'], '2004-10')

    def test_real_calendar_days(self):
        self.assertEqual(normalize({'year': '2000', 'month': 'February', 'date': '29th'})['normalized_published_value'], '2000-02-29')
        self.assertIsNone(normalize({'year': '2001', 'month': 'February', 'date': '29'})['normalized_published_value'])

    def test_missing_day_does_not_become_first(self):
        result = normalize({'year': '1995', 'month': 'July'})
        self.assertEqual(result['normalized_published_value'], '1995-07')
        self.assertIsNone(result['encounter_time'])

    def test_uncertainty_is_preserved(self):
        for year in ['1975?', '1978-1979', '1990 or 1991']:
            result = normalize({'year': year, 'month': 'May', 'date': '15'})
            self.assertIsNone(result['normalized_published_value'])
        for day in ['15 or 16', 'around the 15th', '20th(?)']:
            result = normalize({'year': '2000', 'month': 'May', 'date': day})
            self.assertEqual(result['precision'], 'month')
            self.assertEqual(result['raw']['date'], day)

    def test_field_contradictions_are_not_silently_overridden(self):
        result = normalize({'year': '2011', 'month': 'May', 'date': '4/15/2011'})
        self.assertIn('conflicting_source_month', result['flags'])
        self.assertIsNone(result['normalized_published_value'])

    def test_no_two_digit_century_guess(self):
        result = normalize({'year': '1999', 'month': 'July', 'date': '10/26/03'})
        self.assertIn('two_digit_year_not_corroborated', result['flags'])
        self.assertIsNone(result['normalized_published_value'])

    def test_full_dates_and_month_year(self):
        for day in ['7/4/1995', 'July 4th', 'July 4, 1995']:
            self.assertEqual(normalize({'year': '1995', 'month': 'July', 'date': day})['normalized_published_value'], '1995-07-04')
        self.assertEqual(normalize({'year': '1966', 'month': 'August', 'date': '8/1966'})['normalized_published_value'], '1966-08')


if __name__ == '__main__':
    unittest.main()
