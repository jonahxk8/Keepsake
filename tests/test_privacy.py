"""Privacy regression: the user's home city must never appear in the bot.

The Adhan examples and help text use generic placeholders (<city>,
<country>) only. If this test ever fails, a real location leaked into a
string the user or Amina could see — remove it and use a placeholder.
"""

import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

# The home-city name, written in pieces so this test file itself does not
# contain it as a literal string.
FORBIDDEN = "".join(["Coa", "chella"])

FILES = ["bot.py", "logic.py", "README.md"]
for _dir in ("keepsake", "scripts", "docs"):
    _path = os.path.join(ROOT, _dir)
    if os.path.isdir(_path):
        for _name in sorted(os.listdir(_path)):
            if _name.endswith((".py", ".md")):
                FILES.append(os.path.join(_dir, _name))


class TestNoHomeCity(unittest.TestCase):
    def test_home_city_appears_nowhere(self):
        for name in FILES:
            path = os.path.join(ROOT, name)
            with open(path, encoding="utf-8") as f:
                text = f.read()
            self.assertNotRegex(
                text,
                re.compile(re.escape(FORBIDDEN), re.IGNORECASE),
                f"{name} mentions the home city",
            )

    def test_adhan_has_no_default_or_hardcoded_city(self):
        # Neither person's city is hard-coded: set_adhan_user requires the
        # caller to pass a city, and no default city exists in logic.py.
        import logic

        self.assertIsNone(
            logic.set_adhan_user(
                logic.new_adhan(), 111, "Elijah", "  ", "United States",
                2, 1, 2, "2026-12-02T10:00:00+00:00",
            )
        )


if __name__ == "__main__":
    unittest.main()
