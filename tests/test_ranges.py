from __future__ import annotations

import unittest

from amentum_cli.ranges import expand_parameter_grid, expand_range_values, parse_range_spec


class RangeTests(unittest.TestCase):
    def test_parse_and_expand_numeric_range(self) -> None:
        request = parse_range_spec("latitude:0:20:10")
        self.assertEqual(expand_range_values(request, "number"), [0.0, 10.0, 20.0])

    def test_parse_and_expand_integer_range(self) -> None:
        request = parse_range_spec("month:1:3:1")
        self.assertEqual(expand_range_values(request, "integer"), [1, 2, 3])

    def test_expand_parameter_grid(self) -> None:
        fixed = {"year": 2026}
        ranges = {"month": [1, 2], "day": [1, 2]}
        self.assertEqual(
            expand_parameter_grid(fixed, ranges),
            [
                {"year": 2026, "month": 1, "day": 1},
                {"year": 2026, "month": 1, "day": 2},
                {"year": 2026, "month": 2, "day": 1},
                {"year": 2026, "month": 2, "day": 2},
            ],
        )
