import customtkinter as ctk
import tkinter as tk
from core import RegistryScanner, Uninstaller, LeftoverScanner
from utils import elevate
import threading
import time

class App(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("Windows Uninstall Utility MVP")
        self.geometry("900x600")
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        # Layout
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # Sidebar
        self.sidebar_frame = ctk.CTkFrame(self, width=200, corner_radius=0)
        self.sidebar_frame.grid(row=0, column=0, sticky="nsew")
        self.logo_label = ctk.CTkLabel(self.sidebar_frame, text="Uninstaller", font=ctk.CTkFont(size=20, weight="bold"))
        self.logo_label.grid(row=0, column=0, padx=20, pady=(20, 10))
        
        self.refresh_button = ctk.CTkButton(self.sidebar_frame, text="Refresh List", command=self.load_apps)
        self.refresh_button.grid(row=1, column=0, padx=20, pady=10)

        # Main Content
        self.main_frame = ctk.CTkFrame(self, corner_radius=0)
        self.main_frame.grid(row=0, column=1, sticky="nsew", padx=10, pady=10)
        self.main_frame.grid_columnconfigure(0, weight=1)
        self.main_frame.grid_rowconfigure(1, weight=1)

        # Search
        self.search_entry = ctk.CTkEntry(self.main_frame, placeholder_text="Search applications...")
        self.search_entry.grid(row=0, column=0, padx=20, pady=(20, 10), sticky="ew")
        self.search_entry.bind("<KeyRelease>", self.filter_apps)

        # App List
        self.scrollable_frame = ctk.CTkScrollableFrame(self.main_frame, label_text="Installed Applications")
        self.scrollable_frame.grid(row=1, column=0, padx=20, pady=10, sticky="nsew")
        self.scrollable_frame.grid_columnconfigure(0, weight=1)

        self.apps = []
        self.app_items = []
        
        # Initial load
        self.load_apps()

    def load_apps(self):
        # Clear existing
        for item in self.app_items:
            item.destroy()
        self.app_items = []

        self.apps = RegistryScanner.get_installed_apps()
        self.display_apps(self.apps)

    def display_apps(self, app_list):
        for item in self.app_items:
            item.destroy()
        self.app_items = []

        for app in app_list:
            item_frame = ctk.CTkFrame(self.scrollable_frame)
            item_frame.grid(row=len(self.app_items), column=0, padx=5, pady=5, sticky="ew")
            item_frame.grid_columnconfigure(0, weight=1)

            label = ctk.CTkLabel(item_frame, text=f"{app.name}\n{app.version} | {app.publisher}", anchor="w", justify="left")
            label.grid(row=0, column=0, padx=10, pady=10, sticky="w")

            btn = ctk.CTkButton(item_frame, text="Uninstall", width=100, command=lambda a=app: self.confirm_uninstall(a))
            btn.grid(row=0, column=1, padx=10, pady=10)

            self.app_items.append(item_frame)

    def filter_apps(self, event=None):
        query = self.search_entry.get().lower()
        filtered = [app for app in self.apps if query in app.name.lower() or query in app.publisher.lower()]
        self.display_apps(filtered)

    def confirm_uninstall(self, app):
        dialog = ctk.CTkInputDialog(text=f"Type 'CONFIRM' to uninstall {app.name}:", title="Confirm Uninstallation")
        input_val = dialog.get_input()
        if input_val == "CONFIRM":
            self.start_uninstall(app)

    def center_window(self, window, width, height):
        self.update_idletasks()
        x = self.winfo_x() + (self.winfo_width() // 2) - (width // 2)
        y = self.winfo_y() + (self.winfo_height() // 2) - (height // 2)
        window.geometry(f"{width}x{height}+{x}+{y}")

    def start_uninstall(self, app):
        # Minimize main window to show uninstaller
        self.iconify()
        # Show progress/wait window
        self.show_cleanup_wizard(app)

    def show_cleanup_wizard(self, app):
        wizard = ctk.CTkToplevel(self)
        wizard.title(f"Cleanup Wizard - {app.name}")
        self.center_window(wizard, 600, 500)

        label = ctk.CTkLabel(wizard, text="Uninstallation in progress...\nCheck for any open uninstaller windows.", font=ctk.CTkFont(size=14))
        label.pack(pady=20)

        progress = ctk.CTkProgressBar(wizard)
        progress.pack(pady=10, padx=50, fill="x")
        progress.start()

        def execution_thread():
            # Run uninstaller and wait for completion
            success, msg = Uninstaller.run(app)
            
            # Brief sleep to allow registry to update
            time.sleep(2)
            
            # Restore main window
            self.deiconify()
            
            label.configure(text="Scanning for leftovers...")
            leftovers = LeftoverScanner.scan(app.name, app.publisher)
            
            progress.stop()
            progress.pack_forget()
            
            self.display_leftovers(wizard, app, leftovers)

        threading.Thread(target=execution_thread, daemon=True).start()

    def display_leftovers(self, wizard, app, leftovers):
        for child in wizard.winfo_children():
            child.destroy()

        ctk.CTkLabel(wizard, text=f"Leftovers found for {app.name}", font=ctk.CTkFont(size=16, weight="bold")).pack(pady=10)

        leftover_frame = ctk.CTkScrollableFrame(wizard)
        leftover_frame.pack(fill="both", expand=True, padx=20, pady=10)

        file_vars = []
        for f in leftovers["files"]:
            var = tk.BooleanVar(value=True)
            cb = ctk.CTkCheckBox(leftover_frame, text=f"File: {f}", variable=var)
            cb.pack(anchor="w", pady=2)
            file_vars.append((f, var))

        reg_vars = []
        for r in leftovers["registry"]:
            var = tk.BooleanVar(value=True)
            cb = ctk.CTkCheckBox(leftover_frame, text=f"Reg: {r['hive']}\\{r['path']}", variable=var)
            cb.pack(anchor="w", pady=2)
            reg_vars.append((r, var))

        if not leftovers["files"] and not leftovers["registry"]:
            ctk.CTkLabel(leftover_frame, text="No leftovers found.").pack(pady=20)
            ctk.CTkButton(wizard, text="Close", command=wizard.destroy).pack(pady=20)
            return

        def perform_cleanup():
            results = []
            for path, var in file_vars:
                if var.get():
                    s, m = LeftoverScanner.delete_file_leftover(path)
                    results.append(m)
            
            for reg, var in reg_vars:
                if var.get():
                    s, m = LeftoverScanner.delete_reg_leftover(reg['hive'], reg['path'])
                    results.append(m)
            
            tk.messagebox.showinfo("Cleanup Complete", "\n".join(results) if results else "Nothing to clean.")
            wizard.destroy()
            self.load_apps()

        ctk.CTkButton(wizard, text="Clean Selected", command=perform_cleanup).pack(pady=20)

if __name__ == "__main__":
    elevate()
    app = App()
    app.mainloop()
