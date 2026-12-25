import tkinter as tk
from tkinter import messagebox

import customtkinter as ctk
from core.auth import AuthManager


# Coachwyse Cool Ice-Blue Theme Tokens & Typography
BG_MAIN = "#e6eff9"
BG_SIDEBAR = "#edf4fc"
BG_CARD = "#ffffff"
BLUE_PRIMARY = "#0073e6"
BLUE_HOVER = "#005bb5"
TEXT_DARK = "#1e293b"
TEXT_MUTED = "#64748b"
BORDER_SOFT = "#d8e5f3"
FONT_MAIN = "Segoe UI"


class AdminDashboard(ctk.CTkFrame):
    def __init__(self, master, db, user, on_logout):
        super().__init__(master, fg_color=BG_MAIN)
        self.db = db
        self.auth = AuthManager(db)
        self.user = user
        self.on_logout = on_logout
        self.active_tab = "dashboard"
        self.nav_buttons = {}

        self.pack(fill="both", expand=True)
        self.build_layout()
        self.show_dashboard()

    def _get_user_field(self, field, default="Admin"):
        if hasattr(self.user, "keys") and field in self.user.keys():
            return self.user[field]
        if isinstance(self.user, dict):
            return self.user.get(field, default)
        return default

    # -------------------- LAYOUT --------------------
    def build_layout(self):
        self.grid_columnconfigure(0, weight=0)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # ---- Left Ice-Blue Sidebar (No Icons/Logos) ----
        self.sidebar = ctk.CTkFrame(
            self,
            width=225,
            corner_radius=0,
            fg_color=BG_SIDEBAR,
            border_width=1,
            border_color=BORDER_SOFT,
        )
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.grid_propagate(False)

        ctk.CTkLabel(
            self.sidebar, text="BioSeqAdmin", font=(FONT_MAIN, 18, "bold"), text_color=TEXT_DARK
        ).pack(anchor="w", padx=22, pady=(28, 22))

        nav_items = [
            ("dashboard", "   Dashboard", self.show_dashboard),
            ("users", "   Manage Users", self.show_manage_users),
            ("resets", "   Reset Requests", self.show_reset_requests),
            ("data", "   Stored Data", self.show_stored_data),
            ("logs", "   Activity Logs", self.show_activity_logs),
        ]

        for key, label, cmd in nav_items:
            btn = ctk.CTkButton(
                self.sidebar,
                text=label,
                height=42,
                corner_radius=10,
                anchor="w",
                font=(FONT_MAIN, 14, "bold"),
                command=lambda k=key, c=cmd: self._switch_tab(k, c),
            )
            btn.pack(fill="x", padx=14, pady=4)
            self.nav_buttons[key] = btn

        ctk.CTkFrame(self.sidebar, height=1, fg_color=BORDER_SOFT).pack(fill="x", padx=18, pady=18)

        ctk.CTkButton(
            self.sidebar,
            text="   Logout",
            height=42,
            corner_radius=10,
            anchor="w",
            fg_color="transparent",
            hover_color="#fee2e2",
            text_color="#475569",
            font=(FONT_MAIN, 14, "bold"),
            command=self.on_logout,
        ).pack(side="bottom", fill="x", padx=14, pady=24)

        self._update_nav_styles()

        # ---- Right Main Area ----
        right_shell = ctk.CTkFrame(self, fg_color=BG_MAIN, corner_radius=0)
        right_shell.grid(row=0, column=1, sticky="nsew")
        right_shell.grid_rowconfigure(1, weight=1)
        right_shell.grid_columnconfigure(0, weight=1)

        # Clean Top Header Bar
        topbar = ctk.CTkFrame(right_shell, fg_color="transparent", height=78)
        topbar.grid(row=0, column=0, sticky="ew", padx=28, pady=(16, 4))

        admin_name = self._get_user_field("full_name", self._get_user_field("username", "System Admin"))
        left_greet = ctk.CTkFrame(topbar, fg_color="transparent")
        left_greet.pack(side="left")
        ctk.CTkLabel(
            left_greet, text=f"Welcome back, {admin_name}!", font=(FONT_MAIN, 12, "bold"), text_color=BLUE_PRIMARY
        ).pack(anchor="w")
        self.page_title_lbl = ctk.CTkLabel(
            left_greet, text="Admin Dashboard", font=(FONT_MAIN, 26, "bold"), text_color=TEXT_DARK
        )
        self.page_title_lbl.pack(anchor="w")

        # Clean Right Profile Badge (No extra search/bell icons)
        prof_wrap = ctk.CTkFrame(topbar, fg_color="transparent")
        prof_wrap.pack(side="right")
        av = ctk.CTkFrame(prof_wrap, width=36, height=36, corner_radius=18, fg_color=BLUE_PRIMARY)
        av.pack(side="left", padx=(0, 10))
        av.pack_propagate(False)
        ctk.CTkLabel(
            av,
            text=(str(admin_name)[0] if admin_name else "A").upper(),
            font=(FONT_MAIN, 14, "bold"),
            text_color="#ffffff",
        ).place(relx=0.5, rely=0.5, anchor="center")
        ctk.CTkLabel(prof_wrap, text=admin_name, font=(FONT_MAIN, 13, "bold"), text_color=TEXT_DARK).pack(side="left")

        # Content Frame
        self.content = ctk.CTkFrame(right_shell, fg_color=BG_MAIN, corner_radius=0)
        self.content.grid(row=1, column=0, sticky="nsew", padx=28, pady=(8, 22))

    def _switch_tab(self, key, callback):
        self.active_tab = key
        self._update_nav_styles()
        titles = {
            "dashboard": "Admin Dashboard",
            "users": "Manage Users",
            "resets": "Reset Requests",
            "data": "Stored Data",
            "logs": "Activity Logs",
        }
        self.page_title_lbl.configure(text=titles.get(key, "Admin Dashboard"))
        callback()

    def _update_nav_styles(self):
        for key, btn in self.nav_buttons.items():
            if key == self.active_tab:
                btn.configure(fg_color=BLUE_PRIMARY, hover_color=BLUE_HOVER, text_color="#ffffff")
            else:
                btn.configure(fg_color="transparent", hover_color="#dce9f7", text_color="#3b82f6")

    def clear_content(self):
        for w in self.content.winfo_children():
            w.destroy()

    def make_card(self, parent=None):
        p = parent or self.content
        return ctk.CTkFrame(
            p, corner_radius=16, fg_color=BG_CARD, border_width=1, border_color=BORDER_SOFT
        )

    # -------------------- DB HELPERS --------------------
    def _fetch_admin_stats(self):
        conn = None
        stats = {
            "users": 0, "analyses": 0, "dna": 0, "rna": 0,
            "align": 0, "pending_resets": 0, "recent_users": [],
        }
        try:
            conn = self.db.get_connection()
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) FROM users WHERE role='user'")
            stats["users"] = cur.fetchone()[0] or 0
            cur.execute("SELECT COUNT(*) FROM sequence_analyses")
            stats["analyses"] = cur.fetchone()[0] or 0
            cur.execute("SELECT COUNT(*) FROM sequence_analyses WHERE seq_type='DNA'")
            stats["dna"] = cur.fetchone()[0] or 0
            cur.execute("SELECT COUNT(*) FROM sequence_analyses WHERE seq_type='RNA'")
            stats["rna"] = cur.fetchone()[0] or 0
            cur.execute("SELECT COUNT(*) FROM alignment_history")
            stats["align"] = cur.fetchone()[0] or 0
            try:
                cur.execute("SELECT COUNT(*) FROM password_reset_requests WHERE status='pending'")
                stats["pending_resets"] = cur.fetchone()[0] or 0
            except Exception:
                stats["pending_resets"] = 0
            cur.execute("SELECT full_name, username, role FROM users ORDER BY user_id DESC LIMIT 6")
            stats["recent_users"] = cur.fetchall()
        except Exception:
            pass
        finally:
            if conn:
                conn.close()
        return stats

    # -------------------- ADMIN DASHBOARD VIEW --------------------
    def show_dashboard(self):
        self.clear_content()
        stats = self._fetch_admin_stats()

        top_row = ctk.CTkFrame(self.content, fg_color="transparent")
        top_row.pack(fill="x", pady=(0, 18))
        top_row.grid_columnconfigure(0, weight=1, uniform="top")
        top_row.grid_columnconfigure(1, weight=1, uniform="top")

        # Card 1: System Overview (Clean Side-by-Side Stat Boxes)
        c_ov = self.make_card(top_row)
        c_ov.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        lh = ctk.CTkFrame(c_ov, fg_color="transparent")
        lh.pack(fill="x", padx=24, pady=(18, 12))
        ctk.CTkLabel(
            lh, text="System Overview", font=(FONT_MAIN, 16, "bold"), text_color=TEXT_DARK
        ).pack(side="left")
        ctk.CTkButton(
            lh, text="Manage Users", width=100, height=24, fg_color="transparent",
            hover_color="#f1f5f9", text_color=BLUE_PRIMARY, font=(FONT_MAIN, 12, "bold"),
            command=lambda: self._switch_tab("users", self.show_manage_users)
        ).pack(side="right")

        ov_grid = ctk.CTkFrame(c_ov, fg_color="transparent")
        ov_grid.pack(fill="x", padx=24, pady=(0, 20))
        ov_grid.grid_columnconfigure(0, weight=1, uniform="ov")
        ov_grid.grid_columnconfigure(1, weight=1, uniform="ov")

        # Left Mini Box: Active Users
        u_box = ctk.CTkFrame(ov_grid, fg_color="#f4f8fd", corner_radius=12, border_width=1, border_color=BORDER_SOFT)
        u_box.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        u_lbl = "USER" if stats["users"] == 1 else "USERS"
        ctk.CTkLabel(u_box, text=f"ACTIVE {u_lbl}", font=(FONT_MAIN, 10, "bold"), text_color=TEXT_MUTED).pack(anchor="w", padx=16, pady=(12, 0))
        ctk.CTkLabel(u_box, text=str(stats["users"]), font=(FONT_MAIN, 24, "bold"), text_color=BLUE_PRIMARY).pack(anchor="w", padx=16, pady=(0, 12))

        # Right Mini Box: Pending Resets
        p_box = ctk.CTkFrame(ov_grid, fg_color="#fdf2f8", corner_radius=12, border_width=1, border_color="#fbcfe8")
        p_box.grid(row=0, column=1, sticky="ew", padx=(8, 0))
        p_lbl = "RESET REQUEST" if stats["pending_resets"] == 1 else "RESET REQUESTS"
        ctk.CTkLabel(p_box, text=f"PENDING {p_lbl}", font=(FONT_MAIN, 10, "bold"), text_color=TEXT_MUTED).pack(anchor="w", padx=16, pady=(12, 0))
        ctk.CTkLabel(p_box, text=str(stats["pending_resets"]), font=(FONT_MAIN, 24, "bold"), text_color="#db2777").pack(anchor="w", padx=16, pady=(0, 12))

        # Card 2: Platform Statistic
        c_stat = self.make_card(top_row)
        c_stat.grid(row=0, column=1, sticky="nsew", padx=(10, 0))
        sh = ctk.CTkFrame(c_stat, fg_color="transparent")
        sh.pack(fill="x", padx=24, pady=(18, 12))
        ctk.CTkLabel(sh, text="Platform Statistic", font=(FONT_MAIN, 16, "bold"), text_color=TEXT_DARK).pack(side="left")
        ctk.CTkButton(
            sh, text="View All Data", width=95, height=24, fg_color="transparent",
            hover_color="#f1f5f9", text_color=BLUE_PRIMARY, font=(FONT_MAIN, 12, "bold"),
            command=lambda: self._switch_tab("data", self.show_stored_data)
        ).pack(side="right")

        bar_canvas = tk.Canvas(c_stat, height=18, bg=BG_CARD, highlightthickness=0)
        bar_canvas.pack(fill="x", padx=24, pady=(6, 10))
        tot = max(1, stats["dna"] + stats["rna"] + stats["align"])
        w_total = 460
        w_dna = int((stats["dna"] / tot) * w_total)
        w_rna = int((stats["rna"] / tot) * w_total)
        bar_canvas.create_rectangle(0, 4, w_total, 14, fill="#e2e8f0", outline="")
        if w_dna > 0:
            bar_canvas.create_rectangle(0, 4, w_dna, 14, fill="#0073e6", outline="")
        if w_rna > 0:
            bar_canvas.create_rectangle(w_dna, 4, w_dna + w_rna, 14, fill="#06b6d4", outline="")
        if stats["align"] > 0:
            bar_canvas.create_rectangle(w_dna + w_rna, 4, w_total, 14, fill="#ec4899", outline="")

        nums_row = ctk.CTkFrame(c_stat, fg_color="transparent")
        nums_row.pack(fill="x", padx=24, pady=(4, 20))
        for i in range(4):
            nums_row.grid_columnconfigure(i, weight=1)
        for idx, (lbl, val) in enumerate([
            ("TOTAL", stats["analyses"] + stats["align"]),
            ("DNA", stats["dna"]),
            ("RNA", stats["rna"]),
            ("ALIGN", stats["align"]),
        ]):
            col = ctk.CTkFrame(nums_row, fg_color="transparent")
            col.grid(row=0, column=idx, sticky="w")
            ctk.CTkLabel(col, text=lbl, font=(FONT_MAIN, 10, "bold"), text_color=TEXT_MUTED).pack(anchor="w")
            ctk.CTkLabel(col, text=str(val), font=(FONT_MAIN, 20, "bold"), text_color=TEXT_DARK).pack(anchor="w")

        # Bottom Row
        bot_row = ctk.CTkFrame(self.content, fg_color="transparent")
        bot_row.pack(fill="both", expand=True)
        bot_row.grid_columnconfigure(0, weight=5)
        bot_row.grid_columnconfigure(1, weight=4)

        # ---- Premium Full-Width Grid Table: Recent Users ----
        tbl_card = self.make_card(bot_row)
        tbl_card.grid(row=0, column=0, sticky="nsew", padx=(0, 10))

        th = ctk.CTkFrame(tbl_card, fg_color="transparent")
        th.pack(fill="x", padx=24, pady=(18, 12))
        ctk.CTkLabel(th, text="Recent Users", font=(FONT_MAIN, 16, "bold"), text_color=TEXT_DARK).pack(side="left")
        ctk.CTkButton(
            th, text="View All", width=72, height=26, corner_radius=8,
            fg_color="#f1f5f9", hover_color="#e2e8f0", text_color=BLUE_PRIMARY,
            font=(FONT_MAIN, 11, "bold"),
            command=lambda: self._switch_tab("users", self.show_manage_users)
        ).pack(side="right")

        hdr_bg = ctk.CTkFrame(tbl_card, fg_color="#f4f8fd", corner_radius=8)
        hdr_bg.pack(fill="x", padx=20, pady=(0, 6))
        col_weights = [1, 4, 3, 2, 2]
        for i, w_val in enumerate(col_weights):
            hdr_bg.grid_columnconfigure(i, weight=w_val, uniform="utbl")

        headers = ["#", "NAME", "USERNAME", "ROLE", "STATUS"]
        for i, h_txt in enumerate(headers):
            ctk.CTkLabel(
                hdr_bg, text=h_txt, anchor="w" if i not in (3, 4) else "center",
                font=(FONT_MAIN, 10, "bold"), text_color=TEXT_MUTED
            ).grid(row=0, column=i, sticky="ew", padx=(12 if i == 0 else 6, 6), pady=8)

        for idx, u in enumerate(stats["recent_users"], start=1):
            row_f = ctk.CTkFrame(tbl_card, fg_color="transparent")
            row_f.pack(fill="x", padx=20)
            for i, w_val in enumerate(col_weights):
                row_f.grid_columnconfigure(i, weight=w_val, uniform="utbl")

            ctk.CTkLabel(
                row_f, text=f"{idx}.", anchor="w",
                font=(FONT_MAIN, 12, "bold"), text_color=TEXT_MUTED
            ).grid(row=0, column=0, sticky="ew", padx=(12, 6), pady=10)

            ctk.CTkLabel(
                row_f, text=str(u["full_name"])[:26], anchor="w",
                font=(FONT_MAIN, 12, "bold"), text_color=TEXT_DARK
            ).grid(row=0, column=1, sticky="ew", padx=6, pady=10)

            ctk.CTkLabel(
                row_f, text=f"@{u['username']}", anchor="w",
                font=(FONT_MAIN, 12), text_color=TEXT_MUTED
            ).grid(row=0, column=2, sticky="ew", padx=6, pady=10)

            is_admin = u["role"] == "admin"
            role_wrap = ctk.CTkFrame(row_f, fg_color="transparent")
            role_wrap.grid(row=0, column=3, pady=8)
            ctk.CTkLabel(
                role_wrap,
                text=f"  {str(u['role']).capitalize()} · {u['status']}  ",
                fg_color="#fce7f3" if is_admin else "#e0f2fe",
                text_color="#db2777" if is_admin else BLUE_PRIMARY,
                corner_radius=6,
                font=(FONT_MAIN, 10, "bold"),
                height=22,
            ).pack()

            st_wrap = ctk.CTkFrame(row_f, fg_color="transparent")
            st_wrap.grid(row=0, column=4, pady=8)
            ctk.CTkLabel(
                st_wrap,
                text="  Active  ",
                fg_color="#d1fae5",
                text_color="#059669",
                corner_radius=6,
                font=(FONT_MAIN, 10, "bold"),
                height=22,
            ).pack()

            if idx < len(stats["recent_users"]):
                ctk.CTkFrame(tbl_card, height=1, fg_color="#edf2f7").pack(fill="x", padx=24)

        # Right Column: 2x2 KPIs + Banner
        right_col = ctk.CTkFrame(bot_row, fg_color="transparent")
        right_col.grid(row=0, column=1, sticky="nsew", padx=(10, 0))
        right_col.grid_columnconfigure(0, weight=1, uniform="m2")
        right_col.grid_columnconfigure(1, weight=1, uniform="m2")

        mini_defs = [
            (0, 0, "U", "TOTAL USERS", f"{stats['users']}", "#6366f1", "#e0e7ff"),
            (0, 1, "S", "TOTAL ANALYSES", f"{stats['analyses']}", "#ec4899", "#fce7f3"),
            (1, 0, "A", "ALIGNMENTS", f"{stats['align']}", "#0ea5e9", "#e0f2fe"),
            (1, 1, "R", "PENDING RESETS", f"{stats['pending_resets']}", "#10b981", "#d1fae5"),
        ]
        for r_i, c_i, tag, lbl, val, fg_c, bg_c in mini_defs:
            mc = self.make_card(right_col)
            mc.grid(row=r_i, column=c_i, sticky="nsew", padx=(0 if c_i == 0 else 7, 7 if c_i == 0 else 0), pady=(0, 14))
            inner = ctk.CTkFrame(mc, fg_color="transparent")
            inner.pack(fill="x", padx=18, pady=20)
            badge = ctk.CTkFrame(inner, width=44, height=44, corner_radius=12, fg_color=bg_c)
            badge.pack(side="left", padx=(0, 14))
            badge.pack_propagate(False)
            ctk.CTkLabel(badge, text=tag, font=(FONT_MAIN, 14, "bold"), text_color=fg_c).place(relx=0.5, rely=0.5, anchor="center")
            txt_c = ctk.CTkFrame(inner, fg_color="transparent")
            txt_c.pack(side="left")
            ctk.CTkLabel(txt_c, text=lbl, font=(FONT_MAIN, 9, "bold"), text_color=TEXT_MUTED).pack(anchor="w")
            ctk.CTkLabel(txt_c, text=val, font=(FONT_MAIN, 22, "bold"), text_color=TEXT_DARK).pack(anchor="w")

        banner = ctk.CTkFrame(right_col, corner_radius=16, fg_color=BLUE_PRIMARY)
        banner.grid(row=2, column=0, columnspan=2, sticky="nsew", pady=(2, 0))
        b_inner = ctk.CTkFrame(banner, fg_color="transparent")
        b_inner.pack(fill="both", expand=True, padx=24, pady=26)

        left_b = ctk.CTkFrame(b_inner, fg_color="transparent")
        left_b.pack(side="left", fill="y")
        ctk.CTkLabel(left_b, text="REMINDER", font=(FONT_MAIN, 10, "bold"), text_color="#bfdbfe").pack(anchor="w")
        ctk.CTkLabel(
            left_b,
            text=f"Review {stats['pending_resets']} Pending\nReset Requests",
            font=(FONT_MAIN, 18, "bold"),
            text_color="#ffffff",
            justify="left",
        ).pack(anchor="w", pady=(6, 0))

        ctk.CTkButton(
            b_inner, text="Review Now", width=124, height=38, corner_radius=10,
            fg_color="#ffffff", hover_color="#e2e8f0", text_color=BLUE_PRIMARY,
            font=(FONT_MAIN, 12, "bold"),
            command=lambda: self._switch_tab("resets", self.show_reset_requests)
        ).pack(side="right", pady=12)

    # -------------------- MANAGE USERS --------------------
    def show_manage_users(self):
        self.clear_content()
        panel = self.make_card()
        panel.pack(fill="both", expand=True)
        scroll = ctk.CTkScrollableFrame(panel, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=16, pady=14)

        conn = None
        rows = []
        try:
            conn = self.db.get_connection()
            cur = conn.cursor()
            cur.execute("SELECT user_id, full_name, username, email, role, status FROM users ORDER BY user_id DESC")
            rows = cur.fetchall()
        finally:
            if conn:
                conn.close()

        for u in rows:
            c = ctk.CTkFrame(scroll, fg_color="#f8fbff", corner_radius=10, border_width=1, border_color=BORDER_SOFT)
            c.pack(fill="x", pady=5, padx=4)
            ctk.CTkLabel(
                c, text=f"{u['full_name']}  (@{u['username']})  •  {u['email']}",
                font=(FONT_MAIN, 13, "bold"), text_color=TEXT_DARK
            ).pack(side="left", padx=16, pady=14)
            is_admin = u["role"] == "admin"
            if not is_admin:
                status = "active" if u["status"] == "blocked" else "blocked"
                ctk.CTkButton(c, text="Unblock" if status == "active" else "Block", width=90, height=30,
                    fg_color="#059669" if status == "active" else "#dc2626",
                    command=lambda uid=u["user_id"], target=status: self._set_status(uid, target)).pack(side="right", padx=8, pady=10)
            ctk.CTkLabel(
                c, text=f"  {str(u['role']).capitalize()} · {u['status']}  ",
                fg_color="#fce7f3" if is_admin else "#e0f2fe",
                text_color="#db2777" if is_admin else BLUE_PRIMARY,
                corner_radius=6, font=(FONT_MAIN, 11, "bold"), height=24
            ).pack(side="right", padx=16, pady=12)

    def _set_status(self, uid, target):
        if not messagebox.askyesno("Confirm user status", f"Set account status to {target}?", parent=self):
            return
        try:
            self.auth.set_user_status(self._get_user_field("user_id"), uid, target)
            self.show_manage_users()
        except (PermissionError, ValueError) as error:
            messagebox.showerror("Account status", str(error), parent=self)

    def _resolve_reset(self, request_id, approve):
        action = "approve and issue a temporary password" if approve else "reject"
        if not messagebox.askyesno("Confirm request", f"Do you want to {action} this request? Verify the user's identity first.", parent=self):
            return
        try:
            password = self.auth.resolve_reset_request(self._get_user_field("user_id"), request_id, approve)
            if password:
                messagebox.showinfo("Temporary password", f"Temporary password: {password}\nShare it privately with the verified user. They must change it on login.", parent=self)
            else:
                messagebox.showinfo("Request rejected", "Password reset request rejected.", parent=self)
            self.show_reset_requests()
        except (PermissionError, ValueError) as error:
            messagebox.showerror("Reset request", str(error), parent=self)

    # -------------------- RESET REQUESTS --------------------
    def show_reset_requests(self):
        self.clear_content()
        panel = self.make_card()
        panel.pack(fill="both", expand=True)
        scroll = ctk.CTkScrollableFrame(panel, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=16, pady=14)

        conn = None
        rows = []
        try:
            conn = self.db.get_connection()
            cur = conn.cursor()
            cur.execute("SELECT r.*, u.username, u.status AS user_status FROM password_reset_requests r JOIN users u ON u.user_id=r.user_id ORDER BY request_id DESC")
            rows = cur.fetchall()
        except Exception:
            rows = []
        finally:
            if conn:
                conn.close()

        if not rows:
            ctk.CTkLabel(
                scroll, text="No password reset requests found.",
                font=(FONT_MAIN, 14), text_color=TEXT_MUTED
            ).pack(pady=40)
            return

        for r in rows:
            c = ctk.CTkFrame(scroll, fg_color="#f8fbff", corner_radius=10, border_width=1, border_color=BORDER_SOFT)
            c.pack(fill="x", pady=5, padx=4)
            if r["status"] == "pending" and r["user_status"] == "active":
                ctk.CTkButton(c, text="Reject", width=80, fg_color="#dc2626",
                    command=lambda rid=r["request_id"]: self._resolve_reset(rid, False)).pack(side="right", padx=8, pady=12)
                ctk.CTkButton(c, text="Approve", width=90, fg_color="#059669",
                    command=lambda rid=r["request_id"]: self._resolve_reset(rid, True)).pack(side="right", padx=8, pady=12)
            ctk.CTkLabel(c, text=f"Request #{r['request_id']}  •  @{r['username']}  •  {r['contact_info']}  •  {r['status']}",
                font=(FONT_MAIN, 13, "bold"), text_color=TEXT_DARK).pack(side="left", padx=16, pady=14)

    # -------------------- STORED DATA --------------------
    def show_stored_data(self):
        self.clear_content()
        panel = self.make_card()
        panel.pack(fill="both", expand=True)
        tabs = ctk.CTkTabview(
            panel, corner_radius=12, fg_color="#f8fbff",
            segmented_button_fg_color="#e2e8f0", segmented_button_selected_color=BLUE_PRIMARY,
            segmented_button_selected_hover_color=BLUE_HOVER, segmented_button_unselected_color="#e2e8f0",
            text_color=TEXT_DARK,
        )
        tabs.pack(fill="both", expand=True, padx=16, pady=14)
        scroll_a = ctk.CTkScrollableFrame(tabs.add("All Analyses"), fg_color="transparent")
        scroll_a.pack(fill="both", expand=True)
        scroll_m = ctk.CTkScrollableFrame(tabs.add("All Alignments"), fg_color="transparent")
        scroll_m.pack(fill="both", expand=True)

        conn = None
        rows_a, rows_m = [], []
        try:
            conn = self.db.get_connection()
            cur = conn.cursor()
            cur.execute("SELECT title, seq_type, gc_content, length, created_at FROM sequence_analyses ORDER BY analysis_id DESC")
            rows_a = cur.fetchall()
            cur.execute("SELECT score, matches, gaps, similarity_percent, created_at FROM alignment_history ORDER BY align_id DESC")
            rows_m = cur.fetchall()
        finally:
            if conn:
                conn.close()

        for r in rows_a:
            c = ctk.CTkFrame(scroll_a, fg_color="#ffffff", corner_radius=10, border_width=1, border_color=BORDER_SOFT)
            c.pack(fill="x", pady=4, padx=4)
            ctk.CTkLabel(
                c, text=f"{r['title']}  •  {r['seq_type']}  |  Len: {r['length']} bp  |  GC: {r['gc_content']:.1f}%  |  {str(r['created_at'])[:10]}",
                font=(FONT_MAIN, 12, "bold"), text_color=TEXT_DARK
            ).pack(anchor="w", padx=14, pady=10)

        for r in rows_m:
            c = ctk.CTkFrame(scroll_m, fg_color="#ffffff", corner_radius=10, border_width=1, border_color=BORDER_SOFT)
            c.pack(fill="x", pady=4, padx=4)
            ctk.CTkLabel(
                c, text=f"Similarity: {r['similarity_percent']:.2f}%  |  Score: {r['score']}  |  Matches: {r['matches']}  |  {str(r['created_at'])[:10]}",
                font=(FONT_MAIN, 12, "bold"), text_color=TEXT_DARK
            ).pack(anchor="w", padx=14, pady=10)

    # -------------------- ACTIVITY LOGS --------------------
    def show_activity_logs(self):
        self.clear_content()
        panel = self.make_card()
        panel.pack(fill="both", expand=True)
        scroll = ctk.CTkScrollableFrame(panel, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=16, pady=14)

        conn = None
        rows = []
        try:
            conn = self.db.get_connection()
            cur = conn.cursor()
            cur.execute("SELECT action, details, timestamp AS created_at FROM activity_logs ORDER BY log_id DESC LIMIT 100")
            rows = cur.fetchall()
        except Exception:
            rows = []
        finally:
            if conn:
                conn.close()

        if not rows:
            ctk.CTkLabel(scroll, text="No activity logs recorded yet.", font=(FONT_MAIN, 14), text_color=TEXT_MUTED).pack(pady=40)
            return

        for r in rows:
            c = ctk.CTkFrame(scroll, fg_color="#f8fbff", corner_radius=10, border_width=1, border_color=BORDER_SOFT)
            c.pack(fill="x", pady=4, padx=4)
            ctk.CTkLabel(
                c, text=f"{r['action']}  —  {r['details']}  ({str(r['created_at'])[:16]})",
                font=(FONT_MAIN, 12, "bold"), text_color=TEXT_DARK
            ).pack(anchor="w", padx=14, pady=10)