import customtkinter as ctk
from tkinter import messagebox, simpledialog
from core.auth import AuthManager


class LoginWindow(ctk.CTkFrame):
    def __init__(self, master, db, on_login_success):
        super().__init__(master, fg_color="#7b8f9e")
        self.db = db
        self.auth = AuthManager(db)
        self.on_login_success = on_login_success
        self.selected_role = "user"
        self.show_login_pass = False
        self.show_reg_pass = False
        self.pack(fill="both", expand=True)

        self.build_shell()
        self.build_login_ui()

    def build_shell(self):
        # Clean frosted-style white card (no corner artifacts)
        self.card = ctk.CTkFrame(
            self,
            width=400,
            height=550,
            corner_radius=26,
            fg_color="#f4f7f9",
            bg_color="#7b8f9e",
            border_width=2,
            border_color="#ffffff"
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
            fg_color="#0f172a",
            bg_color="#f4f7f9",
            border_width=2,
            border_color="#cbd5e1"
        )
        logo_box.pack(pady=(28, 12))
        logo_box.pack_propagate(False)

        ctk.CTkLabel(
            logo_box,
            text="🧬",
            font=("Segoe UI Emoji", 24),
            text_color="#ffffff"
        ).place(relx=0.5, rely=0.5, anchor="center")

    def bind_hover_style(self, box, entry=None, normal_fg="#ffffff", hover_fg="#e2e8f0",
                         normal_border="#cbd5e1", hover_border="#cbd5e1", focus_border="#0f172a"):
        """Exact same design & hover animation as the 'Sign in as Admin' button."""
        state = {"hovered": False, "focused": False}

        def apply():
            if state["focused"]:
                box.configure(fg_color="#ffffff", border_color=focus_border, border_width=2)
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
            fg_color="#ffffff",
            bg_color="#f4f7f9",
            border_width=1,
            border_color="#cbd5e1"
        )
        box.pack(pady=6)
        box.pack_propagate(False)

        entry = ctk.CTkEntry(
            box,
            placeholder_text=placeholder,
            border_width=0,
            fg_color="transparent",
            text_color="#0f172a",
            placeholder_text_color="#64748b",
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
            fg_color="#0f172a",
            hover_color="#1e293b",
            text_color="#ffffff",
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
            fg_color="#ffffff",
            hover_color="#e2e8f0",
            border_width=1,
            border_color="#cbd5e1",
            text_color="#0f172a",
            font=("Arial", 12, "bold"),
            command=command
        )
        return btn

    def build_login_ui(self):
        self.clear_card()
        self.build_logo()

        title_text = "BioSeqAnalyzer" if self.selected_role == "user" else "Admin Portal"
        ctk.CTkLabel(
            self.card,
            text=title_text,
            font=("Arial", 22, "bold"),
            text_color="#0f172a"
        ).pack(pady=(0, 6))

        sub_row = ctk.CTkFrame(self.card, fg_color="transparent")
        sub_row.pack(pady=(0, 18))

        if self.selected_role == "user":
            ctk.CTkLabel(
                sub_row,
                text="First time here?",
                font=("Arial", 12),
                text_color="#64748b"
            ).pack(side="left")
            ctk.CTkButton(
                sub_row,
                text="Sign up for free",
                width=92,
                height=20,
                fg_color="transparent",
                hover_color="#e2e8f0",
                text_color="#0f172a",
                font=("Arial", 12, "bold"),
                command=self.build_signup_ui
            ).pack(side="left", padx=(2, 0))
        else:
            ctk.CTkLabel(
                sub_row,
                text="Authorized administrator access only",
                font=("Arial", 12),
                text_color="#64748b"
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
            hover_color="#e2e8f0",
            text_color="#475569",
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
                hover_color="#e2e8f0",
                text_color="#0f172a",
                font=("Arial", 11, "bold"),
                command=self.build_reset_ui
            ).pack(pady=(0, 12))
        else:
            ctk.CTkFrame(self.card, height=34, fg_color="transparent").pack()

        div = ctk.CTkFrame(self.card, fg_color="transparent", width=300, height=20)
        div.pack(pady=(2, 12))
        div.pack_propagate(False)
        ctk.CTkFrame(div, height=1, width=125, fg_color="#cbd5e1").place(x=0, rely=0.5, anchor="w")
        ctk.CTkLabel(div, text="or", font=("Arial", 11), text_color="#64748b").place(relx=0.5, rely=0.5, anchor="center")
        ctk.CTkFrame(div, height=1, width=125, fg_color="#cbd5e1").place(x=300, rely=0.5, anchor="e")

        switch_text = "Sign in as Admin" if self.selected_role == "user" else "Sign in as User"
        self.make_secondary_button(self.card, switch_text, self.toggle_role).pack()

        ctk.CTkLabel(
            self.card,
            text="BioSeqAnalyzer • Secure local SQLite workspace",
            font=("Arial", 10),
            text_color="#64748b"
        ).pack(side="bottom", pady=18)

    def build_signup_ui(self):
        self.clear_card()

        ctk.CTkLabel(
            self.card,
            text="Create account",
            font=("Arial", 22, "bold"),
            text_color="#0f172a"
        ).pack(pady=(18, 2))

        ctk.CTkLabel(
            self.card,
            text="Start analyzing DNA & RNA sequences",
            font=("Arial", 12),
            text_color="#64748b"
        ).pack(pady=(0, 8))

        scroll = ctk.CTkScrollableFrame(
            self.card,
            fg_color="#f4f7f9",
            width=330,
            height=330,
            scrollbar_button_color="#cbd5e1",
            scrollbar_button_hover_color="#94a3b8"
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
            hover_color="#e2e8f0",
            text_color="#475569",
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
        self.clear_card()
        self.build_logo()

        ctk.CTkLabel(
            self.card,
            text="Reset password",
            font=("Arial", 22, "bold"),
            text_color="#0f172a"
        ).pack(pady=(0, 6))

        ctk.CTkLabel(
            self.card,
            text="Admin will reset your password after verification.",
            font=("Arial", 12),
            text_color="#64748b"
        ).pack(pady=(0, 18))

        self.reset_user, _ = self.make_input(self.card, "Username or Email")
        self.reset_phone, _ = self.make_input(self.card, "Registered Phone Number")

        self.make_primary_button(self.card, "Send reset request", self.handle_reset_request).pack(pady=(14, 10))
        self.make_secondary_button(self.card, "Back to Sign in", self.build_login_ui).pack()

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