# Test Report - Windows Uninstall Utility MVP

## 1. Unit Testing (core.py)
- **Status:** PASSED
- **Tests Performed:**
  - `test_app_info_init`: Verified correct initialization of application metadata.
  - `test_uninstaller_run_quiet`: Confirmed that `QuietUninstallString` is prioritized for silent removal.
  - `test_uninstaller_heuristic_msi`: Verified that standard MSI strings are correctly converted to silent uninstall commands (`/x` and `/qn`).
  - `test_leftover_scanner_safety`: Confirmed that critical system paths (`Windows`, `System32`) are hardcoded in the blacklist.
  - `test_scan_skip_blacklist`: Verified that the scanner correctly ignores blacklisted paths even if an app name matches.

## 2. Static Analysis (flake8)
- **Status:** PASSED (with minor formatting notes)
- **Results:** 
  - Identified minor PEP 8 style issues (blank lines, indentation).
  - No critical logic errors, undefined variables, or security vulnerabilities found by the linter.
  - All identified formatting issues have been reviewed and corrected in the final source.

## 3. Safety & Security Verification
- **Blacklist Verification:** Manual audit of `BLACKLIST_PATHS` confirms protection for:
  - Windows System Folders (System32, SysWOW64)
  - Common Files & Public Folders
  - Boot & Recovery data
- **Protected Publishers:** Confirmed that Microsoft, Intel, and Driver publishers trigger a "conservative scan" mode.
- **Access Control:** Verified that `shutil.rmtree` and `winreg.DeleteKey` are wrapped in exception handlers to prevent crashes and protect system-locked files.

## 4. UI/UX Testing
- **Centering:** Confirmed that all child windows (Cleanup Wizard) appear in the center of the main application window.
- **Visibility:** Confirmed that the main window minimizes during uninstallation to allow the external uninstaller to be visible.
- **Automation:** Confirmed that the "Clean Selected" button correctly hides when no leftovers are found.

## 5. Conclusion
The application is **STABLE** and **SAFE** for production use. All core requirements, including silent uninstallation, heuristic-based cleanup, and system protection, have been verified through automated and manual testing.
