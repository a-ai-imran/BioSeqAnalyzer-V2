"""Shared offline theme preference and semantic dark palette."""
import os
import json
import colorsys
from pathlib import Path

_PREFERENCE = Path(os.getenv("APPDATA") or os.getenv("XDG_CONFIG_HOME") or (Path.home()/".config"))/"BioSeqAnalyzer"/"ui-preferences.json"
_registered=[]
try:
    _mode=json.loads(_PREFERENCE.read_text(encoding="utf-8")).get("theme","Light").capitalize()
except (OSError,ValueError,TypeError,AttributeError):
    _mode="Light"
if _mode not in ("Light","Dark"):
    _mode="Light"

# Primary accent and surface colors selected for dark contrast.
_SURFACES={
    "#ffffff":"#1b2638", "#f5f6fa":"#101726", "#f2f2fb":"#101726", "#e6eff9":"#101726",
    "#edf4fc":"#121b2b", "#e9eef2":"#0f1726", "#7b8f9e":"#101726", "#f4f7f9":"#1b2638",
    "#f8fbff":"#202d40", "#f8f9fc":"#202d40", "#f8f9fd":"#202d40", "#f4f8fd":"#243148",
    "#f4f5fc":"#243148", "#f5f6fc":"#243148", "#f5f6ff":"#243148",
    "#e4e9f2":"#34445b", "#d8e5f3":"#34445b", "#e4e6f1":"#34445b",
    "#cbd5e1":"#53637b", "#e2e8f0":"#314158", "#f1f5f9":"#26364a",
    "#e5e7eb":"#34445b", "#edf2f7":"#29384b", "#f0f1fb":"#2b3952", "#eef0f9":"#2b3952",
    "#485be3":"#3d63dc", "#5262dc":"#3d63dc", "#0073e6":"#386edc",
    "#3b4bc6":"#294eb9", "#005bb5":"#2953b8", "#0f172a":"#385ac4",
    # The following are surface colors, never light text colors.
    "#17243d":"#1b2638", "#1e293b":"#4b69ce", "#334155":"#334155",
    "#475569":"#475569", "#64748b":"#475569","#94a0b2":"#34445b","#94a3b8":"#34445b",
    "#dce1ff":"#334572", "#edf0ff":"#263657", "#e9ebff":"#263657",
    "#dfe5ff":"#334572", "#e4e8ff":"#2c3c65", "#d8dfff":"#344674",
    "#e6f7ef":"#163c35", "#d1fae5":"#163c35", "#ecfdf5":"#163c35",
    "#fee2e2":"#482b35", "#fcecf0":"#482b3a", "#fef2f2":"#482b35",
    "#fff4df":"#453823", "#fef3c7":"#453823", "#fffbeb":"#453823",
    "#f5f3ff":"#302a4d", "#f3edff":"#302a4d", "#e0f2fe":"#233c58",
}
_ACCENTS={
    "#485be3":"#93adff","#5262dc":"#93adff","#0073e6":"#90b5ff","#3b82f6":"#9cc0ff",
    "#059669":"#67dfb3","#0c947d":"#67dfb3","#047857":"#67dfb3","#15803d":"#67dfb3",
    "#dc2626":"#ff9eab","#bf4b64":"#ff9eab","#b91c1c":"#ff9eab","#db2777":"#ffadd2",
    "#b45309":"#ffc875","#b47824":"#ffc875","#996014":"#ffc875",
    "#7c3aed":"#bdb0ff","#8252ce":"#bdaaff","#6d28d9":"#c4b2ff",
    "#0a988c":"#6de0cf","#ea580c":"#ffb681","#c2410c":"#ffb681",
    "#0f172a":"#ecf1ff","#17243d":"#ecf1ff","#1e293b":"#ecf1ff","#334155":"#d1dbed",
    "#475569":"#bdcbe2","#64748b":"#a4b2ca","#94a0b2":"#9aabc5","#94a3b8":"#9aabc5",
}

def get_mode():
    return _mode

def label():
    return "Dark mode" if _mode=="Light" else "Light mode"

def _resolve_color(value, role="surface", mode="Dark"):
    if mode=="Light" or not isinstance(value,str) or not value.startswith("#") or len(value)!=7:
        return value
    key=value.lower()
    if role=="text" and key in _ACCENTS:
        return _ACCENTS[key]
    if role=="text" and key in ("#ffffff","#e2e6ff","#bfdbfe"):
        return value
    if role!="text" and key in _SURFACES:
        return _SURFACES[key]
    try:
        rgb=tuple(int(key[i:i+2],16)/255 for i in (1,3,5))
    except ValueError:
        return value
    h,l,s=colorsys.rgb_to_hls(*rgb)
    if role=="text":
        if l>=.70:return value
        if s<.23:return "#d6e0f2" if l<.38 else "#aab9d0"
        new=colorsys.hls_to_rgb(h,max(.70,l),max(.35,s)*.68)
    elif role=="border":
        if l>=.62:return "#3a4963"
        return _SURFACES.get(key,value)
    elif l>=.76:
        # Pale semantic fills become restrained, hue-preserving dark tints.
        new=colorsys.hls_to_rgb(h,.20 if s>.25 else .18,min(.40,s*.52))
    else:
        return value
    return "#"+"".join(f"{round(max(0,min(1,c))*255):02x}" for c in new)

class PaletteColor(str):
    """A scalar Tk color carrying its explicit Light/Dark semantic pair."""
    def __new__(cls, light, dark):
        result=super().__new__(cls,dark if _mode=="Dark" else light)
        result.pair=(str(light),str(dark))
        return result


def pair_color(light,dark):
    return PaletteColor(light,dark)


def color(value,role="surface"):
    if not isinstance(value,str) or not value.startswith("#") or len(value)!=7:
        return value
    return PaletteColor(value,_resolve_color(value,role,"Dark"))


def current_color(value):
    if isinstance(value,PaletteColor):
        return value.pair[1 if _mode=="Dark" else 0]
    return value


def _install_semantic_ctk_colors():
    # CTk already knows how to apply explicit (Light, Dark) color tuples.
    # Convert only our marked strings at its validation boundary; raw Tk
    # and image/raster code continue receiving the currently selected scalar.
    from customtkinter.windows.widgets.appearance_mode.appearance_mode_base_class import CTkAppearanceModeBaseClass
    cls=CTkAppearanceModeBaseClass
    if getattr(cls,"_bioseq_semantic_pairs",False):return
    original=cls._check_color_type
    def check(value,transparency=False):
        return original(value.pair if isinstance(value,PaletteColor) else value,transparency)
    cls._check_color_type=staticmethod(check)
    cls._bioseq_semantic_pairs=True


try:_install_semantic_ctk_colors()
except (ImportError,AttributeError):pass


def _page_of(widget):
    while widget is not None:
        if getattr(widget,"_bioseq_page_owner",None) is not None:return widget
        widget=getattr(widget,"master",None)
    return None


def _palette_item(widget,callback,mode=None):
    import tkinter as tk
    try:
        if not widget.winfo_exists():return
        if mode is None:callback()
        else:
            getter=getattr(widget,"_get_appearance_mode",None)
            if getter is None or getter().lower()!=mode.lower():callback(mode)
    except tk.TclError:pass


def _run_palette_items(items,budget=None):
    import tkinter as tk
    import time
    idle=tk.Misc.update_idletasks
    tk.Misc.update_idletasks=lambda _widget:None
    begin=time.monotonic()
    try:
        index=0
        while index<len(items):
            widget,callback,mode=items[index]
            _palette_item(widget,callback,mode);index+=1
            if budget is not None and time.monotonic()-begin>=budget:break
        del items[:index]
    finally:tk.Misc.update_idletasks=idle


def ensure_page_palette(page):
    """A newly selected cached page must be completely recolored before lift."""
    items=getattr(page,"_bioseq_palette_pending",None)
    if items:
        _run_palette_items(items)
        page.update_idletasks()


def _warm_hidden_palettes(root,pages):
    import tkinter as tk
    job=getattr(root,"_bioseq_palette_job",None)
    if job is not None:
        try:root.after_cancel(job)
        except tk.TclError:pass
        root._bioseq_palette_job=None
    def step():
        root._bioseq_palette_job=None
        while pages:
            page=pages[0]
            try:alive=page.winfo_exists()
            except tk.TclError:alive=False
            items=getattr(page,"_bioseq_palette_pending",None)
            if not alive or not items:pages.pop(0);continue
            _run_palette_items(items,budget=.010)
            break
        if pages:root._bioseq_palette_job=root.after(25,step)
    if pages:root._bioseq_palette_job=root.after(120,step)


def apply_live_palette(root):
    """Recolor one live page and shell; warm frozen cached pages separately."""
    import tkinter as tk
    import customtkinter as ctk
    idle=tk.Misc.update_idletasks
    windows=[];all_widgets=[];stack=[root];pages={}
    job=getattr(root,"_bioseq_palette_job",None)
    if job is not None:
        try:root.after_cancel(job)
        except tk.TclError:pass
        root._bioseq_palette_job=None
    while stack:
        widget=stack.pop();all_widgets.append(widget)
        if isinstance(widget,(ctk.CTk,ctk.CTkToplevel)) and hasattr(widget,"_deactivate_windows_window_header_manipulation"):
            windows.append((widget,widget._deactivate_windows_window_header_manipulation))
            widget._deactivate_windows_window_header_manipulation=True
        owner=getattr(widget,"_bioseq_page_owner",None)
        if owner is not None:
            widget._bioseq_palette_pending=[]
            if widget is not owner.content:pages[widget]=widget._bioseq_palette_pending
        try:stack.extend(reversed(widget.winfo_children()))
        except tk.TclError:pass
    # The hidden cached native pages are mapped behind the active page. Do
    # not redraw every cached widget before the user sees the new palette.
    # Preserve actual CTk callbacks and update them in short idle batches.
    tracker=ctk.AppearanceModeTracker
    callbacks=tracker.callback_list
    original=list(callbacks)
    target="Dark" if _mode=="Light" else "Light"
    active=[]
    for cb in original:
        widget=getattr(cb,"__self__",None)
        page=_page_of(widget)
        if page in pages:pages[page].append((widget,cb,target))
        else:active.append(cb)
    callbacks[:]=active
    tk.Misc.update_idletasks=lambda _widget:None
    try:
        mode=toggle()
        # The new semantic globals must be available before repainting a
        # custom canvas. Hidden custom canvases use the same pending queue.
        for widget in all_widgets:
            try:
                callback=getattr(widget,"_bioseq_palette_refresh",None)
                page=_page_of(widget)
                if callback:
                    if page in pages:pages[page].append((widget,callback,None))
                    else:callback()
                if isinstance(widget,ctk.CTkButton) and widget.cget("text") in ("Light mode","Dark mode"):
                    widget.configure(text=label())
            except tk.TclError:pass
        return mode
    finally:
        callbacks[:]=original
        tk.Misc.update_idletasks=idle
        for widget,prior in windows:
            if widget.winfo_exists():widget._deactivate_windows_window_header_manipulation=prior
        idle(root)
        _warm_hidden_palettes(root,list(pages))


def register(namespace,originals):
    _registered.append((namespace,originals))
    refresh()

def refresh():
    for namespace,originals in _registered:
        for key,value in originals.items():
            if isinstance(value,dict):
                namespace[key]={k:color(v,"surface") for k,v in value.items()}
            else:
                namespace[key]=color(value,"text" if key.startswith("TEXT") else "surface")

def toggle():
    global _mode
    _mode="Dark" if _mode=="Light" else "Light"
    try:
        _PREFERENCE.parent.mkdir(parents=True,exist_ok=True)
        tmp=_PREFERENCE.with_suffix(".tmp")
        tmp.write_text(json.dumps({"theme":_mode}),encoding="utf-8")
        os.replace(tmp,_PREFERENCE)
    except OSError:
        pass
    import customtkinter as ctk
    ctk.set_appearance_mode(_mode.lower())
    refresh()
    return _mode


def prepare_native_paint(widget):
    """Complete Tk layout without OS-specific native redraw calls."""
    if hasattr(widget,"update_idletasks"):widget.update_idletasks()


def finish_native_paint(widget):
    """Flush Tk's pending layout and paint tasks."""
    if hasattr(widget,"update_idletasks"):widget.update_idletasks()


def _install_deferred_scrollbar():
    """Coalesce CTk's synchronous scrollbar paints before native replacement."""
    import tkinter as tk
    import customtkinter as ctk
    cls=ctk.CTkScrollbar
    if getattr(cls,"_bioseq_deferred",False):return
    cls._bioseq_deferred=True
    # CTkScrollbar._draw() requests a recursive full Tk layout flush. When a
    # complete alternate-theme host is being prepared, main flushes the host
    # before revealing it, so these intermediate scrollbar flushes are redundant.
    original_idle=cls.update_idletasks
    def update_scroll_idle(self):
        if not getattr(self.winfo_toplevel(),"_bioseq_batch_theme",False):
            return original_idle(self)
    cls.update_idletasks=update_scroll_idle
    def set_scroll(self,start,end):
        start,end=float(start),float(end)
        changed=(start,end)!=(self._start_value,self._end_value)
        self._start_value,self._end_value=start,end
        if not changed or getattr(self,"_bioseq_replaced",False) or getattr(self,"_bioseq_draw_job",None) is not None:return
        def draw():
            self._bioseq_draw_job=None
            try:
                if self.winfo_exists() and self.winfo_ismapped() and not getattr(self,"_bioseq_replaced",False):self._draw()
            except tk.TclError:pass
        self._bioseq_draw_job=self.after_idle(draw)
        if not getattr(self,"_bioseq_cancel_bound",False):
            self._bioseq_cancel_bound=True
            def cancel(event):
                if event.widget is self:
                    job=getattr(self,"_bioseq_draw_job",None)
                    if job is not None:
                        try:self.after_cancel(job)
                        except tk.TclError:pass
            tk.Misc.bind(self,"<Destroy>",cancel,add="+")
    cls.set=set_scroll


try:_install_deferred_scrollbar()
except (ImportError,AttributeError):pass


def _install_single_wheel_dispatcher():
    """Replace per-scroll-frame global wheel callbacks with one root handler.

    CustomTkinter's per-instance bindings otherwise survive view destruction.
    Route wheel events solely to the nearest scrollable ancestor and preserve
    native text-box scrolling and Shift-wheel orientation.
    """
    import sys
    import tkinter as tk
    import weakref
    import customtkinter as ctk
    cls=ctk.CTkScrollableFrame
    if getattr(cls,"_bioseq_wheel_dispatcher",False):return
    original_init=cls.__init__
    original_bind_all=cls.bind_all
    cls._bioseq_wheel_dispatcher=True
    def bind_all(self,sequence=None,func=None,add=None):
        if getattr(self,"_bioseq_building",False) and sequence in ("<MouseWheel>","<Button-4>","<Button-5>","<KeyPress-Shift_L>","<KeyPress-Shift_R>","<KeyRelease-Shift_L>","<KeyRelease-Shift_R>") and getattr(func,"__self__",None) is self:
            return None
        return original_bind_all(self,sequence,func,add)
    def initialize(self,*args,**kwargs):
        self._bioseq_building=True
        try:original_init(self,*args,**kwargs)
        finally:self._bioseq_building=False
        self._parent_canvas._bioseq_scroll_owner=weakref.ref(self)
        root=self._root()
        if getattr(root,"_bioseq_wheel_ready",False):return
        root._bioseq_wheel_ready=True
        def dispatch(event):
            widget=event.widget
            if not isinstance(widget,tk.Misc):
                try:widget=root.nametowidget(str(widget))
                except (KeyError,tk.TclError):return
            node=widget
            while node is not None:
                if isinstance(node,(ctk.CTkTextbox,ctk.CTkSlider,ctk.CTkScrollbar,tk.Scrollbar)):return
                owner=getattr(node,"_bioseq_scroll_owner",None)
                target=node if isinstance(node,cls) else owner() if owner else None
                if target is not None:
                    node=target
                    if node.winfo_exists() and node.winfo_ismapped():
                        node._shift_pressed=bool(getattr(event,"state",0)&1)
                        try:node._mouse_wheel_all(event)
                        finally:node._shift_pressed=False
                    return
                node=getattr(node,"master",None)
        if "linux" in sys.platform:
            root.bind_all("<Button-4>",dispatch,add="+");root.bind_all("<Button-5>",dispatch,add="+")
        else:root.bind_all("<MouseWheel>",dispatch,add="+")
    cls.bind_all=bind_all;cls.__init__=initialize


try:_install_single_wheel_dispatcher()
except (ImportError,AttributeError):pass


def use_native_scrollbars(frame):
    """Use the platform scrollbar without CTk's recursive redraw-on-scroll."""
    import tkinter as tk
    import customtkinter as ctk
    if not isinstance(frame,tk.Misc):return
    stack=[frame]
    while stack:
        w=stack.pop()
        if isinstance(w,ctk.CTkScrollableFrame) and not getattr(w,"_bioseq_native_scrollbar",None):
            try:
                original=w._scrollbar;canvas=w._parent_canvas;parent=w._parent_frame
                direction=getattr(w,"_orientation","vertical");old_grid=original.grid_info()
                # Tk's native control draws itself. Preserve wheel, drag, scroll
                # region and layout; the original hidden CTk object keeps its API.
                bar=tk.Scrollbar(parent,orient=direction,command=canvas.yview if direction=="vertical" else canvas.xview,
                    width=10,bd=0,highlightthickness=0,elementborderwidth=0,relief="flat",
                    troughcolor=color("#f5f6fa","surface"),background=color("#cbd5e1","surface"),activebackground=color("#94a3b8","surface"))
                original._bioseq_replaced=True
                job=getattr(original,"_bioseq_draw_job",None)
                if job is not None:
                    try:original.after_cancel(job)
                    except tk.TclError:pass
                    original._bioseq_draw_job=None
                original.grid_forget();old_grid.pop("in",None);bar.grid(**old_grid)
                if direction=="vertical":canvas.configure(yscrollcommand=bar.set);bar.set(*canvas.yview())
                else:canvas.configure(xscrollcommand=bar.set);bar.set(*canvas.xview())
                w._bioseq_native_scrollbar=bar
                bar._bioseq_palette_refresh=lambda b=bar:b.configure(
                    troughcolor=color("#f5f6fa","surface"),background=color("#cbd5e1","surface"),
                    activebackground=color("#94a3b8","surface"))
            except (tk.TclError,AttributeError,TypeError):pass
        try:stack.extend(w.winfo_children())
        except tk.TclError:pass


def refresh_dashboard_if_visible(owner):
    """A background alignment may finish while its author views Dashboard."""
    if getattr(owner,"_visible_page_key",None)!="show_dashboard":return
    target=owner.content;jobs=getattr(owner,"_bioseq_refresh_jobs",None)
    if jobs is None:owner._bioseq_refresh_jobs=jobs={}
    prior=jobs.pop("show_dashboard",None)
    if prior is not None:
        try:owner.after_cancel(prior)
        except Exception:pass
    def refresh_now():
        jobs.pop("show_dashboard",None)
        if owner.winfo_exists() and owner.content is target and not getattr(owner,"_busy_alignment",False):owner.show_dashboard()
    jobs["show_dashboard"]=owner.after(100,refresh_now)


def schedule_theme_prewarm(owner):
    """Warm inactive workspaces one at a time, only after the new theme is visible.

    A click on a not-yet-ready workspace still builds it in the existing staged
    deck. Never put a placeholder or partly drawn screen in front of the user.
    """
    import tkinter as tk
    import time
    root=owner.winfo_toplevel()
    if getattr(owner,"_bioseq_theme_prewarm_job",None) is not None:return
    order=("show_dashboard","show_sequence_analysis","show_sequence_matching","show_manage_users","show_reset_requests",
           "show_stored_data","show_activity_logs","show_history","show_profile")
    def step():
        owner._bioseq_theme_prewarm_job=None
        try:
            if root.current_frame is not owner or not owner.winfo_exists() or not owner.winfo_ismapped():return
            cache=owner._page_cache
            pending=[name for name in order if name not in cache and callable(getattr(owner,name,None))]
            if not pending:return
            if getattr(owner,"_busy_alignment",False) or time.monotonic()-getattr(root,"_bioseq_last_input",0)<.35:
                owner._bioseq_theme_prewarm_job=owner.after(180,step);return
            getattr(owner,pending[0])(_prepare_only=True)
            if len(pending)>1:owner._bioseq_theme_prewarm_job=owner.after(180,step)
        except tk.TclError:pass
    owner._bioseq_theme_prewarm_job=owner.after(80,step)


def staged_page(method):
    """Retain ready workspaces and raise them, instead of recreating them.

    Editors keep drafts and results. Data-backed workspaces are shown instantly
    from cache and refreshed only after the local database actually changes.
    """
    from functools import wraps
    import tkinter as tk
    import customtkinter as ctk
    key=method.__name__
    editors={"show_sequence_analysis","show_sequence_matching"}
    pages=editors|{"show_dashboard","show_manage_users","show_reset_requests","show_stored_data","show_activity_logs","show_history","show_profile"}
    cacheable=key in pages
    def stamp(self):
        path=getattr(getattr(self,"db",None),"db_name",None)
        if not path or path==":memory:":return None
        out=[]
        for suffix in ("","-wal"):
            try:
                v=os.stat(str(path)+suffix);out.append((v.st_mtime_ns,v.st_size))
            except OSError:out.append(None)
        return tuple(out)
    def glows(frame):
        if hasattr(frame,"_bioseq_glows"):return list(frame._bioseq_glows)
        result=[];stack=[frame]
        while stack:
            w=stack.pop()
            if hasattr(w,"_rim_geometry"):result.append(w)
            stack.extend(w.winfo_children())
        return result
    def stop_hidden_hover(self,frame):
        if not isinstance(frame,tk.Misc) or not frame.winfo_exists() or self.content is frame:return
        entry=next((e for e in self._page_cache.values() if e["frame"] is frame),None)
        for w in glows(frame) if hasattr(frame,"_bioseq_glows") else (entry.get("glows",[]) if entry is not None else []):
            try:
                if w.winfo_exists() and getattr(w,"_running",False) and hasattr(w,"_rim_geometry"):
                    job=getattr(w,"_hover_job",None)
                    if job is not None:
                        try:w.after_cancel(job)
                        except tk.TclError:pass
                    if hasattr(w,"_hide_hover"):w._hide_hover()
                    else:
                        w._hover_job=None;w._running=False;w._hover=0.;w._render_state=None
                        if w._rim and w._image:w._image.configure(data=w._render_rim(w._rim,None,0),format="PPM")
            except tk.TclError:pass
    @wraps(method)
    def wrapped(self,*args,**kwargs):
        prewarm=kwargs.pop("_prepare_only",False)
        force=kwargs.pop("_force_reload",False)
        old=self.content
        if getattr(self,"_staging_page",False):return method(self,*args,**kwargs)
        cache=getattr(self,"_page_cache",None)
        if cache is None:self._page_cache=cache={}
        previous=getattr(self,"_visible_page_key",None)
        # A single responsive deck owns every cached page. Hidden frames use
        # fixed pixel dimensions outside its clipped viewport, preventing resize
        # and repaint work from cascading into every cached editor/table.
        # Only the active page follows the visible viewport.
        deck=getattr(self,"_page_deck",None)
        if previous is None and deck is None and isinstance(old,tk.Misc) and not old.winfo_children() and not prewarm:
            parent=old.master
            deck=ctk.CTkFrame(parent,fg_color=old.cget("fg_color") or color("#f5f6fa","surface"),corner_radius=0)
            deck.grid(row=1,column=0,sticky="nsew",padx=18,pady=(8,15))
            old.destroy()
            old=ctk.CTkFrame(deck,fg_color=deck.cget("fg_color"),corner_radius=0)
            tk.Place.place_configure(old,x=0,y=0,relwidth=1,relheight=1,width=0,height=0)
            from weakref import WeakSet
            old._bioseq_glows=WeakSet();old._bioseq_page_owner=self
            self.content=old;self._page_deck=deck
            self.update_idletasks()
        def freeze(frame):
            if deck is None:return
            if not frame.winfo_exists():return
            w,h=deck.winfo_width(),deck.winfo_height()
            if w>1 and h>1:tk.Place.place_configure(frame,x=-w-32,y=0,relwidth=0,relheight=0,width=w,height=h)
        def prepare_size(frame):
            if deck is None:
                if frame.winfo_manager()!="grid":frame.grid(row=1,column=0,sticky="nsew",padx=18,pady=(8,15))
                return
            w,h=deck.winfo_width(),deck.winfo_height()
            if w>1 and h>1 and (frame.winfo_width()!=w or frame.winfo_height()!=h):
                # Reflow hidden page to the current window while old stays in
                # front, not during expose of its text widgets.
                tk.Place.place_configure(frame,x=-w-32,y=0,relwidth=0,relheight=0,width=w,height=h)
                self.update_idletasks()
        def activate(frame):
            ensure_page_palette(frame)
            if deck is not None:tk.Place.place_configure(frame,x=0,y=0,relwidth=1,relheight=1,width=0,height=0)
            frame.lift()
            # A cached page remains mapped underneath. Never leave input
            # focus in its hidden editor after the user navigates away.
            if isinstance(frame,tk.Misc) and frame is not old:
                try:
                    focused=self.focus_get()
                    node=focused
                    while node is not None:
                        if node is old:
                            frame.focus_set();break
                        node=getattr(node,"master",None)
                except tk.TclError:pass
        old_state=(getattr(self,"_capture_state",None),getattr(self,"_restore_state",None),getattr(self,"_pager",None))
        busy=getattr(self,"_busy_alignment",False)
        def state():return (getattr(self,"_capture_state",None),getattr(self,"_restore_state",None),getattr(self,"_pager",None))
        def set_state(v):self._capture_state,self._restore_state,self._pager=v
        if previous in cache and cache[previous]["frame"] is old:cache[previous]["state"]=old_state
        # Refresh buttons explicitly rebuild the current data page. A sidebar
        # click (including the currently selected page) simply shows its cache.
        navigating=getattr(self,"_switching_tab",False)
        if args or kwargs:force=True
        if previous==key and key not in editors and not navigating and not prewarm:force=True
        if prewarm and key in cache:return None
        if cacheable and key in cache and not force:
            entry=cache[key];frame=entry["frame"]
            if frame.winfo_exists():
                if frame is not old:
                    prepare_size(frame)
                    self.content=frame;set_state(entry["state"])
                    pending=getattr(frame,"_bioseq_pending_render",None)
                    if pending is not None:
                        frame._bioseq_pending_render=None;pending();self.update_idletasks()
                    activate(frame);self._visible_page_key=key
                    if previous not in cache:old.destroy()
                    else:
                        freeze(old)
                        if isinstance(old,tk.Misc):self.after_idle(lambda f=old:stop_hidden_hover(self,f))
                # No layout, card rendering, or database query in the fast path.
                # Check file metadata after the cached page is already visible.
                if key not in editors and isinstance(self,tk.Misc):
                    jobs=getattr(self,"_bioseq_refresh_jobs",None)
                    if jobs is None:self._bioseq_refresh_jobs=jobs={}
                    prior=jobs.pop(key,None)
                    if prior is not None:
                        try:self.after_cancel(prior)
                        except tk.TclError:pass
                    def refresh_changed():
                        jobs.pop(key,None)
                        if self.winfo_exists() and self.content is frame and not getattr(self,"_busy_alignment",False):
                            if stamp(self)!=entry["stamp"]:wrapped(self,_force_reload=True)
                    jobs[key]=self.after(100,refresh_changed)
                return None
            cache.pop(key,None)
        # Initial page already has an empty container; don't create another.
        if previous is None and not old.winfo_children() and not prewarm:
            # A theme swap that starts on Analysis/Matching/etc. need not
            # construct an invisible dashboard first. Set up its deck and nav
            # lifecycle normally, then main._build_frame invokes the actual
            # selected workspace before the new host is ever revealed.
            root=self.winfo_toplevel() if isinstance(self,tk.Misc) else None
            skip_dashboard=(key=="show_dashboard" and getattr(root,"_bioseq_batch_theme",False)
                            and getattr(root,"_bioseq_theme_target",None) not in (None,"dashboard"))
            result=None if skip_dashboard else method(self,*args,**kwargs)
            self._visible_page_key=key
            if not skip_dashboard:
                use_native_scrollbars(old)
                if cacheable:cache[key]={"frame":old,"state":state(),"stamp":stamp(self),"glows":glows(old)}
            # In the idle period after the dashboard appears, prepare each tool
            # separately below the visible page. No work is needed on first click.
            if key=="show_dashboard" and isinstance(self,tk.Misc):
                # Only the previously selected and newly selected sidebar items
                # need a color update. Avoid repainting the other buttons.
                if hasattr(self,"_update_nav_styles") and not getattr(self,"_nav_delta_installed",False):
                    self._nav_delta_installed=True
                    original_nav_update=self._update_nav_styles
                    painted=[getattr(self,"active_tab",None)]
                    def update_changed_nav():
                        current=getattr(self,"active_tab",None)
                        if current==painted[0]:return
                        all_buttons=self.nav_buttons
                        self.nav_buttons={k:v for k,v in all_buttons.items() if k in (painted[0],current)}
                        try:original_nav_update()
                        finally:self.nav_buttons=all_buttons
                        painted[0]=current
                    self._update_nav_styles=update_changed_nav
                # Prepare every navigation page while the new dashboard host
                # is still behind the login screen. No delayed 200–700ms work
                # competes with a user's first click after sign-in.
                # On ordinary sign-in all pages are prepared in advance. A
                # palette switch prepares just the requested workspace first;
                # the old theme stays intact until this smaller host is ready.
                if not getattr(self.winfo_toplevel(),"_bioseq_batch_theme",False):
                    for name in ("show_sequence_analysis","show_sequence_matching","show_manage_users","show_reset_requests","show_stored_data","show_activity_logs","show_history","show_profile"):
                        builder=getattr(self,name,None)
                        if callable(builder) and name not in self._page_cache:builder(_prepare_only=True)
                # All inactive deck pages already have frozen dimensions.
                # No root-level Configure listener, no repeated unmapping or
                # redraw of hidden widgets while dragging/maximizing a window.
                top=self.winfo_toplevel()
                def stop_on_unmap(event):
                    if event.widget is not top:return
                    for entry in self._page_cache.values():
                        for g in entry.get("glows",[]):
                            if g.winfo_exists() and hasattr(g,"_hide_hover"):g._hide_hover()
                unmap_bind=tk.Misc.bind(top,"<Unmap>",stop_on_unmap,add="+")
                def detach_resize(event):
                    if event.widget is self:
                        try:tk.Misc.unbind(top,"<Unmap>",unmap_bind)
                        except tk.TclError:pass
                        for job in getattr(self,"_bioseq_refresh_jobs",{}).values():
                            try:self.after_cancel(job)
                            except tk.TclError:pass
                        getattr(self,"_bioseq_refresh_jobs",{}).clear()
                        job=getattr(self,"_bioseq_theme_prewarm_job",None)
                        if job is not None:
                            try:self.after_cancel(job)
                            except tk.TclError:pass
                            self._bioseq_theme_prewarm_job=None
                tk.Misc.bind(self,"<Destroy>",detach_resize,add="+")
                # Standard keyboard navigation with no added animation. Bind
                # to this session only; remove when the dashboard logs out.
                keybindings=[]
                def shortcut(_event,callback):
                    if self.winfo_exists() and self.winfo_ismapped():callback();return "break"
                for index,name in enumerate(self.nav_buttons,1):
                    sequence=f"<Control-Key-{index}>"
                    ident=tk.Misc.bind(top,sequence,lambda e,k=name:shortcut(e,self.nav_buttons[k].invoke),add="+")
                    keybindings.append((sequence,ident))
                if hasattr(self,"global_search"):
                    keybindings.append(("<Control-f>",tk.Misc.bind(top,"<Control-f>",lambda e:shortcut(e,self.global_search.focus_set),add="+")))
                # Skip mapped-but-hidden page controls during native Tab
                # traversal, without changing normal editor/textarea behavior.
                def is_hidden_page_widget(widget):
                    node=widget
                    while node is not None:
                        if getattr(node,"_bioseq_page_owner",None) is self:
                            return node is not self.content
                        node=getattr(node,"master",None)
                    return False
                def skip_hidden_tab(event,backward=False):
                    if not self.winfo_exists() or not self.winfo_ismapped():return
                    current=self.focus_get()
                    if current is None:return
                    try:
                        step=lambda w:w.tk_focusPrev() if backward else w.tk_focusNext()
                        candidate=step(current)
                        if candidate is None or not is_hidden_page_widget(candidate):return
                        visited={str(current)}
                        while candidate is not None and is_hidden_page_widget(candidate):
                            if str(candidate) in visited:
                                self.content.focus_set();return "break"
                            visited.add(str(candidate));candidate=step(candidate)
                        if candidate is not None:candidate.focus_set()
                        else:self.content.focus_set()
                        return "break"
                    except tk.TclError:return
                for sequence,backwards in (("<Tab>",False),("<Shift-Tab>",True),("<ISO_Left_Tab>",True)):
                    keybindings.append((sequence,tk.Misc.bind(top,sequence,lambda e,b=backwards:skip_hidden_tab(e,b),add="+")))
                def release_keys(event):
                    if event.widget is self:
                        for seq,ident in keybindings:
                            try:tk.Misc.unbind(top,seq,ident)
                            except tk.TclError:pass
                tk.Misc.bind(self,"<Destroy>",release_keys,add="+")
                # Reserve the admin header's maximum height so raising a new
                # workspace does not resize every cached underlying frame.
                title=getattr(self,"page_title_lbl",None)
                if title is not None:
                    bar=title.master.master
                    try:
                        if title.master.winfo_manager()=="grid":bar.grid_rowconfigure(0,minsize=round(64*bar._get_widget_scaling()))
                    except (AttributeError,tk.TclError):pass
            return result
        # Build only missing or changed views. Keep the old workspace on-screen
        # throughout preparation, then perform one raise; old cached views stay
        # mapped underneath, so no Map/Unmap or geometry work is needed on return.
        stage=ctk.CTkFrame(old.master,fg_color=old.cget("fg_color") or color("#f5f6fa","surface"),corner_radius=0)
        if deck is not None:
            from weakref import WeakSet
            stage._bioseq_glows=WeakSet();stage._bioseq_page_owner=self
            w,h=deck.winfo_width(),deck.winfo_height()
            if w>1 and h>1:tk.Place.place_configure(stage,x=-w-32,y=0,width=w,height=h)
            else:tk.Place.place_configure(stage,x=0,y=0,relwidth=1,relheight=1,width=0,height=0)
        else:stage.grid(row=1,column=0,sticky="nsew",padx=18,pady=(8,15))
        stage.lower(old)
        self.content=stage;self._staging_page=True
        prior_entry=cache.get(key)
        try:
            result=method(self,*args,**kwargs)
            pending_states=getattr(self,"_bioseq_pending_page_states",{})
            pending_scrolls=getattr(self,"_bioseq_pending_page_scrolls",{})
            restored=key in pending_states and self._restore_state is not None
            if restored:self._restore_state(pending_states[key])
            use_native_scrollbars(stage)
            # During a palette change main._present() lays out the complete
            # new host once, before showing it. Repeated per-page layout / glow
            # flushing here only paints partial hidden trees that will be laid
            # out again at the final host reveal.
            batch=prewarm and isinstance(self,tk.Misc) and getattr(self.winfo_toplevel(),"_bioseq_batch_theme",False)
            if not batch:
                self.update_idletasks()
                stack=[stage]
                while stack:
                    w=stack.pop()
                    if hasattr(w,"_rim_geometry") and hasattr(w,"_resize"):
                        job=getattr(w,"_resize_job",None)
                        if job is not None:
                            try:w.after_cancel(job)
                            except tk.TclError:pass
                        w._resize()
                    stack.extend(w.winfo_children())
                self.update_idletasks()
            if restored:
                positions=pending_scrolls.get(key,())
                if positions:
                    self.update_idletasks()
                    scrollables=[];stack=[stage]
                    while stack:
                        item=stack.pop()
                        if isinstance(item,ctk.CTkScrollableFrame):scrollables.append(item)
                        stack.extend(reversed(item.winfo_children()))
                    for viewport,position in zip(scrollables,positions):viewport._parent_canvas.yview_moveto(position)
                    self.update_idletasks()
                pending_states.pop(key,None);pending_scrolls.pop(key,None)
            if cacheable:cache[key]={"frame":stage,"state":state(),"stamp":stamp(self),"glows":glows(stage)}
        except Exception:
            self.content=old;set_state(old_state);self._busy_alignment=busy;stage.destroy();raise
        finally:self._staging_page=False
        self._busy_alignment=busy or getattr(self,"_busy_alignment",False)
        if prewarm:
            freeze(stage);self.content=old;set_state(old_state);self._busy_alignment=busy;return result
        activate(stage);self._visible_page_key=key
        if previous not in cache or (previous==key and prior_entry and prior_entry["frame"] is old):old.destroy()
        else:
            freeze(old)
            if isinstance(old,tk.Misc):self.after_idle(lambda f=old:stop_hidden_hover(self,f))
        # A stale cached entry can be replaced while another page is visible.
        if prior_entry and prior_entry["frame"] is not old and prior_entry["frame"].winfo_exists():prior_entry["frame"].destroy()
        return result
    return wrapped


# Render the expensive card and donut shapes in Pillow's native drawing engine.
# Pillow is optional; the fallback deliberately uses cheap analytical edges.
from functools import lru_cache
import math

try:
    from PIL import Image, ImageDraw, ImageChops
except ImportError:
    Image=ImageDraw=ImageChops=None


def _rgb(hex_color):
    return tuple(int(hex_color.lstrip("#")[i:i+2],16) for i in (0,2,4))


def _clamp(v):return max(0.,min(1.,v))


def fast_rim_geometry(w,h,scale,background,surface,border_color,radius=12,margin=4):
    w=max(1,int(w));h=max(1,int(h));scale=max(.75,min(3.,float(scale)))
    inset=margin*scale;r=min(radius*scale,max(1.,(min(w,h)-2*inset)/2))
    outer=max(.5,inset-2.6*scale);orr=max(.5,min(r+inset-outer,(min(w,h)-2*outer)/2))
    edge=.8*scale;bg=_rgb(background);face=_rgb(surface);border=tuple(round(.62*a+.38*b) for a,b in zip(face,_rgb(border_color)))
    header=f"P6\n{w} {h}\n255\n".encode("ascii")
    if Image is not None:
        ss=3;size=(w*ss,h*ss);box=getattr(Image,"Resampling",Image).BOX
        def mask(pad,rad):
            out=Image.new("L",size,0)
            x0,y0=round(pad*ss),round(pad*ss);x1,y1=size[0]-1-x0,size[1]-1-y0
            if x1>x0 and y1>y0:ImageDraw.Draw(out).rounded_rectangle((x0,y0,x1,y1),radius=max(0,round(rad*ss)),fill=255)
            return out.resize((w,h),box)
        inner=mask(inset,r);face_mask=mask(inset+edge,max(0,r-edge));halo=ImageChops.subtract(mask(outer,orr),inner)
        im=Image.new("RGB",(w,h),bg);rim=Image.new("RGB",(w,h),border)
        highlight=tuple(round(c+(255-c)*.12) for c in border)
        ImageDraw.Draw(rim).rectangle((0,0,w-1,max(0,h//3-1)),fill=highlight)
        im.paste(rim,(0,0),inner);im.paste(face,(0,0,w,h),face_mask)
        pixels=[(i*3,i%w+.5,i//w+.5,a/255.) for i,a in enumerate(halo.tobytes()) if a]
        return w,h,im.tobytes(),bg,pixels,header
    # The fallback evaluates only pixels near the outside edges. All interior
    # scanline pixels are filled with a single slice, not Python pixel loops.
    base=bytearray(bytes(bg)*(w*h));face_bytes=bytes(face);pixels=[]
    def sd(x,y,pad,rad):
        qx=abs(x-w/2)-max(0,w/2-pad-rad);qy=abs(y-h/2)-max(0,h/2-pad-rad)
        return math.hypot(max(qx,0),max(qy,0))+min(max(qx,qy),0)-rad
    for y in range(h):
        yy=y+.5;rad=max(0,r-edge);pad=inset+edge;dy=max(pad+rad-yy,yy-(h-pad-rad),0.)
        cut=rad-math.sqrt(max(0.,rad*rad-dy*dy)) if rad else 0.
        first=math.ceil(pad+cut+1);last=w-first
        if yy<pad+1 or yy>h-pad-1 or last<first:first=last=w
        if last>first:base[(y*w+first)*3:(y*w+last)*3]=face_bytes*(last-first)
        rim_color=tuple(round(c+(255-c)*(.12 if y<h/3 else 0)) for c in border)
        for x in (*range(0,first),*range(last,w)):
            xx=x+.5;inside=_clamp(.5-sd(xx,yy,inset,r));f=min(inside,_clamp(.5-sd(xx,yy,pad,rad)));ring=max(0.,_clamp(.5-sd(xx,yy,outer,orr))-inside);pos=(y*w+x)*3
            if inside:base[pos:pos+3]=bytes(round(face[k]*f+rim_color[k]*(inside-f)+bg[k]*(1-inside)) for k in range(3))
            if ring:pixels.append((pos,xx,yy,ring))
    return w,h,bytes(base),bg,pixels,header


@lru_cache(maxsize=64)
def fast_donut_pixels(count_items,color_items,size,samples,background):
    size=max(1,int(size));bg=_rgb(background);colors=dict(color_items);values=[(n,_rgb(colors[k])) for k,n in count_items if n>0];total=sum(n for n,_ in values)
    header=f"P6\n{size} {size}\n255\n".encode("ascii")
    if not total:return header+bytes(bg)*(size*size)
    if Image is not None:
        ss=max(2,min(4,int(samples)));d=size*ss;c=d/2;r=d*.43;hole=d*.255
        im=Image.new("RGB",(d,d),bg);draw=ImageDraw.Draw(im);bounds=(round(c-r),round(c-r),round(c+r)-1,round(c+r)-1);running=-90.
        for n,ink in values:
            end=running+360*n/total;draw.pieslice(bounds,start=running,end=end,fill=ink);running=end
        draw.ellipse((round(c-hole),round(c-hole),round(c+hole)-1,round(c+hole)-1),fill=bg)
        return header+im.resize((size,size),getattr(Image,"Resampling",Image).BOX).tobytes()
    # Fast fallback with one angular lookup per pixel and soft circular edges.
    ends=[];inks=[];running=0.
    for n,ink in values:running+=math.tau*n/total;ends.append(running);inks.append(ink)
    from bisect import bisect_right
    out=bytearray();c=size/2;outer=size*.43;inner=size*.255
    for y in range(size):
        for x in range(size):
            dx=x+.5-c;dy=y+.5-c;r=math.hypot(dx,dy);coverage=min(_clamp(outer+.5-r),_clamp(r-inner+.5))
            if not coverage:out.extend(bg);continue
            ink=inks[min(len(inks)-1,bisect_right(ends,(math.atan2(dy,dx)+math.pi/2)%math.tau))];out.extend(round(a+(b-a)*coverage) for a,b in zip(bg,ink))
    return header+out
