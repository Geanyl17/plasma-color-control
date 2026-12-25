"""Unit tests for the Qt bootstrap (no network, no real venv)."""

from __future__ import annotations

import subprocess
import unittest
from unittest import mock

from plasma_color_control import qt_env


class TestEnsureQt(unittest.TestCase):
    def setUp(self):
        for name in ("has_qt", "venv_works", "install_venv", "notify"):
            p = mock.patch.object(qt_env, name)
            setattr(self, name, p.start())
            self.addCleanup(p.stop)
        p = mock.patch.object(qt_env.os, "execve")
        self.execve = p.start()
        self.addCleanup(p.stop)
        p = mock.patch.dict(qt_env.os.environ)
        p.start()
        self.addCleanup(p.stop)
        qt_env.os.environ.pop(qt_env._REEXEC_FLAG, None)
        self.has_qt.return_value = False

    def test_system_qt_is_used_directly(self):
        self.has_qt.return_value = True
        self.assertTrue(qt_env.ensure_qt("/app"))
        self.install_venv.assert_not_called()
        self.execve.assert_not_called()

    def test_working_venv_is_reused(self):
        self.venv_works.return_value = True
        qt_env.ensure_qt("/app")
        self.install_venv.assert_not_called()
        self.assertEqual(self.execve.call_args.args[1][:2], [qt_env.VENV_PYTHON, "/app"])

    def test_broken_venv_is_rebuilt(self):
        self.venv_works.side_effect = [False, True]
        qt_env.ensure_qt("/app")
        self.install_venv.assert_called_once()
        self.execve.assert_called_once()

    def test_failed_install_is_reported(self):
        self.venv_works.return_value = False
        self.install_venv.side_effect = subprocess.CalledProcessError(1, "pip")
        self.assertFalse(qt_env.ensure_qt("/app"))
        self.notify.assert_called_once()
        self.execve.assert_not_called()

    def test_no_reexec_loop(self):
        qt_env.os.environ[qt_env._REEXEC_FLAG] = "1"
        self.venv_works.return_value = True
        self.assertFalse(qt_env.ensure_qt("/app"))
        self.execve.assert_not_called()


if __name__ == "__main__":
    unittest.main()
