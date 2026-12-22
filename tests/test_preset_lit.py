"""Which preset button is lit: the page's own activePreset() run in node, with the real presets from export.preset()."""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

from util import SR  # noqa: F401  (puts the repo on sys.path)
from choir_practice.export import preset
from choir_practice.synth import STEMS

HTML = (Path(__file__).resolve().parents[1] / "choir_practice" / "static" / "index.html").read_text()
KEYS = ["backing", "singers_forward", "only_singers", "everything"]


def as_dict(name):
    return {k: {"mute": v.mute, "solo": v.solo, "volume": v.volume} for k, v in preset(name, STEMS).items()}


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class ActivePreset(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        a = HTML.index("const PRESET_KEYS")
        b = HTML.index("function updatePresetLit")
        cls.js = HTML[a:b]
        cls.presets = {k: as_dict(k) for k in KEYS}

    def active(self, st):
        code = self.js + f"console.log(JSON.stringify(activePreset({json.dumps(st)}, {json.dumps(self.presets)})))"
        return json.loads(subprocess.check_output(["node", "-e", code], text=True))

    def test_each_preset_lights_itself(self):
        for k in KEYS:
            self.assertEqual(self.active(as_dict(k)), k)

    def test_default_when_a_song_opens_is_everything(self):
        st = {n: {"mute": False, "solo": False, "volume": 1} for n in STEMS}
        self.assertEqual(self.active(st), "everything")

    def test_moving_a_slider_clears_it(self):
        for k in KEYS:
            st = as_dict(k)
            n = "drums"
            st[n]["volume"] = round(st[n]["volume"] + 0.25, 2)
            self.assertIsNone(self.active(st), k)

    def test_hand_mute_or_solo_clears_it(self):
        st = as_dict("everything")
        st["bass"]["mute"] = True
        self.assertIsNone(self.active(st))
        st = as_dict("everything")
        st["drums"]["solo"] = True
        self.assertIsNone(self.active(st))

    def test_slider_back_to_the_preset_value_lights_it_again(self):
        st = as_dict("singers_forward")
        st["drums"]["volume"] = 0.8
        self.assertIsNone(self.active(st))
        st["drums"]["volume"] = 0.35
        self.assertEqual(self.active(st), "singers_forward")

    def test_wrong_set_of_parts_matches_nothing(self):
        st = as_dict("everything")
        del st["bass"]
        self.assertIsNone(self.active(st))


class PageMarkup(unittest.TestCase):
    def test_buttons_start_with_aria_pressed_and_lit_style_has_a_check_mark(self):
        for k in KEYS:
            self.assertRegex(HTML, rf'<button data-preset="{k}" aria-pressed="false">')
        self.assertIn('button[data-preset].lit::before { content:"\\2713\\00a0"; }', HTML)
        self.assertIn('setAttribute("aria-pressed"', HTML)
        self.assertIn("Custom mix", HTML)

    def test_lit_colours_have_enough_contrast(self):
        def lum(h):
            c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
            c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
            return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
        bg = re.search(r"button\[data-preset\]\.lit \{ background:(#\w+); color:#fff", HTML).group(1)
        self.assertGreaterEqual(1.05 / (lum(bg) + 0.05), 4.5)
        self.assertGreaterEqual(1.05 / (lum("#5b6578") + 0.05), 4.5)     # the "Custom mix" label on white


if __name__ == "__main__":
    unittest.main()
