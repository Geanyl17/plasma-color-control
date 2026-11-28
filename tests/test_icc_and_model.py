"""Unit tests for Plasma Color Control math, ICC generation, and persistence."""

from __future__ import annotations

import os
import tempfile
import unittest

from plasma_color_control.icc import generate_icc, transform_rgb
from plasma_color_control.model import (
    BUILTIN_PRESETS,
    ColorSettings,
    load_state,
    load_user_presets,
    save_state,
    save_user_presets,
)


class TestColorModelAndMath(unittest.TestCase):
    def test_default_is_identity(self):
        s = ColorSettings()
        self.assertTrue(s.is_default())
        for rgb in [(0.0, 0.0, 0.0), (0.5, 0.5, 0.5), (1.0, 1.0, 1.0), (0.8, 0.3, 0.2)]:
            out = transform_rgb(*rgb, s)
            for a, b in zip(rgb, out):
                self.assertAlmostEqual(a, b, places=6)

    def test_vibrance_grayscale_and_boost(self):
        # -100% vibrance -> exact BT.709 grayscale
        gray = transform_rgb(1.0, 0.0, 0.0, ColorSettings(vibrance=-100))
        self.assertAlmostEqual(gray[0], 0.2126, places=4)
        self.assertAlmostEqual(gray[1], 0.2126, places=4)
        self.assertAlmostEqual(gray[2], 0.2126, places=4)

        # Neutral grays must stay untouched at any vibrance
        for v in (-100, -50, 50, 100):
            out = transform_rgb(0.4, 0.4, 0.4, ColorSettings(vibrance=v))
            for ch in out:
                self.assertAlmostEqual(ch, 0.4, places=6)

        # Positive vibrance increases chroma distance from luma
        base = (0.8, 0.3, 0.3)
        boosted = transform_rgb(*base, ColorSettings(vibrance=50))
        self.assertGreater(boosted[0] - boosted[1], base[0] - base[1])

    def test_gamma_brightens_above_one(self):
        brighter = transform_rgb(0.5, 0.5, 0.5, ColorSettings(gamma=1.5))
        darker = transform_rgb(0.5, 0.5, 0.5, ColorSettings(gamma=0.7))
        self.assertGreater(brighter[0], 0.5)
        self.assertLess(darker[0], 0.5)

    def test_hue_preserves_neutral_gray(self):
        for deg in (-180, -90, 45, 120, 180):
            out = transform_rgb(0.6, 0.6, 0.6, ColorSettings(hue=deg))
            for ch in out:
                self.assertAlmostEqual(ch, 0.6, places=6)

    def test_temperature_warms_and_cools(self):
        warm = transform_rgb(0.5, 0.5, 0.5, ColorSettings(temperature=60))
        cool = transform_rgb(0.5, 0.5, 0.5, ColorSettings(temperature=-60))
        self.assertGreater(warm[0], warm[2])
        self.assertGreater(cool[2], cool[0])

    def test_clamping_and_serialization(self):
        s = ColorSettings(vibrance=999, brightness=-999, gamma=9.9, hue=-500).clamped()
        self.assertEqual(s.vibrance, 100)
        self.assertEqual(s.brightness, -50)
        self.assertEqual(s.gamma, 2.5)
        self.assertEqual(s.hue, -180)
        self.assertEqual(ColorSettings.from_dict(s.to_dict()), s)

    def test_state_and_presets_persistence(self):
        with tempfile.TemporaryDirectory() as tmp:
            sp = os.path.join(tmp, "state.json")
            pp = os.path.join(tmp, "presets.json")
            st = {"DP-2": ColorSettings(vibrance=35, gamma=1.15, temperature=10)}
            save_state(st, sp)
            self.assertEqual(load_state(sp), st)

            pr = {"My Gaming": ColorSettings(vibrance=60, contrast=12)}
            save_user_presets(pr, pp)
            self.assertEqual(load_user_presets(pp), pr)
            self.assertIn("Gaming Pop", BUILTIN_PRESETS)

    def test_generate_icc_profile(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = generate_icc("DP-TEST", ColorSettings(vibrance=40, gamma=1.1, contrast=8), icc_dir=tmp)
            self.assertTrue(os.path.exists(path))
            size = os.path.getsize(path)
            self.assertGreater(size, 50_000)
            with open(path, "rb") as fh:
                header = fh.read(40)
            # ICC profile signature 'acsp' is at bytes 36..40
            self.assertEqual(header[36:40], b"acsp")


if __name__ == "__main__":
    unittest.main()
