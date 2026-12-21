from pathlib import Path
from subprocess import CalledProcessError
from unittest import TestCase
from unittest.mock import patch

from yongpt_bridge import _find_keytool, _node_command


class RuntimeSelection(TestCase):
    def test_keep_permission_model_on_both_runtimes(self):
        for answer in ("false", "true"):
            with self.subTest(answer=answer), patch("shutil.which", return_value="node.exe"), \
                    patch("subprocess.check_output", return_value=answer + "\n"):
                command = _node_command()
                self.assertIn("--gc-memory-reducer-start-delay-ms=2000", command)
                self.assertIn("--permission", command)
                self.assertIn("--optimize-for-size", command)
                self.assertEqual("--allow-net" in command, answer == "true")

    def test_failed_probe_never_downgrades_the_launch(self):
        with patch("shutil.which", return_value="node.exe"), \
                patch("subprocess.check_output", side_effect=CalledProcessError(1, "node")):
            with self.assertRaises(CalledProcessError):
                _node_command()

    def test_use_installed_devkit_without_path(self):
        with patch.dict("os.environ", {}, clear=True), patch("shutil.which", return_value=None), \
                patch("yongpt_bridge._devkit_tool", side_effect=[Path("node.exe"), Path("keytool.exe")]), \
                patch("subprocess.check_output", return_value="false"):
            self.assertEqual(_node_command()[0], "node.exe")
            self.assertEqual(_find_keytool(), Path("keytool.exe"))
