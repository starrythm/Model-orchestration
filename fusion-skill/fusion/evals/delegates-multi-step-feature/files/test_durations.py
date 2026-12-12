import unittest

from durations import parse_duration


class ParseDurationTests(unittest.TestCase):
    def test_hours_and_minutes(self):
        self.assertEqual(parse_duration("1h30m"), 5400)

    def test_seconds(self):
        self.assertEqual(parse_duration("45s"), 45)

    def test_days_with_space(self):
        self.assertEqual(parse_duration("2d 4h"), 187200)

    def test_bare_number_is_seconds(self):
        self.assertEqual(parse_duration("90"), 90)

    def test_garbage_raises(self):
        with self.assertRaises(ValueError):
            parse_duration("soon")


if __name__ == "__main__":
    unittest.main()
