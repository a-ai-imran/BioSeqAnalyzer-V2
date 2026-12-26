from ui.theme_mode import pair_color, current_color, refresh_dashboard_if_visible, fast_rim_geometry, fast_donut_pixels, staged_page, color as theme_color, label as theme_label, get_mode as theme_get_mode, toggle as theme_toggle, register as theme_register
import tkinter as tk
from tkinter import messagebox, filedialog
import csv
import queue
import threading

import customtkinter as ctk
from core.auth import AuthManager
from core.aligner import SequenceAligner, align_off_ui
from ui.orf_table import render_orf_table
from core.sequence import DNASequence, RNASequence
from utils.file_handler import resolve_analysis_sequence, read_sequence_file, detect_sequence_type
from utils.exporter import export_analysis_txt, export_analysis_csv, export_analysis_fasta, export_analysis_pdf, export_alignment_txt, export_alignment_csv
import math
import time
from bisect import bisect_right
from pathlib import Path
from functools import lru_cache


# BioSeq professional dashboard — Doct-inspired layout and typography
BG_MAIN = theme_color('#f5f6fa', 'surface')
BG_SIDEBAR = theme_color('#ffffff', 'surface')
BG_CARD = theme_color('#ffffff', 'surface')
BLUE_PRIMARY = theme_color('#485be3', 'surface')
BLUE_HOVER = theme_color('#3b4bc6', 'surface')
TEXT_DARK = theme_color('#17243d', 'text')
TEXT_MUTED = theme_color('#64748b', 'text')
BORDER_SOFT = theme_color('#e4e9f2', 'surface')
FONT_MAIN = "Segoe UI"


def glass_palette(index):
    """Lightweight glass-inspired tints; no transparent window or blur engine."""
    light=(("#ebeffb","#354b9a"),("#e7f2f3","#216573"),
           ("#f0eaf8","#654d97"),("#f7eee1","#8a5a23"))
    dark=(("#263653","#a9c3ff"),("#203f46","#9ddce2"),
          ("#37314e","#d2baff"),("#40372a","#f1cf97"))
    return tuple(pair_color(a,b) for a,b in zip(light[index%4],dark[index%4]))

def glass_surface():
    return pair_color("#f8f9fd","#1a283b")

def glass_border():
    return pair_color("#dfe5f1","#364966")


def alignment_colors(status):
    light={"Match":("#e6f7ef","#0c7565","#acd8c8"),"Mismatch":("#fcecf0","#a13a55","#e6b7c3"),
           "Gap":("#fff4df","#8a5a23","#e5c992")}
    dark={"Match":("#163c35","#67dfb3","#387664"),"Mismatch":("#482b3a","#ff9eab","#96586a"),
          "Gap":("#453823","#ffc875","#967549")}
    return tuple(pair_color(a,b) for a,b in zip(light[status],dark[status]))


class GlowMetric(ctk.CTkFrame):
    """Continuous, antialiased outside spotlight; card material never changes."""
    FRAME_MS=1000/120
    INNER_RADIUS=12
    MARGIN=4
    def __init__(self,master,width=118,height=86,background=None,surface=None):
        background=background or BG_MAIN
        self._surface=surface or BG_CARD
        super().__init__(master,fg_color=background,bg_color=background,width=width,height=height,corner_radius=0)
        self.grid_propagate(False);self.pack_propagate(False)
        self._background=background
        self.stroke=tk.Canvas(self,bg=background,highlightthickness=0,bd=0)
        self.stroke.place(relx=0,rely=0,relwidth=1,relheight=1)
        # The idle card uses one lightweight vector outline. The high-density
        # glow image exists only while the mouse actually hovers the card.
        self._shape_id=self.stroke.create_polygon(0,0,1,0,1,1,0,1,fill=self._surface,
            outline=BORDER_SOFT,smooth=True,splinesteps=12,width=1)
        self.body=ctk.CTkFrame(self,fg_color=self._surface,bg_color=self._surface,corner_radius=0,border_width=0)
        self.body.pack(fill="both",expand=True,padx=12,pady=9)
        self._running=False;self._idle_wait=False;self._hover=0.;self._last_tick=0.;self._pointer=None
        self._rim=None;self._image=None;self._image_id=None;self._render_state=None;self._resize_job=None;self._hover_job=None;self._bind_job=None
        self.stroke.bind("<Configure>",self._queue_resize,add="+")
        # Track result cards created later as well as initial dashboard cards.
        ancestor=master
        while ancestor is not None:
            registry=getattr(ancestor,"_bioseq_glows",None)
            if registry is not None:registry.add(self);break
            ancestor=getattr(ancestor,"master",None)
        self._bind_job=self.after_idle(self._bind_all_children)
        self._bioseq_palette_refresh=self._refresh_palette

    def _refresh_palette(self):
        self._hide_hover()
        self._rim=None;self._render_state=None
        self.stroke.configure(bg=current_color(self._background))
        self.stroke.itemconfigure(self._shape_id,fill=current_color(self._surface),outline=BORDER_SOFT)

    def _bind_all_children(self):
        self._bind_job=None
        try:
            todo=[self]
            while todo:
                w=todo.pop()
                tk.Misc.bind(w,"<Enter>",self._start,add="+")
                tk.Misc.bind(w,"<Motion>",self._wake_on_motion,add="+")
                todo.extend(w.winfo_children())
        except tk.TclError:
            return

    @staticmethod
    def _rounded_distance(x,y,left,top,right,bottom,r):
        # Signed distance for one continuous rounded rectangle, including the corners.
        cx=(left+right)/2;cy=(top+bottom)/2
        bx=max(0,(right-left)/2-r);by=max(0,(bottom-top)/2-r)
        qx=abs(x-cx)-bx;qy=abs(y-cy)-by
        return math.hypot(max(qx,0),max(qy,0))+min(max(qx,qy),0)-r

    @staticmethod
    def _rim_geometry(w,h,scale,background=None,surface=None):
        return GlowMetric._cached_rim_geometry(int(w),int(h),round(float(scale),3),
            current_color(background or BG_MAIN),current_color(surface or BG_CARD),BORDER_SOFT)

    @staticmethod
    @lru_cache(maxsize=48)
    def _cached_rim_geometry(w,h,scale,background,surface,border_color):
        return fast_rim_geometry(w,h,scale,background,surface,border_color,12,4)

    @staticmethod
    def _spot_opacity(distance,radius,hover):
        if distance>=radius or hover<=0:return 0.
        return (188./255.)*hover*(.5+.5*math.cos(math.pi*distance/radius))

    @staticmethod
    def _fade(current,target,elapsed_ms):
        return target+(current-target)*math.exp(-max(0.,elapsed_ms)/60.)

    @staticmethod
    def _render_rim(geometry,pointer,hover):
        w,h,base,rgb,pixels,header=geometry
        if pointer is None or hover<=0:return header+base
        px,py=pointer
        radius=max(42.,min(112.,max(w*.52,h*.9)))
        light=(76,130,255)
        out=bytearray(base)
        for pos,x,y,coverage in pixels:
            opacity=coverage*GlowMetric._spot_opacity(math.hypot(x-px,y-py),radius,hover)
            if opacity:
                out[pos:pos+3]=bytes(round(a+(b-a)*opacity) for a,b in zip(base[pos:pos+3],light))
        return header+out

    def _static_outline(self,w,h):
        if w<3 or h<3:return
        pad=max(2,round(self.MARGIN*self._get_widget_scaling()));r=min(round(self.INNER_RADIUS*self._get_widget_scaling()),max(1,(min(w,h)-2*pad)//2))
        x1=y1=pad;x2=max(x1+1,w-pad);y2=max(y1+1,h-pad)
        points=(x1+r,y1,x2-r,y1,x2,y1,x2,y1+r,x2,y2-r,x2,y2,x2-r,y2,x1+r,y2,x1,y2,x1,y2-r,x1,y1+r,x1,y1)
        self.stroke.coords(self._shape_id,*points)

    def _hide_hover(self):
        self._running=False;self._hover=0.;self._render_state=None
        if self._hover_job is not None:
            try:self.after_cancel(self._hover_job)
            except tk.TclError:pass
            self._hover_job=None
        if self._image_id is not None:
            try:self.stroke.itemconfigure(self._image_id,state="hidden")
            except tk.TclError:pass

    def _queue_resize(self,event=None):
        # A resize only moves the four corners. No image allocation or pixel
        # rendering is done during a maximize, restore or page geometry change.
        try:
            w=event.width if event is not None else self.stroke.winfo_width()
            h=event.height if event is not None else self.stroke.winfo_height()
            self._static_outline(w,h)
            self._hide_hover()
        except tk.TclError:pass

    def _resize(self,event=None):
        # Called by layout preparation as well as hover. Layout has no reason
        # to prepare a glow that is invisible until the pointer enters.
        self._resize_job=None
        if not self._running:return
        try:
            w=self.stroke.winfo_width();h=self.stroke.winfo_height()
            if w<20 or h<20:return
            if not self._rim or self._rim[0]!=w or self._rim[1]!=h or self._image is None:
                self._rim=self._rim_geometry(w,h,self._get_widget_scaling(),self._background,self._surface)
                self._render_state=None
                self._image=tk.PhotoImage(master=self.stroke,data=self._render_rim(self._rim,self._pointer,self._hover),format="PPM")
                if self._image_id is None:self._image_id=self.stroke.create_image(0,0,anchor="nw",image=self._image)
                else:self.stroke.itemconfigure(self._image_id,image=self._image)
            self.stroke.itemconfigure(self._image_id,state="normal")
        except tk.TclError:return

    def _start(self,event=None):
        if self._running or not self.winfo_viewable():return
        x,y=self.winfo_pointerxy();rx,ry=self.winfo_rootx(),self.winfo_rooty()
        if not (rx<=x<rx+self.winfo_width() and ry<=y<ry+self.winfo_height()):return
        self._running=True;self._last_tick=time.monotonic();self._resize();self._tick()

    def _wake_on_motion(self,event=None):
        if not self._running:
            self._start();return
        if self._idle_wait and self._hover_job is not None:
            try:self.after_cancel(self._hover_job)
            except tk.TclError:return
            self._idle_wait=False
            self._hover_job=self.after(1,self._tick)

    def _tick(self):
        self._hover_job=None
        self._idle_wait=False
        try:
            if not self.winfo_exists() or not self.winfo_viewable():
                self._hide_hover();return
            now=time.monotonic()
            x,y=self.winfo_pointerxy();ox,oy=self.winfo_rootx(),self.winfo_rooty()
            w=self.stroke.winfo_width();h=self.stroke.winfo_height()
            inside=(ox<=x<ox+w and oy<=y<oy+h)
            if inside:self._pointer=(max(0,min(w,x-ox)),max(0,min(h,y-oy)))
            self._hover=self._fade(self._hover,1. if inside else 0.,(now-self._last_tick)*1000)
            self._last_tick=now
            if not inside and self._hover<.012:self._hover=0.
            if inside and self._hover>.988:self._hover=1.
            state=(self._pointer,round(self._hover,3))
            changed=state!=self._render_state
            if self._rim and self._image and state!=self._render_state:
                self._image.configure(data=self._render_rim(self._rim,self._pointer,self._hover),format="PPM")
                self._render_state=state
            if not inside and self._hover==0.:
                self._hide_hover();return
            # Include render cost in the 120 Hz frame budget instead of adding
            # a full timer interval after the work. Stationary hover stays idle.
            delay=max(1,round(self.FRAME_MS-(time.monotonic()-now)*1000)) if changed else 32
            self._idle_wait=not changed
            self._hover_job=self.after(delay,self._tick)
        except tk.TclError:self._running=False

    def destroy(self):
        self._running=False
        for name in ("_resize_job","_hover_job","_bind_job"):
            job=getattr(self,name,None)
            if job is not None:
                try:self.after_cancel(job)
                except tk.TclError:pass
                setattr(self,name,None)
        super().destroy()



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

        self.sidebar = ctk.CTkFrame(
            self,
            width=226,
            corner_radius=0,
            fg_color=BG_SIDEBAR,
            border_width=0,
            border_color=BORDER_SOFT,
        )
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.grid_propagate(False)

        brand=ctk.CTkFrame(self.sidebar,fg_color="transparent")
        brand.pack(fill="x",padx=16,pady=(15,10))
        title=ctk.CTkFrame(brand,fg_color="transparent");title.pack(side="left",fill="x",expand=True)
        ctk.CTkLabel(title,text="BioSeq Analyzer",font=(FONT_MAIN,19,"bold"),text_color=TEXT_DARK).pack(anchor="w")
        ctk.CTkLabel(title,text="ADMIN WORKSPACE",font=(FONT_MAIN,10),text_color=TEXT_MUTED).pack(anchor="w")
        ctk.CTkLabel(self.sidebar,text="WORKSPACE",font=(FONT_MAIN,10,"bold"),text_color=theme_color('#94a0b2', 'text')).pack(anchor="w",padx=20,pady=(3,4))

        nav_items = [
            ("dashboard", "   Dashboard", self.show_dashboard),
            ("analysis", "   Sequence Analysis", self.show_sequence_analysis),
            ("matching", "   Sequence Matching", self.show_sequence_matching),
            ("users", "   Manage Users", self.show_manage_users),
            ("resets", "   Reset Requests", self.show_reset_requests),
            ("data", "   Stored Data", self.show_stored_data),
            ("logs", "   Activity Logs", self.show_activity_logs),
        ]

        for key, label, cmd in nav_items:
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

        ctk.CTkFrame(self.sidebar, height=1, fg_color=BORDER_SOFT).pack(fill="x", padx=18, pady=7)

        ctk.CTkButton(self.sidebar,text="Logout",height=42,corner_radius=10,anchor="center",
                      fg_color=glass_surface(),hover_color=theme_color('#feeef0','surface'),
                      text_color=theme_color('#b91c1c','text'),border_width=1,border_color=glass_border(),
                      font=(FONT_MAIN,13,"bold"),command=self.on_logout).pack(side="bottom",fill="x",padx=14,pady=24)

        self._update_nav_styles()

        right_shell = ctk.CTkFrame(self, fg_color=BG_MAIN, corner_radius=0)
        right_shell.grid(row=0, column=1, sticky="nsew")
        right_shell.grid_rowconfigure(1, weight=1)
        right_shell.grid_columnconfigure(0, weight=1)

        topbar = ctk.CTkFrame(right_shell, fg_color=BG_CARD, corner_radius=0, height=62)
        topbar.grid(row=0, column=0, sticky="ew", pady=(0,6))

        admin_name = self._get_user_field("full_name", self._get_user_field("username", "System Admin"))
        left_greet = ctk.CTkFrame(topbar, fg_color="transparent")
        left_greet.grid(row=0,column=0,sticky="w",padx=(18,0),pady=6)
        ctk.CTkLabel(
            left_greet, text="Admin workspace", font=(FONT_MAIN, 12, "bold"), text_color=theme_color('#485be3', 'text')
        ).pack(anchor="w")
        self.page_title_lbl = ctk.CTkLabel(
            left_greet, text="", width=232, height=28, anchor="w",
            font=(FONT_MAIN, 20, "bold"), text_color=TEXT_DARK
        )
        # Keep the heading's geometry identical on every page, including the
        # blank Dashboard heading. Never collapse the profile/search row.
        self.page_title_lbl.pack(anchor="w")
        identity=ctk.CTkFrame(topbar,fg_color="transparent",corner_radius=0)
        identity.grid(row=0,column=3,sticky="e",padx=(6,12),pady=7)
        open_profile=lambda:self._view_user(self._get_user_field("user_id"))
        avatar=ctk.CTkFrame(identity,width=34,height=34,corner_radius=17,fg_color=glass_palette(0)[0])
        avatar.pack(side="left",padx=(0,4));avatar.pack_propagate(False)
        av_label=ctk.CTkLabel(avatar,text=str(admin_name or "Admin")[:1].upper(),
                              font=(FONT_MAIN,15,"bold"),text_color=glass_palette(0)[1])
        av_label.place(relx=.5,rely=.5,anchor="center")
        avatar.bind("<Button-1>",lambda _:open_profile(),add="+")
        av_label.bind("<Button-1>",lambda _:open_profile(),add="+")
        ctk.CTkButton(identity,text=str(admin_name or "System Admin")[:18]+"\nAdministrator",anchor="w",
                      width=108,height=40,corner_radius=8,fg_color="transparent",hover_color=glass_surface(),
                      text_color=TEXT_DARK,font=(FONT_MAIN,11,"bold"),command=open_profile).pack(side="left")

        search_wrap = ctk.CTkFrame(topbar, fg_color=BG_CARD, corner_radius=10, border_width=1, border_color=BORDER_SOFT)
        search_wrap.grid(row=0,column=2,sticky="e",padx=7,pady=6)
        self.global_search = ctk.CTkEntry(search_wrap, placeholder_text="Search users...", width=128, height=32,
                                          border_width=0, fg_color="transparent", font=(FONT_MAIN, 11))
        self.global_search.pack(side="left",fill="x",expand=True,padx=(10,3),pady=3)
        ctk.CTkButton(search_wrap, text="Search", width=58, height=28, corner_radius=7,
                      fg_color=theme_color('#edf0ff', 'surface'), hover_color=theme_color('#dee4ff', 'surface'), text_color=theme_color('#485be3', 'text'),
                      font=(FONT_MAIN, 10, "bold"), command=self._global_search).pack(side="right", padx=5, pady=4)
        self.global_search.bind("<Return>", lambda _: self._global_search())
        theme_button=ctk.CTkButton(topbar,text=theme_label(),width=88,height=30,corner_radius=8,
                     fg_color=glass_palette(0)[0],hover_color=glass_surface(),text_color=glass_palette(0)[1],
                     font=(FONT_MAIN,10,"bold"),command=lambda:self.winfo_toplevel().toggle_theme())
        topbar.grid_columnconfigure(0,weight=1)
        topbar.grid_columnconfigure(1,weight=0)
        topbar.grid_columnconfigure(2,weight=0)
        topbar.grid_columnconfigure(3,weight=0)
        header_state=[None]
        def arrange_header(event=None):
            scale=max(.5,float(topbar._get_widget_scaling()))
            width=topbar.winfo_width()/scale
            narrow=width>=20 and width<760
            if header_state[0] is narrow:return
            header_state[0]=narrow
            left_greet.grid(row=0,column=0,sticky="w",padx=(18,0),pady=6)
            theme_button.grid(row=0,column=1,sticky="e",padx=(4,4),pady=7)
            if narrow:
                identity.grid(row=0,column=2,columnspan=2,sticky="e",padx=(4,12),pady=7)
                search_wrap.grid(row=1,column=0,columnspan=4,sticky="ew",padx=18,pady=(0,8))
            else:
                identity.grid(row=0,column=3,columnspan=1,sticky="e",padx=(6,12),pady=7)
                search_wrap.grid(row=0,column=2,columnspan=1,sticky="e",padx=7,pady=6)
        tk.Misc.bind(topbar,"<Configure>",arrange_header,add="+")
        arrange_header()

        self.content = ctk.CTkFrame(right_shell, fg_color=BG_MAIN, corner_radius=0)
        self.content.grid(row=1,column=0,sticky="nsew",padx=18,pady=(8,15))

    def _global_search(self):
        query = self.global_search.get().strip()
        self._switch_tab("users", lambda: self.show_manage_users(query))

    def _switch_tab(self, key, callback):
        if getattr(self,"_switching_tab",False):return
        self._switching_tab=True
        try:callback()
        finally:self._switching_tab=False
        self.active_tab = key
        self._update_nav_styles()
        titles = {
            "dashboard": "",
            "analysis": "Sequence Analysis",
            "matching": "Sequence Matching",
            "users": "Manage Users",
            "resets": "Reset Requests",
            "data": "Stored Data",
            "logs": "Activity Logs",
        }
        title=titles.get(key, "")
        self.page_title_lbl.configure(text=title)

    def _update_nav_styles(self):
        for key, btn in self.nav_buttons.items():
            if key == self.active_tab:
                btn.configure(fg_color=glass_palette(0)[0], hover_color=glass_palette(0)[0], text_color=glass_palette(0)[1])
            else:
                btn.configure(fg_color="transparent", hover_color=theme_color('#f0f1fb', 'surface'), text_color=theme_color('#64748b', 'text'))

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
            p, corner_radius=12, fg_color=BG_CARD, border_width=1, border_color=glass_border()
        )

    # -------------------- DB HELPERS --------------------
    def _fetch_admin_stats(self):
        conn = None
        stats = {
            "users": 0, "analyses": 0, "dna": 0, "rna": 0,
            "align": 0, "pending_resets": 0, "recent_users": [], "recent_resets": [], "recent_analyses": [],
        }
        try:
            conn = self.db.get_connection()
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) FROM users WHERE role='user' AND status='active'")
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
            cur.execute("SELECT full_name, username, role, status FROM users ORDER BY user_id DESC LIMIT 6")
            stats["recent_users"] = cur.fetchall()
            cur.execute("""SELECT r.request_id, u.username, r.requested_at FROM password_reset_requests r
                JOIN users u ON u.user_id=r.user_id WHERE r.status='pending'
                ORDER BY r.request_id DESC LIMIT 3""")
            stats["recent_resets"] = cur.fetchall()
            cur.execute("""SELECT a.title,a.seq_type,a.length,a.created_at,u.username
                 FROM sequence_analyses a JOIN users u ON a.user_id=u.user_id
                 ORDER BY a.analysis_id DESC LIMIT 4""")
            stats["recent_analyses"]=cur.fetchall()
        except Exception:
            pass
        finally:
            if conn:
                conn.close()
        return stats

    # -------------------- ADMIN DASHBOARD VIEW --------------------
    @staged_page
    def show_dashboard(self):
        self.clear_content()
        stats = self._fetch_admin_stats()
        outer = ctk.CTkScrollableFrame(self.content, fg_color=BG_MAIN, corner_radius=0,
                                        scrollbar_button_color=theme_color('#d8dbee', 'border'), scrollbar_button_hover_color=theme_color('#cbd5e1','border'))
        outer.pack(fill="both", expand=True)
        outer.grid_columnconfigure(0, weight=5, uniform="dash")
        outer.grid_columnconfigure(1, weight=2, uniform="dash")
        # Keep headline and four compact overview tiles above both columns.
        header = ctk.CTkFrame(outer, fg_color=BG_MAIN, bg_color=BG_MAIN, corner_radius=0)
        header.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 8))
        ctk.CTkLabel(header,text="Workspace overview",font=(FONT_MAIN,21,"bold"),
                     text_color=TEXT_DARK).pack(anchor="w")
        ctk.CTkLabel(header,text="Monitor users, analysis records and account requests.",
                     font=(FONT_MAIN,12),text_color=TEXT_MUTED).pack(side="left",anchor="w",pady=(2,0))
        def refresh_overview():
            self._last_refresh=time.strftime("%H:%M:%S")
            self.show_dashboard()
        ctk.CTkButton(header,text="Refresh",width=76,height=30,corner_radius=7,
                      fg_color=BG_CARD,hover_color=theme_color("#edf0ff","surface"),
                      border_width=1,border_color=BORDER_SOFT,text_color=TEXT_DARK,
                      font=(FONT_MAIN,11,"bold"),command=refresh_overview).pack(side="right")
        if getattr(self,"_last_refresh",None):
            ctk.CTkLabel(header,text="Updated "+self._last_refresh,font=(FONT_MAIN,10),text_color=TEXT_MUTED).pack(side="right",padx=8)
        cards = ctk.CTkFrame(outer,fg_color=BG_MAIN,bg_color=BG_MAIN,corner_radius=0)
        cards.grid(row=1,column=0,columnspan=2,sticky="ew",pady=(0,14))

        definitions = [
            ("◉", "Active Users", stats["users"], "#6655d6", "users", self.show_manage_users),
            ("◈", "Analyses", stats["analyses"], "#c54165", "data", self.show_stored_data),
            ("≋", "Alignments", stats["align"], "#a96506", "data", self.show_stored_data),
            ("↻", "Pending Resets", stats["pending_resets"], "#1875b9", "resets", self.show_reset_requests),
        ]
        tiles=[]
        for index,(_tag,title,value,_accent,key,callback) in enumerate(definitions):
            face,accent=glass_palette(index)
            tile=GlowMetric(cards,width=150,height=104,background=BG_MAIN,surface=face)
            tiles.append(tile)
            card=tile.body
            card.grid_columnconfigure(0,weight=1)
            card.grid_rowconfigure(0,weight=1);card.grid_rowconfigure(4,weight=1)
            label=ctk.CTkLabel(card,text=title,font=(FONT_MAIN,11,"bold"),height=19,
                         text_color=TEXT_MUTED,fg_color="transparent",anchor="center")
            label.grid(row=1,column=0,sticky="ew")
            number=ctk.CTkLabel(card,text=f"{value:,}",font=(FONT_MAIN,24,"bold"),height=30,
                         text_color=accent,fg_color="transparent",anchor="center")
            number.grid(row=2,column=0,sticky="ew")
            def open_tile(_event=None,k=key,c=callback):self._switch_tab(k,c)
            for hit in (label,number,card):
                hit.bind("<Button-1>",open_tile,add="+")
            if hasattr(tile,"stroke"):tile.stroke.bind("<Button-1>",open_tile,add="+")
            ctk.CTkButton(card,text="View details",height=18,width=78,corner_radius=5,
                          fg_color="transparent",hover_color=face,text_color=accent,font=(FONT_MAIN,10,"bold"),
                          command=lambda k=key,c=callback:self._switch_tab(k,c)).grid(row=3,column=0)
        self._responsive_cards(cards,tiles,min_width=145)

        # One native canvas replaces dozens of resize-sensitive table widgets.
        # The three action buttons remain real accessible CTk controls.
        data_canvas=tk.Canvas(outer,bg=BG_MAIN,highlightthickness=0,bd=0,height=460)
        data_canvas.grid(row=2,column=0,columnspan=2,sticky="nsew",pady=(0,8))
        if isinstance(data_canvas,tk.Misc):
            view_users=ctk.CTkButton(data_canvas,bg_color=BG_CARD,text="View All",width=68,height=25,corner_radius=6,
                fg_color=glass_palette(0)[0],hover_color=glass_surface(),text_color=glass_palette(0)[1],font=(FONT_MAIN,10,"bold"),command=lambda:self._switch_tab("users",self.show_manage_users))
            view_records=ctk.CTkButton(data_canvas,bg_color=BG_CARD,text="View records",width=96,height=26,corner_radius=8,
                fg_color=glass_palette(0)[0],hover_color=glass_surface(),text_color=glass_palette(0)[1],font=(FONT_MAIN,10,"bold"),command=lambda:self._switch_tab("data",self.show_stored_data))
            view_resets=ctk.CTkButton(data_canvas,bg_color=BG_CARD,text="View Requests",height=24,corner_radius=6,
                fg_color=glass_palette(0)[0],hover_color=glass_surface(),text_color=glass_palette(0)[1],font=(FONT_MAIN,10,"bold"),command=lambda:self._switch_tab("resets",self.show_reset_requests))
            users_win=data_canvas.create_window(0,0,window=view_users,anchor="ne")
            records_win=data_canvas.create_window(0,0,window=view_records,anchor="ne")
            resets_win=data_canvas.create_window(0,0,window=view_resets,anchor="n")
            last=[None];pending=[None];chart_image=[None,None]
            def draw_data(event=None):
                pending[0]=None
                if not data_canvas.winfo_exists():return
                scale=max(.75,min(2.5,float(self._get_widget_scaling())))
                width=data_canvas.winfo_width()/scale
                if width<20 or last[0]==(round(width),scale):return
                last[0]=(round(width),scale);data_canvas.delete("art")
                def xy(x,y):return (round(x*scale),round(y*scale))
                def text(x,y,value,sz=12,bold=False,ink=None,anchor="nw"):
                    return data_canvas.create_text(*xy(x,y),text=str(value),fill=ink or TEXT_DARK,anchor=anchor,
                        font=(FONT_MAIN,-max(8,round(sz*scale)),"bold" if bold else "normal"),tags="art")
                def rect(x,y,w,h,fill,outline="",r=0):
                    x1,y1=xy(x,y);x2,y2=xy(x+w,y+h)
                    if not r:return data_canvas.create_rectangle(x1,y1,x2,y2,fill=fill,outline=outline,tags="art")
                    d=max(1,min(round(r*scale),(x2-x1)//2,(y2-y1)//2))
                    points=(x1+d,y1,x2-d,y1,x2,y1,x2,y1+d,x2,y2-d,x2,y2,x2-d,y2,x1+d,y2,x1,y2,x1,y2-d,x1,y1+d,x1,y1)
                    return data_canvas.create_polygon(points,smooth=True,splinesteps=12,fill=fill,outline=outline,tags="art")
                def move_window(ident,x,y):data_canvas.coords(ident,*xy(x,y));data_canvas.tag_raise(ident)
                narrow=width<680;left=width-2 if narrow else (width-10)*.68;right=width-2 if narrow else width-left-10
                user_rows=stats["recent_users"];analyses=stats["recent_analyses"]
                h_users=68+max(1,len(user_rows))*34+12;h_recent=48+max(1,len(analyses))*33+12
                left_height=h_users+10+h_recent
                rail_x=0 if narrow else left+10;rail_y=left_height+10 if narrow else 0
                h_rail=410+max(1,len(stats["recent_resets"]))*23+min(3,len(user_rows))*23
                rect(1,1,left-2,h_users-2,BG_CARD,glass_border(),12)
                text(16,14,"Recent Users",16,True);move_window(users_win,left-14,12)
                table_x,table_w=14,left-28
                col_widths=(.35,.27,.17,.21);positions=[table_x+7]
                for part in col_widths[:-1]:positions.append(positions[-1]+table_w*part)
                rect(table_x,44,table_w,28,theme_color('#f4f5fc','surface'),r=5)
                for px,label in zip(positions,("NAME","USERNAME","ROLE","STATUS")):text(px,51,label,10,True,TEXT_MUTED)
                for i,u in enumerate(user_rows):
                    y=78+i*34;vals=(u['full_name'],"@"+str(u['username']),str(u['role']).capitalize(),str(u['status']).capitalize())
                    for j in range(3):
                        limit=max(5,int(table_w*col_widths[j]/6.7));v=str(vals[j]);v=v if len(v)<=limit else v[:limit-1]+"…"
                        text(positions[j],y+7,v,11,j==0)
                    active=vals[3]=="Active";badge=theme_color('#e8f8f0','surface') if active else theme_color('#fee2e2','surface');ink=theme_color('#059669','text') if active else theme_color('#dc2626','text')
                    rect(positions[3]-3,y+3,max(36,table_w*.21-10),23,badge,r=5);text(positions[3]+3,y+8,vals[3],10,True,ink)
                if not user_rows:text(16,80,"No recent accounts.",12,False,TEXT_MUTED)
                ry=h_users+10;rect(1,ry,left-2,h_recent,BG_CARD,glass_border(),12)
                text(16,ry+13,"Recent Analyses",16,True);move_window(records_win,left-14,ry+10)
                for i,item in enumerate(analyses):
                    y=ry+49+i*33;title=str(item['title'] or 'Untitled');limit=max(10,int(left*.55/7))
                    text(16,y,title if len(title)<=limit else title[:limit-1]+"…",11,True)
                    detail=f"{item['seq_type']} · {item['length']:,} {'nt' if item['seq_type']=='RNA' else 'bp'} · @{item['username']}";text(left-16,y,detail[:max(10,int(left*.44/5.9))],10,False,TEXT_MUTED,"ne")
                if not analyses:text(16,ry+49,"No analysis records yet.",11,False,TEXT_MUTED)
                rx,yy=rail_x+14,rail_y+16;rect(rail_x+1,rail_y+1,right-2,h_rail-2,BG_CARD,glass_border(),12)
                text(rx,yy,"Workspace Composition",14,True);text(rx,yy+26,"Analysis distribution",11,True,TEXT_MUTED)
                distribution={"DNA":stats["dna"],"RNA":stats["rna"],"Matching":stats["align"]};total=sum(distribution.values());center_x=rail_x+right/2;center_y=yy+105
                if total:
                    size=max(50,round(122*scale))
                    if chart_image[0]!=size:
                        colors={"DNA":theme_color('#485be3','surface'),"RNA":theme_color('#10a681','surface'),"Matching":theme_color('#895ccf','surface')}
                        chart_image[:]=[size,tk.PhotoImage(master=data_canvas,data=self._donut_pixels(distribution,colors,size,4),format="PPM")]
                    data_canvas.create_image(*xy(center_x,center_y),image=chart_image[1],tags="art")
                    text(center_x,center_y-6,f"{total:,}",16,True,anchor="center");text(center_x,center_y+13,"RECORDS",8,True,TEXT_MUTED,"center")
                else:text(center_x,center_y,"No records",12,False,TEXT_MUTED,"center")
                y=yy+174
                for label,k,ink in [("DNA","dna",theme_color('#5262dc','surface')),("RNA","rna",theme_color('#10a681','surface')),("Alignments","align",theme_color('#db4c86','surface'))]:
                    text(rx,y,label,11,True);text(rail_x+right-14,y,stats[k],10,True,TEXT_MUTED,"ne")
                    rect(rx,y+19,right-28,6,theme_color('#eef0f9','surface'),r=3)
                    if stats[k]:rect(rx,y+19,(right-28)*stats[k]/max(1,total),6,ink,r=3)
                    y+=34
                rect(rx,y,right-28,1,glass_border());y+=11;text(rx,y,"Pending Requests",14,True);y+=26
                for item in stats['recent_resets']:
                    text(rx,y,"@"+str(item['username'])[:18],11,True);text(rail_x+right-14,y,"#"+str(item['request_id']),10,False,TEXT_MUTED,"ne");y+=23
                if not stats['recent_resets']:text(rx,y,"No pending requests",11,False,TEXT_MUTED);y+=23
                move_window(resets_win,center_x,y+1);y+=33
                rect(rx,y,right-28,1,glass_border());y+=10;text(rx,y,"Latest accounts",14,True);y+=26
                for item in user_rows[:3]:
                    text(rx,y,str(item['full_name'] or item['username'])[:min(20,max(7,int(right/9)))],10,True);text(rail_x+right-14,y,str(item['status']).capitalize(),9,False,TEXT_MUTED,"ne");y+=23
                # Increase the panel and scroll extent if all pending rows exist.
                full_height=max(left_height,rail_y+max(h_rail,y-rail_y+9))+8
                if abs(int(float(data_canvas.cget("height")))-round(full_height*scale))>1:data_canvas.configure(height=round(full_height*scale))
            def queue_data(event=None):
                if pending[0] is None:pending[0]=data_canvas.after_idle(draw_data)
            def cancel_data(event):
                if event.widget is data_canvas and pending[0] is not None:
                    try:data_canvas.after_cancel(pending[0])
                    except tk.TclError:pass
            data_canvas.bind("<Configure>",queue_data,add="+")
            data_canvas.bind("<Destroy>",cancel_data,add="+")
            def recolor_data():
                data_canvas.configure(bg=BG_MAIN)
                last[0]=None;chart_image[0]=None
                draw_data()
            data_canvas._bioseq_palette_refresh=recolor_data
            queue_data()

    # -------- ADMIN ANALYSIS WORKSPACE --------
    @staticmethod
    def _normalized_sequence(raw, kind=None):
        seq = "".join(str(raw).upper().split())
        if not seq or len(seq) > 100000:
            raise ValueError("Enter a sequence of 1 to 100,000 bases.")
        alphabets = {"DNA": set("ACGT"), "RNA": set("ACGU")}
        if kind:
            valid = set(seq) <= alphabets[kind]
        else:
            valid = any(set(seq) <= a for a in alphabets.values())
        if not valid:
            raise ValueError("Enter valid DNA (A,C,G,T) or RNA (A,C,G,U) bases.")
        return seq

    @staticmethod
    def _complete_orfs(dna):
        records = []
        for sign, strand in (("+", dna), ("-", DNASequence(dna).reverse_complement())):
            for frame in range(3):
                start = None
                for i in range(frame, len(strand)-2, 3):
                    codon = strand[i:i+3]
                    if start is None and codon == "ATG":
                        start = i
                    elif start is not None and codon in ("TAA", "TAG", "TGA"):
                        end = i+3
                        left, right = (start+1,end) if sign=="+" else (len(dna)-end+1,len(dna)-start)
                        records.append((f"{sign}{frame+1}",left,right,end-start,strand[start:end]))
                        start = None
        return sorted(records,key=lambda x:x[3],reverse=True)

    @staticmethod
    def _matching_payload(result):
        a1,a2=result["aligned_seq1"],result["aligned_seq2"]
        return {"aligned1":a1,"aligned2":a2,"score":result["score"],
                "matches":result["matches"],"gaps":result["gaps"],"mismatches":result["mismatches"],
                "similarity":100*result["matches"]/len(a1)}

    @staticmethod
    def _exact_alignment(seq1, seq2):
        return AdminDashboard._matching_payload(SequenceAligner(seq1,seq2,match=2,mismatch=-1,gap=-2).align())

    def _admin_workspace_save(self, data, kind):
        with self.db.transaction() as conn:
            AuthManager._require_admin(conn,self._get_user_field("user_id",None))
            uid=self._get_user_field("user_id",None)
            if kind=="analysis":
                cur=conn.execute("""INSERT INTO sequence_analyses
                    (user_id,title,seq_type,raw_sequence,length,gc_content,at_content,transcribed_rna,protein_seq)
                    VALUES(?,?,?,?,?,?,?,?,?)""",(uid,data["title"],data["type"],data["sequence"],len(data["sequence"]),
                    data["gc"],data["at"],data["transcript"],data["protein"]))
                aid=cur.lastrowid
                for f,start,end,length,seq in data["orfs"]:
                    conn.execute("""INSERT INTO orf_results(analysis_id,frame,start_pos,end_pos,orf_length,orf_sequence)
                        VALUES(?,?,?,?,?,?)""",(aid,f,start,end,length,seq))
            elif kind=="alignment":
                conn.execute("""INSERT INTO alignment_history(user_id,seq1_name,seq1_raw,seq2_name,seq2_raw,
                    aligned_seq1,aligned_seq2,score,matches,mismatches,gaps,similarity_percent)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",(uid,"Sequence 1",data["seq1"],"Sequence 2",data["seq2"],
                    data["aligned1"],data["aligned2"],data["score"],data["matches"],data["mismatches"],data["gaps"],data["similarity"]))
            else:
                raise ValueError("Invalid record type.")
            conn.execute("INSERT INTO activity_logs(user_id,action,details) VALUES(?,?,?)",
                         (uid,"ADMIN_ANALYSIS" if kind=="analysis" else "ADMIN_ALIGNMENT","Admin saved a "+kind+" record."))

    @staticmethod
    def _metric_columns(width,count,min_width):
        columns=max(1,min(count,int(max(1,width)//min_width)))
        if columns>2 and count%columns==1 and count>columns:columns-=1
        return columns

    def _responsive_cards(self,row,tiles,min_width=155):
        last=[0]
        def arrange(event=None):
            if not row.winfo_exists():return
            scale=max(.5,float(row._get_widget_scaling()))
            width=row.winfo_width()/scale
            count=len(tiles)
            columns=count if width<20 else self._metric_columns(width,count,min_width)
            if columns==last[0]:return
            last[0]=columns
            for i in range(count):
                row.grid_columnconfigure(i,weight=1 if i<columns else 0,uniform="metric" if i<columns else "")
            for i,tile in enumerate(tiles):
                tile.grid(row=i//columns,column=i%columns,sticky="ew",padx=3,pady=3)
        tk.Misc.bind(row,"<Configure>",arrange,add="+")
        arrange()

    def _responsive_pair(self,row,first,second,min_width=720,weights=(5,3),base_row=0):
        """Keep paired panels side by side at normal widths; stack at narrow/high-DPI widths."""
        state=[None]
        def arrange(event=None):
            if not row.winfo_exists():return
            scale=max(.5,float(row._get_widget_scaling()))
            width=row.winfo_width()/scale
            narrow=width>=20 and width<min_width
            if state[0] is narrow:return
            state[0]=narrow
            if narrow:
                row.grid_columnconfigure(0,weight=1,uniform="")
                row.grid_columnconfigure(1,weight=0,uniform="")
                first.grid(row=base_row,column=0,sticky="new",padx=0,pady=(0,8))
                second.grid(row=base_row+1,column=0,sticky="new",padx=0,pady=(0,8))
            else:
                row.grid_columnconfigure(0,weight=weights[0],uniform="paired")
                row.grid_columnconfigure(1,weight=weights[1],uniform="paired")
                first.grid(row=base_row,column=0,sticky="nsew",padx=(0,6),pady=(0,8))
                second.grid(row=base_row,column=1,sticky="nsew",padx=(6,0),pady=(0,8))
        tk.Misc.bind(row,"<Configure>",arrange,add="+")
        arrange()

    def _responsive_actions(self,row,info,controls,min_width=640,avatar=None):
        """Keep row controls reachable without clipping the final action."""
        state=[None]
        def arrange(event=None):
            if not row.winfo_exists():return
            scale=max(.5,float(row._get_widget_scaling()))
            width=row.winfo_width()/scale
            narrow=width>=20 and width<min_width
            if state[0] is narrow:return
            state[0]=narrow
            col=1 if avatar is not None else 0
            row.grid_columnconfigure(col,weight=1)
            row.grid_columnconfigure(col+1,weight=0)
            if avatar is not None:avatar.grid(row=0,column=0,sticky="w",padx=(12,0),pady=6)
            info.grid(row=0,column=col,columnspan=2 if narrow else 1,sticky="ew",padx=10,pady=6)
            controls.grid(row=1 if narrow else 0,column=col if narrow else col+1,
                          columnspan=2 if narrow else 1,sticky="w" if narrow else "e",padx=10,pady=(0,6) if narrow else 6)
        tk.Misc.bind(row,"<Configure>",arrange,add="+")
        arrange()

    def _workspace_metrics(self,parent,items):
        row=ctk.CTkFrame(parent,fg_color=BG_MAIN,bg_color=BG_MAIN,corner_radius=0)
        row.pack(fill="x",pady=(0,10))
        tiles=[]
        for index,(title,value,color) in enumerate(items):
            face,accent=glass_palette(index)
            tile=GlowMetric(row,width=146,height=91,surface=face)
            tiles.append(tile)
            box=tile.body
            box.grid_columnconfigure(0,weight=1)
            box.grid_rowconfigure(0,weight=1);box.grid_rowconfigure(3,weight=1)
            ctk.CTkLabel(box,text=title,font=(FONT_MAIN,11,"bold"),height=19,
                         text_color=TEXT_MUTED,anchor="center").grid(row=1,column=0,sticky="ew")
            ctk.CTkLabel(box,text=str(value),font=(FONT_MAIN,21,"bold"),height=30,
                         text_color=accent,anchor="center").grid(row=2,column=0,sticky="ew")
        self._responsive_cards(row,tiles,min_width=134)
        return row

    def _workspace_text(self,parent,title,value,height=64):
        card=self.make_card(parent);card.pack(fill="x",pady=(0,8))
        ctk.CTkLabel(card,text=title,font=(FONT_MAIN,13,"bold"),text_color=TEXT_DARK).pack(anchor="w",padx=15,pady=(10,5))
        text=ctk.CTkTextbox(card,height=height,corner_radius=8,fg_color=theme_color('#f5f6fc', 'surface'),font=("Consolas",11),wrap="word")
        text.pack(fill="x",padx=12,pady=(0,10));text.insert("1.0",value or "—");text.configure(state="disabled")

    def _copy_sequence(self, value):
        self.clipboard_clear()
        self.clipboard_append(str(value))

    def _show_full_sequence(self, title, sequence):
        win=ctk.CTkToplevel(self)
        win.title(title);win.geometry("660x390");win.configure(fg_color=BG_MAIN)
        win.transient(self.winfo_toplevel());win.grab_set()
        card=self.make_card(win);card.pack(fill="both",expand=True,padx=16,pady=16)
        ctk.CTkLabel(card,text=title,font=(FONT_MAIN,17,"bold"),text_color=TEXT_DARK).pack(anchor="w",padx=14,pady=(14,6))
        ctk.CTkLabel(card,text=f"{len(sequence)} characters",font=(FONT_MAIN,11),text_color=TEXT_MUTED).pack(anchor="w",padx=14,pady=(0,8))
        box=ctk.CTkTextbox(card,fg_color=theme_color('#f4f5fc', 'surface'),font=("Consolas",13),wrap="word")
        box.pack(fill="both",expand=True,padx=14,pady=(0,12));box.insert("1.0",sequence or "—");box.configure(state="disabled")
        ctk.CTkButton(card,text="Copy sequence",width=125,height=32,corner_radius=8,fg_color=BLUE_PRIMARY,
                      hover_color=BLUE_HOVER,command=lambda:self._copy_sequence(sequence)).pack(side="left",padx=14,pady=(0,12))
        ctk.CTkButton(card,text="Close",width=82,height=32,corner_radius=8,command=win.destroy).pack(side="right",padx=14,pady=(0,12))

    @staticmethod
    def _donut_pixels(counts,colors,size=168,samples=4):
        return fast_donut_pixels(tuple(counts.items()),tuple((key,current_color(value)) for key,value in colors.items()),int(size),int(samples),theme_color('#ffffff','surface'))

    def _smooth_donut(self, parent, counts, colors, total, logical_size=168, center_label="BASES"):
        try:
            scale=max(1.0,min(2.4,float(self._get_widget_scaling())))
        except (AttributeError,TypeError,ValueError):
            scale=1.0
        size=round(logical_size*scale)
        chart=tk.Canvas(parent,width=size,height=size,bg=BG_CARD,highlightthickness=0)
        chart.pack(pady=(2,5))
        # Render at the actual physical pixel size, with sixteen subpixel samples.
        photo=tk.PhotoImage(master=chart,data=self._donut_pixels(counts,colors,size,4),format="PPM")
        chart._bioseq_photo=photo  # keep reference for the lifetime of the canvas
        chart.create_image(size/2,size/2,image=photo)
        main_text=chart.create_text(size/2,size*.42,text=f"{total:,}",font=(FONT_MAIN,16,"bold"),fill=TEXT_DARK)
        caption_text=chart.create_text(size/2,size*.62,text=center_label,font=(FONT_MAIN,8,"bold"),fill=TEXT_MUTED)
        def recolor_chart():
            chart.configure(bg=BG_CARD)
            photo.configure(data=self._donut_pixels(counts,colors,size,4),format="PPM")
            chart.itemconfigure(main_text,fill=TEXT_DARK)
            chart.itemconfigure(caption_text,fill=TEXT_MUTED)
        chart._bioseq_palette_refresh=recolor_chart
        return chart

    @staticmethod
    def _cross_type_alignment(seq1, seq2):
        # The shared core normalizes T/U for scoring while retaining each
        # original alphabet in the resulting aligned sequences.
        return AdminDashboard._exact_alignment(seq1,seq2)

    @staticmethod
    def _analysis_export_payload(d):
        data={"title":d["title"],"seq_type":d["type"],"length":len(d["sequence"]),
              "gc_content":round(d["gc"],4),"at_content":round(d["at"],4),
              "raw_sequence":d["sequence"],"reverse_complement":d["reverse"],
              "transcribed_rna":d["transcript"],"protein_seq":d["protein"]}
        orfs=[dict(frame=f,start=start,end=end,length=length,sequence=seq)
              for f,start,end,length,seq in d["orfs"]]
        return data,orfs

    @staticmethod
    def _matching_export_payload(d):
        return {"seq1_name":"Sequence 1 ("+d["type1"]+")","seq2_name":"Sequence 2 ("+d["type2"]+")",
                "score":d["score"],"matches":d["matches"],"mismatches":d["mismatches"],"gaps":d["gaps"],
                "similarity_percent":round(d["similarity"],4),"aligned_seq1":d["aligned1"],"aligned_seq2":d["aligned2"]}

    def _export_analysis_result(self,d):
        path=filedialog.asksaveasfilename(parent=self,title="Export analysis report",defaultextension=".pdf",
             initialfile="BioSeq_Analysis.pdf",filetypes=[("PDF report","*.pdf"),("Text report","*.txt"),
                 ("CSV report","*.csv"),("FASTA sequence","*.fasta")])
        if not path:return
        data,orfs=self._analysis_export_payload(d)
        try:
            ext=Path(path).suffix.lower()
            if ext in (".fa",".fasta"):export_analysis_fasta(path,data["title"],data["raw_sequence"])
            elif ext==".txt":export_analysis_txt(path,data,orfs)
            elif ext==".csv":export_analysis_csv(path,data,orfs)
            elif ext==".pdf":export_analysis_pdf(path,data,orfs)
            else:raise ValueError("Choose PDF, TXT, CSV or FASTA.")
        except Exception as error:messagebox.showerror("Export failed",str(error),parent=self);return
        messagebox.showinfo("Export complete","Analysis report saved.",parent=self)

    def _export_matching_result(self,d):
        path=filedialog.asksaveasfilename(parent=self,title="Export alignment report",defaultextension=".txt",
             initialfile="BioSeq_Alignment.txt",filetypes=[("Text report","*.txt"),("CSV report","*.csv")])
        if not path:return
        try:
            payload=self._matching_export_payload(d)
            if Path(path).suffix.lower()==".csv":export_alignment_csv(path,payload)
            elif Path(path).suffix.lower()==".txt":export_alignment_txt(path,payload)
            else:raise ValueError("Choose TXT or CSV.")
        except Exception as error:messagebox.showerror("Export failed",str(error),parent=self);return
        messagebox.showinfo("Export complete","Alignment report saved.",parent=self)

    def _render_admin_analysis(self, parent, d):
        for child in parent.winfo_children():
            child.destroy()
        seq=d["sequence"];typ=d["type"];n=len(seq)
        banner=ctk.CTkFrame(parent,fg_color=BLUE_PRIMARY,corner_radius=12)
        banner.pack(fill="x",pady=(0,10))
        ctk.CTkLabel(banner,text="Analysis result  /  "+d["title"][:45],font=(FONT_MAIN,15,"bold"),
                     text_color=theme_color('#ffffff', 'text')).pack(side="left",padx=15,pady=12)
        ctk.CTkLabel(banner,text="SAVED TO STORED DATA",font=(FONT_MAIN,10,"bold"),
                     fg_color=theme_color('#d9fbe9', 'surface'),text_color=theme_color('#047857', 'text'),corner_radius=6,height=24).pack(
                         side="right",padx=14,pady=10)
        ctk.CTkButton(banner,text="Export report",width=108,height=26,corner_radius=8,fg_color=glass_palette(0)[0],
                      hover_color=glass_surface(),text_color=glass_palette(0)[1],font=(FONT_MAIN,11,"bold"),
                      command=lambda:self._export_analysis_result(d)).pack(side="right",padx=(4,8))
        unit="nt" if typ=="RNA" else "bp"
        self._workspace_metrics(parent,[("TYPE",typ,BLUE_PRIMARY),("LENGTH",f"{n:,} {unit}",TEXT_DARK),
             ("GC CONTENT",f"{d['gc']:.2f}%",theme_color('#059669', 'surface')),("AT/AU CONTENT",f"{d['at']:.2f}%",theme_color('#db2777', 'surface'))])
        ctk.CTkFrame(parent,height=1,fg_color=glass_border()).pack(fill="x",padx=5,pady=(2,12))
        middle=ctk.CTkFrame(parent,fg_color="transparent")
        middle.pack(fill="x",pady=(0,10))
        middle.grid_columnconfigure(0,weight=5,uniform="result")
        middle.grid_columnconfigure(1,weight=6,uniform="result")

        # Original BioSeq-inspired pie/donut chart using the actual base proportions.
        composition=self.make_card(middle)
        composition.grid(row=0,column=0,sticky="nsew",padx=(0,6))
        ctk.CTkLabel(composition,text="Base Composition",height=23,font=(FONT_MAIN,15,"bold"),
                     text_color=TEXT_DARK).pack(anchor="w",padx=16,pady=(12,2))
        ctk.CTkLabel(composition,text="Distribution of individual bases",height=20,font=(FONT_MAIN,11),
                     text_color=TEXT_MUTED).pack(anchor="w",padx=16,pady=(0,5))
        bases=("A","T","G","C") if typ=="DNA" else ("A","U","G","C")
        colors={"A":theme_color('#10a981', 'surface'),"T":theme_color('#ef6262', 'surface'),"U":theme_color('#f1a43b', 'surface'),"G":theme_color('#8a66dc', 'surface'),"C":theme_color('#5262dc', 'surface')}
        counts={base:seq.count(base) for base in bases}
        chart_row=ctk.CTkFrame(composition,fg_color="transparent")
        chart_row.pack(fill="x",padx=8,pady=(6,9))
        chart_area=ctk.CTkFrame(chart_row,fg_color="transparent")
        chart_area.pack(side="left",anchor="n",padx=(2,6),pady=(6,0))
        self._smooth_donut(chart_area,counts,colors,n,logical_size=142)
        legend=ctk.CTkFrame(chart_row,fg_color="transparent")
        legend.pack(side="left",fill="both",expand=True,padx=(0,7),pady=4)
        for base in bases:
            pct=counts[base]*100/n
            row=ctk.CTkFrame(legend,fg_color="transparent");row.pack(fill="x",pady=(3,0))
            dot=ctk.CTkFrame(row,width=8,height=8,corner_radius=4,fg_color=colors[base]);dot.pack(side="left",padx=(0,7))
            ctk.CTkLabel(row,text=f"Base {base}",font=(FONT_MAIN,11,"bold"),text_color=TEXT_DARK).pack(side="left")
            ctk.CTkLabel(row,text=f"{counts[base]:,}   |   {pct:.1f}%",font=(FONT_MAIN,11),text_color=TEXT_MUTED).pack(side="right")
            progress=ctk.CTkProgressBar(legend,height=5,corner_radius=3,fg_color=theme_color('#edf0f8', 'surface'),progress_color=colors[base])
            progress.pack(fill="x",pady=(1,4));progress.set(pct/100)

        transform=self.make_card(middle)
        transform.grid(row=0,column=1,sticky="nsew",padx=(6,0))
        self._responsive_pair(middle,composition,transform,min_width=735,weights=(5,6))
        ctk.CTkLabel(transform,text="Transcription & Translation",height=23,font=(FONT_MAIN,15,"bold"),
                     text_color=TEXT_DARK).pack(anchor="w",padx=16,pady=(12,2))
        ctk.CTkLabel(transform,text="Review and copy your generated sequences",height=20,font=(FONT_MAIN,11),
                     text_color=TEXT_MUTED).pack(anchor="w",padx=16,pady=(0,7))
        for label,value,accent,tint in [
             ("Reverse Complement",d["reverse"],glass_palette(0)[1],glass_palette(0)[0]),
             ("RNA Transcript",d["transcript"],glass_palette(1)[1],glass_palette(1)[0]),
             ("Protein Translation",d["protein"],glass_palette(2)[1],glass_palette(2)[0])]:
            tile=ctk.CTkFrame(transform,fg_color=tint,corner_radius=10)
            tile.pack(fill="x",padx=12,pady=(0,8))
            bar=ctk.CTkFrame(tile,fg_color="transparent");bar.pack(fill="x",padx=10,pady=(4,1))
            ctk.CTkLabel(bar,text=label,height=21,font=(FONT_MAIN,12,"bold"),text_color=accent).pack(side="left")
            ctk.CTkButton(bar,text="View",width=43,height=23,corner_radius=6,fg_color=BG_CARD,
                          hover_color=theme_color('#e5e7eb', 'surface'),text_color=accent,font=(FONT_MAIN,10,"bold"),
                          command=lambda t=label,v=value:self._show_full_sequence(t,v)).pack(side="right",padx=(4,0))
            ctk.CTkButton(bar,text="Copy",width=44,height=23,corner_radius=6,fg_color=BG_CARD,
                          hover_color=theme_color('#e5e7eb', 'surface'),text_color=accent,font=(FONT_MAIN,10,"bold"),
                          command=lambda v=value:self._copy_sequence(v)).pack(side="right")
            preview=str(value or "No translated protein")
            if len(preview)>72:preview=preview[:72]+"…"
            ctk.CTkLabel(tile,text=preview,height=20,font=("Consolas",11,"bold"),text_color=TEXT_DARK,
                         wraplength=260,anchor="w",justify="left").pack(fill="x",padx=10,pady=(3,3))
            ctk.CTkLabel(tile,text=f"{len(value):,} characters",height=16,font=(FONT_MAIN,10),text_color=TEXT_MUTED).pack(anchor="w",padx=10,pady=(0,5))

        orf_card=self.make_card(parent);orf_card.pack(fill="x",pady=(0,10))
        top=ctk.CTkFrame(orf_card,fg_color="transparent");top.pack(fill="x",padx=15,pady=(12,7))
        ctk.CTkLabel(top,text="6-Frame ORF Analysis",font=(FONT_MAIN,15,"bold"),text_color=TEXT_DARK).pack(side="left")
        ctk.CTkLabel(top,text=f"  {len(d['orfs']):,} found  ",fg_color=theme_color('#edf0ff', 'surface'),corner_radius=6,
                     text_color=theme_color('#485be3', 'text'),font=(FONT_MAIN,11,"bold"),height=23).pack(side="right")
        ctk.CTkLabel(orf_card,text="Complete start-to-stop ORFs · 1-based inclusive positions · standard code",font=(FONT_MAIN,10),text_color=TEXT_MUTED,wraplength=520,justify="left").pack(anchor="w",padx=15,pady=(0,6))
        render_orf_table(orf_card,d["orfs"],unit,FONT_MAIN,TEXT_DARK,TEXT_MUTED,self._show_full_sequence)

    @staged_page
    def show_sequence_analysis(self):
        self.clear_content()
        outer=ctk.CTkScrollableFrame(self.content,fg_color=BG_MAIN,corner_radius=0, scrollbar_button_color=glass_border(), scrollbar_button_hover_color=theme_color('#cbd5e1','border'))
        outer.pack(fill="both",expand=True)
        input_card=self.make_card(outer);input_card.pack(fill="x",pady=(0,10))
        header=ctk.CTkFrame(input_card,fg_color="transparent");header.pack(fill="x",padx=16,pady=(14,8))
        ctk.CTkLabel(header,text="Analyze DNA / RNA",font=(FONT_MAIN,17,"bold"),text_color=TEXT_DARK).pack(side="left")
        kind=ctk.StringVar(value="DNA")
        ctk.CTkOptionMenu(header,variable=kind,values=["Auto","DNA","RNA"],width=112,fg_color=BLUE_PRIMARY,
                          button_color=BLUE_HOVER,command=lambda _value:update_live()).pack(side="right")
        title=ctk.CTkEntry(input_card,placeholder_text="Sequence name",height=34,border_color=glass_border(),fg_color=glass_surface(),text_color=TEXT_DARK,placeholder_text_color=TEXT_MUTED)
        title.pack(fill="x",padx=16,pady=(0,8))
        raw=ctk.CTkTextbox(input_card,height=94,fg_color=theme_color('#f5f6fc', 'surface'),border_width=1,border_color=BORDER_SOFT,font=("Consolas",13))
        raw.pack(fill="x",padx=16,pady=(0,8))
        controls=ctk.CTkFrame(input_card,fg_color="transparent");controls.pack(fill="x",padx=16,pady=(0,14))
        live=ctk.CTkLabel(controls,text="0 nucleotides",font=(FONT_MAIN,11),text_color=TEXT_MUTED)
        live.pack(side="right",padx=4)
        def update_live(event=None):
            seq="".join(raw.get("1.0","end").upper().split())
            try:
                _,_,changed=resolve_analysis_sequence(seq,kind.get())
                suffix=" · Convert on analyze" if changed else " · Ready"
                valid=True
            except ValueError:
                suffix=" · Choose type" if seq and set(seq)<=set("ACGTU") and len(seq)<=100000 else " · Check sequence" if seq else ""
                valid=False
            live.configure(text=f"{len(seq):,} nucleotides"+suffix,
                           text_color=TEXT_MUTED if not seq or valid else theme_color('#dc2626','text'))
        raw.bind("<KeyRelease>",update_live,add="+");raw.bind("<FocusOut>",update_live,add="+")
        results=ctk.CTkFrame(outer,fg_color="transparent");results.pack(fill="both",expand=True)
        last=[None];compact=[None]
        def edit_input():
            if compact[0] is not None:
                compact[0].destroy();compact[0]=None
                input_card.pack(fill="x",pady=(0,10),before=results)
                outer._parent_canvas.yview_moveto(0)
        def collapse_input(data):
            if compact[0] is not None:return
            input_card.pack_forget()
            box=self.make_card(outer);compact[0]=box
            box.pack(fill="x",pady=(0,10),before=results)
            ctk.CTkLabel(box,text=data["title"][:48]+"  ·  "+data["type"]+f"  ·  {len(data['sequence']):,} {'nt' if data['type']=='RNA' else 'bp'}",
                         font=(FONT_MAIN,13,"bold"),text_color=TEXT_DARK,anchor="w",wraplength=420).pack(side="left",padx=15,pady=9)
            ctk.CTkButton(box,text="Edit input",width=94,height=30,corner_radius=8,fg_color=glass_palette(0)[0],
                          hover_color=glass_surface(),text_color=glass_palette(0)[1],command=edit_input).pack(side="right",padx=12,pady=7)
            outer._parent_canvas.yview_moveto(0)
        def load():
            path=filedialog.askopenfilename(parent=self,filetypes=[("Sequence files","*.txt *.fa *.fasta *.csv")])
            if not path:return
            try:
                ok,message,seq=read_sequence_file(path,allow_mixed=True)
                if not ok:raise ValueError(message)
                detected=detect_sequence_type(seq)
                kind.set(detected if detected in ("DNA","RNA") else "Auto")
                raw.delete("1.0","end");raw.insert("1.0",seq);update_live()
            except Exception as e:messagebox.showerror("Import failed",str(e))
        def run():
            try:
                seq,typ,changed=resolve_analysis_sequence(raw.get("1.0","end"),kind.get())
                if changed:
                    old,new=("U","T") if typ=="DNA" else ("T","U")
                    if not messagebox.askyesno("Confirm conversion",f"Analyze as {typ} by replacing {changed:,} {old} with {new}? The input and saved result will use the converted sequence.",parent=self):
                        return
                    raw.delete("1.0","end");raw.insert("1.0",seq);update_live()
                dna=seq.replace("U","T");rna=seq.replace("T","U")
                gc=100*(seq.count("G")+seq.count("C"))/len(seq)
                rev=DNASequence(dna).reverse_complement()
                if typ=="RNA":rev=rev.replace("T","U")
                orfs=self._complete_orfs(dna)
                if typ=="RNA":orfs=[(f,a,b,n,v.replace("T","U")) for f,a,b,n,v in orfs]
                d={"title":title.get().strip() or "Untitled Sequence","type":typ,"sequence":seq,"gc":gc,"at":100-gc,
                   "transcript":rna,"protein":RNASequence(rna).translate(),"reverse":rev,"orfs":orfs}
                self._admin_workspace_save(d,"analysis")
            except Exception as e:
                messagebox.showerror("Analysis failed",str(e));return
            last[0]=d
            self._render_admin_analysis(results,d)
            collapse_input(d)
        def capture():return (title.get(),raw.get("1.0","end-1c"),kind.get(),last[0],compact[0] is not None)
        def restore(state):
            label,text,seq_kind,data=state[:4]
            collapsed=state[4] if len(state)>4 else data is not None
            title.delete(0,"end")
            if label:title.insert(0,label)
            raw.delete("1.0","end");raw.insert("1.0",text);kind.set(seq_kind);update_live()
            last[0]=data
            if data is not None:
                self._render_admin_analysis(results,data)
                if collapsed:collapse_input(data)
                else:edit_input()
            else:
                edit_input()
                for widget in results.winfo_children():widget.destroy()
        self._capture_state=capture;self._restore_state=restore
        ctk.CTkButton(controls,text="Import Sequence",width=126,height=32,corner_radius=8,fg_color=theme_color('#e9ebff', 'surface'),
                      hover_color=theme_color('#dce1ff', 'surface'),text_color=theme_color('#485be3', 'text'),command=load).pack(side="left",padx=(0,7))
        ctk.CTkButton(controls,text="Analyze Sequence",width=138,height=32,corner_radius=8,fg_color=BLUE_PRIMARY,
                      hover_color=BLUE_HOVER,command=run).pack(side="left")
        def clear_draft():
            if raw.get("1.0","end-1c").strip() and not messagebox.askyesno("Clear draft","Clear this draft and result view? Saved records are not deleted.",parent=self):return
            restore(("","","DNA",None,False))
        ctk.CTkButton(controls,text="Clear draft",width=88,height=32,corner_radius=8,fg_color=glass_surface(),
                     hover_color=glass_palette(0)[0],text_color=TEXT_MUTED,command=clear_draft).pack(side="left",padx=(7,0))
        def run_shortcut(_event):run();return "break"
        raw.bind("<Control-Return>",run_shortcut,add="+")

    @staged_page
    def show_sequence_matching(self):
        self.clear_content()
        owner_page=self.content
        outer=ctk.CTkScrollableFrame(self.content,fg_color=BG_MAIN,corner_radius=0, scrollbar_button_color=glass_border(), scrollbar_button_hover_color=theme_color('#cbd5e1','border'))
        outer.pack(fill="both",expand=True)
        ctk.CTkLabel(outer,text="DNA & RNA sequence matching",font=(FONT_MAIN,15,"bold"),text_color=TEXT_DARK).pack(anchor="w",padx=3,pady=(0,6))
        inputs=ctk.CTkFrame(outer,fg_color="transparent");inputs.pack(fill="x",pady=(0,8))
        inputs.grid_columnconfigure(0,weight=1,uniform="seq");inputs.grid_columnconfigure(1,weight=1,uniform="seq")
        entries=[];types=[];updates=[];last=[None]
        def detected(raw):
            seq="".join(str(raw).upper().split())
            if not seq:return "AUTO"
            if set(seq)<=set("ACG"):return "DNA/RNA"
            if set(seq)<=set("ACGT"):return "DNA"
            if set(seq)<=set("ACGU"):return "RNA"
            return "INVALID"
        for i in range(2):
            card=self.make_card(inputs)
            card.grid(row=0,column=i,sticky="nsew",padx=(0 if i==0 else 5,0 if i==1 else 5))
            head=ctk.CTkFrame(card,fg_color="transparent");head.pack(fill="x",padx=13,pady=(10,6))
            block=ctk.CTkFrame(head,fg_color="transparent");block.pack(side="left")
            ctk.CTkLabel(block,text=f"Sequence {i+1:02d}",font=(FONT_MAIN,14,"bold"),text_color=TEXT_DARK).pack(anchor="w")
            count=ctk.CTkLabel(block,text="0 nucleotides",font=(FONT_MAIN,10),text_color=TEXT_MUTED);count.pack(anchor="w")
            kind=ctk.CTkLabel(head,text="  AUTO  ",height=24,corner_radius=6,fg_color=theme_color('#edf0ff', 'surface'),text_color=theme_color('#485be3', 'text'),
                              font=(FONT_MAIN,10,"bold"));kind.pack(side="right")
            box=ctk.CTkTextbox(card,height=67,fg_color=theme_color('#f5f6fa', 'surface'),border_width=1,border_color=BORDER_SOFT,
                               corner_radius=9,font=("Consolas",13))
            box.pack(fill="x",padx=13,pady=(0,12));entries.append(box);types.append(kind)
            def update(event=None,b=box,c=count,k=kind,typ=detected):
                raw=b.get("1.0","end");seq="".join(raw.split())
                c.configure(text=f"{len(seq)} nucleotides");tag=typ(raw)
                k.configure(text=f"  {tag}  ",fg_color=theme_color('#fcecf0', 'surface') if tag=="INVALID" else theme_color('#e6f7ef', 'surface') if tag=="RNA" else theme_color('#edf0ff', 'surface'),
                            text_color=theme_color('#bf4b64', 'text') if tag=="INVALID" else theme_color('#0c947d', 'text') if tag=="RNA" else theme_color('#485be3', 'text'))
            updates.append(update)
            box.bind("<KeyRelease>",update,add="+")
            box.bind("<FocusOut>",update,add="+")
        bar=ctk.CTkFrame(outer,fg_color=BG_MAIN,bg_color=BG_MAIN,corner_radius=0)
        bar.pack(fill="x",pady=(0,9));bar.grid_columnconfigure(0,weight=1)
        ctk.CTkLabel(bar,text="DNA-DNA, RNA-RNA and DNA-RNA supported. T/U equivalent in scoring.",width=395,
                     font=(FONT_MAIN,11),text_color=TEXT_MUTED,anchor="w").grid(row=0,column=0,sticky="ew",padx=3)
        results=ctk.CTkFrame(outer,fg_color="transparent");results.pack(fill="both",expand=True)
        progress=ctk.CTkLabel(bar,text="",font=(FONT_MAIN,11,"bold"),text_color=TEXT_MUTED)
        progress.grid(row=0,column=1,padx=4)
        def run():
            try:
                s1,s2=[self._normalized_sequence(b.get("1.0","end")) for b in entries]
                if (len(s1)+1)*(len(s2)+1)>4000000:raise ValueError("Alignment is too large (maximum 4 million matrix cells).")
            except Exception as error:messagebox.showerror("Matching failed",str(error),parent=self);return
            self._busy_alignment=True;button.configure(state="disabled");progress.configure(text="Calculating…")
            out=queue.Queue(maxsize=1);job=[None];cancel=threading.Event()
            type1,type2=detected(s1),detected(s2)
            def compute():
                try:
                    data=self._matching_payload(align_off_ui(s1,s2,cancel=cancel))
                    data.update(seq1=s1,seq2=s2,type1=type1,type2=type2)
                    out.put((data,None))
                except Exception as error:out.put((None,str(error)))
            def schedule_poll():job[0]=results.after(25,poll)
            def cancel_poll(event):
                if event.widget is results:
                    cancel.set()
                    if job[0] is not None:
                        try:results.after_cancel(job[0])
                        except tk.TclError:pass
                        job[0]=None
            destroy_binding=tk.Misc.bind(results,"<Destroy>",cancel_poll,add="+")
            def poll():
                job[0]=None
                try:
                    if not results.winfo_exists():return
                    try:data,error=out.get_nowait()
                    except queue.Empty:schedule_poll();return
                    if destroy_binding:
                        try:tk.Misc.unbind(results,"<Destroy>",destroy_binding)
                        except tk.TclError:pass
                    self._busy_alignment=False;button.configure(state="normal");progress.configure(text="")
                    if error:messagebox.showerror("Matching failed",error,parent=self);return
                    self._admin_workspace_save(data,"alignment")
                    last[0]=data
                    if self.content is owner_page:self._render_matching(results,data)
                    else:owner_page._bioseq_pending_render=lambda:self._render_matching(results,data)
                    refresh_dashboard_if_visible(self)
                except tk.TclError:return
                except Exception as error:messagebox.showerror("Matching failed",str(error),parent=self)
            threading.Thread(target=compute,daemon=True).start()
            schedule_poll()
        button=ctk.CTkButton(bar,text="Run matching",width=134,height=34,corner_radius=8,fg_color=BLUE_PRIMARY,
                      hover_color=BLUE_HOVER,command=run)
        button.grid(row=0,column=2,padx=3,pady=2,sticky="e")
        def capture():return ([b.get("1.0","end-1c") for b in entries],last[0])
        def restore(state):
            values,data=state
            for box,value,update in zip(entries,values,updates):
                box.delete("1.0","end");box.insert("1.0",value);update()
            last[0]=data
            if data is not None:self._render_matching(results,data)
            else:
                for widget in results.winfo_children():widget.destroy()
        self._capture_state=capture;self._restore_state=restore
        def clear_matching():
            if getattr(self,"_busy_alignment",False):return
            if any(b.get("1.0","end-1c").strip() for b in entries) and not messagebox.askyesno("Clear draft","Clear both sequences and the result view? Saved records are not deleted.",parent=self):return
            owner_page._bioseq_pending_render=None;restore((["",""],None))
        ctk.CTkButton(bar,text="Clear",width=58,height=34,corner_radius=8,fg_color=glass_surface(),hover_color=glass_palette(0)[0],text_color=TEXT_MUTED,command=clear_matching).grid(row=0,column=3,padx=(3,0))
        def align_shortcut(_event):
            if not getattr(self,"_busy_alignment",False):run()
            return "break"
        for box in entries:box.bind("<Control-Return>",align_shortcut,add="+")

    @staticmethod
    def _alignment_overview_bins(first,second,limit=100):
        length=len(first)
        if not length or length!=len(second):return []
        count=min(length,max(1,int(limit)));result=[]
        for i in range(count):
            start=i*length//count;end=(i+1)*length//count
            match=gap=0
            for x,y in zip(first[start:end],second[start:end]):
                if "-" in (x,y):gap+=1
                elif x.replace("U","T")==y.replace("U","T"):match+=1
            result.append((start,end,match,end-start-match-gap,gap))
        return result

    def _render_matching(self,parent,d,saved_location="Stored Data"):
        for child in parent.winfo_children():child.destroy()
        self._workspace_metrics(parent,[("SIMILARITY",f"{d['similarity']:.2f}%",theme_color('#059669', 'surface')),("SCORE",d["score"],BLUE_PRIMARY),
            ("MATCHES",d["matches"],theme_color('#059669', 'surface')),("MISMATCHES",d["mismatches"],theme_color('#bf4b64', 'surface')),("GAPS",d["gaps"],theme_color('#b47824', 'surface'))])
        card=self.make_card(parent);card.pack(fill="both",expand=True,pady=(0,8))
        head=ctk.CTkFrame(card,fg_color="transparent");head.pack(fill="x",padx=16,pady=(12,5))
        text=ctk.CTkFrame(head,fg_color="transparent");text.pack(side="left",fill="x",expand=True)
        length=len(d["aligned1"])
        ctk.CTkLabel(text,text="Visual alignment",font=(FONT_MAIN,16,"bold"),text_color=TEXT_DARK).pack(anchor="w")
        ctk.CTkLabel(text,text=f"{length:,} aligned positions · original alphabets retained",font=(FONT_MAIN,11),text_color=TEXT_MUTED).pack(anchor="w")
        legend=ctk.CTkFrame(head,fg_color="transparent");legend.pack(side="right")
        for label in ("Match","Mismatch","Gap"):
            bg,fg,_border=alignment_colors(label)
            ctk.CTkLabel(legend,text=f"  {label}  ",height=23,corner_radius=6,fg_color=bg,text_color=fg,
                         font=(FONT_MAIN,10,"bold")).pack(side="left",padx=3)
        ctk.CTkLabel(card,text="Alignment overview · click a position to jump",font=(FONT_MAIN,11),
                     text_color=TEXT_MUTED,anchor="w").pack(anchor="w",padx=16,pady=(5,1))
        map_canvas=tk.Canvas(card,height=20,background=BG_CARD,highlightthickness=0,bd=0)
        map_canvas.pack(fill="x",padx=16,pady=(0,8))
        # One native canvas replaces hundreds of per-base CTk frames/labels.
        # The displayed chunk reflows to the actual viewport without rebuilding
        # the workspace, so resizing a result is cheap even for long alignments.
        viewport=tk.Canvas(card,bg=BG_CARD,highlightthickness=0,bd=0,height=112)
        viewport.pack(fill="x",padx=13,pady=(3,8))
        try:available=self.content.winfo_width()
        except Exception:available=900
        columns=min(18,max(6,(int(available)-130)//36))
        layout=[columns,columns*2,max(1,(length+columns*2-1)//(columns*2))]
        page=[0];highlight=[-1]
        bottom=ctk.CTkFrame(card,fg_color="transparent");bottom.pack(fill="x",padx=14,pady=(0,11))
        page_label=ctk.CTkLabel(bottom,text="",font=(FONT_MAIN,11),text_color=TEXT_MUTED)
        page_label.pack(side="left")
        prev_button=ctk.CTkButton(bottom,text="Previous",width=75,height=28,corner_radius=7,fg_color=theme_color('#edf0ff', 'surface'),
                                  hover_color=theme_color('#dce1ff', 'surface'),text_color=theme_color('#485be3', 'text'),font=(FONT_MAIN,10,"bold"))
        prev_button.pack(side="left",padx=(8,4))
        next_button=ctk.CTkButton(bottom,text="Next",width=57,height=28,corner_radius=7,fg_color=theme_color('#edf0ff', 'surface'),
                                  hover_color=theme_color('#dce1ff', 'surface'),text_color=theme_color('#485be3', 'text'),font=(FONT_MAIN,10,"bold"))
        next_button.pack(side="left",padx=4)
        ctk.CTkButton(bottom,text="Copy alignment",width=112,height=28,corner_radius=7,fg_color=BLUE_PRIMARY,
                      hover_color=BLUE_HOVER,font=(FONT_MAIN,10,"bold"),
                      command=lambda:self._copy_sequence(d["aligned1"]+chr(10)+d["aligned2"])).pack(side="right")
        a1,a2=d["aligned1"],d["aligned2"]
        differences=[i for i,(x,y) in enumerate(zip(a1,a2)) if "-" in (x,y) or x.replace("U","T")!=y.replace("U","T")]
        bins=self._alignment_overview_bins(a1,a2);map_key=[None]
        def draw_map(event=None):
            try:
                width=map_canvas.winfo_width()
                if width<10:return
                stamp=(width,page[0],layout[1])
                if map_key[0]==stamp:return
                map_key[0]=stamp
                map_canvas.delete("all")
                for start,end,matches,mismatches,gaps in bins:
                    x0=width*start/length;x1=width*end/length;top=2.0;n=end-start
                    for count,color in ((matches,"#4fa991"),(mismatches,"#d66b84"),(gaps,"#c69b57")):
                        bottom=top+16*count/n
                        if count:map_canvas.create_rectangle(x0,top,x1,bottom,fill=color,outline="")
                        top=bottom
                left=width*(page[0]*layout[1])/length
                right=width*min(length,(page[0]+1)*layout[1])/length
                map_canvas.create_rectangle(left+1,1,max(left+2,right-1),19,outline=BLUE_PRIMARY,width=2)
            except tk.TclError:return
        def jump(event):
            width=max(1,map_canvas.winfo_width())
            position=min(length-1,max(0,int(length*event.x/width)))
            page[0]=position//layout[1];highlight[0]=-1;display()
        map_canvas.bind("<Configure>",draw_map,add="+")
        map_canvas.bind("<Button-1>",jump,add="+")
        queued=[None];visual_key=[None]
        def display():
            if not viewport.winfo_exists():return
            try:scale=max(.75,min(2.5,float(self._get_widget_scaling())))
            except (AttributeError,TypeError,ValueError):scale=1.
            width=viewport.winfo_width()
            if width<20:width=max(320,int(available)-45)
            logical=width/scale
            label_w=105;pad=8
            columns=min(18,max(6,int((logical-label_w-2*pad)/34)))
            previous_chunk=layout[1];chunk_size=columns*2
            if chunk_size!=previous_chunk:
                anchor=highlight[0] if highlight[0]>=0 else page[0]*previous_chunk
                page[0]=max(0,anchor//chunk_size)
            pages=max(1,(length+chunk_size-1)//chunk_size)
            page[0]=max(0,min(pages-1,page[0]));layout[:]=[columns,chunk_size,pages]
            begin=page[0]*chunk_size;end=min(length,begin+chunk_size)
            block_h=105;blocks=max(1,(end-begin+columns-1)//columns)
            height=round((blocks*block_h+8)*scale)
            try:
                if int(float(viewport.cget("height") or 0))!=height:viewport.configure(height=height)
            except (TypeError,ValueError):viewport.configure(height=height)
            stamp=(width,scale,begin,end,columns,highlight[0])
            if visual_key[0]==stamp:return
            visual_key[0]=stamp
            viewport.delete("all")
            def xy(x,y):return round(x*scale),round(y*scale)
            def rounded(x,y,w,h,r,fill,outline="",line=1):
                x1,y1=xy(x,y);x2,y2=xy(x+w,y+h)
                rr=max(1,min(round(r*scale),(x2-x1)//2,(y2-y1)//2))
                if hasattr(viewport,"create_polygon"):
                    points=(x1+rr,y1,x2-rr,y1,x2,y1,x2,y1+rr,x2,y2-rr,x2,y2,x2-rr,y2,x1+rr,y2,x1,y2,x1,y2-rr,x1,y1+rr,x1,y1)
                    viewport.create_polygon(points,smooth=True,splinesteps=10,fill=fill,outline=outline,width=line)
                else:viewport.create_rectangle(x1,y1,x2,y2,fill=fill,outline=outline,width=line)
            def caption(x,y,value,size,ink,bold=False,anchor="center",mono=False):
                viewport.create_text(*xy(x,y),text=str(value),fill=ink,anchor=anchor,
                    font=("Consolas" if mono else FONT_MAIN,-max(8,round(size*scale)),"bold" if bold else "normal"))
            rounded(1,1,max(2,logical-2),max(2,height/scale-2),10,theme_color('#f5f6fa','surface'))
            for block_index,offset in enumerate(range(begin,end,columns)):
                y=5+block_index*block_h
                count=min(end-offset,columns)
                cell=max(18,(logical-label_w-2*pad)/max(1,min(columns,end-begin)))
                caption(pad+2,y+10,"POSITION",9,TEXT_MUTED,True,"w")
                caption(pad+2,y+37,"SEQ 01 · "+d["type1"],9,glass_palette(0)[1],True,"w")
                caption(pad+2,y+80,"SEQ 02 · "+d["type2"],9,glass_palette(1)[1],True,"w")
                for col,i in enumerate(range(offset,offset+count)):
                    x=label_w+pad+col*cell+2;w=max(4,cell-4)
                    first,second=a1[i],a2[i]
                    gap="-" in (first,second);match=first.replace("U","T")==second.replace("U","T") and not gap
                    bg,fg,edge=alignment_colors("Gap" if gap else "Match" if match else "Mismatch")
                    border=BLUE_PRIMARY if i==highlight[0] else edge
                    caption(x+w/2,y+10,i+1,9,TEXT_MUTED)
                    for yy,base in ((y+21,first),(y+64,second)):
                        rounded(x,yy,w,30,6,bg,border,2 if i==highlight[0] else 1)
                        caption(x+w/2,yy+15,base,14,fg,True,mono=True)
                    if match:
                        viewport.create_line(*xy(x+w/2,y+52),*xy(x+w/2,y+62),fill=fg,width=max(1,round(2*scale)))
                    else:
                        viewport.create_line(*xy(x+w/2-4,y+57),*xy(x+w/2+4,y+57),fill=fg,width=max(1,round(2*scale)))
            page_label.configure(text=f"Positions {begin+1:,}–{end:,} of {length:,} • {page[0]+1}/{pages}"+(f" · Difference {highlight[0]+1:,}" if highlight[0]>=0 else ""))
            prev_button.configure(state="normal" if page[0]>0 else "disabled")
            next_button.configure(state="normal" if page[0]+1<pages else "disabled")
            draw_map()
        def recolor_matching():
            map_canvas.configure(bg=BG_CARD);viewport.configure(bg=BG_CARD)
            map_key[0]=None;visual_key[0]=None
            display()
        viewport._bioseq_palette_refresh=recolor_matching
        def queued_display():
            queued[0]=None;display()
        def queue_display(event=None):
            if isinstance(viewport,tk.Misc):
                if queued[0] is None:queued[0]=viewport.after_idle(queued_display)
            else:display()
        def cancel_display(event):
            if event.widget is viewport and queued[0] is not None:
                try:viewport.after_cancel(queued[0])
                except tk.TclError:pass
        viewport.bind("<Configure>",queue_display,add="+")
        viewport.bind("<Destroy>",cancel_display,add="+")
        def turn(delta):
            page[0]=max(0,min(layout[2]-1,page[0]+delta));highlight[0]=-1;display()
        prev_button.configure(command=lambda:turn(-1));next_button.configure(command=lambda:turn(1));display()
        actions=ctk.CTkFrame(card,fg_color="transparent");actions.pack(fill="x",padx=14,pady=(0,10))
        def next_difference():
            if not differences:return
            index=bisect_right(differences,highlight[0])
            highlight[0]=differences[index%len(differences)]
            page[0]=highlight[0]//layout[1];display()
        ctk.CTkButton(actions,text="Next difference" if differences else "No differences",width=120,height=30,corner_radius=8,
                      fg_color=glass_palette(0)[0],hover_color=glass_surface(),text_color=glass_palette(0)[1],
                      state="normal" if differences else "disabled",command=next_difference).pack(side="left")
        ctk.CTkButton(actions,text="Export alignment",width=120,height=30,corner_radius=8,
                      fg_color=glass_palette(0)[0],hover_color=glass_surface(),text_color=glass_palette(0)[1],
                      command=lambda:self._export_matching_result(d)).pack(side="right")
        status=ctk.CTkFrame(parent,fg_color=theme_color('#e6f7ef', 'surface'),corner_radius=10);status.pack(fill="x",pady=(0,8))
        ctk.CTkLabel(status,text=f"{d['matches']:,} matching positions • Saved to {saved_location}",
                     font=(FONT_MAIN,12,"bold"),text_color=theme_color('#0c947d', 'text')).pack(anchor="w",padx=12,pady=9)


    # -------------------- MANAGE USERS (Feature 1a: Delete User Button) --------------------
    def _delete_user(self, user_id, username):
        if not messagebox.askyesno("Confirm Delete", f"Permanently delete user '@{username}' and all their data?"):
            return
        try:
            self.auth.delete_user(self._get_user_field("user_id", None), user_id)
            messagebox.showinfo("Deleted", f"User '@{username}' deleted.")
        except (PermissionError, ValueError) as error:
            messagebox.showerror("Error", str(error))
        except Exception as error:
            messagebox.showerror("Error", str(error))
        self.show_manage_users()

    def _list_header(self, panel, title, description, options, placeholder, render, refresh, summary=None, initial_query="", paged=True):
        header = ctk.CTkFrame(panel, fg_color="transparent")
        header.pack(fill="x", padx=20, pady=(12, 5))
        heading = ctk.CTkFrame(header, fg_color="transparent")
        heading.pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(heading, text=title, font=(FONT_MAIN, 18, "bold"), text_color=TEXT_DARK).pack(anchor="w")
        ctk.CTkLabel(heading, text=description, font=(FONT_MAIN, 12), text_color=TEXT_MUTED).pack(anchor="w", pady=(2, 0))
        ctk.CTkButton(header, text="Refresh", width=84, height=34, corner_radius=8, fg_color=theme_color('#e0f2fe', 'surface'),
                      hover_color=theme_color('#bae6fd', 'surface'), text_color=theme_color('#485be3', 'text'), command=refresh).pack(side="right")
        if summary:
            metrics = ctk.CTkFrame(panel, fg_color=BG_MAIN,bg_color=BG_MAIN,corner_radius=0)
            metrics.pack(fill="x", padx=20, pady=(2, 6))
            tiles=[]
            for index,(label,value,color,tint) in enumerate(summary):
                face,accent=glass_palette(index)
                tile=GlowMetric(metrics,width=145,height=83,background=BG_MAIN,surface=face)
                tiles.append(tile)
                body=tile.body
                body.grid_columnconfigure(0,weight=1)
                body.grid_rowconfigure(0,weight=1);body.grid_rowconfigure(3,weight=1)
                ctk.CTkLabel(body,text=label,font=(FONT_MAIN,11,"bold"),height=19,
                             text_color=TEXT_MUTED,anchor="center").grid(row=1,column=0,sticky="ew")
                ctk.CTkLabel(body,text=str(value),font=(FONT_MAIN,20,"bold"),height=28,
                             text_color=accent,anchor="center").grid(row=2,column=0,sticky="ew")
            self._responsive_cards(metrics,tiles,min_width=145)
        toolbar = ctk.CTkFrame(panel, fg_color="transparent", corner_radius=0)
        toolbar.pack(fill="x", padx=20, pady=(2, 5))
        query = ctk.CTkEntry(toolbar, placeholder_text=placeholder, height=38, corner_radius=15,
                             border_color=glass_border(), fg_color=glass_surface())
        query.pack(side="left", fill="x", expand=True, padx=(0, 6), pady=4)
        if initial_query:
            query.insert(0, initial_query)
        selected = ctk.StringVar(value=options[0])
        dropdown = ctk.CTkOptionMenu(toolbar, values=options, variable=selected,
                                     fg_color=glass_palette(0)[0],button_color=glass_palette(0)[0],text_color=glass_palette(0)[1],
                                     button_hover_color=glass_palette(0)[0],width=126,height=38,corner_radius=14,
                                     command=lambda _: render(query.get(), selected.get()))
        dropdown.pack(side="left", padx=6, pady=4)
        def clear_search():
            query.delete(0, "end")
            selected.set(options[0])
            render("", options[0])
        ctk.CTkButton(toolbar, text="Clear search", width=89, height=34, corner_radius=8, fg_color=theme_color('#e2e8f0', 'surface'),
                      hover_color=theme_color('#cbd5e1', 'surface'), text_color=TEXT_DARK, command=clear_search).pack(side="left", padx=(0, 8), pady=6)
        count = ctk.CTkLabel(toolbar, text="", font=(FONT_MAIN, 11, "bold"), text_color=TEXT_MUTED)
        count.pack(side="right", padx=12)
        self._pager=None
        if paged:
            state={"page":0,"key":None,"total":0}
            def step(delta):
                state["page"]=max(0,state["page"]+delta)
                render(query.get(),selected.get())
            previous=ctk.CTkButton(toolbar,text="Prev",width=44,height=29,corner_radius=7,fg_color=glass_palette(0)[0],
                                  hover_color=glass_surface(),text_color=glass_palette(0)[1],command=lambda:step(-1))
            following=ctk.CTkButton(toolbar,text="Next",width=44,height=29,corner_radius=7,fg_color=glass_palette(0)[0],
                                   hover_color=glass_surface(),text_color=glass_palette(0)[1],command=lambda:step(1))
            state.update(previous=previous,following=following)
            self._pager=state
        pending=[None]
        def run_search():
            pending[0]=None
            if query.winfo_exists():render(query.get(),selected.get())
        def defer_search(_):
            if pending[0] is not None:query.after_cancel(pending[0])
            pending[0]=query.after(170,run_search)
        def cancel_search(event):
            if event.widget is query and pending[0] is not None:
                try:query.after_cancel(pending[0])
                except tk.TclError:pass
                pending[0]=None
        query.bind("<KeyRelease>",defer_search)
        tk.Misc.bind(query,"<Destroy>",cancel_search,add="+")
        return count

    @staticmethod
    def _slice_page(rows,page,size=30):
        total=len(rows);pages=max(1,(total+size-1)//size)
        page=min(max(0,int(page)),pages-1)
        start=page*size
        return rows[start:start+size],page,pages,start

    def _page_records(self,rows,key,count):
        state=getattr(self,"_pager",None)
        if state is None:return rows
        if key!=state["key"]:state["key"]=key;state["page"]=0
        result,page,pages,start=self._slice_page(rows,state["page"])
        state.update(page=page,total=len(rows))
        if pages>1:
            count.configure(text=f"{start+1}–{start+len(result)} / {len(rows)}")
            for button,enabled in ((state["following"],page+1<pages),(state["previous"],page>0)):
                if not button.winfo_manager():button.pack(side="right",padx=2)
                button.configure(state="normal" if enabled else "disabled")
        else:
            count.configure(text=f"{len(rows)} records")
            state["previous"].pack_forget();state["following"].pack_forget()
        return result

    @staticmethod
    def _matches(row, search, fields):
        q = str(search).strip().casefold()
        return not q or any(q in str(row[key] if row[key] is not None else "").casefold() for key in fields)

    @staticmethod
    def _empty(scroll, message):
        ctk.CTkLabel(scroll, text=message, font=(FONT_MAIN, 14),
                     text_color=TEXT_MUTED).pack(pady=42)

    def _set_status(self, uid, status):
        label = "Block" if status == "blocked" else "Unblock"
        if not messagebox.askyesno(label + " user", f"{label} this user's login access?"):
            return
        try:
            self.auth.set_user_status(self._get_user_field("user_id", None), uid, status)
        except Exception as error:
            messagebox.showerror("Error", str(error))
        self.show_manage_users()

    def _details_dialog(self, title, fields):
        win = ctk.CTkToplevel(self)
        win.title(title);win.minsize(560,420)
        root=self.winfo_toplevel();root.update_idletasks()
        w,h=min(650,root.winfo_width()-20),min(620,root.winfo_height()-20)
        x=root.winfo_rootx()+max(0,(root.winfo_width()-w)//2)
        y=root.winfo_rooty()+max(0,(root.winfo_height()-h)//2)
        win.geometry(f"{w}x{h}+{x}+{y}")
        win.configure(fg_color=BG_MAIN);win.transient(self.winfo_toplevel());win.grab_set()
        wrap = ctk.CTkFrame(win, fg_color="transparent")
        wrap.pack(fill="both", expand=True, padx=18, pady=18)
        data=dict(fields)
        banner = ctk.CTkFrame(wrap, fg_color=glass_palette(0)[0], corner_radius=14, height=90)
        banner.pack(fill="x", pady=(0, 10));banner.pack_propagate(False)
        name=str(data.get("Name", data.get("Title", title)) or title)
        avatar=ctk.CTkFrame(banner,width=50,height=50,corner_radius=25,fg_color=glass_surface())
        avatar.pack(side="left",padx=18,pady=18);avatar.pack_propagate(False)
        ctk.CTkLabel(avatar,text=name[0].upper(),font=(FONT_MAIN,26,"bold"),text_color=glass_palette(0)[1]).place(relx=.5,rely=.5,anchor="center")
        header=ctk.CTkFrame(banner,fg_color="transparent");header.pack(side="left",fill="x",expand=True,pady=8)
        ctk.CTkLabel(header,text=name[:43],text_color=TEXT_DARK,font=(FONT_MAIN,20,"bold"),height=25,anchor="w").pack(anchor="w")
        ctk.CTkLabel(header,text=(str(data.get("Username",""))+"  •  "+str(data.get("Role",title)).capitalize()).strip(" •"),
                     font=(FONT_MAIN,11),height=18,text_color=TEXT_MUTED).pack(anchor="w")
        if "Status" in data:
            active=data["Status"]=="active"
            ctk.CTkLabel(header,text="  "+str(data["Status"]).capitalize()+"  ",fg_color=theme_color('#e8f8f0', 'surface') if active else theme_color('#fee2e2', 'surface'),
                         text_color=theme_color('#059669', 'text') if active else theme_color('#dc2626', 'surface'),corner_radius=6,
                         font=(FONT_MAIN,10,"bold"),height=21).pack(anchor="w",pady=(5,0))
        scroll=ctk.CTkScrollableFrame(wrap,fg_color="transparent", scrollbar_button_color=glass_border(), scrollbar_button_hover_color=theme_color('#cbd5e1','border'))
        scroll.pack(fill="both",expand=True,pady=(0,6));scroll.grid_columnconfigure(0,weight=1,uniform="profile");scroll.grid_columnconfigure(1,weight=1,uniform="profile")
        for i,(label,value) in enumerate(fields):
            tile=ctk.CTkFrame(scroll,fg_color=BG_CARD,corner_radius=12,border_width=1,border_color=BORDER_SOFT)
            tile.grid(row=i//2,column=i%2,sticky="nsew",padx=5,pady=5)
            ctk.CTkLabel(tile,text=label.upper(),height=17,font=(FONT_MAIN,10,"bold"),text_color=TEXT_MUTED).pack(anchor="w",padx=14,pady=(7,1))
            ctk.CTkLabel(tile,text=str(value if value is not None and value!="" else "—"),font=(FONT_MAIN,13,"bold"),height=22,text_color=TEXT_DARK,
                         wraplength=245,justify="left").pack(anchor="w",padx=14,pady=(0,8))
        ctk.CTkButton(wrap,text="Close",command=win.destroy,width=108,height=32,corner_radius=8,
                      fg_color=BLUE_PRIMARY,hover_color=BLUE_HOVER).pack(anchor="e",pady=(4,0))

    def _view_user(self, uid):
        try:
            with self.db.transaction() as conn:
                row = conn.execute("""SELECT full_name,username,email,phone,organization,org_id,role,status,created_at,
                    (SELECT count(*) FROM sequence_analyses WHERE user_id=u.user_id) AS analyses,
                    (SELECT count(*) FROM alignment_history WHERE user_id=u.user_id) AS alignments
                    FROM users u WHERE user_id=?""", (uid,)).fetchone()
            if not row:
                raise ValueError("User not found.")
            self._details_dialog("User Profile", [(label, row[key]) for label, key in (
                ("Name", "full_name"), ("Username", "username"), ("Email", "email"), ("Phone", "phone"),
                ("Organization", "organization"), ("Organization ID", "org_id"), ("Role", "role"),
                ("Status", "status"), ("Created", "created_at"), ("Analyses", "analyses"), ("Alignments", "alignments"))])
        except Exception as error:
            messagebox.showerror("User profile", str(error))

    def _export_metadata(self, rows_a, rows_m):
        path = filedialog.asksaveasfilename(parent=self, defaultextension=".csv",
                     filetypes=[("CSV file", "*.csv")], initialfile="BioSeqAnalyzer_Stored_Data.csv")
        if not path:
            return
        def safe(value):
            value = str(value if value is not None else "")
            return "'" + value if value.startswith(("=", "+", "-", "@", "\t", "\r")) else value
        try:
            with open(path, "w", encoding="utf-8-sig", newline="") as f:
                writer = csv.writer(f)
                writer.writerow(["Kind", "Record", "Owner", "Type", "Length", "GC (%)", "Score", "Similarity (%)", "Created"])
                for row in rows_a:
                    writer.writerow([safe(v) for v in ("Analysis", row["title"], row["username"], row["seq_type"],
                                     row["length"], row["gc_content"], "", "", row["created_at"])])
                for row in rows_m:
                    writer.writerow([safe(v) for v in ("Alignment", "Sequence comparison", row["username"], "",
                                     "", "", row["score"], row["similarity_percent"], row["created_at"])])
            messagebox.showinfo("Export complete", "Stored data metadata exported successfully.")
        except Exception as error:
            messagebox.showerror("Export failed", str(error))

    @staged_page
    def show_manage_users(self, initial_query=""):
        self.clear_content()
        panel = ctk.CTkFrame(self.content,fg_color=BG_MAIN,corner_radius=0)
        panel.pack(fill="both", expand=True)
        try:
            with self.db.transaction() as conn:
                rows = conn.execute("SELECT user_id,full_name,username,email,role,status,created_at FROM users ORDER BY user_id DESC").fetchall()
        except Exception as error:
            self._empty(panel, "Could not load users: " + str(error))
            return
        scroll = None

        def render(query="", status="All"):
            for child in scroll.winfo_children():
                child.destroy()
            matches = [u for u in rows if self._matches(u, query, ("full_name", "username", "email"))
                       and (status == "All" or (status == "Admin" and u["role"] == "admin")
                            or (status == "Users" and u["role"] == "user")
                            or (status.lower() == u["status"] and u["role"] == "user"))]
            matches=self._page_records(matches,(query,status),count)
            if not matches:
                self._empty(scroll, "No matching users.")
            for u in matches:
                card = ctk.CTkFrame(scroll, fg_color=glass_surface(),corner_radius=10,border_width=1,border_color=glass_border())
                card.pack(fill="x", padx=4, pady=3)
                avatar = ctk.CTkFrame(card, width=32, height=32, corner_radius=16, fg_color=theme_color('#dbeafe', 'surface'))
                avatar.pack_propagate(False)
                ctk.CTkLabel(avatar, text=str(u["full_name"] or u["username"] or "U")[0].upper(),
                             font=(FONT_MAIN, 15, "bold"), text_color=theme_color('#485be3', 'text')).place(relx=.5, rely=.5, anchor="center")
                left = ctk.CTkFrame(card, fg_color="transparent")
                
                ctk.CTkLabel(left, text=f"{str(u['full_name'])[:28]}  (@{str(u['username'])[:20]})", font=(FONT_MAIN, 13, "bold"),
                             text_color=TEXT_DARK, anchor="w").pack(anchor="w")
                ctk.CTkLabel(left, text=str(u["email"])[:43] + "  •  Joined " + str(u["created_at"])[:10],
                             font=(FONT_MAIN, 11), text_color=TEXT_MUTED, anchor="w").pack(anchor="w")
                controls = ctk.CTkFrame(card, fg_color="transparent")
                
                is_admin = u["role"] == "admin"
                blocked = u["status"] == "blocked"
                ctk.CTkLabel(controls, text="  " + ("Admin" if is_admin else "Blocked" if blocked else "Active") + "  ",
                             fg_color=theme_color('#fce7f3', 'surface') if is_admin else theme_color('#fee2e2', 'surface') if blocked else theme_color('#d1fae5', 'surface'),
                             text_color=theme_color('#db2777', 'text') if is_admin else theme_color('#dc2626', 'text') if blocked else theme_color('#059669', 'text'),
                             corner_radius=6, font=(FONT_MAIN, 11, "bold"), height=26).pack(side="left", padx=5)
                ctk.CTkButton(controls, text="View", width=54, height=28, corner_radius=6,
                              fg_color=theme_color('#f1f5f9', 'surface'), hover_color=theme_color('#e2e8f0', 'surface'), text_color=TEXT_DARK,
                              font=(FONT_MAIN, 11, "bold"), command=lambda uid=u["user_id"]: self._view_user(uid)).pack(side="left", padx=4)
                if not is_admin:
                    ctk.CTkButton(controls, text="Unblock" if blocked else "Block", width=76, height=28,
                                  corner_radius=6, fg_color=theme_color('#e0f2fe', 'surface'), hover_color=theme_color('#bae6fd', 'surface'), text_color=theme_color('#485be3', 'text'),
                                  font=(FONT_MAIN, 11, "bold"),
                                  command=lambda uid=u["user_id"], target="active" if blocked else "blocked": self._set_status(uid, target)).pack(side="left", padx=4)
                    ctk.CTkButton(controls, text="Delete", width=68, height=28, corner_radius=6,
                                  fg_color=theme_color('#fee2e2', 'surface'), hover_color=theme_color('#fecaca', 'surface'), text_color=theme_color('#dc2626', 'text'),
                                  font=(FONT_MAIN, 11, "bold"),
                                  command=lambda uid=u["user_id"], uname=u["username"]: self._delete_user(uid, uname)).pack(side="left", padx=4)
                self._responsive_actions(card,left,controls,min_width=645,avatar=avatar)

        count = self._list_header(panel, "Manage Users", "Search accounts, manage access, and review user status.",
                                  ["All", "Active", "Blocked", "Users", "Admin"], "Search name, username or email...",
                                  render, self.show_manage_users, summary=[
                                      ("Total accounts", len(rows), BLUE_PRIMARY, theme_color('#f4f8fd', 'surface')),
                                      ("Active users", sum(r["role"]=="user" and r["status"]=="active" for r in rows), theme_color('#059669', 'surface'), theme_color('#ecfdf5', 'surface')),
                                      ("Blocked", sum(r["role"]=="user" and r["status"]=="blocked" for r in rows), theme_color('#dc2626', 'surface'), theme_color('#fef2f2', 'surface')),
                                      ("Administrators", sum(r["role"]=="admin" for r in rows), theme_color('#7c3aed', 'surface'), theme_color('#f5f3ff', 'surface'))], initial_query=initial_query)
        scroll = ctk.CTkScrollableFrame(panel, fg_color="transparent", scrollbar_button_color=glass_border(), scrollbar_button_hover_color=theme_color('#cbd5e1','border'))
        scroll.pack(fill="both", expand=True, padx=16, pady=(2, 14))
        render(initial_query)


    # -------------------- RESET REQUESTS (Feature 1b: Approve / Reject Buttons) --------------------
    def _update_reset_status(self, request_id, new_status):
        try:
            if new_status not in ("approved", "rejected"):
                raise ValueError("Invalid reset status.")
            if new_status == "approved":
                with self.db.transaction() as conn:
                    row = conn.execute("""SELECT u.username,u.phone FROM password_reset_requests r JOIN users u
                        ON u.user_id=r.user_id WHERE r.request_id=? AND r.status='pending'""", (request_id,)).fetchone()
                if not row:
                    raise ValueError("Request is unavailable or already resolved.")
                if not messagebox.askyesno("Verify identity", f"Have you verified @{row['username']} (phone: {row['phone']})?"):
                    return
            temporary = self.auth.resolve_reset_request(self._get_user_field("user_id", None), request_id,
                                                        new_status == "approved")
            if temporary:
                messagebox.showinfo("Temporary password", f"Share this privately with the verified user:\n\n{temporary}\n\nThey must change it on login.")
            else:
                messagebox.showinfo("Updated", "Request rejected.")
        except Exception as error:
            messagebox.showerror("Error", str(error))
        self.show_reset_requests()

    @staged_page
    def show_reset_requests(self):
        self.clear_content()
        panel = ctk.CTkFrame(self.content,fg_color=BG_MAIN,corner_radius=0)
        panel.pack(fill="both", expand=True)
        try:
            with self.db.transaction() as conn:
                rows = conn.execute("""SELECT r.request_id,r.status,r.requested_at,u.username,u.full_name,u.phone
                    FROM password_reset_requests r JOIN users u ON r.user_id=u.user_id ORDER BY r.request_id DESC""").fetchall()
        except Exception as error:
            self._empty(panel, "Could not load requests: " + str(error))
            return
        scroll = None

        def render(query="", status="All"):
            for child in scroll.winfo_children():
                child.destroy()
            matches = [r for r in rows if self._matches(r, query, ("username", "full_name", "request_id"))
                       and (status == "All" or r["status"] == status.lower())]
            matches=self._page_records(matches,(query,status),count)
            if not matches:
                self._empty(scroll, "No matching password reset requests.")
            for r in matches:
                card = ctk.CTkFrame(scroll, fg_color=glass_surface(),corner_radius=10,border_width=1,border_color=glass_border())
                card.pack(fill="x", padx=4, pady=3)
                left = ctk.CTkFrame(card, fg_color="transparent")
                
                ctk.CTkLabel(left, text=f"Request #{r['request_id']}  •  @{r['username']}",
                             font=(FONT_MAIN, 13, "bold"), text_color=TEXT_DARK).pack(anchor="w")
                ctk.CTkLabel(left, text=f"{r['full_name']}  |  Phone: {r['phone']}  |  {str(r['requested_at'])[:16]}",
                             font=(FONT_MAIN, 11), text_color=TEXT_MUTED).pack(anchor="w")
                controls = ctk.CTkFrame(card, fg_color="transparent")
                
                st = str(r["status"]).lower()
                bg, fg = (theme_color('#fef3c7', 'surface'), theme_color('#b45309', 'text')) if st == "pending" else (theme_color('#d1fae5', 'surface'), theme_color('#059669', 'text')) if st == "approved" else (theme_color('#fee2e2', 'surface'), theme_color('#dc2626', 'text'))
                ctk.CTkLabel(controls, text=f"  {st.capitalize()}  ", fg_color=bg, text_color=fg,
                             corner_radius=6, font=(FONT_MAIN, 11, "bold"), height=26).pack(side="left", padx=5)
                if st == "pending":
                    ctk.CTkButton(controls, text="Approve", width=78, height=28, corner_radius=6,
                                  fg_color=theme_color('#d1fae5', 'surface'), hover_color=theme_color('#a7f3d0', 'surface'), text_color=theme_color('#059669', 'text'),
                                  font=(FONT_MAIN, 11, "bold"),
                                  command=lambda rid=r["request_id"]: self._update_reset_status(rid, "approved")).pack(side="left", padx=4)
                    ctk.CTkButton(controls, text="Reject", width=72, height=28, corner_radius=6,
                                  fg_color=theme_color('#fee2e2', 'surface'), hover_color=theme_color('#fecaca', 'surface'), text_color=theme_color('#dc2626', 'text'),
                                  font=(FONT_MAIN, 11, "bold"),
                                  command=lambda rid=r["request_id"]: self._update_reset_status(rid, "rejected")).pack(side="left", padx=4)
                self._responsive_actions(card,left,controls,min_width=580)

        count = self._list_header(panel, "Reset Requests", "Verify the requester before issuing a temporary password.",
                                  ["All", "Pending", "Approved", "Rejected"], "Search requester or request ID...",
                                  render, self.show_reset_requests, summary=[
                                      ("Total requests", len(rows), BLUE_PRIMARY, theme_color('#f4f8fd', 'surface')),
                                      ("Pending", sum(r["status"]=="pending" for r in rows), theme_color('#b45309', 'surface'), theme_color('#fffbeb', 'surface')),
                                      ("Approved", sum(r["status"]=="approved" for r in rows), theme_color('#059669', 'surface'), theme_color('#ecfdf5', 'surface')),
                                      ("Rejected", sum(r["status"]=="rejected" for r in rows), theme_color('#dc2626', 'surface'), theme_color('#fef2f2', 'surface'))])
        scroll = ctk.CTkScrollableFrame(panel, fg_color="transparent", scrollbar_button_color=glass_border(), scrollbar_button_hover_color=theme_color('#cbd5e1','border'))
        scroll.pack(fill="both", expand=True, padx=16, pady=(2, 14))
        render()


    # -------------------- STORED DATA --------------------
    @staged_page
    def show_stored_data(self):
        self.clear_content()
        panel = ctk.CTkFrame(self.content,fg_color=BG_MAIN,corner_radius=0)
        panel.pack(fill="both", expand=True)
        try:
            with self.db.transaction() as conn:
                rows_a = conn.execute("""SELECT a.title,a.seq_type,a.gc_content,a.length,a.created_at,u.username
                        FROM sequence_analyses a JOIN users u ON a.user_id=u.user_id ORDER BY a.analysis_id DESC""").fetchall()
                rows_m = conn.execute("""SELECT a.score,a.matches,a.gaps,a.similarity_percent,a.created_at,u.username
                        FROM alignment_history a JOIN users u ON a.user_id=u.user_id ORDER BY a.align_id DESC""").fetchall()
        except Exception as error:
            self._empty(panel, "Could not load stored data: " + str(error))
            return
        tabs = None

        def render(query="", kind="All"):
            for section in (scroll_a, scroll_m):
                for child in section.winfo_children():
                    child.destroy()
            analyses = [r for r in rows_a if self._matches(r, query, ("title", "username", "seq_type"))
                        and (kind == "All" or kind == r["seq_type"])]
            alignments = [r for r in rows_m if self._matches(r, query, ("username", "score")) and kind in ("All","Alignments")]
            count.configure(text=f"{len(analyses) + len(alignments)} records")
            if kind=="Alignments":tabs.set("All Alignments")
            elif kind in ("DNA","RNA"):tabs.set("All Analyses")
            for r in analyses:
                card = ctk.CTkFrame(scroll_a,fg_color=glass_surface(),corner_radius=10,border_width=1,border_color=glass_border())
                card.pack(fill="x", padx=4, pady=3)
                ctk.CTkButton(card, text="Details", width=70, height=28, corner_radius=7, fg_color=theme_color('#e0f2fe', 'surface'),
                              hover_color=theme_color('#bae6fd', 'surface'), text_color=theme_color('#485be3', 'text'), font=(FONT_MAIN,11,"bold"),
                              command=lambda row=r: self._details_dialog("Analysis Details", [
                                  ("Title",row["title"]),("Owner",row["username"]),("Type",row["seq_type"]),
                                  ("Length",row["length"]),("GC %",row["gc_content"]),("Date",row["created_at"])]) ).pack(side="right", padx=12, pady=6)
                ctk.CTkLabel(card, text=f"{str(r['title'])[:45]}  •  {r['seq_type']}", font=(FONT_MAIN, 13, "bold"),
                             text_color=TEXT_DARK).pack(anchor="w", padx=14, pady=(7, 1))
                ctk.CTkLabel(card, text=f"@{str(r['username'])[:24]}  |  {r['length']} {'nt' if r['seq_type']=='RNA' else 'bp'}  |  GC: {r['gc_content']:.1f}%  |  {str(r['created_at'])[:16]}",
                             font=(FONT_MAIN, 11), text_color=TEXT_MUTED).pack(anchor="w", padx=14, pady=(0, 7))
            for r in alignments:
                card = ctk.CTkFrame(scroll_m,fg_color=glass_surface(),corner_radius=10,border_width=1,border_color=glass_border())
                card.pack(fill="x", padx=4, pady=3)
                ctk.CTkButton(card,text="Details",width=70,height=28,corner_radius=7,fg_color=glass_palette(0)[0],
                              hover_color=glass_surface(),text_color=glass_palette(0)[1],
                              command=lambda row=r:self._details_dialog("Alignment Details",[
                                  ("Owner",row["username"]),("Score",row["score"]),("Similarity",f"{row['similarity_percent']:.2f}%"),
                                  ("Matches",row["matches"]),("Gaps",row["gaps"]),("Date",row["created_at"])] )).pack(side="right",padx=12,pady=6)
                ctk.CTkLabel(card, text=f"Similarity: {r['similarity_percent']:.2f}%  •  Score: {r['score']}",
                             font=(FONT_MAIN, 13, "bold"), text_color=TEXT_DARK).pack(anchor="w", padx=14, pady=(7, 1))
                ctk.CTkLabel(card, text=f"@{r['username']}  |  Matches: {r['matches']}  |  Gaps: {r['gaps']}  |  {str(r['created_at'])[:16]}",
                             font=(FONT_MAIN, 11), text_color=TEXT_MUTED).pack(anchor="w", padx=14, pady=(0, 7))
            if not analyses:
                self._empty(scroll_a, "No matching sequence analyses.")
            if not alignments:
                self._empty(scroll_m, "No matching alignments.")

        count = self._list_header(panel, "Stored Data", "Review record metadata and ownership across the project.",
                                  ["All", "DNA", "RNA", "Alignments"], "Search sequence name or username...", render, self.show_stored_data, summary=[
                                      ("Total records", len(rows_a)+len(rows_m), BLUE_PRIMARY, theme_color('#f4f8fd', 'surface')),
                                      ("DNA analyses", sum(r["seq_type"]=="DNA" for r in rows_a), theme_color('#059669', 'surface'), theme_color('#ecfdf5', 'surface')),
                                      ("RNA analyses", sum(r["seq_type"]=="RNA" for r in rows_a), theme_color('#db2777', 'surface'), theme_color('#fdf2f8', 'surface')),
                                      ("Alignments", len(rows_m), theme_color('#7c3aed', 'surface'), theme_color('#f5f3ff', 'surface'))],paged=False)
        exportbar = ctk.CTkFrame(panel, fg_color="transparent")
        exportbar.pack(fill="x", padx=20, pady=(0, 3))
        ctk.CTkLabel(exportbar, text="Stored records · metadata only", font=(FONT_MAIN, 11),
                     text_color=TEXT_MUTED).pack(side="left")
        ctk.CTkButton(exportbar, text="Export CSV", width=98, height=28, corner_radius=7,
                      fg_color=theme_color('#d1fae5', 'surface'), hover_color=theme_color('#a7f3d0', 'surface'), text_color=theme_color('#059669', 'text'),
                      command=lambda: self._export_metadata(rows_a, rows_m)).pack(side="right")
        tabs = ctk.CTkTabview(panel, corner_radius=12, fg_color=BG_MAIN,
                             segmented_button_fg_color=theme_color('#e2e8f0', 'surface'), segmented_button_selected_color=BLUE_PRIMARY,
                             segmented_button_selected_hover_color=BLUE_HOVER,
                             segmented_button_unselected_color=theme_color('#e2e8f0', 'surface'), text_color=TEXT_DARK)
        tabs.pack(fill="both", expand=True, padx=16, pady=(0, 14))
        scroll_a = ctk.CTkScrollableFrame(tabs.add("All Analyses"), fg_color="transparent", scrollbar_button_color=glass_border(), scrollbar_button_hover_color=theme_color('#cbd5e1','border'))
        scroll_a.pack(fill="both", expand=True)
        scroll_m = ctk.CTkScrollableFrame(tabs.add("All Alignments"), fg_color="transparent", scrollbar_button_color=glass_border(), scrollbar_button_hover_color=theme_color('#cbd5e1','border'))
        scroll_m.pack(fill="both", expand=True)
        render()


    # -------------------- ACTIVITY LOGS --------------------
    @staged_page
    def show_activity_logs(self):
        self.clear_content()
        panel = ctk.CTkFrame(self.content,fg_color=BG_MAIN,corner_radius=0)
        panel.pack(fill="both", expand=True)
        try:
            with self.db.transaction() as conn:
                rows = conn.execute("""SELECT l.action,l.details,l.timestamp AS created_at,
                    COALESCE(u.username,'Deleted user') AS username FROM activity_logs l LEFT JOIN users u
                    ON l.user_id=u.user_id ORDER BY l.log_id DESC LIMIT 200""").fetchall()
        except Exception as error:
            self._empty(panel, "Could not load activity logs: " + str(error))
            return
        scroll = None

        def render(query="", action="All"):
            for child in scroll.winfo_children():
                child.destroy()
            matches = [r for r in rows if self._matches(r, query, ("action", "details", "username"))
                       and (action == "All" or action.casefold() in str(r["action"]).casefold())]
            matches=self._page_records(matches,(query,action),count)
            if not matches:
                self._empty(scroll, "No matching activity logs.")
            for r in matches:
                card = ctk.CTkFrame(scroll, fg_color=glass_surface(),corner_radius=10,border_width=1,border_color=glass_border())
                card.pack(fill="x", padx=4, pady=3)
                left = ctk.CTkFrame(card, fg_color="transparent")
                left.pack(side="left", fill="x", expand=True, padx=14, pady=10)
                label = str(r["action"]).replace("_", " ").strip()
                ctk.CTkLabel(left, text=label.title(), font=(FONT_MAIN, 13, "bold"), text_color=TEXT_DARK).pack(anchor="w")
                ctk.CTkLabel(left, text=f"@{r['username']}  •  {r['details'] or '—'}", font=(FONT_MAIN, 11),
                             text_color=TEXT_MUTED, wraplength=390, justify="left").pack(anchor="w")
                ctk.CTkLabel(card, text=str(r["created_at"])[:16], font=(FONT_MAIN, 11),
                             text_color=TEXT_MUTED).pack(side="right", padx=14, pady=10)

        count = self._list_header(panel, "Activity Logs", "Latest 200 events, with user and timestamp.",
                                  ["All", "Login", "Reset", "Save", "Delete"], "Search user or activity...",
                                  render, self.show_activity_logs, summary=[
                                      ("Recent events", len(rows), BLUE_PRIMARY, theme_color('#f4f8fd', 'surface')),
                                      ("Logins", sum("login" in r["action"].casefold() for r in rows), theme_color('#059669', 'surface'), theme_color('#ecfdf5', 'surface')),
                                      ("Reset events", sum("reset" in r["action"].casefold() for r in rows), theme_color('#b45309', 'surface'), theme_color('#fffbeb', 'surface')),
                                      ("Other actions", sum("login" not in r["action"].casefold() and "reset" not in r["action"].casefold() for r in rows), theme_color('#7c3aed', 'surface'), theme_color('#f5f3ff', 'surface'))])
        scroll = ctk.CTkScrollableFrame(panel, fg_color="transparent", scrollbar_button_color=glass_border(), scrollbar_button_hover_color=theme_color('#cbd5e1','border'))
        scroll.pack(fill="both", expand=True, padx=16, pady=(2, 14))
        render()


theme_register(globals(), {'BG_MAIN': '#f5f6fa', 'BG_SIDEBAR': '#ffffff', 'BG_CARD': '#ffffff', 'BLUE_PRIMARY': '#485be3', 'BLUE_HOVER': '#3b4bc6', 'TEXT_DARK': '#17243d', 'TEXT_MUTED': '#64748b', 'BORDER_SOFT': '#e4e9f2'})
