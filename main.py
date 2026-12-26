from ui.theme_mode import color as theme_color, label as theme_label, get_mode as theme_get_mode, toggle as theme_toggle, register as theme_register
import os
import sys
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
        self._transitioning=False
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

    def _present(self,user,tab="dashboard",role="user",state=None,scrolls=None,page_states=None,page_scrolls=None):
        previous=self._host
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
        host.lift()
        self.update_idletasks()
        self._host=host
        self.current_frame=next_frame
        self._current_user=user
        self.configure(fg_color=theme_color('#e9eef2','surface'))
        if previous is not None:previous.destroy()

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
        page_states={};page_scrolls={}
        for key,entry in getattr(frame,"_page_cache",{}).items():
            if key in ("show_sequence_analysis","show_sequence_matching") and entry["state"][0]:
                page_states[key]=entry["state"][0]()
                page_scrolls[key]=[v._parent_canvas.yview()[0] for v in self._scrollables(entry["frame"])]
        self._transitioning=True
        changed=False
        # CustomTkinter's global appearance callbacks would otherwise repaint
        # the outgoing page in the opposite palette before the next page exists.
        # Keep only this window's outgoing callbacks frozen during construction.
        tracker=getattr(ctk,"AppearanceModeTracker",None)
        callbacks=getattr(tracker,"callback_list",None)
        suspended=[]
        if isinstance(callbacks,list):
            for cb in callbacks[:]:
                owner=getattr(cb,"__self__",None)
                widget=owner
                while widget is not None and widget is not self and widget is not self._host:
                    widget=getattr(widget,"master",None)
                if widget is self or widget is self._host:
                    suspended.append(cb);callbacks.remove(cb)
        try:
            theme_toggle();changed=True
            self._present(user,tab,role,state,scrolls,page_states,page_scrolls)
        except Exception as error:
            if changed:theme_toggle()
            messagebox.showerror("Theme switch",str(error),parent=self)
        finally:
            if isinstance(callbacks,list):
                for cb in suspended:
                    owner=getattr(cb,"__self__",None)
                    try:alive=owner is not None and owner.winfo_exists()
                    except (AttributeError,tk.TclError):alive=False
                    if alive:
                        if cb not in callbacks:callbacks.append(cb)
                        cb(theme_get_mode())
            self._transitioning=False

    def clear_window(self):
        if self._host is not None:self._host.destroy()
        self._host=None;self.current_frame=None

    def show_auth(self):
        self._present(None)

    def on_login_success(self,user):
        self._present(user)

if __name__ == "__main__":
    app = BioSeqApp()
    app.mainloop()