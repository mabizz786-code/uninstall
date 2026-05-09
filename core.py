import winreg
import os
import subprocess
import shutil
import re
from pathlib import Path

class AppInfo:
    def __init__(self, name, version, publisher, uninstall_string, quiet_uninstall_string, install_location, icon):
        self.name = name
        self.version = version
        self.publisher = publisher
        self.uninstall_string = uninstall_string
        self.quiet_uninstall_string = quiet_uninstall_string
        self.install_location = install_location
        self.icon = icon

    def __repr__(self):
        return f"<App: {self.name} ({self.version})>"

class RegistryScanner:
    HIVES = [
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall")
    ]

    @staticmethod
    def get_installed_apps():
        apps = []
        for hive, path in RegistryScanner.HIVES:
            try:
                with winreg.OpenKey(hive, path, 0, winreg.KEY_READ) as key:
                    num_subkeys, _, _ = winreg.QueryInfoKey(key)
                    for i in range(num_subkeys):
                        try:
                            subkey_name = winreg.EnumKey(key, i)
                            with winreg.OpenKey(key, subkey_name) as subkey:
                                def get_val(name):
                                    try:
                                        return winreg.QueryValueEx(subkey, name)[0]
                                    except FileNotFoundError:
                                        return ""

                                name = get_val("DisplayName")
                                if not name:
                                    continue

                                app = AppInfo(
                                    name=name,
                                    version=get_val("DisplayVersion"),
                                    publisher=get_val("Publisher"),
                                    uninstall_string=get_val("UninstallString"),
                                    quiet_uninstall_string=get_val("QuietUninstallString"),
                                    install_location=get_val("InstallLocation"),
                                    icon=get_val("DisplayIcon")
                                )
                                apps.append(app)
                        except OSError:
                            continue
            except FileNotFoundError:
                continue
        
        # Deduplicate and sort
        unique_apps = {app.name: app for app in apps}.values()
        return sorted(unique_apps, key=lambda x: x.name.lower())

class Uninstaller:
    @staticmethod
    def run(app):
        # Prioritize official QuietUninstallString if available
        if app.quiet_uninstall_string:
            try:
                subprocess.run(app.quiet_uninstall_string, shell=True)
                return True, "Quiet uninstallation completed."
            except Exception as e:
                pass # Fallback to heuristic

        if not app.uninstall_string:
            return False, "No uninstall string found."
        
        # Heuristic to add silent flags to standard UninstallString
        u_str = app.uninstall_string
        u_str_lower = u_str.lower()
        silent_cmd = u_str

        if "msiexec" in u_str_lower:
            # Handle MSI: Replace /I with /X case-insensitively and add silent flags
            silent_cmd = re.sub(r"/i", "/x", u_str, flags=re.IGNORECASE)
            if "/qn" not in silent_cmd.lower():
                silent_cmd += " /qn /norestart"
        elif "unins000.exe" in u_str_lower or "setup.exe" in u_str_lower:
            # Inno Setup / InstallShield
            if "/verysilent" not in u_str_lower:
                silent_cmd += " /VERYSILENT /SUPPRESSMSGBOXES /NORESTART"
        elif "uninst.exe" in u_str_lower or "uninstall.exe" in u_str_lower:
            # NSIS
            if "/s" not in u_str_lower:
                silent_cmd += " /S"

        try:
            # Ensure the command is executed correctly as a single string via shell
            # or wrapped if it's a simple path with spaces.
            full_cmd = silent_cmd
            
            # If the command is just a path with spaces and not already quoted
            if " " in full_cmd and not full_cmd.startswith('"'):
                 # Heuristic: only quote if it looks like a path and doesn't have args already
                 if os.path.exists(full_cmd.split(" /")[0].strip('"')):
                      path_part = full_cmd.split(" /")[0]
                      full_cmd = f'"{path_part}"' + full_cmd[len(path_part):]

            process = subprocess.run(full_cmd, shell=True)
            return True, "Uninstaller finished."
        except Exception as e:
            # Final fallback to manual if all else fails
            try:
                subprocess.run(app.uninstall_string, shell=True)
                return True, "Uninstaller completed (manual fallback)."
            except Exception as ex:
                return False, str(ex)

class LeftoverScanner:
    COMMON_PATHS = [
        Path(os.environ.get("ProgramFiles", "C:\\Program Files")),
        Path(os.environ.get("ProgramFiles(x86)", "C:\\Program Files (x86)")),
        Path(os.environ.get("AppData", "")),
        Path(os.environ.get("LocalAppData", "")),
        Path(os.environ.get("ProgramData", "C:\\ProgramData")),
    ]

    REGISTRY_PATHS = [
        (winreg.HKEY_CURRENT_USER, r"Software"),
        (winreg.HKEY_LOCAL_MACHINE, r"Software"),
        (winreg.HKEY_LOCAL_MACHINE, r"Software\WOW6432Node"),
    ]

    # Critical system paths that should NEVER be scanned or touched
    BLACKLIST_PATHS = [
        "Windows", "System32", "SysWOW64", "Program Files\\Common Files",
        "Program Files (x86)\\Common Files", "Users\\Public", "Microsoft",
        "Boot", "Recovery", "System Volume Information"
    ]

    # Publishers that are generally system-critical and should be handled with extreme care
    PROTECTED_PUBLISHERS = [
        "Microsoft Corporation", "Microsoft", "Intel", "AMD", "NVIDIA", "Driver"
    ]

    @staticmethod
    def scan(app_name, publisher=""):
        leftovers = {"files": [], "registry": []}
        
        # Safety Check: If publisher is system-critical, be extremely conservative
        is_protected = any(p.lower() in publisher.lower() for p in LeftoverScanner.PROTECTED_PUBLISHERS)
        
        search_terms = [app_name.lower()]
        # Do not use publisher as a search term if it's too broad (like "Microsoft")
        if publisher and not is_protected:
            search_terms.append(publisher.lower())

        # Scan File System
        for base_path in LeftoverScanner.COMMON_PATHS:
            if not base_path or not base_path.exists():
                continue
            
            try:
                for item in base_path.iterdir():
                    # Robust path blacklisting
                    if any(black.lower() in str(item).lower() for black in LeftoverScanner.BLACKLIST_PATHS):
                        continue
                    
                    # Heuristic: folder name must contain the app name
                    if any(term in item.name.lower() for term in search_terms):
                        # Final check: Don't target root level common folders
                        if item.name.lower() in ["software", "microsoft", "temp"]:
                            continue
                        leftovers["files"].append(str(item))
            except PermissionError:
                continue

        # Scan Registry
        for hive, path in LeftoverScanner.REGISTRY_PATHS:
            try:
                with winreg.OpenKey(hive, path, 0, winreg.KEY_READ) as key:
                    num_subkeys, _, _ = winreg.QueryInfoKey(key)
                    for i in range(num_subkeys):
                        try:
                            subkey_name = winreg.EnumKey(key, i)
                            if any(term in subkey_name.lower() for term in search_terms):
                                # Safety: Never target "Microsoft" keys directly in Software hives
                                if subkey_name.lower() == "microsoft":
                                    continue
                                    
                                leftovers["registry"].append({
                                    "hive": "HKCU" if hive == winreg.HKEY_CURRENT_USER else "HKLM",
                                    "path": f"{path}\\{subkey_name}"
                                })
                        except OSError:
                            continue
            except FileNotFoundError:
                continue

        return leftovers

    @staticmethod
    def delete_file_leftover(path):
        try:
            p = Path(path)
            if p.is_dir():
                shutil.rmtree(p, ignore_errors=False)
            else:
                p.unlink()
            return True, f"Deleted {path}"
        except PermissionError:
            return False, f"Access Denied: {path} (File may be in use)"
        except Exception as e:
            return False, f"Error deleting {path}: {str(e)}"

    @staticmethod
    def delete_reg_leftover(hive_str, path):
        hive = winreg.HKEY_CURRENT_USER if hive_str == "HKCU" else winreg.HKEY_LOCAL_MACHINE
        try:
            def delete_key_recursive(h, p):
                try:
                    with winreg.OpenKey(h, p, 0, winreg.KEY_ALL_ACCESS) as key:
                        while True:
                            try:
                                subkey = winreg.EnumKey(key, 0)
                                delete_key_recursive(h, f"{p}\\{subkey}")
                            except OSError:
                                break
                    winreg.DeleteKey(h, p)
                except PermissionError:
                    raise PermissionError(f"Access Denied to registry key: {p}")
                except FileNotFoundError:
                    pass

            delete_key_recursive(hive, path)
            return True, f"Deleted Registry Key {path}"
        except PermissionError as pe:
            return False, str(pe)
        except Exception as e:
            return False, f"Error deleting Reg Key {path}: {str(e)}"
