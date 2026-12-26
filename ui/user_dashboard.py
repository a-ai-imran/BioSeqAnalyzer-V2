from ui.theme_mode import color as theme_color, label as theme_label, get_mode as theme_get_mode, toggle as theme_toggle, register as theme_register
import csv
import queue
import threading
import os
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog
import webbrowser

import customtkinter as ctk
from core.sequence import DNASequence, RNASequence
from core.auth import AuthManager
from ui.admin_dashboard import AdminDashboard,GlowMetric,glass_palette,glass_surface,glass_border,staged_page
from ui.theme_mode import refresh_dashboard_if_visible
from ui.orf_table import render_orf_table, show_sequence_dialog
from core.aligner import SequenceAligner, align_off_ui
from core.orf_finder import ORFFinder
from utils.file_handler import read_sequence_file, detect_sequence_type, resolve_analysis_sequence
from utils.exporter import export_analysis_txt, export_analysis_csv, export_analysis_fasta, export_analysis_pdf


CODON_TABLE = {
    "ATA": "I", "ATC": "I", "ATT": "I", "ATG": "M",
    "ACA": "T", "ACC": "T", "ACG": "T", "ACT": "T",
    "AAC": "N", "AAT": "N", "AAA": "K", "AAG": "K",
    "AGC": "S", "AGT": "S", "AGA": "R", "AGG": "R",
    "CTA": "L", "CTC": "L", "CTG": "L", "CTT": "L",
    "CCA": "P", "CCC": "P", "CCG": "P", "CCT": "P",
    "CAC": "H", "CAT": "H", "CAA": "Q", "CAG": "Q",
    "CGA": "R", "CGC": "R", "CGG": "R", "CGT": "R",
    "GTA": "V", "GTC": "V", "GTG": "V", "GTT": "V",
    "GCA": "A", "GCC": "A", "GCG": "A", "GCT": "A",
    "GAC": "D", "GAT": "D", "GAA": "E", "GAG": "E",
    "GGA": "G", "GGC": "G", "GGG": "G", "GGT": "G",
    "TCA": "S", "TCC": "S", "TCG": "S", "TCT": "S",
    "TTC": "F", "TTT": "F", "TTA": "L", "TTG": "L",
    "TAC": "Y", "TAT": "Y", "TAA": "*", "TAG": "*",
    "TGC": "C", "TGT": "C", "TGA": "*", "TGG": "W",
}

BASE_COLORS = {
    "A": theme_color('#16a34a', 'surface'),
    "T": theme_color('#dc2626', 'surface'),
    "U": theme_color('#ea580c', 'surface'),
    "G": theme_color('#d97706', 'surface'),
    "C": theme_color('#2563eb', 'surface'),
}

# Coachwyse Cool Ice-Blue Theme Tokens & Typography
BG_MAIN = theme_color('#f5f6fa', 'surface')
BG_SIDEBAR = theme_color('#ffffff', 'surface')
BG_CARD = theme_color('#ffffff', 'surface')
BLUE_PRIMARY = theme_color('#485be3', 'surface')
BLUE_HOVER = theme_color('#3b4bc6', 'surface')
TEXT_DARK = theme_color('#1e293b', 'text')
TEXT_MUTED = theme_color('#64748b', 'text')
BORDER_SOFT = theme_color('#e4e9f2', 'surface')
FONT_MAIN = "Segoe UI"


class UserDashboard(ctk.CTkFrame):
    # Shared rendering helpers never access authentication or admin-only data.
    _metric_columns=staticmethod(AdminDashboard._metric_columns)
    _responsive_cards=AdminDashboard._responsive_cards
    _responsive_pair=AdminDashboard._responsive_pair
    _workspace_metrics=AdminDashboard._workspace_metrics
    _smooth_donut=AdminDashboard._smooth_donut
    _donut_pixels=staticmethod(AdminDashboard._donut_pixels)
    _render_matching=AdminDashboard._render_matching
    _alignment_overview_bins=staticmethod(AdminDashboard._alignment_overview_bins)
    _matching_export_payload=staticmethod(AdminDashboard._matching_export_payload)
    _export_matching_result=AdminDashboard._export_matching_result
    _copy_sequence=AdminDashboard._copy_sequence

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
        self._saved_analysis_id = None
        self._saved_alignment_id = None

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
            border_width=0,
            border_color=BORDER_SOFT,
        )
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.grid_propagate(False)

        ctk.CTkLabel(
            self.sidebar, text="BioSeq Analyzer", font=(FONT_MAIN, 19, "bold"), text_color=TEXT_DARK
        ).pack(anchor="w", padx=16, pady=(15, 0))
        ctk.CTkLabel(self.sidebar,text="USER WORKSPACE",font=(FONT_MAIN,10),text_color=TEXT_MUTED).pack(anchor="w",padx=16,pady=(0,14))
        ctk.CTkLabel(self.sidebar,text="WORKSPACE",font=(FONT_MAIN,10,"bold"),text_color=TEXT_MUTED).pack(anchor="w",padx=20,pady=(3,4))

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
                height=38,
                corner_radius=10,
                anchor="w",
                font=(FONT_MAIN, 12, "bold"),
                command=lambda k=key, c=cmd: self._switch_tab(k, c),
            )
            btn.pack(fill="x", padx=12, pady=2)
            self.nav_buttons[key] = btn

        ctk.CTkFrame(self.sidebar, height=1, fg_color=BORDER_SOFT).pack(fill="x", padx=18, pady=18)

        ctk.CTkButton(
            self.sidebar,
            text="Logout",
            height=42,
            corner_radius=10,
            anchor="center",
            fg_color=glass_surface(),border_width=1,border_color=glass_border(),
            hover_color=theme_color('#fee2e2', 'surface'),
            text_color=theme_color('#b91c1c', 'text'),
            font=(FONT_MAIN, 13, "bold"),
            command=self.on_logout,
        ).pack(side="bottom", fill="x", padx=14, pady=24)

        self._update_nav_styles()

        # ---- Right Main Area ----
        right_shell = ctk.CTkFrame(self, fg_color=BG_MAIN, corner_radius=0)
        right_shell.grid(row=0, column=1, sticky="nsew")
        right_shell.grid_rowconfigure(1, weight=1)
        right_shell.grid_columnconfigure(0, weight=1)

        topbar = ctk.CTkFrame(right_shell,fg_color=BG_CARD,corner_radius=0,height=62)
        topbar.grid(row=0,column=0,sticky="ew",pady=(0,6))

        user_name = self._get_user_field("full_name", self._get_user_field("username", "User"))
        left_greet = ctk.CTkFrame(topbar, fg_color="transparent")
        left_greet.pack(side="left",padx=(18,0),pady=6)
        ctk.CTkLabel(
            left_greet, text=f"Welcome back, {user_name}!", font=(FONT_MAIN, 12, "bold"), text_color=theme_color('#0073e6', 'text')
        ).pack(anchor="w")
        self.page_title_lbl = ctk.CTkLabel(
            left_greet, text="Dashboard", font=(FONT_MAIN, 20, "bold"), text_color=TEXT_DARK
        )
        self.page_title_lbl.pack(anchor="w")

        prof_wrap = ctk.CTkFrame(topbar, fg_color="transparent")
        prof_wrap.pack(side="right",padx=14,pady=7)
        ctk.CTkButton(topbar,text=theme_label(),width=92,height=30,corner_radius=8,
                     fg_color=theme_color('#e0f2fe', 'surface'),hover_color=theme_color('#bae6fd', 'surface'),text_color=theme_color('#0073e6', 'text'),
                     font=(FONT_MAIN,11,"bold"),command=lambda:self.winfo_toplevel().toggle_theme()).pack(side="right",padx=10,pady=7)
        av = ctk.CTkFrame(prof_wrap, width=36, height=36, corner_radius=18, fg_color=BLUE_PRIMARY)
        av.pack(side="left", padx=(0, 10))
        av.pack_propagate(False)
        ctk.CTkLabel(
            av,
            text=(str(user_name)[0] if user_name else "U").upper(),
            font=(FONT_MAIN, 14, "bold"),
            text_color=theme_color('#ffffff', 'text'),
        ).place(relx=0.5, rely=0.5, anchor="center")
        ctk.CTkLabel(prof_wrap, text=user_name, font=(FONT_MAIN, 13, "bold"), text_color=TEXT_DARK).pack(side="left")

        self.content = ctk.CTkFrame(right_shell, fg_color=BG_MAIN, corner_radius=0)
        self.content.grid(row=1,column=0,sticky="nsew",padx=18,pady=(8,15))

    def _switch_tab(self, key, callback):
        if getattr(self,"_switching_tab",False):return
        self._switching_tab=True
        try:callback()
        finally:self._switching_tab=False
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

    def _update_nav_styles(self):
        for key, btn in self.nav_buttons.items():
            if key == self.active_tab:
                btn.configure(fg_color=glass_palette(0)[0],hover_color=glass_palette(0)[0],text_color=glass_palette(0)[1])
            else:
                btn.configure(fg_color="transparent",hover_color=glass_surface(),text_color=TEXT_MUTED)

    def clear_content(self):
        self._capture_state=None;self._restore_state=None;self._busy_alignment=False
        for w in self.content.winfo_children():
            w.destroy()

    def capture_view_state(self):
        capture=getattr(self,"_capture_state",None)
        return capture() if capture else None

    def restore_view_state(self,state):
        restore=getattr(self,"_restore_state",None)
        if restore and state is not None:restore(state)

    def make_card(self, parent=None):
        p = parent or self.content
        return ctk.CTkFrame(
            p, corner_radius=16, fg_color=BG_CARD, border_width=1, border_color=BORDER_SOFT
        )

    # -------------------- BIOINFORMATICS HELPERS --------------------
    def _clean_sequence_from_file(self, path):
        ok, message, sequence = read_sequence_file(path, allow_mixed=True)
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
            cur.execute("BEGIN IMMEDIATE")
            active=cur.execute("SELECT 1 FROM users WHERE user_id=? AND role='user' AND status='active' AND must_change_password=0",(self._get_user_id(),)).fetchone()
            if not active:raise PermissionError("Your account is no longer active. Sign in again.")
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
            cur.execute("INSERT INTO activity_logs (user_id, action, details) VALUES (?, ?, ?)",
                        (self._get_user_id(), "Save Analysis", f"Saved '{data['name']}'"))
            conn.commit()
            self._saved_analysis = data
            self._saved_analysis_id = aid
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
            cur.execute("BEGIN IMMEDIATE")
            active=cur.execute("SELECT 1 FROM users WHERE user_id=? AND role='user' AND status='active' AND must_change_password=0",(self._get_user_id(),)).fetchone()
            if not active:raise PermissionError("Your account is no longer active. Sign in again.")
            cur.execute(
                """INSERT INTO alignment_history
                   (user_id, seq1_name, seq1_raw, seq2_name, seq2_raw, aligned_seq1, aligned_seq2,
                    score, matches, mismatches, gaps, similarity_percent)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (self._get_user_id(), "Sequence 1", data["seq1"], "Sequence 2", data["seq2"],
                 data["aligned1"], data["aligned2"], data["score"], data["matches"],
                 data["mismatches"], data["gaps"], data["similarity"]),
            )
            align_id = cur.lastrowid
            cur.execute("INSERT INTO activity_logs (user_id, action, details) VALUES (?, ?, ?)",
                        (self._get_user_id(), "Save Alignment", f"Similarity: {data['similarity']:.2f}%"))
            conn.commit()
            self._saved_alignment = data
            self._saved_alignment_id = align_id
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

    # -------------------- DASHBOARD VIEW --------------------
    @staged_page
    def show_dashboard(self):
        self.clear_content()
        stats = self._fetch_dashboard_stats()

        outer=ctk.CTkScrollableFrame(self.content,fg_color=BG_MAIN,corner_radius=0, scrollbar_button_color=glass_border(), scrollbar_button_hover_color=theme_color('#cbd5e1','border'))
        outer.pack(fill="both",expand=True)
        ctk.CTkLabel(outer,text="Your analysis workspace",font=(FONT_MAIN,21,"bold"),
                     text_color=TEXT_DARK).pack(anchor="w",pady=(0,2))
        ctk.CTkLabel(outer,text="Review your private sequence records and results.",font=(FONT_MAIN,12),
                     text_color=TEXT_MUTED).pack(anchor="w",pady=(0,12))
        self._workspace_metrics(outer,[("TOTAL ANALYSES",stats["total"],BLUE_PRIMARY),
             ("ALIGNMENTS",stats["align"],BLUE_PRIMARY),("AVERAGE GC",f"{stats['avg_gc']}%",BLUE_PRIMARY),
             ("NUCLEOTIDES",f"{stats['total_bp']:,}",BLUE_PRIMARY)])
        body=ctk.CTkFrame(outer,fg_color="transparent");body.pack(fill="both",expand=True)
        body.grid_columnconfigure(0,weight=5,uniform="body")
        body.grid_columnconfigure(1,weight=3,uniform="body")
        left=ctk.CTkFrame(body,fg_color="transparent");left.grid(row=0,column=0,sticky="new",padx=(0,10))
        recent=self.make_card(left);recent.pack(fill="x")
        h=ctk.CTkFrame(recent,fg_color="transparent");h.pack(fill="x",padx=16,pady=(15,10))
        ctk.CTkLabel(h,text="Recent Analyses",font=(FONT_MAIN,16,"bold"),text_color=TEXT_DARK).pack(side="left")
        ctk.CTkButton(h,text="View History",width=96,height=28,corner_radius=8,
                      fg_color=glass_palette(0)[0],hover_color=glass_surface(),text_color=glass_palette(0)[1],
                      command=lambda:self._switch_tab("history",self.show_history)).pack(side="right")
        for entry in stats["recent"]:
            row=ctk.CTkFrame(recent,fg_color=glass_surface(),corner_radius=8,border_width=1,border_color=glass_border())
            row.pack(fill="x",padx=14,pady=3)
            ctk.CTkLabel(row,text=str(entry["title"] or "Untitled")[:32],font=(FONT_MAIN,13,"bold"),
                         text_color=TEXT_DARK,anchor="w",height=21).pack(anchor="w",padx=12,pady=(6,1))
            ctk.CTkLabel(row,text=f"{entry['seq_type']}  ·  {entry['length']:,} {'nt' if entry['seq_type']=='RNA' else 'bp'}  ·  GC {entry['gc_content']:.1f}%  ·  {str(entry['created_at'])[:10]}",
                         font=(FONT_MAIN,11),text_color=TEXT_MUTED,anchor="w",height=17).pack(anchor="w",padx=12,pady=(0,6))
        if not stats["recent"]:
            ctk.CTkLabel(recent,text="No analyses yet. Start with Analyze Sequence.",font=(FONT_MAIN,12),text_color=TEXT_MUTED).pack(pady=35)
        ctk.CTkFrame(recent,height=7,fg_color=BG_CARD,bg_color=BG_CARD).pack(pady=(0,3))
        quick=self.make_card(left);quick.pack(fill="x",pady=(10,0))
        ctk.CTkLabel(quick,text="Quick actions",font=(FONT_MAIN,15,"bold"),text_color=TEXT_DARK).pack(anchor="w",padx=16,pady=(12,5))
        for title,subtitle,nav,callback in (("Analyze a sequence","Base composition, transcription and ORFs","analysis",self.show_sequence_analysis),
                ("Compare two sequences","DNA/RNA alignment and difference navigation","matching",self.show_sequence_matching)):
            row=ctk.CTkFrame(quick,fg_color="transparent");row.pack(fill="x",padx=14,pady=4)
            ctk.CTkButton(row,text=title,height=33,corner_radius=8,fg_color=glass_palette(0)[0],
                          hover_color=glass_surface(),text_color=glass_palette(0)[1],
                          command=lambda key=nav,cb=callback:self._switch_tab(key,cb)).pack(fill="x")
            ctk.CTkLabel(row,text=subtitle,font=(FONT_MAIN,11),text_color=TEXT_MUTED).pack(anchor="w",padx=3)
        ctk.CTkFrame(quick,height=7,fg_color=BG_CARD,bg_color=BG_CARD).pack(pady=(0,3))
        rail=self.make_card(body);rail.grid(row=0,column=1,sticky="nsew")
        self._responsive_pair(body,left,rail,min_width=680,weights=(5,3))
        ctk.CTkLabel(rail,text="Workspace Composition",font=(FONT_MAIN,16,"bold"),text_color=TEXT_DARK).pack(anchor="w",padx=15,pady=(15,8))
        counts={"DNA":stats["dna"],"RNA":stats["rna"],"Alignments":stats["align"]}
        colors={"DNA":BLUE_PRIMARY,"RNA":"#10a681","Alignments":"#895ccf"}
        total=sum(counts.values())
        self._smooth_donut(rail,counts,colors,total,logical_size=133,center_label="RECORDS")
        for title,num in counts.items():
            line=ctk.CTkFrame(rail,fg_color="transparent");line.pack(fill="x",padx=15,pady=3)
            ctk.CTkLabel(line,text=title,font=(FONT_MAIN,11,"bold"),text_color=TEXT_DARK).pack(side="left")
            ctk.CTkLabel(line,text=str(num),font=(FONT_MAIN,11,"bold"),text_color=TEXT_MUTED).pack(side="right")
            progress=ctk.CTkProgressBar(rail,height=6,fg_color=glass_surface(),progress_color=colors[title] if num else glass_surface())
            progress.pack(fill="x",padx=15,pady=(0,5));progress.set(num/max(1,total))
        ctk.CTkFrame(rail,height=1,fg_color=glass_border()).pack(fill="x",padx=15,pady=12)
        last=stats["last_item"]
        ctk.CTkLabel(rail,text="Last analysis",font=(FONT_MAIN,14,"bold"),text_color=TEXT_DARK).pack(anchor="w",padx=15)
        if last:
            ctk.CTkLabel(rail,text=f"{last['seq_type']}  ·  GC {last['gc_content']:.1f}%  ·  AT/AU {last['at_content']:.1f}%",
                         font=(FONT_MAIN,11),text_color=TEXT_MUTED).pack(anchor="w",padx=15,pady=5)
        else:ctk.CTkLabel(rail,text="No completed analysis",font=(FONT_MAIN,11),text_color=TEXT_MUTED).pack(anchor="w",padx=15,pady=5)
        ctk.CTkButton(rail,text="Analyze Sequence",height=34,corner_radius=8,fg_color=BLUE_PRIMARY,
                      hover_color=BLUE_HOVER,text_color="#ffffff",font=(FONT_MAIN,12,"bold"),
                      command=lambda:self._switch_tab("analysis",self.show_sequence_analysis)).pack(fill="x",padx=15,pady=(8,15))

    # -------------------- SINGLE SEQUENCE ANALYSIS --------------------
    @staged_page
    def show_sequence_analysis(self):
        self.clear_content()
        outer_scroll = ctk.CTkScrollableFrame(self.content, fg_color="transparent", scrollbar_button_color=glass_border(), scrollbar_button_hover_color=theme_color('#cbd5e1','border'))
        outer_scroll.pack(fill="both", expand=True)

        in_panel = self.make_card(outer_scroll)
        in_panel.pack(fill="x", pady=(0, 14))

        name_row = ctk.CTkFrame(in_panel, fg_color="transparent")
        name_row.pack(fill="x", padx=20, pady=(16, 8))
        ctk.CTkLabel(name_row, text="Sequence Name:", font=(FONT_MAIN, 13, "bold"), text_color=TEXT_DARK).pack(side="left", padx=(0, 10))
        seq_name_entry = ctk.CTkEntry(
            name_row, height=38, corner_radius=10, fg_color=theme_color('#f8fbff', 'surface'),
            border_width=1, border_color=BORDER_SOFT, text_color=TEXT_DARK,
            font=(FONT_MAIN, 12), placeholder_text="e.g. Sample_Gene_01"
        )
        seq_name_entry.pack(side="left", fill="x", expand=True)

        input_kind = ctk.StringVar(value="Auto")
        ctk.CTkLabel(name_row, text="Input type", font=(FONT_MAIN, 11, "bold"), text_color=TEXT_MUTED).pack(side="left", padx=(12, 6))
        ctk.CTkOptionMenu(name_row, variable=input_kind, values=["Auto", "DNA", "RNA"],
                          width=102, fg_color=BLUE_PRIMARY, button_color=BLUE_HOVER).pack(side="right")

        # Explicit flat buttons avoid CTkTabview's segmented-button edge
        # at fractional display scaling. Both input panels stay constructed.
        input_panel = ctk.CTkFrame(in_panel, corner_radius=12, border_width=0,
                                   fg_color=theme_color('#f8fbff', 'surface'))
        input_panel.pack(fill="x", padx=20, pady=(4, 10))
        tabs_bar = ctk.CTkFrame(input_panel, fg_color="transparent", border_width=0)
        tabs_bar.pack(pady=(7, 5))
        body = ctk.CTkFrame(input_panel, height=112, fg_color="transparent", border_width=0)
        body.pack(fill="x", padx=6, pady=(0, 6))
        body.pack_propagate(False)
        tab_paste = ctk.CTkFrame(body, fg_color="transparent", border_width=0)
        tab_upload = ctk.CTkFrame(body, fg_color="transparent", border_width=0)
        panels = {"Paste Text": tab_paste, "Upload File": tab_upload}
        tab_buttons = {}
        active_input = ["Paste Text"]
        def select_input_tab(name):
            if name not in panels: name = "Paste Text"
            active_input[0] = name
            for key, panel in panels.items():
                if key != name: panel.pack_forget()
            panels[name].pack(fill="both", expand=True)
            for key, btn in tab_buttons.items():
                selected = key == name
                btn.configure(fg_color=BLUE_PRIMARY if selected else theme_color('#e2e8f0','surface'),
                              hover_color=BLUE_HOVER if selected else glass_surface(),
                              text_color="#ffffff" if selected else TEXT_DARK)
        for name in panels:
            btn = ctk.CTkButton(tabs_bar, text=name, width=106, height=28, corner_radius=8,
                                border_width=0, font=(FONT_MAIN, 12, "bold"),
                                command=lambda key=name: select_input_tab(key))
            btn.pack(side="left", padx=3)
            tab_buttons[name] = btn
        select_input_tab("Paste Text")

        seq_textbox = ctk.CTkTextbox(
            tab_paste, height=90, corner_radius=10, fg_color=theme_color('#ffffff', 'surface'),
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
                upload_status.configure(text=f"Loaded ({len(loaded)} bases)", text_color=theme_color('#059669', 'text'))
                select_input_tab("Paste Text")

        ctk.CTkButton(
            tab_upload, text="Choose File", width=180, height=36, corner_radius=10,
            fg_color=BLUE_PRIMARY, hover_color=BLUE_HOVER, text_color=theme_color('#ffffff', 'text'), font=(FONT_MAIN, 12, "bold"),
            command=upload_seq_file
        ).pack()

        action_bar = ctk.CTkFrame(in_panel, fg_color="transparent")
        action_bar.pack(fill="x", padx=20, pady=(0, 8))
        export_bar = ctk.CTkFrame(in_panel, fg_color="transparent")
        export_bar.pack(fill="x", padx=20, pady=(0, 16))
        res_container = ctk.CTkFrame(outer_scroll, fg_color="transparent")
        res_container.pack(fill="both", expand=True)

        rendered=[None]
        def render_results(data):
            rendered[0]=data
            for w in res_container.winfo_children():
                w.destroy()

            saved=(self._saved_analysis is data)
            ctk.CTkLabel(res_container,text="Saved to My History" if saved else "Not saved — use Save to History to retry",font=(FONT_MAIN,11,"bold"),text_color=theme_color('#059669','text') if saved else theme_color('#b45309','text')).pack(anchor="e",pady=(0,3))
            unit="nt" if data["seq_type"]=="RNA" else "bp"
            self._workspace_metrics(res_container,[
                ("TYPE",data["seq_type"],TEXT_DARK),("LENGTH",f"{data['length']:,} {unit}",BLUE_PRIMARY),
                ("GC CONTENT",f"{data['gc']:.2f}%",BLUE_PRIMARY),("AT/AU CONTENT",f"{data['at']:.2f}%",BLUE_PRIMARY)])
            ctk.CTkFrame(res_container,height=1,fg_color=glass_border()).pack(fill="x",padx=5,pady=(2,12))

            mid_row = ctk.CTkFrame(res_container, fg_color="transparent")
            mid_row.pack(fill="x", pady=(0, 12))
            mid_row.grid_columnconfigure(0, weight=5, uniform="mid")
            mid_row.grid_columnconfigure(1, weight=6, uniform="mid")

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

            chart_holder=ctk.CTkFrame(chart_body,fg_color="transparent")
            chart_holder.grid(row=0,column=0,padx=(4,8),pady=6)
            counts=data["counts"];total=max(1,sum(counts.values()))
            self._smooth_donut(chart_holder,counts,BASE_COLORS,data["length"],logical_size=165,center_label="BASES")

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
                bar = ctk.CTkProgressBar(item, height=7, corner_radius=4, fg_color=theme_color('#e2e8f0', 'surface'), progress_color=BASE_COLORS[base])
                bar.pack(fill="x", pady=(4, 0))
                bar.set(val / total)

            tt_panel = self.make_card(mid_row)
            tt_panel.grid(row=0, column=1, sticky="nsew")
            self._responsive_pair(mid_row,chart_panel,tt_panel,min_width=760,weights=(5,6))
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

            def add_seq_block(title, value, badge_color, badge_bg, box_fg=None):
                if box_fg is None: box_fg=theme_color('#0f172a')
                hdr = ctk.CTkFrame(tt_panel, fg_color="transparent")
                hdr.pack(fill="x", padx=22, pady=(4, 4))
                ctk.CTkLabel(
                    hdr, text=f"  {title}  ", fg_color=badge_bg, text_color=badge_color,
                    corner_radius=6, font=(FONT_MAIN, 11, "bold"), height=24
                ).pack(side="left")
                ctk.CTkButton(
                    hdr, text="Copy", width=52, height=22, corner_radius=6,
                    fg_color=theme_color('#f1f5f9', 'surface'), hover_color=theme_color('#e2e8f0', 'surface'), text_color=TEXT_MUTED,
                    font=(FONT_MAIN, 10, "bold"),
                    command=lambda v=value: (self.clipboard_clear(), self.clipboard_append(v))
                ).pack(side="right")
                tb = ctk.CTkTextbox(
                    tt_panel, height=48, corner_radius=10,
                    fg_color=theme_color('#f4f8fd', 'surface'), border_width=1, border_color=BORDER_SOFT,
                    text_color=box_fg, font=("Consolas", 15, "bold")
                )
                tb.pack(fill="x", padx=22, pady=(0, 10))
                tb.insert("1.0", value)
                tb.configure(state="disabled")

            add_seq_block("RNA Transcript",data["transcript"],glass_palette(0)[1],glass_palette(0)[0],box_fg=TEXT_DARK)
            add_seq_block("Reverse Complement",data["rev_comp"],glass_palette(1)[1],glass_palette(1)[0],box_fg=TEXT_DARK)
            add_seq_block(
                "Protein (+1 Frame)",prot_display,glass_palette(2)[1],glass_palette(2)[0],
                box_fg=TEXT_DARK
            )

            orf_card = self.make_card(res_container)
            orf_card.pack(fill="x", pady=(0, 12))
            ctk.CTkLabel(
                orf_card, text=f"6-Frame ORF Details ({len(data['orfs'])} Found)",
                font=(FONT_MAIN, 15, "bold"), text_color=TEXT_DARK
            ).pack(anchor="w", padx=22, pady=(16, 10))

            ctk.CTkLabel(orf_card,text="Complete start-to-stop ORFs · 1-based inclusive positions · standard code",font=(FONT_MAIN,10),text_color=TEXT_MUTED,wraplength=520,justify="left").pack(anchor="w",padx=22,pady=(0,8))
            render_orf_table(orf_card,data["orfs"],unit,FONT_MAIN,TEXT_DARK,TEXT_MUTED,
                             lambda title,seq:show_sequence_dialog(self,title,seq))

        def run_analysis():
            try:
                seq, sequence_type, changed = resolve_analysis_sequence(
                    seq_textbox.get("1.0", "end"), input_kind.get())
            except ValueError as error:
                messagebox.showwarning("Check sequence", str(error), parent=self)
                return
            if changed:
                old, new = ("U", "T") if sequence_type == "DNA" else ("T", "U")
                if not messagebox.askyesno("Confirm conversion",
                        f"Analyze as {sequence_type} by replacing {changed:,} {old} with {new}? The input and saved result will use the converted sequence.", parent=self):
                    return
                seq_textbox.delete("1.0","end");seq_textbox.insert("1.0",seq)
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
            orfs=self._find_6frame_orfs(dna_seq)
            if is_rna:orfs=[(f,a,b,n,seq.replace("T","U")) for f,a,b,n,seq in orfs]
            data = {
                "name": seq_name_entry.get().strip() or "Untitled_Sequence",
                "sequence": seq, "seq_type": seq_type, "length": length, "counts": counts,
                "gc": (gc_sum / length) * 100, "at": (at_sum / length) * 100,
                "rev_comp": self._rev_comp(seq, is_rna=is_rna), "transcript": transcript,
                "protein": self._translate(dna_seq), "orfs": orfs,
            }
            self.last_analysis = data
            self._safe_save_analysis(data)
            render_results(data)

        def capture():return (seq_name_entry.get(),seq_textbox.get("1.0","end-1c"),active_input[0],rendered[0],
                             self.last_analysis,self._saved_analysis,self._saved_analysis_id,input_kind.get())
        def restore(state):
            name,sequence,tab,data,last,saved,saved_id=state[:7]
            input_kind.set(state[7] if len(state)>7 else "Auto")
            seq_name_entry.delete(0,"end")
            if name:seq_name_entry.insert(0,name)
            seq_textbox.delete("1.0","end");seq_textbox.insert("1.0",sequence)
            select_input_tab(tab);self.last_analysis=last;self._saved_analysis=saved;self._saved_analysis_id=saved_id
            if data is not None:render_results(data)
            else:
                rendered[0]=None
                for widget in res_container.winfo_children():widget.destroy()
        self._capture_state=capture;self._restore_state=restore

        def save_analysis():
            if self.last_analysis and self._safe_save_analysis(self.last_analysis):
                render_results(self.last_analysis)
                messagebox.showinfo("Saved", "Saved to History!")

        def export_analysis(fmt):
            if not self.last_analysis:
                return
            d = self.last_analysis
            self._export_data(fmt, d)

        ctk.CTkButton(
            action_bar, text="Analyze Sequence", width=160, height=38, corner_radius=10,
            fg_color=BLUE_PRIMARY, hover_color=BLUE_HOVER, text_color=theme_color('#ffffff', 'text'), font=(FONT_MAIN, 13, "bold"), command=run_analysis
        ).pack(side="left", padx=(0, 10))
        ctk.CTkButton(
            action_bar, text="Save to History", width=150, height=38, corner_radius=10,
            fg_color=theme_color('#059669', 'surface'), hover_color=theme_color('#047857', 'surface'), text_color=theme_color('#ffffff', 'text'), font=(FONT_MAIN, 13, "bold"), command=save_analysis
        ).pack(side="left")
        def clear_draft():
            if seq_textbox.get("1.0","end-1c").strip() and not messagebox.askyesno("Clear draft","Clear current input and results? Saved records are not deleted.",parent=self):return
            restore(("","","Paste Text",None,None,None,None))
        ctk.CTkButton(action_bar,text="Clear draft",width=88,height=38,corner_radius=8,fg_color=glass_surface(),hover_color=glass_palette(0)[0],text_color=TEXT_MUTED,command=clear_draft).pack(side="left",padx=8)
        def run_shortcut(_event):run_analysis();return "break"
        seq_textbox.bind("<Control-Return>",run_shortcut,add="+")
        ctk.CTkLabel(export_bar, text="Export:", font=(FONT_MAIN, 11, "bold"), text_color=TEXT_MUTED).pack(side="left", padx=(0, 6))
        for fmt in ["PDF", "TXT", "CSV", "FASTA"]:
            ctk.CTkButton(
                export_bar, text=fmt, width=62, height=30, corner_radius=8,
                fg_color=theme_color('#f8fbff', 'surface'), hover_color=theme_color('#e2e8f0', 'surface'), border_width=1, border_color=BORDER_SOFT,
                text_color=TEXT_DARK, font=(FONT_MAIN, 11, "bold"), command=lambda f=fmt: export_analysis(f)
            ).pack(side="left", padx=4)

    # -------------------- SEQUENCE MATCHING (KPI Cards + Premium Visual Alignment) --------------------
    @staged_page
    def show_sequence_matching(self):
        self.clear_content()
        owner_page=self.content
        outer_scroll = ctk.CTkScrollableFrame(self.content, fg_color="transparent", scrollbar_button_color=glass_border(), scrollbar_button_hover_color=theme_color('#cbd5e1','border'))
        outer_scroll.pack(fill="both", expand=True)

        inputs_row = ctk.CTkFrame(outer_scroll, fg_color="transparent")
        inputs_row.pack(fill="x", pady=(0, 12))
        inputs_row.grid_columnconfigure(0, weight=1, uniform="si")
        inputs_row.grid_columnconfigure(1, weight=1, uniform="si")

        input_updates=[]
        def build_box(col,title,pad):
            card=self.make_card(inputs_row);card.grid(row=0,column=col,sticky="nsew",padx=pad)
            head=ctk.CTkFrame(card,fg_color="transparent");head.pack(fill="x",padx=16,pady=(12,5))
            ctk.CTkLabel(head,text=title,font=(FONT_MAIN,14,"bold"),text_color=TEXT_DARK).pack(side="left")
            badge=ctk.CTkLabel(head,text="AUTO",height=23,corner_radius=7,fg_color=glass_palette(col)[0],
                               text_color=glass_palette(col)[1],font=(FONT_MAIN,10,"bold"))
            badge.pack(side="right")
            tb=ctk.CTkTextbox(card,height=95,corner_radius=10,fg_color=glass_surface(),
                              border_width=1,border_color=glass_border(),text_color=TEXT_DARK,font=("Consolas",12))
            tb.pack(fill="both",expand=True,padx=16,pady=(0,4))
            count=ctk.CTkLabel(card,text="0 nucleotides",font=(FONT_MAIN,10),text_color=TEXT_MUTED)
            count.pack(anchor="w",padx=16,pady=(0,9))
            def update(event=None):
                value="".join(tb.get("1.0","end").upper().split())
                tag=detect_sequence_type(value) if value else "AUTO"
                if tag=="AMBIGUOUS":tag="DNA/RNA"
                badge.configure(text=tag,text_color=theme_color('#dc2626','text') if tag=="INVALID" else glass_palette(col)[1])
                count.configure(text=f"{len(value):,} nucleotides")
            tb.bind("<KeyRelease>",update,add="+");tb.bind("<FocusOut>",update,add="+")
            input_updates.append(update)
            return tb

        s1_box = build_box(0, "Sequence 1", (0, 8))
        s2_box = build_box(1, "Sequence 2", (8, 0))

        act_panel = self.make_card(outer_scroll)
        act_panel.pack(fill="x", pady=(0, 12))
        act_bar = ctk.CTkFrame(act_panel, fg_color="transparent")
        act_bar.pack(fill="x", padx=18, pady=12)
        res_container = ctk.CTkFrame(outer_scroll, fg_color="transparent")
        res_container.pack(fill="both", expand=True)

        rendered=[None]
        progress=ctk.CTkLabel(act_bar,text="",font=(FONT_MAIN,11),text_color=TEXT_MUTED);progress.pack(side="right")
        def run_align():
            s1="".join(s1_box.get("1.0","end").upper().split())
            s2="".join(s2_box.get("1.0","end").upper().split())
            if not SequenceAligner.valid_sequence(s1) or not SequenceAligner.valid_sequence(s2):
                messagebox.showwarning("Invalid sequence","Enter both valid DNA or RNA sequences.",parent=self);return
            if max(len(s1),len(s2))>100_000:
                messagebox.showwarning("Input too long","Enter at most 100,000 bases per sequence.",parent=self);return
            if (len(s1)+1)*(len(s2)+1)>SequenceAligner.MAX_CELLS:
                messagebox.showwarning("Alignment too large","Maximum 4 million matrix cells.",parent=self);return
            self._busy_alignment=True;run_button.configure(state="disabled");progress.configure(text="Calculating…")
            result=queue.Queue(maxsize=1);job=[None];cancel=threading.Event()
            def compute():
                try:
                    d=align_off_ui(s1,s2,cancel=cancel)
                    data={"seq1":s1,"seq2":s2,"aligned1":d["aligned_seq1"],"aligned2":d["aligned_seq2"],
                          "score":d["score"],"matches":d["matches"],"mismatches":d["mismatches"],
                          "gaps":d["gaps"],"similarity":d["similarity_percent"],
                          "type1":"RNA" if "U" in s1 else "DNA/RNA" if "T" not in s1 else "DNA",
                          "type2":"RNA" if "U" in s2 else "DNA/RNA" if "T" not in s2 else "DNA"}
                    result.put((data,None))
                except Exception as error:result.put((None,str(error)))
            def schedule_poll():job[0]=res_container.after(25,poll)
            def cancel_poll(event):
                if event.widget is res_container:
                    cancel.set()
                    if job[0] is not None:
                        try:res_container.after_cancel(job[0])
                        except tk.TclError:pass
                        job[0]=None
            destroy_binding=tk.Misc.bind(res_container,"<Destroy>",cancel_poll,add="+")
            def poll():
                job[0]=None
                try:
                    if not res_container.winfo_exists():return
                    try:data,error=result.get_nowait()
                    except queue.Empty:schedule_poll();return
                    if destroy_binding:
                        try:tk.Misc.unbind(res_container,"<Destroy>",destroy_binding)
                        except tk.TclError:pass
                    self._busy_alignment=False;run_button.configure(state="normal");progress.configure(text="")
                    if error:messagebox.showerror("Alignment error",error,parent=self);return
                    self.last_alignment=data
                    if self._safe_save_alignment(data):
                        rendered[0]=data
                        if self.content is owner_page:self._render_matching(res_container,data,saved_location="My History")
                        else:owner_page._bioseq_pending_render=lambda:self._render_matching(res_container,data,saved_location="My History")
                        refresh_dashboard_if_visible(self)
                except tk.TclError:return
                except Exception as error:messagebox.showerror("Alignment error",str(error),parent=self)
            threading.Thread(target=compute,daemon=True).start()
            schedule_poll()

        run_button=ctk.CTkButton(act_bar,text="Run Alignment",width=160,height=38,corner_radius=10,
             fg_color=BLUE_PRIMARY,hover_color=BLUE_HOVER,text_color="#ffffff",font=(FONT_MAIN,13,"bold"),command=run_align)
        run_button.pack(side="left",padx=(0,10))
        def capture():
            return (s1_box.get("1.0","end-1c"),s2_box.get("1.0","end-1c"),rendered[0],
                    self.last_alignment,self._saved_alignment,self._saved_alignment_id)
        def restore(state):
            first,second,data,last,saved,saved_id=state
            for box,value,update in zip((s1_box,s2_box),(first,second),input_updates):
                box.delete("1.0","end");box.insert("1.0",value);update()
            self.last_alignment=last;self._saved_alignment=saved;self._saved_alignment_id=saved_id
            rendered[0]=data
            if data is not None:self._render_matching(res_container,data,saved_location="My History")
            else:
                for widget in res_container.winfo_children():widget.destroy()
        self._capture_state=capture;self._restore_state=restore
        def clear_alignment():
            if getattr(self,"_busy_alignment",False):return
            if (s1_box.get("1.0","end-1c").strip() or s2_box.get("1.0","end-1c").strip()) and not messagebox.askyesno("Clear draft","Clear both sequences and the result view? Saved records are not deleted.",parent=self):return
            owner_page._bioseq_pending_render=None;restore(("","",None,None,None,None))
        ctk.CTkButton(act_bar,text="Clear",width=62,height=38,corner_radius=8,fg_color=glass_surface(),hover_color=glass_palette(0)[0],text_color=TEXT_MUTED,command=clear_alignment).pack(side="left",padx=(0,10))
        def align_shortcut(_event):
            if not getattr(self,"_busy_alignment",False):run_align()
            return "break"
        for box in (s1_box,s2_box):box.bind("<Control-Return>",align_shortcut,add="+")
        ctk.CTkLabel(act_bar,text="DNA-DNA, RNA-RNA and DNA-RNA supported. T/U equivalent in scoring.",
                     font=(FONT_MAIN,11),text_color=TEXT_MUTED).pack(side="left",padx=6)

    # -------------------- HISTORY --------------------
    def _delete_analysis_item(self, analysis_id):
        if not messagebox.askyesno("Confirm Delete", "Delete this sequence analysis from history?"):
            return
        try:
            self.db.delete_history(self._get_user_id(), analysis_id, "analysis")
            if getattr(self, "_saved_analysis_id", None) == analysis_id:
                self._saved_analysis = None
                self._saved_analysis_id = None
                self.last_analysis = None
        except Exception as error:
            messagebox.showerror("Error", str(error))
        self.show_history()

    def _delete_alignment_item(self, align_id):
        if not messagebox.askyesno("Confirm Delete", "Delete this alignment record from history?"):
            return
        try:
            self.db.delete_history(self._get_user_id(), align_id, "alignment")
            if getattr(self, "_saved_alignment_id", None) == align_id:
                self._saved_alignment = None
                self._saved_alignment_id = None
                self.last_alignment = None
        except Exception as error:
            messagebox.showerror("Error", str(error))
        self.show_history()

    def _open_detail_popup(self, title, content_text):
        win = ctk.CTkToplevel(self)
        win.title(title)
        win.geometry("620x420")
        win.configure(fg_color=BG_MAIN)
        win.grab_set()
        card = ctk.CTkFrame(win, fg_color=BG_CARD, corner_radius=14, border_width=1, border_color=BORDER_SOFT)
        card.pack(fill="both", expand=True, padx=18, pady=18)
        ctk.CTkLabel(card, text=title, font=(FONT_MAIN, 16, "bold"), text_color=TEXT_DARK).pack(anchor="w", padx=18, pady=(14, 8))
        tb = ctk.CTkTextbox(card, fg_color=theme_color('#f8fbff', 'surface'), border_width=1, border_color=BORDER_SOFT, text_color=TEXT_DARK, font=("Consolas", 12))
        tb.pack(fill="both", expand=True, padx=18, pady=(0, 12))
        tb.insert("1.0", content_text)
        tb.configure(state="disabled")
        ctk.CTkButton(card, text="Close", width=100, height=34, corner_radius=8, fg_color=BLUE_PRIMARY, command=win.destroy).pack(pady=(0, 14))

    def _read_history_detail(self,kind,record_id):
        uid=self._get_user_id()
        with self.db.transaction() as conn:
            if kind=="analysis":
                r=conn.execute("""SELECT * FROM sequence_analyses WHERE analysis_id=? AND user_id=?""",(record_id,uid)).fetchone()
                if r is None:raise ValueError("Record not found.")
                return r["title"],(f"Title: {r['title']}\nType: {r['seq_type']}  |  Length: {r['length']} {'nt' if r['seq_type']=='RNA' else 'bp'}\n"
                    f"GC: {r['gc_content']:.2f}%  |  AT/AU: {r['at_content']:.2f}%\nDate: {r['created_at']}\n\n"
                    f"Raw Sequence:\n{r['raw_sequence']}\n\nRNA Transcript:\n{r['transcribed_rna'] or '—'}\n\nProtein (+1):\n{r['protein_seq'] or '—'}")
            if kind=="alignment":
                r=conn.execute("""SELECT * FROM alignment_history WHERE align_id=? AND user_id=?""",(record_id,uid)).fetchone()
                if r is None:raise ValueError("Record not found.")
                return "Alignment Details",(f"Similarity: {r['similarity_percent']:.2f}%\nScore: {r['score']}\n"
                    f"Matches: {r['matches']}  |  Mismatches: {r['mismatches']}  |  Gaps: {r['gaps']}\nDate: {r['created_at']}\n\n"
                    f"Aligned Seq 1:\n{r['aligned_seq1']}\n\nAligned Seq 2:\n{r['aligned_seq2']}")
            raise ValueError("Invalid record type.")

    def _view_history_item(self,kind,record_id):
        try:title,text=self._read_history_detail(kind,record_id);self._open_detail_popup(title,text)
        except Exception as error:messagebox.showerror("History",str(error),parent=self)

    @staged_page
    def show_history(self):
        self.clear_content()
        panel=ctk.CTkFrame(self.content,fg_color=BG_MAIN,corner_radius=0);panel.pack(fill="both",expand=True)
        ctk.CTkLabel(panel,text="My History",font=(FONT_MAIN,21,"bold"),text_color=TEXT_DARK).pack(anchor="w")
        ctk.CTkLabel(panel,text="Private records stored on this device.",font=(FONT_MAIN,12),text_color=TEXT_MUTED).pack(anchor="w",pady=(0,10))
        with self.db.transaction() as conn:
            rows_a=conn.execute("""SELECT analysis_id,title,seq_type,length,gc_content,created_at FROM sequence_analyses
                                    WHERE user_id=? ORDER BY analysis_id DESC""",(self._get_user_id(),)).fetchall()
            rows_m=conn.execute("""SELECT align_id,score,matches,similarity_percent,created_at FROM alignment_history
                                    WHERE user_id=? ORDER BY align_id DESC""",(self._get_user_id(),)).fetchall()
        toolbar=ctk.CTkFrame(panel,fg_color="transparent");toolbar.pack(fill="x",pady=(0,8))
        query=ctk.CTkEntry(toolbar,placeholder_text="Search title, type, score or date…",height=38,corner_radius=14,
                           fg_color=glass_surface(),border_color=glass_border())
        query.pack(side="left",fill="x",expand=True,padx=(0,8))
        tabs=ctk.CTkTabview(panel,corner_radius=12,fg_color=BG_MAIN,
             segmented_button_fg_color=glass_surface(),segmented_button_selected_color=glass_palette(0)[0],
             segmented_button_selected_hover_color=glass_palette(0)[0],segmented_button_unselected_color=glass_surface(),
             text_color=TEXT_DARK)
        tabs.pack(fill="both",expand=True)
        scroll_a=ctk.CTkScrollableFrame(tabs.add("Sequence Analyses"),fg_color="transparent", scrollbar_button_color=glass_border(), scrollbar_button_hover_color=theme_color('#cbd5e1','border'))
        scroll_a.pack(fill="both",expand=True)
        scroll_m=ctk.CTkScrollableFrame(tabs.add("Sequence Alignments"),fg_color="transparent", scrollbar_button_color=glass_border(), scrollbar_button_hover_color=theme_color('#cbd5e1','border'))
        scroll_m.pack(fill="both",expand=True)
        pages=[0,0];buttons=[]
        def render(index):
            scroll,rows,kind=(scroll_a,rows_a,"analysis") if index==0 else (scroll_m,rows_m,"alignment")
            for child in scroll.winfo_children():child.destroy()
            term=query.get().strip().casefold()
            filtered=[r for r in rows if not term or any(term in str(r[k]).casefold() for k in r.keys())]
            subset,page,total_pages,offset=AdminDashboard._slice_page(filtered,pages[index],25);pages[index]=page
            date_col="created_at"
            for r in subset:
                row=ctk.CTkFrame(scroll,fg_color=glass_surface(),corner_radius=10,border_width=1,border_color=glass_border())
                row.pack(fill="x",padx=4,pady=3)
                record_id=r["analysis_id"] if index==0 else r["align_id"]
                actions=ctk.CTkFrame(row,fg_color="transparent");actions.pack(side="right",padx=10,pady=8)
                ctk.CTkButton(actions,text="View",width=59,height=28,corner_radius=8,fg_color=glass_palette(0)[0],
                              hover_color=glass_surface(),text_color=glass_palette(0)[1],
                              command=lambda key=kind,rid=record_id:self._view_history_item(key,rid)).pack(side="left",padx=3)
                ctk.CTkButton(actions,text="Delete",width=65,height=28,corner_radius=8,fg_color=theme_color('#fee2e2','surface'),
                              hover_color=theme_color('#fecaca','surface'),text_color=theme_color('#dc2626','text'),
                              command=lambda k=kind,rid=record_id:self._delete_analysis_item(rid) if k=="analysis" else self._delete_alignment_item(rid)).pack(side="left",padx=3)
                if index==0:
                    title=str(r["title"])[:45];sub=f"{r['seq_type']}  ·  {r['length']:,} {'nt' if r['seq_type']=='RNA' else 'bp'}  ·  GC {r['gc_content']:.2f}%  ·  {str(r[date_col])[:16]}"
                else:
                    title=f"Similarity {r['similarity_percent']:.2f}%  ·  Score {r['score']}";sub=f"{r['matches']} matches  ·  {str(r[date_col])[:16]}"
                ctk.CTkLabel(row,text=title,font=(FONT_MAIN,13,"bold"),text_color=TEXT_DARK,anchor="w").pack(anchor="w",padx=14,pady=(8,1))
                ctk.CTkLabel(row,text=sub,font=(FONT_MAIN,11),text_color=TEXT_MUTED).pack(anchor="w",padx=14,pady=(0,8))
            if not subset:
                ctk.CTkLabel(scroll,text="No matching records.",font=(FONT_MAIN,13),text_color=TEXT_MUTED).pack(pady=40)
            if total_pages>1:
                pager=ctk.CTkFrame(scroll,fg_color="transparent");pager.pack(fill="x",padx=8,pady=8)
                ctk.CTkLabel(pager,text=f"{offset+1}–{offset+len(subset)} of {len(filtered)}",text_color=TEXT_MUTED).pack(side="left")
                def step(delta):
                    pages[index]+=delta;render(index)
                for text,delta,enabled in [("Next",1,page+1<total_pages),("Previous",-1,page>0)]:
                    ctk.CTkButton(pager,text=text,width=75,height=28,corner_radius=8,fg_color=glass_palette(0)[0],
                                  hover_color=glass_surface(),text_color=glass_palette(0)[1],state="normal" if enabled else "disabled",
                                  command=lambda change=delta:step(change)).pack(side="right",padx=3)
        pending=[None]
        def refresh():
            pending[0]=None;pages[:]=[0,0];render(0);render(1)
        def defer(_):
            if pending[0] is not None:query.after_cancel(pending[0])
            pending[0]=query.after(170,refresh)
        def clear_search():
            query.delete(0,"end");refresh()
        ctk.CTkButton(toolbar,text="Clear search",width=92,height=36,corner_radius=13,fg_color=glass_palette(0)[0],
                      hover_color=glass_surface(),text_color=glass_palette(0)[1],command=clear_search).pack(side="right")
        query.bind("<KeyRelease>",defer,add="+")
        def cancel_history_search(event):
            if event.widget is query and pending[0] is not None:
                try:query.after_cancel(pending[0])
                except tk.TclError:pass
                pending[0]=None
        tk.Misc.bind(query,"<Destroy>",cancel_history_search,add="+")
        refresh()
        self._capture_state=lambda:(query.get(),tabs.get(),pages[:])
        def restore(state):
            term,tab,positions=state
            query.delete(0,"end");query.insert(0,term);pages[:]=positions
            tabs.set(tab);render(0);render(1)
        self._restore_state=restore

    def _change_my_password(self):
        old=simpledialog.askstring("Change password","Current password:",show="*",parent=self)
        if old is None:return
        new=simpledialog.askstring("Change password","New password (at least 8 characters):",show="*",parent=self)
        if new is None:return
        confirm=simpledialog.askstring("Confirm password","Re-enter the new password:",show="*",parent=self)
        if confirm!=new:messagebox.showerror("Password mismatch","Passwords must match.",parent=self);return
        try:ok,message=AuthManager(self.db).change_password(self._get_user_id(),old,new)
        except Exception as error:messagebox.showerror("Change password",str(error),parent=self);return
        if ok:messagebox.showinfo("Password changed",message,parent=self)
        else:messagebox.showerror("Change password",message,parent=self)

    @staged_page
    def show_profile(self):
        self.clear_content()
        outer=ctk.CTkScrollableFrame(self.content,fg_color=BG_MAIN,corner_radius=0, scrollbar_button_color=glass_border(), scrollbar_button_hover_color=theme_color('#cbd5e1','border'));outer.pack(fill="both",expand=True)
        identity=self.make_card(outer);identity.pack(fill="x",pady=(0,12))
        name=str(self._get_user_field("full_name","User") or "User")
        avatar=ctk.CTkFrame(identity,width=58,height=58,corner_radius=29,fg_color=glass_palette(0)[0])
        avatar.pack(side="left",padx=18,pady=14);avatar.pack_propagate(False)
        ctk.CTkLabel(avatar,text=name[:1].upper(),font=(FONT_MAIN,22,"bold"),text_color=glass_palette(0)[1]).place(relx=.5,rely=.5,anchor="center")
        heading=ctk.CTkFrame(identity,fg_color="transparent");heading.pack(side="left",fill="x",expand=True,pady=12)
        ctk.CTkLabel(heading,text=name,font=(FONT_MAIN,20,"bold"),text_color=TEXT_DARK).pack(anchor="w")
        ctk.CTkLabel(heading,text="@"+str(self._get_user_field("username"))+"  ·  User",font=(FONT_MAIN,12),text_color=TEXT_MUTED).pack(anchor="w")
        info=self.make_card(outer);info.pack(fill="x",pady=(0,12))
        ctk.CTkLabel(info,text="Account information",font=(FONT_MAIN,16,"bold"),text_color=TEXT_DARK).pack(anchor="w",padx=16,pady=(15,6))
        for label,val in [("Full Name",self._get_user_field("full_name")),("Username",self._get_user_field("username")),
            ("Email",self._get_user_field("email")),("Phone",self._get_user_field("phone")),
            ("Organization",self._get_user_field("organization")),("Role","User")]:
            row=ctk.CTkFrame(info,fg_color="transparent");row.pack(fill="x",padx=16,pady=4)
            ctk.CTkLabel(row,text=label,width=120,anchor="w",font=(FONT_MAIN,12),text_color=TEXT_MUTED).pack(side="left")
            ctk.CTkLabel(row,text=str(val or "—"),font=(FONT_MAIN,12,"bold"),text_color=TEXT_DARK,anchor="w",wraplength=460).pack(side="left",fill="x",expand=True)
            ctk.CTkFrame(info,height=1,fg_color=glass_border()).pack(fill="x",padx=16)
        ctk.CTkFrame(info,height=12,fg_color="transparent").pack()
        security=self.make_card(outer);security.pack(fill="x")
        ctk.CTkLabel(security,text="Account security",font=(FONT_MAIN,15,"bold"),text_color=TEXT_DARK).pack(side="left",padx=16,pady=15)
        ctk.CTkButton(security,text="Change password",width=142,height=34,corner_radius=9,
                      fg_color=glass_palette(0)[0],hover_color=glass_surface(),text_color=glass_palette(0)[1],
                      command=self._change_my_password).pack(side="right",padx=16,pady=12)

theme_register(globals(), {'BASE_COLORS': {'A': '#16a34a', 'T': '#dc2626', 'U': '#ea580c', 'G': '#d97706', 'C': '#2563eb'}, 'BG_MAIN': '#f5f6fa', 'BG_SIDEBAR': '#ffffff', 'BG_CARD': '#ffffff', 'BLUE_PRIMARY': '#485be3', 'BLUE_HOVER': '#3b4bc6', 'TEXT_DARK': '#1e293b', 'TEXT_MUTED': '#64748b', 'BORDER_SOFT': '#e4e9f2'})
