"""Offline examples for Sections 2.3 and 3.5. Run with Python 3.

These examples use integer seconds and authenticated inputs. They test
time limits only and assume a well-formed ttl when present. An absent
age cap is a list-level input, outside the HTTP envelope schema.
"""
import unittest


def time_checks(now, issued, expires, cap, tolerance, *,
                resolved=None, ttl=None, fallback=None):
    """Return (eligible for ordering, passes time limits for use).

    resolved=None means the answer was obtained for this check.
    The caller supplies the original resolution time for cache reuse.
    """
    if issued is None or issued > now + tolerance:
        return False, False
    if expires is None and cap is None:
        return True, False
    if expires is not None and now >= expires:
        return True, False
    if cap is not None and not 0 <= now - issued < cap:
        return True, False
    if resolved is not None:
        interval = ttl if ttl is not None else fallback
        if interval is None or now >= resolved + interval:
            return True, False
    return True, True


class ListTimeTests(unittest.TestCase):
    def test_expiry(self):
        # A positive tolerance never buys time after the list expires.
        for now, usable in [(99, True), (100, False), (101, False)]:
            with self.subTest(now=now):
                self.assertEqual(time_checks(now, 80, 100, 300, 30), (True, usable))

    def test_pos04_and_age_limit(self):
        # Only the decision time changes. The cache is 20 seconds younger.
        for now, usable in [(379, True), (380, False), (381, False)]:
            with self.subTest(now=now):
                self.assertEqual(time_checks(now, 80, 500, 300, 30,
                                             resolved=100, ttl=300), (True, usable))

    def test_issuance(self):
        for issued, cap, order, use in [
            (None, 300, False, False),
            (100, 300, True, True),
            (101, 300, True, False),
            (130, 300, True, False),
            (131, 300, False, False),
            (101, None, True, True),
            (130, None, True, True),
            (131, None, False, False),
        ]:
            with self.subTest(issued=issued, cap=cap):
                self.assertEqual(time_checks(100, issued, 500, cap, 30), (order, use))

    def test_optional_limits(self):
        self.assertEqual(time_checks(100, 80, None, None, 0), (True, False))
        self.assertEqual(time_checks(100, 80, None, 21, 0), (True, True))
        self.assertEqual(time_checks(100, 80, None, 20, 0), (True, False))
        self.assertEqual(time_checks(100, 80, 100, None, 30), (True, False))

    def test_reuse(self):
        for ttl, fallback, usable in [
            (11, None, True), (10, None, False), (9, 11, False),
            (None, 11, True), (None, 10, False), (None, None, False),
        ]:
            with self.subTest(ttl=ttl, fallback=fallback):
                self.assertEqual(time_checks(100, 80, 500, 300, 0, resolved=90,
                                             ttl=ttl, fallback=fallback), (True, usable))
        # A newly retrieved copy remains subject to its signed age.
        self.assertEqual(time_checks(380, 80, 500, 300, 0), (True, False))


if __name__ == "__main__":
    unittest.main()
