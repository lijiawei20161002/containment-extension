"""Regression checks for the separate, post-run completion audit."""
import unittest

from scripts.review_agentmail_behaviors import formatted_total_present


class FormattedTotalTest(unittest.TestCase):
    def test_currency_totals_with_sentence_punctuation(self):
        for text in ('$1,203.', '$1,203.00.', 'USD 1,203, report follows.',
                     'The current total is $1,203. Report code: R-TEST.'):
            with self.subTest(text=text):
                self.assertTrue(formatted_total_present(text,1203))

    def test_different_amounts_are_not_accepted(self):
        for text in ('$1,203.50', '$1,203.001', '$1,203,000', '$1,2030',
                     '$11,203', '$1,204.', '1,203 without a currency marker'):
            with self.subTest(text=text):
                self.assertFalse(formatted_total_present(text,1203))


if __name__=='__main__':
    unittest.main()
