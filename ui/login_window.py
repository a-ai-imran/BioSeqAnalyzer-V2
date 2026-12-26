from ui.theme_mode import color as theme_color, label as theme_label, get_mode as theme_get_mode, toggle as theme_toggle, register as theme_register
import customtkinter as ctk
from tkinter import messagebox, simpledialog
from core.auth import AuthManager


class LoginWindow(ctk.CTkFrame):
    def __init__(self, master, db, on_login_success):
        super().__init__(master, fg_color=theme_color('#7b8f9e', 'surface'))
        self.db = db
        self.auth = AuthManager(db)
        self.on_login_success = on_login_success
        self.selected_role = "user"
        self.show_login_pass = False
        self.show_reg_pass = False
        self.pack(fill="both", expand=True)

        self.build_shell()
        self.build_login_ui()
        ctk.CTkButton(self,text=theme_label(),width=100,height=31,corner_radius=9,
                      fg_color=theme_color('#f4f7f9', 'surface'),hover_color=theme_color('#e2e8f0', 'surface'),text_color=theme_color('#0f172a', 'text'),
                      font=("Arial",11,"bold"),command=lambda:self.winfo_toplevel().toggle_theme()).place(relx=.98,rely=.03,anchor="ne")

    def build_shell(self):
        # Clean frosted-style white card (no corner artifacts)
        self.card = ctk.CTkFrame(
            self,
            width=400,
            height=550,
            corner_radius=26,
            fg_color=theme_color('#f4f7f9', 'surface'),
            bg_color=theme_color('#7b8f9e', 'surface'),
            border_width=2,
            border_color=theme_color('#ffffff', 'border')
        )
        self.card.place(relx=0.5, rely=0.5, anchor="center")
        self.card.pack_propagate(False)

    def clear_card(self):
        for widget in self.card.winfo_children():
            widget.destroy()

    def build_logo(self):
        logo_box = ctk.CTkFrame(
            self.card,
            width=58,
            height=58,
            corner_radius=29,
            fg_color=theme_color('#0f172a', 'surface'),
            bg_color=theme_color('#f4f7f9', 'surface'),
            border_width=2,
            border_color=theme_color('#cbd5e1', 'border')
        )
        logo_box.pack(pady=(28, 12))
        logo_box.pack_propagate(False)

        # Preserve the original Windows DNA emoji (the image is only a Linux
        # fallback for Tk builds without the Windows emoji font).
        import os,sys
        if os.name=="nt" or sys.platform.startswith(("win","msys","cygwin")) or "msys" in sys.base_prefix.lower():
            ctk.CTkLabel(logo_box,text="🧬",width=34,height=34,font=("Segoe UI Emoji",24),
                         text_color="#ffffff",fg_color="transparent").place(relx=.5,rely=.5,anchor="center")
            return
        # The identical DNA symbol is embedded so it does not disappear on
        # systems whose Tk cannot display color emoji.
        try:
            import base64,io
            from PIL import Image
            dna=Image.open(io.BytesIO(base64.b64decode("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")))
            logo=ctk.CTkImage(light_image=dna,dark_image=dna,size=(32,32))
            icon=ctk.CTkLabel(logo_box,text="",image=logo,width=34,height=34,fg_color="transparent")
            icon._dna_image=logo
            icon.place(relx=0.5,rely=0.5,anchor="center")
        except (ImportError,AttributeError,TypeError):
            ctk.CTkLabel(logo_box,text="🧬",width=34,height=34,font=("Segoe UI Emoji",24),
                         text_color=theme_color('#ffffff','text'),fg_color="transparent").place(relx=.5,rely=.5,anchor="center")

    def bind_hover_style(self, box, entry=None, normal_fg=None, hover_fg=None,
                         normal_border=None, hover_border=None, focus_border=None):
        """Exact same design & hover animation as the 'Sign in as Admin' button."""
        if normal_fg is None: normal_fg=theme_color('#ffffff')
        if hover_fg is None: hover_fg=theme_color('#e2e8f0')
        if normal_border is None: normal_border=theme_color('#cbd5e1')
        if hover_border is None: hover_border=theme_color('#cbd5e1')
        if focus_border is None: focus_border=theme_color('#0f172a')
        state = {"hovered": False, "focused": False}

        def apply():
            if state["focused"]:
                box.configure(fg_color=theme_color('#ffffff', 'surface'), border_color=focus_border, border_width=2)
            elif state["hovered"]:
                box.configure(fg_color=hover_fg, border_color=hover_border, border_width=1)
            else:
                box.configure(fg_color=normal_fg, border_color=normal_border, border_width=1)

        def on_enter(_):
            state["hovered"] = True
            apply()

        def on_leave(_):
            state["hovered"] = False
            apply()

        def on_focus_in(_):
            state["focused"] = True
            apply()

        def on_focus_out(_):
            state["focused"] = False
            apply()

        targets = [box] + ([entry] if entry is not None else [])
        for w in targets:
            w.bind("<Enter>", on_enter, add="+")
            w.bind("<Leave>", on_leave, add="+")
        if entry is not None:
            entry.bind("<FocusIn>", on_focus_in, add="+")
            entry.bind("<FocusOut>", on_focus_out, add="+")

    def make_input(self, parent, placeholder, show=None, width=300):
        box = ctk.CTkFrame(
            parent,
            width=width,
            height=42,
            corner_radius=21,
            fg_color=theme_color('#ffffff', 'surface'),
            bg_color=theme_color('#f4f7f9', 'surface'),
            border_width=1,
            border_color=theme_color('#cbd5e1', 'border')
        )
        box.pack(pady=6)
        box.pack_propagate(False)

        entry = ctk.CTkEntry(
            box,
            placeholder_text=placeholder,
            border_width=0,
            fg_color="transparent",
            text_color=theme_color('#0f172a', 'text'),
            placeholder_text_color=theme_color('#64748b', 'text'),
            font=("Arial", 13),
            height=30,
            show=show or ""
        )
        entry.pack(side="left", fill="both", expand=True, padx=(18, 12), pady=6)

        self.bind_hover_style(box, entry)
        return entry, box

    def make_primary_button(self, parent, text, command, width=300, height=42):
        btn = ctk.CTkButton(
            parent,
            text=text,
            width=width,
            height=height,
            corner_radius=height // 2,
            fg_color='#385ac4' if theme_get_mode()=='Dark' else '#0f172a',
            hover_color='#4b69ce' if theme_get_mode()=='Dark' else '#1e293b',
            bg_color='#1b2638' if theme_get_mode()=='Dark' else '#f4f7f9',
            text_color='#ffffff',
            font=("Arial", 13, "bold"),
            command=command
        )
        return btn

    def make_secondary_button(self, parent, text, command, width=300, height=42):
        btn = ctk.CTkButton(
            parent,
            text=text,
            width=width,
            height=height,
            corner_radius=height // 2,
            fg_color='#26364a' if theme_get_mode()=='Dark' else '#ffffff',
            hover_color='#334572' if theme_get_mode()=='Dark' else '#e2e8f0',
            bg_color='#1b2638' if theme_get_mode()=='Dark' else '#f4f7f9',
            border_width=1,
            border_color='#53637b' if theme_get_mode()=='Dark' else '#cbd5e1',
            text_color='#edf1ff' if theme_get_mode()=='Dark' else '#0f172a',
            font=("Arial", 12, "bold"),
            command=command
        )
        return btn

    def build_login_ui(self):
        self._auth_view="login"
        self.clear_card()
        self.build_logo()

        title_text = "BioSeqAnalyzer" if self.selected_role == "user" else "Admin Portal"
        ctk.CTkLabel(
            self.card,
            text=title_text,
            font=("Arial", 22, "bold"),
            text_color=theme_color('#0f172a', 'text')
        ).pack(pady=(0, 6))

        sub_row = ctk.CTkFrame(self.card, fg_color="transparent")
        sub_row.pack(pady=(0, 18))

        if self.selected_role == "user":
            ctk.CTkLabel(
                sub_row,
                text="First time here?",
                font=("Arial", 12),
                text_color=theme_color('#64748b', 'text')
            ).pack(side="left")
            ctk.CTkButton(
                sub_row,
                text="Sign up for free",
                width=92,
                height=20,
                fg_color="transparent",
                hover_color=theme_color('#e2e8f0', 'surface'),
                text_color=theme_color('#0f172a', 'text'),
                font=("Arial", 12, "bold"),
                command=self.build_signup_ui
            ).pack(side="left", padx=(2, 0))
        else:
            ctk.CTkLabel(
                sub_row,
                text="Authorized administrator access only",
                font=("Arial", 12),
                text_color=theme_color('#64748b', 'text')
            ).pack()

        self.login_user_entry, _ = self.make_input(
            self.card,
            "Your username or email" if self.selected_role == "user" else "Admin username"
        )
        self.login_pass_entry, pass_box = self.make_input(
            self.card,
            "Password",
            show="" if self.show_login_pass else "*"
        )

        self.login_eye_btn = ctk.CTkButton(
            pass_box,
            text="Hide" if self.show_login_pass else "Show",
            width=42,
            height=24,
            fg_color="transparent",
            hover_color=theme_color('#e2e8f0', 'surface'),
            text_color=theme_color('#475569', 'text'),
            font=("Arial", 10, "bold"),
            command=self.toggle_login_password
        )
        self.login_eye_btn.pack(side="right", padx=(0, 12))

        self.make_primary_button(self.card, "Sign in", self.handle_login).pack(pady=(12, 8))

        if self.selected_role == "user":
            ctk.CTkButton(
                self.card,
                text="Forgot password?",
                width=120,
                height=22,
                fg_color="transparent",
                hover_color=theme_color('#e2e8f0', 'surface'),
                text_color=theme_color('#0f172a', 'text'),
                font=("Arial", 11, "bold"),
                command=self.build_reset_ui
            ).pack(pady=(0, 12))
        else:
            ctk.CTkFrame(self.card, height=34, fg_color="transparent").pack()

        div = ctk.CTkFrame(self.card, fg_color="transparent", width=300, height=20)
        div.pack(pady=(2, 12))
        div.pack_propagate(False)
        ctk.CTkFrame(div, height=1, width=125, fg_color=theme_color('#cbd5e1', 'surface')).place(x=0, rely=0.5, anchor="w")
        ctk.CTkLabel(div, text="or", font=("Arial", 11), text_color=theme_color('#64748b', 'text')).place(relx=0.5, rely=0.5, anchor="center")
        ctk.CTkFrame(div, height=1, width=125, fg_color=theme_color('#cbd5e1', 'surface')).place(x=300, rely=0.5, anchor="e")

        switch_text = "Sign in as Admin" if self.selected_role == "user" else "Sign in as User"
        self.make_secondary_button(self.card, switch_text, self.toggle_role).pack()

        ctk.CTkLabel(
            self.card,
            text="BioSeqAnalyzer • Secure local SQLite workspace",
            font=("Arial", 10),
            text_color=theme_color('#64748b', 'text')
        ).pack(side="bottom", pady=18)

    def build_signup_ui(self):
        self._auth_view="signup"
        self.clear_card()

        ctk.CTkLabel(
            self.card,
            text="Create account",
            font=("Arial", 22, "bold"),
            text_color=theme_color('#0f172a', 'text')
        ).pack(pady=(18, 2))

        ctk.CTkLabel(
            self.card,
            text="Start analyzing DNA & RNA sequences",
            font=("Arial", 12),
            text_color=theme_color('#64748b', 'text')
        ).pack(pady=(0, 8))

        scroll = ctk.CTkScrollableFrame(
            self.card,
            fg_color=theme_color('#f4f7f9', 'surface'),
            width=330,
            height=330,
            scrollbar_button_color=theme_color('#cbd5e1', 'border'),
            scrollbar_button_hover_color=theme_color('#94a3b8', 'surface')
        )
        scroll.pack(pady=(0, 8))

        self.reg_name, _ = self.make_input(scroll, "Full Name *", width=290)
        self.reg_username, _ = self.make_input(scroll, "Username *", width=290)
        self.reg_email, _ = self.make_input(scroll, "Email *", width=290)
        self.reg_phone, _ = self.make_input(scroll, "Phone Number *", width=290)
        self.reg_org, _ = self.make_input(scroll, "Organization / University", width=290)
        self.reg_org_id, _ = self.make_input(scroll, "Student / Org ID", width=290)

        self.reg_pass, pass_box = self.make_input(
            scroll, "Password *", show="" if self.show_reg_pass else "*", width=290
        )
        self.reg_eye_btn = ctk.CTkButton(
            pass_box,
            text="Hide" if self.show_reg_pass else "Show",
            width=42,
            height=24,
            fg_color="transparent",
            hover_color=theme_color('#e2e8f0', 'surface'),
            text_color=theme_color('#475569', 'text'),
            font=("Arial", 10, "bold"),
            command=self.toggle_reg_password
        )
        self.reg_eye_btn.pack(side="right", padx=(0, 12))

        self.reg_confirm, _ = self.make_input(
            scroll, "Confirm Password *", show="" if self.show_reg_pass else "*", width=290
        )

        self.make_primary_button(self.card, "Create Account", self.handle_signup, height=40).pack(pady=(6, 6))
        self.make_secondary_button(self.card, "Back to Sign in", self.build_login_ui, height=38).pack(pady=(0, 16))

    def build_reset_ui(self):
        self._auth_view="reset"
        self.clear_card()
        self.build_logo()

        ctk.CTkLabel(
            self.card,
            text="Reset password",
            font=("Arial", 22, "bold"),
            text_color=theme_color('#0f172a', 'text')
        ).pack(pady=(0, 6))

        ctk.CTkLabel(
            self.card,
            text="Admin will reset your password after verification.",
            font=("Arial", 12),
            text_color=theme_color('#64748b', 'text')
        ).pack(pady=(0, 18))

        self.reset_user, _ = self.make_input(self.card, "Username or Email")
        self.reset_phone, _ = self.make_input(self.card, "Registered Phone Number")

        self.make_primary_button(self.card, "Send reset request", self.handle_reset_request).pack(pady=(14, 10))
        self.make_secondary_button(self.card, "Back to Sign in", self.build_login_ui).pack()

    _FORM_FIELDS={
        "login":("login_user_entry","login_pass_entry"),
        "signup":("reg_name","reg_username","reg_email","reg_phone","reg_org","reg_org_id","reg_pass","reg_confirm"),
        "reset":("reset_user","reset_phone")
    }

    def capture_view_state(self):
        view=getattr(self,"_auth_view","login")
        # Ephemeral in-memory copy only: no form data is written to preferences.
        return {"view":view,"selected_role":self.selected_role,
                "show_login_pass":self.show_login_pass,"show_reg_pass":self.show_reg_pass,
                "entries":{name:getattr(self,name).get() for name in self._FORM_FIELDS[view]}}

    def restore_view_state(self,state):
        if not state:return
        self.selected_role=state["selected_role"]
        self.show_login_pass=state["show_login_pass"];self.show_reg_pass=state["show_reg_pass"]
        view=state["view"]
        {"login":self.build_login_ui,"signup":self.build_signup_ui,"reset":self.build_reset_ui}[view]()
        for name,value in state["entries"].items():
            entry=getattr(self,name)
            if value:entry.delete(0,"end");entry.insert(0,value)

    def toggle_role(self):
        self.selected_role = "admin" if self.selected_role == "user" else "user"
        self.build_login_ui()

    def toggle_login_password(self):
        self.show_login_pass = not self.show_login_pass
        self.login_pass_entry.configure(show="" if self.show_login_pass else "*")
        self.login_eye_btn.configure(text="Hide" if self.show_login_pass else "Show")

    def toggle_reg_password(self):
        self.show_reg_pass = not self.show_reg_pass
        mask = "" if self.show_reg_pass else "*"
        self.reg_pass.configure(show=mask)
        self.reg_confirm.configure(show=mask)
        self.reg_eye_btn.configure(text="Hide" if self.show_reg_pass else "Show")

    def handle_login(self):
        username_or_email = self.login_user_entry.get()
        password = self.login_pass_entry.get()

        # Set up only the local legacy/default Admin, after the original UI is shown.
        if self.selected_role == "admin" and self.db.needs_admin_setup():
            if username_or_email.strip().lower() not in ("admin", "admin@bioseq.local"):
                messagebox.showerror("Admin setup", "Enter the username admin.")
                return
            new_password = simpledialog.askstring(
                "Local Admin Setup", "Choose a new Admin password (at least 8 characters):",
                show="*", parent=self,
            )
            if new_password is None:
                return
            confirmation = simpledialog.askstring(
                "Confirm Admin Password", "Re-enter your new Admin password:",
                show="*", parent=self,
            )
            if confirmation != new_password:
                messagebox.showerror("Password mismatch", "Passwords do not match!")
                return
            try:
                self.db.setup_admin(new_password)
            except (ValueError, PermissionError) as error:
                messagebox.showerror("Admin setup", str(error))
                return
            username_or_email = "admin"
            password = new_password

        success, msg, user = self.auth.login_user(username_or_email, password)
        if not success:
            messagebox.showerror("Login Failed", msg)
            return

        if user["role"] != self.selected_role:
            messagebox.showerror(
                "Role Mismatch",
                f"This account is not registered as {self.selected_role.capitalize()}."
            )
            return

        if user.get("must_change_password"):
            new_password = simpledialog.askstring("Change temporary password", "Choose a new password (at least 8 characters):", show="*", parent=self)
            if new_password is None:
                return
            confirm = simpledialog.askstring("Confirm password", "Enter your new password again:", show="*", parent=self)
            if confirm != new_password:
                messagebox.showerror("Password mismatch", "Passwords do not match!")
                return
            ok, detail = self.auth.change_password(user["user_id"], password, new_password)
            if not ok:
                messagebox.showerror("Password change failed", detail)
                return
            user["must_change_password"] = 0
        self.on_login_success(user)

    def handle_signup(self):
        password = self.reg_pass.get()
        confirm = self.reg_confirm.get()

        if password != confirm:
            messagebox.showerror("Error", "Passwords do not match!")
            return

        success, msg = self.auth.register_user(
            self.reg_name.get(),
            self.reg_username.get(),
            self.reg_email.get(),
            self.reg_phone.get(),
            self.reg_org.get(),
            self.reg_org_id.get(),
            password
        )
        if success:
            messagebox.showinfo("Success", msg)
            self.selected_role = "user"
            self.build_login_ui()
        else:
            messagebox.showerror("Registration Failed", msg)

    def handle_reset_request(self):
        success, msg = self.auth.request_password_reset(
            self.reset_user.get(),
            self.reset_phone.get()
        )
        if success:
            messagebox.showinfo("Request Sent", msg)
            self.build_login_ui()
        else:
            messagebox.showerror("Error", msg)