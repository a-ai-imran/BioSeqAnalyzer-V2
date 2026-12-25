import customtkinter as ctk
from tkinter import simpledialog, messagebox

from database.db_manager import DatabaseManager
from ui.admin_dashboard import AdminDashboard
from ui.login_window import LoginWindow
from ui.user_dashboard import UserDashboard

ctk.set_appearance_mode("light")
ctk.set_default_color_theme("blue")


class BioSeqApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("BioSeqAnalyzer")
        self.geometry("1220x740")
        self.minsize(1020, 640)
        self.configure(fg_color="#e9eef2")

        self.db = DatabaseManager()
        self.current_frame = None

        if self.db.needs_admin_setup():
            self.withdraw()
            while True:
                password = simpledialog.askstring("First-run admin setup", "Choose a new Admin password (at least 8 characters):", show="*", parent=self)
                if password is None:
                    self.destroy()
                    return
                confirmation = simpledialog.askstring("Confirm password", "Re-enter your new Admin password:", show="*", parent=self)
                if confirmation != password:
                    messagebox.showerror("Password mismatch", "Passwords must match.", parent=self)
                    continue
                try:
                    self.db.setup_admin(password)
                    break
                except (ValueError, PermissionError) as error:
                    messagebox.showerror("Admin setup", str(error), parent=self)
            self.deiconify()
        self.show_auth()

    def clear_window(self):
        if self.current_frame is not None:
            self.current_frame.destroy()
            self.current_frame = None
        for widget in self.winfo_children():
            widget.destroy()

    def show_auth(self):
        self.clear_window()
        self.current_frame = LoginWindow(
            self,
            db=self.db,
            on_login_success=self.on_login_success,
        )

    def on_login_success(self, user):
        self.clear_window()
        role = user["role"] if hasattr(user, "keys") and "role" in user.keys() else user.get("role", "user")
        if str(role).lower() == "admin":
            self.current_frame = AdminDashboard(
                self,
                db=self.db,
                user=user,
                on_logout=self.show_auth,
            )
        else:
            self.current_frame = UserDashboard(
                self,
                db=self.db,
                user=user,
                on_logout=self.show_auth,
            )


if __name__ == "__main__":
    app = BioSeqApp()
    app.mainloop()