import unittest
from unittest.mock import patch, MagicMock
from core import RegistryScanner, Uninstaller, LeftoverScanner, AppInfo
import winreg
import os

class TestCore(unittest.TestCase):

    def test_app_info_init(self):
        app = AppInfo("TestApp", "1.0", "TestPub", "uninst.exe", "uninst.exe /S", "C:\\Path", "icon.ico")
        self.assertEqual(app.name, "TestApp")
        self.assertEqual(app.quiet_uninstall_string, "uninst.exe /S")

    @patch('subprocess.run')
    def test_uninstaller_run_quiet(self, mock_run):
        app = AppInfo("Test", "1", "Pub", "uninst.exe", "quiet.exe", "C:\\", "icon")
        mock_run.return_value = MagicMock(returncode=0)
        
        success, msg = Uninstaller.run(app)
        self.assertTrue(success)
        # Should prioritize quiet_uninstall_string
        mock_run.assert_called_with("quiet.exe", shell=True)

    @patch('subprocess.run')
    def test_uninstaller_heuristic_msi(self, mock_run):
        app = AppInfo("Test", "1", "Pub", "msiexec.exe /I{GUID}", None, "C:\\", "icon")
        mock_run.return_value = MagicMock(returncode=0)
        
        Uninstaller.run(app)
        # Should convert /I to /x and add /qn
        called_cmd = mock_run.call_args[0][0]
        self.assertIn("/x", called_cmd.lower())
        self.assertIn("/qn", called_cmd.lower())

    def test_leftover_scanner_safety(self):
        # Ensure system paths are blacklisted
        self.assertIn("Windows", LeftoverScanner.BLACKLIST_PATHS)
        self.assertIn("System32", LeftoverScanner.BLACKLIST_PATHS)

    @patch('pathlib.Path.exists')
    @patch('pathlib.Path.iterdir')
    def test_scan_skip_blacklist(self, mock_iter, mock_exists):
        mock_exists.return_value = True
        # Mocking iterdir to return a "Windows" folder
        mock_item = MagicMock()
        mock_item.name = "Windows"
        mock_item.__str__.return_value = "C:\\Windows"
        mock_iter.return_value = [mock_item]
        
        leftovers = LeftoverScanner.scan("Windows", "Microsoft")
        self.assertEqual(len(leftovers["files"]), 0)

if __name__ == '__main__':
    unittest.main()
