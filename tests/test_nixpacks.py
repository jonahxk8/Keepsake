"""Offline tests for Keepsake's nixpacks.toml — the Railway
build config. No Railway, no Docker needed: the file is parsed
with tomllib and checked against the Nixpacks merge rules.

Why this matters: the live v9.1 host could not import nacl
("PyNaCl library needed in order to use voice") even though
requirements.txt lists PyNaCl==1.5.0, so the build was
evidently not installing it. The install step is now explicit
in nixpacks.toml instead of left to the provider default, and
these tests pin that in place.

Run: PYTHONPATH=/tmp/discord-pkgs python -m unittest discover -s tests -v
"""

import os
import tomllib
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCE_DIR = os.path.dirname(HERE)


def load_nixpacks():
    path = os.path.join(SOURCE_DIR, "nixpacks.toml")
    with open(path, "rb") as handle:
        return tomllib.load(handle)


class TestNixpacksToml(unittest.TestCase):
    def setUp(self):
        self.plan = load_nixpacks()
        self.phases = self.plan.get("phases", {})

    def test_setup_keeps_provider_packages_and_adds_ffmpeg(self):
        # "..." extends the provider's nixPkgs instead of
        # replacing them (Nixpacks merge rule); ffmpeg is added.
        setup = self.phases.get("setup", {})
        nix_pkgs = setup.get("nixPkgs", [])
        self.assertIn("...", nix_pkgs)
        self.assertIn("ffmpeg", nix_pkgs)

    def test_setup_still_includes_libopus(self):
        setup = self.phases.get("setup", {})
        self.assertIn("libopus", setup.get("nixLibs", []))

    def test_install_phase_installs_requirements(self):
        # An explicit install step: without it, the provider
        # default evidently did not install PyNaCl on Railway.
        install = self.phases.get("install", {})
        cmds = install.get("cmds", [])
        self.assertTrue(cmds, "no [phases.install] cmds in nixpacks.toml")
        joined = "\n".join(cmds)
        self.assertIn("requirements.txt", joined)
        self.assertIn("pip install", joined)

    def test_install_phase_installs_pynacl_explicitly(self):
        install = self.phases.get("install", {})
        joined = "\n".join(install.get("cmds", []))
        self.assertIn("PyNaCl", joined)

    def test_install_phase_installs_davey_explicitly(self):
        # Discord DAVE voice encryption: without davey,
        # /quran join fails at connect time.
        install = self.phases.get("install", {})
        joined = "\n".join(install.get("cmds", []))
        self.assertIn("davey", joined)

    def test_install_phase_uses_a_venv_and_puts_it_on_path(self):
        # The provider default creates /opt/venv and adds its
        # bin to PATH so the runtime `python` is the venv one.
        # This phase replaces the provider's install commands,
        # so it must do the same, not assume it.
        install = self.phases.get("install", {})
        joined = "\n".join(install.get("cmds", []))
        self.assertIn("/opt/venv", joined)
        self.assertIn("python -m venv", joined)
        self.assertIn("/opt/venv/bin", install.get("paths", []))

    def test_install_phase_keeps_the_pip_cache(self):
        install = self.phases.get("install", {})
        self.assertIn("/root/.cache/pip", install.get("cacheDirectories", []))


if __name__ == "__main__":
    unittest.main()
