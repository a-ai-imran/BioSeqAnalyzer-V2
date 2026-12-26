from ui.theme_mode import schedule_theme_prewarm, color as theme_color, label as theme_label, get_mode as theme_get_mode, toggle as theme_toggle, register as theme_register
import os
import sys
import time
from contextlib import contextmanager
from pathlib import Path


# Some MSYS2 virtual environments cannot discover the system Tcl/Tk libraries.
# Only set a path when its actual initialization file exists.
if sys.platform.startswith("win") or "msys" in sys.base_prefix.lower():
    library_roots = [
        Path(sys.base_prefix) / "lib",
        Path(sys.base_prefix) / "tcl",
        Path(r"C:\msys64\ucrt64\lib"),
    ]
    for key, folder, marker in (
        ("TCL_LIBRARY", "tcl8.6", "init.tcl"),
        ("TK_LIBRARY", "tk8.6", "tk.tcl"),
    ):
        existing = os.environ.get(key)
        if existing and (Path(existing) / marker).is_file():
            continue
        for root in library_roots:
            candidate = root / folder
            if (candidate / marker).is_file():
                os.environ[key] = str(candidate)
                break


import customtkinter as ctk
import tkinter as tk
from tkinter import simpledialog, messagebox

from database.db_manager import DatabaseManager
from ui.admin_dashboard import AdminDashboard
from ui.login_window import LoginWindow
from ui.user_dashboard import UserDashboard

ctk.set_appearance_mode(theme_get_mode().lower())
ctk.set_default_color_theme("blue")


# A native Windows owned, opaque layered window holds the old client bitmap
# while Tk's already prepared replacement paints. It never hides or redraw-
# locks the real application window. Microsoft UpdateLayeredWindow replaces
# the entire layered bitmap in one operation; no fade or animation is added.
_RDW_FULL = 0x0001 | 0x0004 | 0x0080 | 0x0100 | 0x0400


class _WindowsThemeShield:
    def __init__(self,user32,dwm,owner,overlay):
        self.user32=user32;self.dwm=dwm;self.owner=owner;self.overlay=overlay

    @classmethod
    def create(cls,window):
        import ctypes
        from ctypes import wintypes as w
        from ctypes import byref
        def unavailable(reason):
            if os.environ.get("BIOSEQ_THEME_FRAME_AUDIT")=="1":
                print(f"Theme snapshot fallback: {reason} (Win32 error {ctypes.get_last_error()})",flush=True)
            return None
        u=ctypes.WinDLL("user32",use_last_error=True)
        g=ctypes.WinDLL("gdi32",use_last_error=True)
        d=ctypes.WinDLL("dwmapi",use_last_error=True)
        def signature(dll,name,result,*args):
            fn=getattr(dll,name);fn.restype=result;fn.argtypes=args;return fn
        handle=w.HANDLE;hwnd=w.HWND;hdc=w.HDC;integer=ctypes.c_int
        signature(u,"GetAncestor",hwnd,hwnd,w.UINT)
        signature(u,"GetForegroundWindow",hwnd)
        signature(u,"IsWindow",w.BOOL,hwnd)
        signature(u,"IsWindowVisible",w.BOOL,hwnd)
        signature(u,"IsIconic",w.BOOL,hwnd)
        signature(u,"GetClientRect",w.BOOL,hwnd,ctypes.POINTER(w.RECT))
        signature(u,"ClientToScreen",w.BOOL,hwnd,ctypes.POINTER(w.POINT))
        signature(u,"GetSystemMetrics",integer,integer)
        signature(u,"GetDC",hdc,hwnd)
        signature(u,"ReleaseDC",integer,hwnd,hdc)
        signature(u,"CreateWindowExW",hwnd,w.DWORD,w.LPCWSTR,w.LPCWSTR,w.DWORD,
                  integer,integer,integer,integer,hwnd,handle,handle,ctypes.c_void_p)
        signature(u,"UpdateLayeredWindow",w.BOOL,hwnd,hdc,ctypes.POINTER(w.POINT),
                  ctypes.POINTER(w.SIZE),hdc,ctypes.POINTER(w.POINT),w.DWORD,ctypes.c_void_p,w.DWORD)
        signature(u,"SetWindowPos",w.BOOL,hwnd,hwnd,integer,integer,integer,integer,w.UINT)
        signature(u,"DestroyWindow",w.BOOL,hwnd)
        signature(u,"RedrawWindow",w.BOOL,hwnd,ctypes.POINTER(w.RECT),w.HRGN,w.UINT)
        signature(g,"CreateCompatibleDC",hdc,hdc)
        signature(g,"CreateCompatibleBitmap",handle,hdc,integer,integer)
        signature(g,"SelectObject",handle,hdc,handle)
        signature(g,"BitBlt",w.BOOL,hdc,integer,integer,integer,integer,hdc,integer,integer,w.DWORD)
        signature(g,"DeleteObject",w.BOOL,handle)
        signature(g,"DeleteDC",w.BOOL,hdc)
        signature(d,"DwmFlush",ctypes.c_long)
        try:
            raw=str(window.tk.call("wm","frame",window._w))
            try:owner=int(raw,0)
            except ValueError:owner=int(raw)
        except (AttributeError,ValueError,TypeError,tk.TclError):owner=int(window.winfo_id())
        owner=u.GetAncestor(owner,2) or owner
        foreground=u.GetForegroundWindow()
        foreground=u.GetAncestor(foreground,2) or foreground if foreground else None
        if not owner or foreground!=owner or not u.IsWindowVisible(owner) or u.IsIconic(owner):return unavailable("window is not visible foreground owner")
        rect=w.RECT();origin=w.POINT(0,0)
        if not u.GetClientRect(owner,byref(rect)) or not u.ClientToScreen(owner,byref(origin)):return unavailable("client rectangle unavailable")
        width,height=rect.right-rect.left,rect.bottom-rect.top
        x,y=origin.x,origin.y
        vx,vy=u.GetSystemMetrics(76),u.GetSystemMetrics(77)
        vw,vh=u.GetSystemMetrics(78),u.GetSystemMetrics(79)
        # Copy only the visible client rectangle, never surrounding desktop.
        if width<100 or height<100 or width*height>32_000_000:return unavailable("client size outside supported bounds")
        if x<vx or y<vy or x+width>vx+vw or y+height>vy+vh:return unavailable(f"client {x},{y},{width},{height} outside desktop {vx},{vy},{vw},{vh}")
        screen=memory=bitmap=prior=overlay=None
        success=False
        try:
            screen=u.GetDC(None)
            if not screen:return unavailable("GetDC")
            memory=g.CreateCompatibleDC(screen)
            if not memory:return unavailable("CreateCompatibleDC")
            bitmap=g.CreateCompatibleBitmap(screen,width,height)
            if not bitmap:return unavailable("CreateCompatibleBitmap")
            prior=g.SelectObject(memory,bitmap)
            if not prior:return unavailable("SelectObject")
            # SRCCOPY | CAPTUREBLT, only the client's pixels. Bitmap remains
            # in-process and is never saved, transmitted, or retained.
            if not g.BitBlt(memory,0,0,width,height,screen,x,y,0x00CC0020|0x40000000):return unavailable("BitBlt")
            # A hidden owned popup, no activation/taskbar entry. Install the
            # complete opaque bitmap before letting the compositor show it.
            exstyle=0x00080000|0x08000000|0x00000080
            overlay=u.CreateWindowExW(exstyle,"STATIC","",0x80000000,x,y,width,height,owner,None,None,None)
            if not overlay:return unavailable("CreateWindowExW")
            point=w.POINT(x,y);size=w.SIZE(width,height);source=w.POINT(0,0)
            if not u.UpdateLayeredWindow(overlay,screen,byref(point),byref(size),memory,byref(source),0,None,4):return unavailable("UpdateLayeredWindow")
            # SWP_NOACTIVATE | SWP_SHOWWINDOW; owner stays mapped throughout.
            if not u.SetWindowPos(overlay,None,x,y,width,height,0x0010|0x0040):return unavailable("SetWindowPos")
            d.DwmFlush()
            success=True
            return cls(u,d,owner,overlay)
        finally:
            if overlay and not success:u.DestroyWindow(overlay)
            if prior and memory:g.SelectObject(memory,prior)
            if bitmap:g.DeleteObject(bitmap)
            if memory:g.DeleteDC(memory)
            if screen:u.ReleaseDC(None,screen)

    def finish_paint(self):
        # Paint the mapped owner and all native children while the separate
        # layered bitmap still covers it. Wait for DWM before removing cover.
        if self.user32.IsWindow(self.owner) and not self.user32.IsIconic(self.owner):
            self.user32.RedrawWindow(self.owner,None,None,_RDW_FULL)
            self.dwm.DwmFlush()

    def close(self):
        overlay,self.overlay=self.overlay,None
        if overlay and self.user32.IsWindow(overlay):
            self.user32.DestroyWindow(overlay)
            self.dwm.DwmFlush()


@contextmanager
def _atomic_windows_reveal(window,enabled=True,*,factory=None):
    """Retain one already complete old bitmap until the live host is painted.

    Unsupported/unfocused/hidden windows use direct Tk rendering. The native
    cover is separate, opaque, owned, non-activating, and always destroyed.
    """
    if not enabled or (factory is None and os.name!="nt"):
        yield False;return
    shield=None
    try:
        if window.winfo_viewable():shield=(factory or _WindowsThemeShield.create)(window)
    except Exception as error:
        if os.environ.get("BIOSEQ_THEME_FRAME_AUDIT")=="1":print(f"Theme snapshot fallback: {type(error).__name__}: {error}",flush=True)
        shield=None
    if shield is None:
        yield False;return
    try:
        yield True
        try:shield.finish_paint()
        except Exception:pass
    finally:shield.close()


class DesktopLoginWindow(LoginWindow):
    """Keep the original LoginWindow UI and defer admin setup to admin sign-in."""
    def handle_login(self):
        if self.selected_role == "admin" and hasattr(self.db, "needs_admin_setup") and self.db.needs_admin_setup():
            password = simpledialog.askstring(
                "First-run admin setup", "Choose your Admin password (at least 8 characters):",
                show="*", parent=self,
            )
            if password is None:
                return
            confirm = simpledialog.askstring(
                "Confirm password", "Re-enter your new Admin password:", show="*", parent=self,
            )
            if confirm != password:
                messagebox.showerror("Password mismatch", "Passwords must match.", parent=self)
                return
            try:
                self.db.setup_admin(password)
            except (ValueError, PermissionError) as error:
                messagebox.showerror("Admin setup", str(error), parent=self)
                return
            messagebox.showinfo("Admin setup complete", "Sign in with username admin and your new password.", parent=self)
            return
        super().handle_login()


class BioSeqApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.withdraw()
        self.title("BioSeqAnalyzer")
        self.geometry("1220x740")
        self.minsize(1020,640)
        self.configure(fg_color=theme_color('#e9eef2','surface'))
        self.db=DatabaseManager()
        self.current_frame=None
        self._current_user=None
        self._host=None
        self._theme_cache=None
        self._transitioning=False
        self._bioseq_last_input=time.monotonic()
        def recently_active(_event):self._bioseq_last_input=time.monotonic()
        for sequence in ("<ButtonPress>","<KeyPress>","<Motion>"):
            tk.Misc.bind(self,sequence,recently_active,add="+")
        self.show_auth()
        self.update_idletasks()
        self.deiconify()
        self.state("normal")
        self.lift()
        self.update_idletasks()
        # Some Windows/MSYS2 Tk builds re-hide the window when the event
        # loop starts. Do the one-time, verified reveal after it has settled.
        if os.name == "nt" or sys.platform.startswith(("win", "msys", "cygwin")) or "msys" in sys.base_prefix.lower():
            self.after(500, self._show_startup_window)

    def _show_startup_window(self):
        try:
            self.attributes("-alpha", 1.0)
            self.deiconify()
            self.state("normal")
            self.geometry("1220x740+80+80")
            self.lift()
            self.focus_force()
        except tk.TclError:
            pass

    def _build_frame(self,host,user,tab="dashboard",role="user"):
        if user is None:
            frame=LoginWindow(host,db=self.db,on_login_success=self.on_login_success)
            if role=="admin":
                frame.selected_role="admin"
                frame.build_login_ui()
        else:
            user_role=user["role"] if hasattr(user,"keys") and "role" in user.keys() else user.get("role","user")
            cls=AdminDashboard if str(user_role).lower()=="admin" else UserDashboard
            frame=cls(host,db=self.db,user=user,on_logout=self.show_auth)
            nav=getattr(frame,"nav_buttons",{})
            if tab!="dashboard" and tab in nav:nav[tab].invoke()
        return frame

    def _present(self,user,tab="dashboard",role="user",state=None,scrolls=None,page_states=None,page_scrolls=None,retain_previous=False):
        if not retain_previous and getattr(self,"_theme_cache",None) is not None:self._discard_theme_cache()
        previous=self._host;previous_frame=getattr(self,"current_frame",None)
        host=ctk.CTkFrame(self,fg_color=theme_color('#e9eef2','surface'),corner_radius=0)
        host.place(x=0,y=0,relwidth=1,relheight=1)
        if previous is not None:host.lower(previous)
        try:
            next_frame=self._build_frame(host,user,tab,role)
            restore=getattr(next_frame,"restore_view_state",None)
            active_key={"analysis":"show_sequence_analysis","matching":"show_sequence_matching"}.get(tab)
            if restore and state is not None and active_key not in (page_states or {}):restore(state)
            # Preserve both editor drafts/results, not merely the visible one.
            # The old session stays visible while the new palette is prepared.
            cache=getattr(next_frame,"_page_cache",{})
            if cache:
                next_frame._bioseq_pending_page_states={k:v for k,v in (page_states or {}).items() if k not in cache}
                next_frame._bioseq_pending_page_scrolls={k:v for k,v in (page_scrolls or {}).items() if k not in cache}
            original_content=getattr(next_frame,"content",None)
            try:
                for key,value in (page_states or {}).items():
                    item=cache.get(key)
                    if item and item["state"][1] and value is not None:
                        next_frame.content=item["frame"]
                        item["state"][1](value)
            finally:
                if original_content is not None:next_frame.content=original_content
            # Process geometry behind the intact previous screen.
            self.update_idletasks()
            stack=[host]
            while stack:
                widget=stack.pop()
                if hasattr(widget,"_rim_geometry") and hasattr(widget,"_resize"):
                    job=getattr(widget,"_resize_job",None)
                    if job is not None:
                        try:widget.after_cancel(job)
                        except tk.TclError:pass
                    widget._resize()
                stack.extend(widget.winfo_children())
            self.update_idletasks()
            for key,positions in (page_scrolls or {}).items():
                entry=cache.get(key)
                if entry:
                    for viewport,position in zip(self._scrollables(entry["frame"]),positions):
                        viewport._parent_canvas.yview_moveto(position)
            if scrolls:
                for viewport,position in zip(self._scrollables(getattr(next_frame,"content",next_frame)),scrolls):
                    viewport._parent_canvas.yview_moveto(position)
                self.update_idletasks()
        except Exception:
            host.destroy()
            raise
        swapping=getattr(self,"_bioseq_batch_theme",False)
        host.lift()
        self._host=host
        self.current_frame=next_frame
        self._current_user=user
        self.configure(fg_color=theme_color('#e9eef2','surface'))
        if swapping:self._flush_theme_reveal(previous_frame)
        if previous is not None:
            if retain_previous:previous.place_forget()
            else:previous.destroy()
        self.update_idletasks()
        if getattr(self,"_bioseq_native_shield",False):self._flush_theme_reveal(previous_frame)
        if getattr(self,"_bioseq_batch_theme",False) and getattr(next_frame,"_page_cache",None):
            self._bioseq_last_input=time.monotonic();schedule_theme_prewarm(next_frame)

    @staticmethod
    def _scrollables(frame):
        result=[]
        stack=[frame] if frame is not None else []
        while stack:
            widget=stack.pop()
            if isinstance(widget,ctk.CTkScrollableFrame):result.append(widget)
            try:stack.extend(reversed(widget.winfo_children()))
            except (AttributeError,tk.TclError):pass
        return result

    def _flush_theme_reveal(self,previous_frame):
        # The new host is completely laid out but Tk's native children need
        # their Expose events serviced. Prevent a nested theme/page change
        # during that one native event drain.
        guards=[]
        for frame in (previous_frame,self.current_frame):
            if frame is not None and hasattr(frame,"nav_buttons"):
                guards.append((frame,getattr(frame,"_switching_tab",False)));frame._switching_tab=True
        try:self.update()
        finally:
            for frame,value in guards:frame._switching_tab=value

    def _theme_stamp(self):
        """Reuse a prepared palette only while the same database is unchanged."""
        path=getattr(self.db,"db_name",None)
        if not path or str(path)==":memory:":return None
        try:
            info=Path(path).stat()
            version=[(info.st_mtime_ns,info.st_size)]
            for suffix in ("-wal","-journal"):
                try:
                    side=Path(str(path)+suffix).stat();version.append((side.st_mtime_ns,side.st_size))
                except FileNotFoundError:version.append(None)
            return (str(Path(path).resolve()),tuple(version),float(self.current_frame._get_widget_scaling()))
        except (OSError,AttributeError):return None

    def _discard_theme_cache(self):
        cached=getattr(self,"_theme_cache",None);self._theme_cache=None
        if cached is not None:
            try:cached["host"].destroy()
            except tk.TclError:pass

    @staticmethod
    def _freeze_theme_frame(frame):
        """An inactive palette must not animate or schedule stale DB refreshes."""
        jobs=getattr(frame,"_bioseq_refresh_jobs",{})
        for job in tuple(jobs.values()):
            try:frame.after_cancel(job)
            except tk.TclError:pass
        jobs.clear()
        warm_job=getattr(frame,"_bioseq_theme_prewarm_job",None)
        if warm_job is not None:
            try:frame.after_cancel(warm_job)
            except tk.TclError:pass
            frame._bioseq_theme_prewarm_job=None
        for entry in getattr(frame,"_page_cache",{}).values():
            for metric in getattr(entry["frame"],"_bioseq_glows",entry.get("glows",())):
                try:
                    if metric.winfo_exists() and hasattr(metric,"_hide_hover"):metric._hide_hover()
                except tk.TclError:pass

    def _reuse_theme_host(self,cached,tab,state,scrolls,page_states,page_scrolls):
        """Show an already constructed alternate theme without recreating controls."""
        host,frame=cached["host"],cached["frame"]
        previous=self._host;previous_frame=self.current_frame
        host.place(x=0,y=0,relwidth=1,relheight=1);host.lower(previous)
        try:
            if tab!=getattr(frame,"active_tab",None):frame.nav_buttons[tab].invoke()
            content=frame.content;entries=frame._page_cache
            frame._bioseq_pending_page_states={k:v for k,v in page_states.items() if k not in entries}
            frame._bioseq_pending_page_scrolls={k:v for k,v in page_scrolls.items() if k not in entries}
            # Only restore a draft/result if it changed since this palette was
            # hidden. In particular a repeated switch never rerenders results.
            for key,value in page_states.items():
                entry=entries.get(key)
                if entry and entry["state"][0] and entry["state"][1] and value is not None:
                    if entry["state"][0]()!=value:
                        try:frame.content=entry["frame"];entry["state"][1](value)
                        finally:frame.content=content
            active_key={"analysis":"show_sequence_analysis","matching":"show_sequence_matching"}.get(tab)
            capture=getattr(frame,"capture_view_state",None);restore=getattr(frame,"restore_view_state",None)
            if active_key not in page_states and state is not None and restore and (not capture or capture()!=state):restore(state)
            self.update_idletasks()
            for key,positions in page_scrolls.items():
                entry=entries.get(key)
                if entry:
                    for viewport,position in zip(self._scrollables(entry["frame"]),positions):viewport._parent_canvas.yview_moveto(position)
            for viewport,position in zip(self._scrollables(content),scrolls):viewport._parent_canvas.yview_moveto(position)
            self.update_idletasks()
        except Exception:
            host.place_forget();raise
        host.lift();self._host=host;self.current_frame=frame
        self.configure(fg_color=theme_color('#e9eef2','surface'))
        self._flush_theme_reveal(previous_frame)
        previous.place_forget();self.update_idletasks()
        if getattr(self,"_bioseq_native_shield",False):self._flush_theme_reveal(previous_frame)
        self._bioseq_last_input=time.monotonic();schedule_theme_prewarm(frame)

    def toggle_theme(self):
        if self._transitioning:return
        frame=self.current_frame
        tab=getattr(frame,"active_tab","dashboard")
        role=getattr(frame,"selected_role","user")
        user=self._current_user
        if getattr(frame,"_busy_alignment",False):
            messagebox.showinfo("Alignment in progress","The calculation is running. Change the theme after it finishes.",parent=self)
            return
        capture=getattr(frame,"capture_view_state",None)
        state=capture() if capture else None
        scrolls=[v._parent_canvas.yview()[0] for v in self._scrollables(getattr(frame,"content",frame))]
        page_states=dict(getattr(frame,"_bioseq_pending_page_states",{}))
        page_scrolls=dict(getattr(frame,"_bioseq_pending_page_scrolls",{}))
        for key,entry in getattr(frame,"_page_cache",{}).items():
            if key in ("show_sequence_analysis","show_sequence_matching") and entry["state"][0]:
                page_states[key]=entry["state"][0]()
                page_scrolls[key]=[v._parent_canvas.yview()[0] for v in self._scrollables(entry["frame"])]
        self._transitioning=True
        self._bioseq_batch_theme=True
        self._bioseq_theme_target=tab
        changed=False;reused=False
        old_host=self._host;old_mode=theme_get_mode();stamp=self._theme_stamp()
        entries=getattr(frame,"_page_cache",{})
        keep_previous=(user is not None and stamp is not None and bool(entries)
                       and all(item.get("stamp")==stamp[1][:2] for key,item in entries.items()
                               if key not in ("show_sequence_analysis","show_sequence_matching")))
        candidate=getattr(self,"_theme_cache",None)
        if candidate is not None:
            valid=(keep_previous and candidate["user"] is user and candidate["mode"]!=old_mode
                   and candidate["stamp"]==stamp and candidate["host"].winfo_exists())
            if not valid:self._discard_theme_cache();candidate=None
        # Freeze appearance callbacks while the outgoing palette remains on
        # screen. On a cached return the inactive host's original callbacks
        # are restored once its own palette is current again.
        tracker=getattr(ctk,"AppearanceModeTracker",None)
        callbacks=getattr(tracker,"callback_list",None)
        suspended=[];root_callbacks=[]
        if isinstance(callbacks,list):
            for cb in callbacks[:]:
                owner=getattr(cb,"__self__",None);widget=owner
                while widget is not None and widget is not self and widget is not old_host:widget=getattr(widget,"master",None)
                if widget is old_host:suspended.append(cb);callbacks.remove(cb)
                elif widget is self:root_callbacks.append(cb);callbacks.remove(cb)
        shield_context=_atomic_windows_reveal(self)
        self._bioseq_native_shield=shield_context.__enter__()
        try:
            self._freeze_theme_frame(frame)
            theme_toggle();changed=True
            if candidate is not None:
                try:
                    self._reuse_theme_host(candidate,tab,state,scrolls,page_states,page_scrolls)
                    self._theme_cache=None;reused=True
                    if isinstance(callbacks,list):
                        for cb in candidate["callbacks"]:
                            owner=getattr(cb,"__self__",None)
                            try:alive=owner is not None and owner.winfo_exists()
                            except (AttributeError,tk.TclError):alive=False
                            if alive and cb not in callbacks:callbacks.append(cb)
                except Exception:
                    self._discard_theme_cache();candidate=None
            if not reused:self._present(user,tab,role,state,scrolls,page_states,page_scrolls,retain_previous=keep_previous)
            if keep_previous:
                self._theme_cache={"host":old_host,"frame":frame,"mode":old_mode,"user":user,
                                   "stamp":stamp,"callbacks":suspended}
                suspended=[]
        except Exception as error:
            if changed:theme_toggle()
            messagebox.showerror("Theme switch",str(error),parent=self)
        finally:
            if isinstance(callbacks,list):
                for cb in suspended+root_callbacks:
                    owner=getattr(cb,"__self__",None)
                    try:alive=owner is not None and owner.winfo_exists()
                    except (AttributeError,tk.TclError):alive=False
                    if alive:
                        if cb not in callbacks:callbacks.append(cb)
                        cb(theme_get_mode())
            try:
                if self._bioseq_native_shield:self._flush_theme_reveal(frame)
            finally:
                try:shield_context.__exit__(None,None,None)
                finally:
                    self._bioseq_native_shield=False
                    self._bioseq_batch_theme=False
                    self._bioseq_theme_target=None
                    self._transitioning=False

    def clear_window(self):
        self._discard_theme_cache()
        if self._host is not None:self._host.destroy()
        self._host=None;self.current_frame=None

    def show_auth(self):
        self._present(None)

    def on_login_success(self,user):
        self._present(user)

if __name__ == "__main__":
    app = BioSeqApp()
    app.mainloop()