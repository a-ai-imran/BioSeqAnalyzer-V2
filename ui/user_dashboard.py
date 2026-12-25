import csv
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog

import customtkinter as ctk

from core.sequence import DNASequence, RNASequence
from core.aligner import SequenceAligner
from core.orf_finder import ORFFinder
from core.auth import AuthManager
from utils.file_handler import read_sequence_file, detect_sequence_type
from utils.exporter import export_analysis_txt, export_analysis_csv, export_analysis_fasta, export_analysis_pdf

BASE_COLORS = {
    "A": "#16a34a",
    "T": "#dc2626",
    "U": "#ea580c",
    "G": "#d97706",
    "C": "#2563eb",
}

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


class UserDashboard(ctk.CTkFrame):
    def __init__(self, master, db, user, on_logout):
        super().__init__(master, fg_color=BG_MAIN)
        self.db = db
        self.user = user
        self.on_logout = on_logout
        self.active_tab = "dashboard"
        self.nav_buttons = {}

        self.last_analysis = None
        self.last_alignment = None
        self._saved_analysis = None
        self._saved_alignment = None

        self.pack(fill="both", expand=True)
        self.build_layout()
        self.show_dashboard()

    def _get_user_id(self):
        if hasattr(self.user, "keys") and "user_id" in self.user.keys():
            return self.user["user_id"]
        if isinstance(self.user, dict):
            return self.user.get("user_id") or self.user.get("id")
        return None

    def _get_user_field(self, field, default="—"):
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

        # ---- Left Ice-Blue Sidebar ----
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
            self.sidebar, text="BioSeqAnalyzer", font=(FONT_MAIN, 18, "bold"), text_color=TEXT_DARK
        ).pack(anchor="w", padx=22, pady=(28, 22))

        nav_primary = [
            ("dashboard", "   Dashboard", self.show_dashboard),
            ("analysis", "   Analysis", self.show_sequence_analysis),
            ("matching", "   Alignment", self.show_sequence_matching),
            ("history", "   My History", self.show_history),
            ("profile", "   Profile", self.show_profile),
        ]

        for key, label, cmd in nav_primary:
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

        # Top Header Bar
        topbar = ctk.CTkFrame(right_shell, fg_color="transparent", height=78)
        topbar.grid(row=0, column=0, sticky="ew", padx=28, pady=(16, 4))

        user_name = self._get_user_field("full_name", self._get_user_field("username", "User"))
        left_greet = ctk.CTkFrame(topbar, fg_color="transparent")
        left_greet.pack(side="left")
        ctk.CTkLabel(
            left_greet, text=f"Welcome back, {user_name}!", font=(FONT_MAIN, 12, "bold"), text_color=BLUE_PRIMARY
        ).pack(anchor="w")
        self.page_title_lbl = ctk.CTkLabel(
            left_greet, text="Dashboard", font=(FONT_MAIN, 26, "bold"), text_color=TEXT_DARK
        )
        self.page_title_lbl.pack(anchor="w")

        # Clean Right Profile Badge
        prof_wrap = ctk.CTkFrame(topbar, fg_color="transparent")
        prof_wrap.pack(side="right")
        av = ctk.CTkFrame(prof_wrap, width=36, height=36, corner_radius=18, fg_color=BLUE_PRIMARY)
        av.pack(side="left", padx=(0, 10))
        av.pack_propagate(False)
        ctk.CTkLabel(
            av,
            text=(str(user_name)[0] if user_name else "U").upper(),
            font=(FONT_MAIN, 14, "bold"),
            text_color="#ffffff",
        ).place(relx=0.5, rely=0.5, anchor="center")
        ctk.CTkLabel(prof_wrap, text=user_name, font=(FONT_MAIN, 13, "bold"), text_color=TEXT_DARK).pack(side="left")

        # Content Frame
        self.content = ctk.CTkFrame(right_shell, fg_color=BG_MAIN, corner_radius=0)
        self.content.grid(row=1, column=0, sticky="nsew", padx=28, pady=(8, 22))

    def _switch_tab(self, key, callback):
        self.active_tab = key
        self._update_nav_styles()
        titles = {
            "dashboard": "Dashboard",
            "analysis": "Sequence Analysis",
            "matching": "Sequence Alignment",
            "history": "My History",
            "profile": "My Profile",
        }
        self.page_title_lbl.configure(text=titles.get(key, "Dashboard"))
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

    # -------------------- BIOINFORMATICS HELPERS --------------------
    def _clean_sequence_from_file(self, path):
        ok, message, sequence = read_sequence_file(path)
        if not ok:
            raise ValueError(message)
        return sequence

    def _rev_comp(self, seq, is_rna=False):
        if is_rna:
            return seq.translate(str.maketrans("AUGC", "UACG"))[::-1]
        return DNASequence(seq).reverse_complement()

    def _translate(self, dna_seq):
        return RNASequence(DNASequence(dna_seq).transcribe()).translate()

    def _find_6frame_orfs(self, dna_seq):
        result = ORFFinder(dna_seq).find_all_orfs()
        return sorted([(r["frame"],r["start"],r["end"],r["length"],r["sequence"]) for r in result],
                      key=lambda r: r[3], reverse=True)

    def _needleman_wunsch(self, s1, s2, match=2, mismatch=-1, gap=-2):
        result = SequenceAligner(s1, s2, match=match, mismatch=mismatch, gap=gap).align()
        return result["aligned_seq1"], result["aligned_seq2"], result["score"]

    # -------------------- DB HELPERS --------------------
    def _fetch_dashboard_stats(self):
        uid = self._get_user_id()
        conn = None
        stats = {
            "total": 0, "dna": 0, "rna": 0, "align": 0,
            "avg_gc": 0.0, "total_bp": 0, "recent": [], "last_item": None,
        }
        try:
            conn = self.db.get_connection()
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*), AVG(gc_content), SUM(length) FROM sequence_analyses WHERE user_id=?", (uid,))
            r = cur.fetchone()
            if r:
                stats["total"] = r[0] or 0
                stats["avg_gc"] = round(r[1], 1) if r[1] is not None else 0.0
                stats["total_bp"] = r[2] or 0
            cur.execute("SELECT COUNT(*) FROM sequence_analyses WHERE user_id=? AND seq_type='DNA'", (uid,))
            stats["dna"] = cur.fetchone()[0] or 0
            cur.execute("SELECT COUNT(*) FROM sequence_analyses WHERE user_id=? AND seq_type='RNA'", (uid,))
            stats["rna"] = cur.fetchone()[0] or 0
            cur.execute("SELECT COUNT(*) FROM alignment_history WHERE user_id=?", (uid,))
            stats["align"] = cur.fetchone()[0] or 0
            cur.execute(
                """SELECT title, seq_type, length, gc_content, at_content, created_at
                   FROM sequence_analyses WHERE user_id=? ORDER BY analysis_id DESC LIMIT 7""",
                (uid,),
            )
            stats["recent"] = cur.fetchall()
            if stats["recent"]:
                stats["last_item"] = stats["recent"][0]
        except Exception:
            pass
        finally:
            if conn:
                conn.close()
        return stats

    def _safe_save_analysis(self, data):
        if self._saved_analysis is data:
            return True
        conn = None
        try:
            conn = self.db.get_connection()
            cur = conn.cursor()
            cur.execute(
                """INSERT INTO sequence_analyses
                   (user_id, title, seq_type, raw_sequence, length, gc_content, at_content, transcribed_rna, protein_seq)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (self._get_user_id(), data["name"], data["seq_type"], data["sequence"],
                 data["length"], data["gc"], data["at"], data["transcript"], data["protein"]),
            )
            aid = cur.lastrowid
            for frame_num, start, end, orf_len, orf_seq in data["orfs"]:
                cur.execute(
                    """INSERT INTO orf_results (analysis_id, frame, start_pos, end_pos, orf_length, orf_sequence)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (aid, frame_num, start, end, orf_len, orf_seq),
                )
            conn.commit()
            self._saved_analysis = data
            self.db.log_activity(self._get_user_id(), "Save Analysis", f"Saved '{data['name']}'")
            return True
        except Exception as e:
            messagebox.showerror("Database Error", f"Could not save analysis:\n{e}")
            return False
        finally:
            if conn:
                conn.close()

    def _safe_save_alignment(self, data):
        if self._saved_alignment is data:
            return True
        conn = None
        try:
            conn = self.db.get_connection()
            cur = conn.cursor()
            cur.execute(
                """INSERT INTO alignment_history
                   (user_id, seq1_name, seq1_raw, seq2_name, seq2_raw, aligned_seq1, aligned_seq2,
                    score, matches, mismatches, gaps, similarity_percent)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (self._get_user_id(), "Sequence 1", data["seq1"], "Sequence 2", data["seq2"],
                 data["aligned1"], data["aligned2"], data["score"], data["matches"],
                 data["mismatches"], data["gaps"], data["similarity"]),
            )
            conn.commit()
            self._saved_alignment = data
            self.db.log_activity(self._get_user_id(), "Save Alignment", f"Similarity: {data['similarity']:.2f}%")
            return True
        except Exception as e:
            messagebox.showerror("Database Error", f"Could not save alignment:\n{e}")
            return False
        finally:
            if conn:
                conn.close()

    def _export_data(self, fmt, data):
        extensions = {"PDF":".pdf", "TXT":".txt", "CSV":".csv", "FASTA":".fasta"}
        ext = extensions[fmt]
        path = filedialog.asksaveasfilename(defaultextension=ext, filetypes=[(fmt, "*" + ext)])
        if not path:
            return
        report = {"title":data["name"],"seq_type":data["seq_type"],"raw_sequence":data["sequence"],
                  "length":data["length"],"gc_content":data["gc"],"at_content":data["at"],
                  "transcribed_rna":data["transcript"],"protein_seq":data["protein"],
                  "reverse_complement":data["rev_comp"]}
        orfs = [dict(zip(("frame","start","end","length","sequence"),row)) for row in data["orfs"]]
        try:
            if fmt == "FASTA":
                export_analysis_fasta(path, report["title"], report["raw_sequence"])
            else:
                {"PDF":export_analysis_pdf,"TXT":export_analysis_txt,"CSV":export_analysis_csv}[fmt](path,report,orfs)
            messagebox.showinfo("Export Successful", f"Saved as {fmt}:\n{path}")
        except Exception as error:
            messagebox.showerror("Export Error",str(error))

    # -------------------- COACHWYSE DASHBOARD VIEW --------------------
    def show_dashboard(self):
        self.clear_content()
        stats = self._fetch_dashboard_stats()

        top_row = ctk.CTkFrame(self.content, fg_color="transparent")
        top_row.pack(fill="x", pady=(0, 18))
        top_row.grid_columnconfigure(0, weight=1, uniform="top")
        top_row.grid_columnconfigure(1, weight=1, uniform="top")

        # Card 1: Last Analysis
        c_last = self.make_card(top_row)
        c_last.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        lh = ctk.CTkFrame(c_last, fg_color="transparent")
        lh.pack(fill="x", padx=24, pady=(18, 6))
        ctk.CTkLabel(lh, text="Last Analysis", font=(FONT_MAIN, 16, "bold"), text_color=TEXT_DARK).pack(side="left")
        ctk.CTkButton(
            lh, text="View History", width=90, height=24, fg_color="transparent",
            hover_color="#f1f5f9", text_color=BLUE_PRIMARY, font=(FONT_MAIN, 12, "bold"),
            command=lambda: self._switch_tab("history", self.show_history)
        ).pack(side="right")

        last = stats["last_item"]
        sub_txt = f"{last['seq_type']} Analysis   •   {str(last['created_at'])[:16]}" if last else "No recent sequence analyzed yet"
        ctk.CTkLabel(c_last, text=sub_txt, font=(FONT_MAIN, 12), text_color=TEXT_MUTED).pack(pady=(4, 14))

        vs_row = ctk.CTkFrame(c_last, fg_color="transparent")
        vs_row.pack(pady=(0, 22))
        gc_val = f"GC  {last['gc_content']:.1f}%" if last else "GC  0.0%"
        at_val = f"AT  {last['at_content']:.1f}%" if last else "AT  0.0%"
        ctk.CTkLabel(vs_row, text=gc_val, font=(FONT_MAIN, 19, "bold"), text_color=BLUE_PRIMARY).pack(side="left", padx=16)
        vs_badge = ctk.CTkFrame(vs_row, width=36, height=36, corner_radius=18, fg_color="#e6eff9")
        vs_badge.pack(side="left", padx=10)
        vs_badge.pack_propagate(False)
        ctk.CTkLabel(vs_badge, text="vs", font=(FONT_MAIN, 12, "bold"), text_color=TEXT_DARK).place(relx=0.5, rely=0.5, anchor="center")
        ctk.CTkLabel(vs_row, text=at_val, font=(FONT_MAIN, 19, "bold"), text_color="#ec4899").pack(side="left", padx=16)

        # Card 2: Sequence Statistic
        c_stat = self.make_card(top_row)
        c_stat.grid(row=0, column=1, sticky="nsew", padx=(10, 0))
        sh = ctk.CTkFrame(c_stat, fg_color="transparent")
        sh.pack(fill="x", padx=24, pady=(18, 12))
        ctk.CTkLabel(sh, text="Sequence Statistic", font=(FONT_MAIN, 16, "bold"), text_color=TEXT_DARK).pack(side="left")
        ctk.CTkButton(
            sh, text="View All Statistic", width=115, height=24, fg_color="transparent",
            hover_color="#f1f5f9", text_color=BLUE_PRIMARY, font=(FONT_MAIN, 12, "bold"),
            command=lambda: self._switch_tab("history", self.show_history)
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
            ("TOTAL", stats["total"] + stats["align"]),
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

        # ---- Premium Full-Width Grid Table: Recent Analyses ----
        tbl_card = self.make_card(bot_row)
        tbl_card.grid(row=0, column=0, sticky="nsew", padx=(0, 10))

        th = ctk.CTkFrame(tbl_card, fg_color="transparent")
        th.pack(fill="x", padx=24, pady=(18, 12))
        ctk.CTkLabel(th, text="Recent Analyses", font=(FONT_MAIN, 16, "bold"), text_color=TEXT_DARK).pack(side="left")
        ctk.CTkButton(
            th, text="View All", width=72, height=26, corner_radius=8,
            fg_color="#f1f5f9", hover_color="#e2e8f0", text_color=BLUE_PRIMARY,
            font=(FONT_MAIN, 11, "bold"),
            command=lambda: self._switch_tab("history", self.show_history)
        ).pack(side="right")

        hdr_bg = ctk.CTkFrame(tbl_card, fg_color="#f4f8fd", corner_radius=8)
        hdr_bg.pack(fill="x", padx=20, pady=(0, 6))
        col_weights = [1, 4, 2, 1, 2, 3]
        for i, w_val in enumerate(col_weights):
            hdr_bg.grid_columnconfigure(i, weight=w_val, uniform="tbl")

        headers = ["#", "SEQUENCE", "TYPE", "LEN", "GC%", "DATE"]
        for i, h_txt in enumerate(headers):
            ctk.CTkLabel(
                hdr_bg, text=h_txt, anchor="w" if i != 2 else "center",
                font=(FONT_MAIN, 10, "bold"), text_color=TEXT_MUTED
            ).grid(row=0, column=i, sticky="ew", padx=(12 if i == 0 else 6, 6), pady=8)

        if not stats["recent"]:
            ctk.CTkLabel(
                tbl_card, text="No analyses yet. Click 'Analyze Now' to start!",
                font=(FONT_MAIN, 13), text_color=TEXT_MUTED
            ).pack(pady=44)
        else:
            for idx, r in enumerate(stats["recent"], start=1):
                row_f = ctk.CTkFrame(tbl_card, fg_color="transparent")
                row_f.pack(fill="x", padx=20)
                for i, w_val in enumerate(col_weights):
                    row_f.grid_columnconfigure(i, weight=w_val, uniform="tbl")

                ctk.CTkLabel(
                    row_f, text=f"{idx}.", anchor="w",
                    font=(FONT_MAIN, 12, "bold"), text_color=TEXT_MUTED
                ).grid(row=0, column=0, sticky="ew", padx=(12, 6), pady=10)

                ctk.CTkLabel(
                    row_f, text=str(r["title"])[:22], anchor="w",
                    font=(FONT_MAIN, 12, "bold"), text_color=TEXT_DARK
                ).grid(row=0, column=1, sticky="ew", padx=6, pady=10)

                is_dna = r["seq_type"] == "DNA"
                badge_wrap = ctk.CTkFrame(row_f, fg_color="transparent")
                badge_wrap.grid(row=0, column=2, pady=8)
                pill = ctk.CTkLabel(
                    badge_wrap,
                    text=f"  {r['seq_type']}  ",
                    fg_color="#e0f2fe" if is_dna else "#d1fae5",
                    text_color=BLUE_PRIMARY if is_dna else "#059669",
                    corner_radius=6,
                    font=(FONT_MAIN, 10, "bold"),
                    height=22,
                )
                pill.pack()

                ctk.CTkLabel(
                    row_f, text=str(r["length"]), anchor="w",
                    font=(FONT_MAIN, 12), text_color=TEXT_DARK
                ).grid(row=0, column=3, sticky="ew", padx=6, pady=10)

                ctk.CTkLabel(
                    row_f, text=f"{r['gc_content']:.1f}%", anchor="w",
                    font=(FONT_MAIN, 12, "bold"), text_color="#334155"
                ).grid(row=0, column=4, sticky="ew", padx=6, pady=10)

                ctk.CTkLabel(
                    row_f, text=str(r["created_at"])[:10], anchor="w",
                    font=(FONT_MAIN, 11), text_color=TEXT_MUTED
                ).grid(row=0, column=5, sticky="ew", padx=6, pady=10)

                if idx < len(stats["recent"]):
                    ctk.CTkFrame(tbl_card, height=1, fg_color="#edf2f7").pack(fill="x", padx=24)

        # Right Column: 2x2 KPIs + Banner
        right_col = ctk.CTkFrame(bot_row, fg_color="transparent")
        right_col.grid(row=0, column=1, sticky="nsew", padx=(10, 0))
        right_col.grid_columnconfigure(0, weight=1, uniform="m2")
        right_col.grid_columnconfigure(1, weight=1, uniform="m2")

        mini_defs = [
            (0, 0, "%", "AVG GC CONTENT", f"{stats['avg_gc']}%", "#6366f1", "#e0e7ff"),
            (0, 1, "S", "TOTAL ANALYSES", f"{stats['total']}", "#ec4899", "#fce7f3"),
            (1, 0, "A", "ALIGNMENTS", f"{stats['align']}", "#0ea5e9", "#e0f2fe"),
            (1, 1, "bp", "TOTAL BASE PAIRS", f"{stats['total_bp']}", "#10b981", "#d1fae5"),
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
        ctk.CTkLabel(left_b, text="QUICK ACTION", font=(FONT_MAIN, 10, "bold"), text_color="#bfdbfe").pack(anchor="w")
        ctk.CTkLabel(
            left_b, text="Analyze New\nDNA / RNA Sequence", font=(FONT_MAIN, 18, "bold"),
            text_color="#ffffff", justify="left"
        ).pack(anchor="w", pady=(6, 0))

        ctk.CTkButton(
            b_inner, text="Analyze Now", width=124, height=38, corner_radius=10,
            fg_color="#ffffff", hover_color="#e2e8f0", text_color=BLUE_PRIMARY,
            font=(FONT_MAIN, 12, "bold"),
            command=lambda: self._switch_tab("analysis", self.show_sequence_analysis)
        ).pack(side="right", pady=12)

    # -------------------- SINGLE SEQUENCE ANALYSIS --------------------
    def show_sequence_analysis(self):
        self.clear_content()
        outer_scroll = ctk.CTkScrollableFrame(self.content, fg_color="transparent")
        outer_scroll.pack(fill="both", expand=True)

        in_panel = self.make_card(outer_scroll)
        in_panel.pack(fill="x", pady=(0, 14))

        name_row = ctk.CTkFrame(in_panel, fg_color="transparent")
        name_row.pack(fill="x", padx=20, pady=(16, 8))
        ctk.CTkLabel(name_row, text="Sequence Name:", font=(FONT_MAIN, 13, "bold"), text_color=TEXT_DARK).pack(side="left", padx=(0, 10))
        seq_name_entry = ctk.CTkEntry(
            name_row, height=38, corner_radius=10, fg_color="#f8fbff",
            border_width=1, border_color=BORDER_SOFT, text_color=TEXT_DARK,
            font=(FONT_MAIN, 12), placeholder_text="e.g. Sample_Gene_01"
        )
        seq_name_entry.pack(side="left", fill="x", expand=True)

        input_tabs = ctk.CTkTabview(
            in_panel, height=155, corner_radius=12, fg_color="#f8fbff",
            segmented_button_fg_color="#e2e8f0", segmented_button_selected_color=BLUE_PRIMARY,
            segmented_button_selected_hover_color=BLUE_HOVER, segmented_button_unselected_color="#e2e8f0",
            text_color=TEXT_DARK,
        )
        input_tabs.pack(fill="x", padx=20, pady=(4, 10))
        tab_paste = input_tabs.add("Paste Text")
        tab_upload = input_tabs.add("Upload File")

        seq_textbox = ctk.CTkTextbox(
            tab_paste, height=90, corner_radius=10, fg_color="#ffffff",
            border_width=1, border_color=BORDER_SOFT, text_color=TEXT_DARK, font=("Consolas", 12)
        )
        seq_textbox.pack(fill="both", expand=True, padx=6, pady=6)

        upload_status = ctk.CTkLabel(tab_upload, text="Supported: .fasta, .fa, .txt, .csv", font=(FONT_MAIN, 12), text_color=TEXT_MUTED)
        upload_status.pack(pady=(16, 8))

        def upload_seq_file():
            path = filedialog.askopenfilename(filetypes=[("Sequence Files", "*.fasta *.fa *.txt *.csv")])
            if path:
                try:
                    loaded = self._clean_sequence_from_file(path)
                except ValueError as error:
                    messagebox.showerror("Import error", str(error))
                    return
                seq_textbox.delete("1.0", "end")
                seq_textbox.insert("1.0", loaded)
                upload_status.configure(text=f"Loaded ({len(loaded)} bp)", text_color="#059669")
                input_tabs.set("Paste Text")

        ctk.CTkButton(
            tab_upload, text="Choose File", width=180, height=36, corner_radius=10,
            fg_color=BLUE_PRIMARY, hover_color=BLUE_HOVER, text_color="#ffffff", font=(FONT_MAIN, 12, "bold"),
            command=upload_seq_file
        ).pack()

        action_bar = ctk.CTkFrame(in_panel, fg_color="transparent")
        action_bar.pack(fill="x", padx=20, pady=(0, 8))
        export_bar = ctk.CTkFrame(in_panel, fg_color="transparent")
        export_bar.pack(fill="x", padx=20, pady=(0, 16))
        res_container = ctk.CTkFrame(outer_scroll, fg_color="transparent")
        res_container.pack(fill="both", expand=True)

        def render_results(data):
            for w in res_container.winfo_children():
                w.destroy()
            m_row = ctk.CTkFrame(res_container, fg_color="transparent")
            m_row.pack(fill="x", pady=(0, 12))
            for i in range(4):
                m_row.grid_columnconfigure(i, weight=1, uniform="m")
            for idx, (lbl, val, col) in enumerate([
                ("Type / Length", f"{data['seq_type']} ({data['length']} bp)", TEXT_DARK),
                ("GC Content", f"{data['gc']:.2f}%", BLUE_PRIMARY),
                ("AT/AU Content", f"{data['at']:.2f}%", "#059669"),
                ("6-Frame ORFs", f"{len(data['orfs'])}", "#7c3aed"),
            ]):
                c = self.make_card(m_row)
                c.grid(row=0, column=idx, sticky="ew", padx=(0, 10) if idx < 3 else (0, 0))
                ctk.CTkLabel(c, text=lbl, font=(FONT_MAIN, 11, "bold"), text_color=TEXT_MUTED).pack(pady=(14, 2))
                ctk.CTkLabel(c, text=val, font=(FONT_MAIN, 20, "bold"), text_color=col).pack(pady=(0, 14))

            mid_row = ctk.CTkFrame(res_container, fg_color="transparent")
            mid_row.pack(fill="x", pady=(0, 12))
            mid_row.grid_columnconfigure(0, weight=5, uniform="mid")
            mid_row.grid_columnconfigure(1, weight=6, uniform="mid")

            # ---- Left Card: Large Donut Chart + Clean Progress Legend ----
            chart_panel = self.make_card(mid_row)
            chart_panel.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
            ctk.CTkLabel(
                chart_panel, text="Nucleotide Distribution",
                font=(FONT_MAIN, 16, "bold"), text_color=TEXT_DARK
            ).pack(anchor="w", padx=22, pady=(16, 8))

            chart_body = ctk.CTkFrame(chart_panel, fg_color="transparent")
            chart_body.pack(fill="both", expand=True, padx=18, pady=(0, 18))
            chart_body.grid_columnconfigure(0, weight=1)
            chart_body.grid_columnconfigure(1, weight=1)

            canvas = tk.Canvas(chart_body, width=210, height=210, bg="#ffffff", highlightthickness=0)
            canvas.grid(row=0, column=0, padx=(4, 8), pady=6)
            counts = data["counts"]
            total = max(1, sum(counts.values()))
            start = 90
            for base, val in counts.items():
                if val > 0:
                    ext = (val / total) * 360
                    if ext >= 359.9:
                        ext = 359.9
                    canvas.create_arc(
                        12, 12, 198, 198, start=start, extent=ext,
                        fill=BASE_COLORS[base], outline="#ffffff", width=3
                    )
                    start += ext

            canvas.create_oval(58, 58, 152, 152, fill="#ffffff", outline="#f1f5f9", width=2)
            canvas.create_text(105, 96, text=f"{data['length']}", font=(FONT_MAIN, 22, "bold"), fill=TEXT_DARK)
            canvas.create_text(105, 118, text="TOTAL BP", font=(FONT_MAIN, 9, "bold"), fill=TEXT_MUTED)

            legend_frame = ctk.CTkFrame(chart_body, fg_color="transparent")
            legend_frame.grid(row=0, column=1, sticky="ew", padx=(8, 10))
            for base, val in counts.items():
                pct = (val / total) * 100
                item = ctk.CTkFrame(legend_frame, fg_color="transparent")
                item.pack(fill="x", pady=6)

                top_l = ctk.CTkFrame(item, fg_color="transparent")
                top_l.pack(fill="x")
                dot = ctk.CTkFrame(top_l, width=10, height=10, corner_radius=5, fg_color=BASE_COLORS[base])
                dot.pack(side="left", padx=(0, 8), pady=2)
                ctk.CTkLabel(top_l, text=f"Base {base}", font=(FONT_MAIN, 12, "bold"), text_color=TEXT_DARK).pack(side="left")
                ctk.CTkLabel(top_l, text=f"{val}  ({pct:.1f}%)", font=(FONT_MAIN, 12, "bold"), text_color=TEXT_MUTED).pack(side="right")

                bar = ctk.CTkProgressBar(item, height=7, corner_radius=4, fg_color="#e2e8f0", progress_color=BASE_COLORS[base])
                bar.pack(fill="x", pady=(4, 0))
                bar.set(val / total)

            # ---- Right Card: Premium Transcription & Translation ----
            tt_panel = self.make_card(mid_row)
            tt_panel.grid(row=0, column=1, sticky="nsew")
            ctk.CTkLabel(
                tt_panel, text="Transcription & Translation",
                font=(FONT_MAIN, 16, "bold"), text_color=TEXT_DARK
            ).pack(anchor="w", padx=22, pady=(16, 12))

            AA_FULL = {
                "M": "Methionine (Start)", "*": "Stop Codon", "F": "Phenylalanine",
                "L": "Leucine", "I": "Isoleucine", "V": "Valine", "S": "Serine",
                "P": "Proline", "T": "Threonine", "A": "Alanine", "Y": "Tyrosine",
                "H": "Histidine", "Q": "Glutamine", "N": "Asparagine", "K": "Lysine",
                "D": "Aspartic Acid", "E": "Glutamic Acid", "C": "Cysteine",
                "W": "Tryptophan", "R": "Arginine", "G": "Glycine",
            }
            raw_prot = data["protein"] or ""
            if not raw_prot:
                prot_display = "—  (Too short for a codon)"
            elif len(raw_prot) == 1 and raw_prot in AA_FULL:
                prot_display = f"{raw_prot}   •   {AA_FULL[raw_prot]}"
            else:
                prot_display = raw_prot

            def add_seq_block(title, value, badge_color, badge_bg, box_fg="#0f172a"):
                hdr = ctk.CTkFrame(tt_panel, fg_color="transparent")
                hdr.pack(fill="x", padx=22, pady=(4, 4))
                ctk.CTkLabel(
                    hdr, text=f"  {title}  ", fg_color=badge_bg, text_color=badge_color,
                    corner_radius=6, font=(FONT_MAIN, 11, "bold"), height=24
                ).pack(side="left")

                def copy_val(v=value):
                    self.clipboard_clear()
                    self.clipboard_append(v)

                ctk.CTkButton(
                    hdr, text="Copy", width=52, height=22, corner_radius=6,
                    fg_color="#f1f5f9", hover_color="#e2e8f0", text_color=TEXT_MUTED,
                    font=(FONT_MAIN, 10, "bold"), command=copy_val
                ).pack(side="right")

                tb = ctk.CTkTextbox(
                    tt_panel, height=48, corner_radius=10,
                    fg_color="#f4f8fd", border_width=1, border_color=BORDER_SOFT,
                    text_color=box_fg, font=("Consolas", 15, "bold")
                )
                tb.pack(fill="x", padx=22, pady=(0, 10))
                tb.insert("1.0", value)
                tb.configure(state="disabled")

            add_seq_block("RNA Transcript", data["transcript"], BLUE_PRIMARY, "#e0f2fe", box_fg="#0369a1")
            add_seq_block("Reverse Complement", data["rev_comp"], "#059669", "#d1fae5", box_fg="#047857")
            add_seq_block(
                "Protein (+1 Frame)", prot_display, "#7c3aed", "#ede9fe",
                box_fg="#dc2626" if raw_prot == "*" else "#6d28d9"
            )

        def run_analysis():
            seq = "".join(seq_textbox.get("1.0", "end").upper().split())
            if not seq:
                messagebox.showwarning("Empty Input", "Please paste or upload a DNA/RNA sequence.")
                return
            if len(seq) > 100_000:
                messagebox.showerror("Input too long", "Analyze up to 100,000 bases at a time.")
                return
            sequence_type = detect_sequence_type(seq)
            if sequence_type == "AMBIGUOUS":
                choice = messagebox.askyesnocancel("Sequence type", "This sequence contains only A, C and G. Is it DNA? Choose No for RNA.")
                if choice is None:
                    return
                sequence_type = "DNA" if choice else "RNA"
            if sequence_type == "DNA":
                seq_type, is_rna, dna_seq, transcript = "DNA", False, seq, seq.replace("T", "U")
                counts = {b: seq.count(b) for b in ["A", "T", "G", "C"]}
                at_sum = counts["A"] + counts["T"]
            elif sequence_type == "RNA":
                seq_type, is_rna, dna_seq, transcript = "RNA", True, seq.replace("U", "T"), seq
                counts = {b: seq.count(b) for b in ["A", "U", "G", "C"]}
                at_sum = counts["A"] + counts["U"]
            else:
                messagebox.showerror("Invalid", "Only A,T,G,C or A,U,G,C allowed.")
                return
            gc_sum = counts["G"] + counts["C"]
            length = len(seq)
            data = {
                "name": seq_name_entry.get().strip() or "Untitled_Sequence",
                "sequence": seq, "seq_type": seq_type, "length": length, "counts": counts,
                "gc": (gc_sum / length) * 100, "at": (at_sum / length) * 100,
                "rev_comp": self._rev_comp(seq, is_rna=is_rna), "transcript": transcript,
                "protein": self._translate(dna_seq), "orfs": self._find_6frame_orfs(dna_seq),
            }
            self.last_analysis = data
            render_results(data)
            self._safe_save_analysis(data)

        def save_analysis():
            if self.last_analysis and self._safe_save_analysis(self.last_analysis):
                messagebox.showinfo("Saved", "Saved to History!")

        def export_analysis(fmt):
            if not self.last_analysis:
                return
            d = self.last_analysis
            self._export_data(fmt, d)

        ctk.CTkButton(action_bar, text="Analyze Sequence", width=160, height=38, corner_radius=10,
                      fg_color=BLUE_PRIMARY, hover_color=BLUE_HOVER, text_color="#ffffff", font=(FONT_MAIN, 13, "bold"), command=run_analysis).pack(side="left", padx=(0, 10))
        ctk.CTkButton(action_bar, text="Save to History", width=150, height=38, corner_radius=10,
                      fg_color="#059669", hover_color="#047857", text_color="#ffffff", font=(FONT_MAIN, 13, "bold"), command=save_analysis).pack(side="left")
        ctk.CTkLabel(export_bar, text="Export:", font=(FONT_MAIN, 11, "bold"), text_color=TEXT_MUTED).pack(side="left", padx=(0, 6))
        for fmt in ["PDF", "TXT", "CSV", "FASTA"]:
            ctk.CTkButton(export_bar, text=fmt, width=62, height=30, corner_radius=8,
                          fg_color="#f8fbff", hover_color="#e2e8f0", border_width=1, border_color=BORDER_SOFT,
                          text_color=TEXT_DARK, font=(FONT_MAIN, 11, "bold"), command=lambda f=fmt: export_analysis(f)).pack(side="left", padx=4)

    # -------------------- SEQUENCE MATCHING --------------------
    def show_sequence_matching(self):
        self.clear_content()
        outer_scroll = ctk.CTkScrollableFrame(self.content, fg_color="transparent")
        outer_scroll.pack(fill="both", expand=True)

        inputs_row = ctk.CTkFrame(outer_scroll, fg_color="transparent")
        inputs_row.pack(fill="x", pady=(0, 12))
        inputs_row.grid_columnconfigure(0, weight=1, uniform="si")
        inputs_row.grid_columnconfigure(1, weight=1, uniform="si")

        def build_box(col, title, pad):
            card = self.make_card(inputs_row)
            card.grid(row=0, column=col, sticky="nsew", padx=pad)
            ctk.CTkLabel(card, text=title, font=(FONT_MAIN, 14, "bold"), text_color=TEXT_DARK).pack(anchor="w", padx=16, pady=(12, 4))
            tb = ctk.CTkTextbox(card, height=95, corner_radius=10, fg_color="#f8fbff", border_width=1, border_color=BORDER_SOFT, text_color=TEXT_DARK, font=("Consolas", 12))
            tb.pack(fill="both", expand=True, padx=16, pady=(0, 14))
            return tb

        s1_box = build_box(0, "Sequence 1", (0, 8))
        s2_box = build_box(1, "Sequence 2", (8, 0))

        act_panel = self.make_card(outer_scroll)
        act_panel.pack(fill="x", pady=(0, 12))
        act_bar = ctk.CTkFrame(act_panel, fg_color="transparent")
        act_bar.pack(fill="x", padx=18, pady=12)
        res_container = ctk.CTkFrame(outer_scroll, fg_color="transparent")
        res_container.pack(fill="both", expand=True)

        def run_align():
            s1 = "".join(s1_box.get("1.0", "end").upper().split())
            s2 = "".join(s2_box.get("1.0", "end").upper().split())
            if not s1 or not s2:
                return
            try:
                a1, a2, score = self._needleman_wunsch(s1, s2)
            except ValueError as error:
                messagebox.showerror("Alignment", str(error))
                return
            matches = sum(1 for x, y in zip(a1, a2) if x == y and x != "-")
            gaps = sum(1 for x, y in zip(a1, a2) if x == "-" or y == "-")
            mismatches = len(a1) - matches - gaps
            similarity = (matches / len(a1)) * 100 if a1 else 0.0
            data = {
                "seq1": s1, "seq2": s2, "aligned1": a1, "aligned2": a2,
                "score": score, "matches": matches, "mismatches": mismatches, "gaps": gaps, "similarity": similarity,
            }
            self.last_alignment = data
            self._safe_save_alignment(data)

            for w in res_container.winfo_children():
                w.destroy()
            vp = self.make_card(res_container)
            vp.pack(fill="both", expand=True)
            ctk.CTkLabel(vp, text=f"Score: {score}  |  Matches: {matches}  |  Gaps: {gaps}  |  Similarity: {similarity:.2f}%",
                         font=(FONT_MAIN, 14, "bold"), text_color=TEXT_DARK).pack(anchor="w", padx=16, pady=(14, 6))
            txt = tk.Text(vp, height=10, wrap="none", font=("Consolas", 12, "bold"), bg="#f8fbff", relief="flat", padx=12, pady=10)
            txt.pack(fill="both", expand=True, padx=16, pady=(0, 14))
            txt.insert("end", f"Seq1: {a1}\nSeq2: {a2}\n")
            txt.configure(state="disabled")

        ctk.CTkButton(act_bar, text="Run Alignment", width=160, height=38, corner_radius=10,
                      fg_color=BLUE_PRIMARY, hover_color=BLUE_HOVER, text_color="#ffffff", font=(FONT_MAIN, 13, "bold"), command=run_align).pack(side="left", padx=(0, 10))
        ctk.CTkButton(act_bar, text="Save Match Result", width=160, height=38, corner_radius=10,
                      fg_color="#059669", hover_color="#047857", text_color="#ffffff", font=(FONT_MAIN, 13, "bold"),
                      command=lambda: self.last_alignment and self._safe_save_alignment(self.last_alignment) and messagebox.showinfo("Saved", "Saved!")).pack(side="left")

    # -------------------- HISTORY --------------------
    def show_history(self):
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
        scroll_a = ctk.CTkScrollableFrame(tabs.add("Sequence Analyses"), fg_color="transparent")
        scroll_a.pack(fill="both", expand=True)
        scroll_m = ctk.CTkScrollableFrame(tabs.add("Sequence Alignments"), fg_color="transparent")
        scroll_m.pack(fill="both", expand=True)

        conn = None
        rows_a, rows_m = [], []
        try:
            conn = self.db.get_connection()
            cur = conn.cursor()
            cur.execute("SELECT title, seq_type, raw_sequence, gc_content, at_content, created_at FROM sequence_analyses WHERE user_id=? ORDER BY analysis_id DESC", (self._get_user_id(),))
            rows_a = cur.fetchall()
            cur.execute("SELECT seq1_raw, seq2_raw, score, matches, gaps, similarity_percent, created_at FROM alignment_history WHERE user_id=? ORDER BY align_id DESC", (self._get_user_id(),))
            rows_m = cur.fetchall()
        finally:
            if conn:
                conn.close()

        for r in rows_a:
            c = ctk.CTkFrame(scroll_a, fg_color="#ffffff", corner_radius=10, border_width=1, border_color=BORDER_SOFT)
            c.pack(fill="x", pady=4, padx=4)
            ctk.CTkLabel(c, text=f"{r['title']}  •  {r['seq_type']}  |  GC: {r['gc_content']:.2f}%  |  {r['created_at']}",
                         font=(FONT_MAIN, 12, "bold"), text_color=TEXT_DARK).pack(anchor="w", padx=14, pady=10)

        for r in rows_m:
            c = ctk.CTkFrame(scroll_m, fg_color="#ffffff", corner_radius=10, border_width=1, border_color=BORDER_SOFT)
            c.pack(fill="x", pady=4, padx=4)
            ctk.CTkLabel(c, text=f"Similarity: {r['similarity_percent']:.2f}%  |  Score: {r['score']}  |  Matches: {r['matches']}  |  {r['created_at']}",
                         font=(FONT_MAIN, 12, "bold"), text_color=TEXT_DARK).pack(anchor="w", padx=14, pady=10)

    # -------------------- PROFILE --------------------
    def show_profile(self):
        self.clear_content()
        panel = self.make_card()
        panel.pack(fill="both", expand=True)
        for label, val in [
            ("Full Name", self._get_user_field("full_name")),
            ("Username", self._get_user_field("username")),
            ("Email", self._get_user_field("email")),
            ("Phone", self._get_user_field("phone")),
            ("Role", str(self._get_user_field("role", "user")).capitalize()),
        ]:
            row = ctk.CTkFrame(panel, fg_color="#f8fbff", corner_radius=10, border_width=1, border_color=BORDER_SOFT)
            row.pack(fill="x", padx=24, pady=6)
            ctk.CTkLabel(row, text=label, width=120, anchor="w", font=(FONT_MAIN, 13, "bold"), text_color=TEXT_MUTED).pack(side="left", padx=16, pady=14)
            ctk.CTkLabel(row, text=str(val), anchor="w", font=(FONT_MAIN, 14, "bold"), text_color=TEXT_DARK).pack(side="left", padx=8, pady=14)
        ctk.CTkButton(panel, text="Change Password", width=180, height=38, fg_color=BLUE_PRIMARY,
                      hover_color=BLUE_HOVER, command=self._change_password).pack(anchor="w", padx=24, pady=16)

    def _change_password(self):
        current = simpledialog.askstring("Change Password", "Current password:", show="*", parent=self)
        if current is None:
            return
        new = simpledialog.askstring("Change Password", "New password:", show="*", parent=self)
        if new is None:
            return
        confirm = simpledialog.askstring("Change Password", "Confirm new password:", show="*", parent=self)
        if confirm != new:
            messagebox.showerror("Password mismatch", "Passwords do not match.", parent=self)
            return
        ok, message = AuthManager(self.db).change_password(self._get_user_id(), current, new)
        if ok:
            messagebox.showinfo("Password", message, parent=self)
        else:
            messagebox.showerror("Password", message, parent=self)
