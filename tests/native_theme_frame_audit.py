"""Screen-sampled desktop theme audit (Windows, visible interactive desktop).

Run: python tests/native_theme_frame_audit.py --output-dir theme-audit

A second thread samples the actual desktop while Tk performs its real theme
switch. Noninteractive/unavailable capture, an unstable reference, or a gap
above the requested sampling bound makes the audit inconclusive (exit 2).
Observed partial frames fail (exit 1). A pass only applies to sampled frames,
not unobserved instants or every device/Windows rendering configuration.
"""
import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import statistics
import sys
import tempfile
import threading
import time
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


class Inconclusive(RuntimeError):
    pass


def compare(first, second):
    from PIL import ImageChops, ImageStat, Image
    delta = ImageChops.difference(first, second)
    mean = sum(ImageStat.Stat(delta).mean) / 3
    # A text-free header/card can be nearly invisible in a whole-frame mean.
    # Check every small region as well, so partial text fails the audit.
    tile = delta.resize((24, 16), Image.Resampling.BOX)
    regional = max(sum(pixel) / 3 for pixel in tile.getdata())
    return mean, regional


def close_enough(first, second):
    mean, regional = compare(first, second)
    return mean <= 0.9 and regional <= 5.0


def background_share(frame, expected):
    target = tuple(int(expected[index:index+2], 16) for index in (1, 3, 5))
    from PIL import Image
    pixels = list(frame.resize((50, 32), Image.Resampling.NEAREST).getdata())
    return sum(all(abs(a - b) <= 10 for a, b in zip(pixel, target)) for pixel in pixels) / len(pixels)


def text_edge_share(frame):
    from PIL import ImageFilter
    edges = frame.convert("L").filter(ImageFilter.FIND_EDGES)
    edges = edges.crop((3, 3, edges.width-3, edges.height-3))
    return sum(edges.histogram()[35:]) / (edges.width * edges.height)


class Sampler:
    def __init__(self, bbox):
        self.bbox = bbox
        self.frames = []
        self.errors = []
        self.ready = threading.Event()
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.run, daemon=True)

    def run(self):
        from PIL import Image, ImageGrab
        width = self.bbox[2] - self.bbox[0]
        height = self.bbox[3] - self.bbox[1]
        thumb_size = (min(width, 800), round(height * min(width, 800) / width))
        try:
            while not self.stop.is_set():
                start = time.monotonic()
                # Read actual desktop pixels, not PrintWindow, mock widgets,
                # synthesized frames or a reconstruction of Tk render state.
                kwargs = {"include_layered_windows": True} if os.name == "nt" else {"xdisplay": os.environ.get("DISPLAY")}
                image = ImageGrab.grab(bbox=self.bbox, **kwargs).convert("RGB")
                stamp = time.monotonic()
                if image.size != (width, height):
                    raise Inconclusive("Desktop capture dimensions differ from the Tk client rectangle.")
                self.frames.append((stamp, image.resize(thumb_size, Image.Resampling.BOX)))
                self.ready.set()
                self.stop.wait(max(0, 1/90 - (time.monotonic() - start)))
        except Exception as error:
            self.errors.append(str(error))
            self.ready.set()

    def start(self):
        self.thread.start()
        if not self.ready.wait(5) or self.errors:
            self.stop.set()
            raise Inconclusive(f"Desktop capture unavailable: {self.errors or 'capture timeout'}")

    def finish(self):
        self.stop.set()
        self.thread.join(5)
        if self.thread.is_alive() or self.errors:
            raise Inconclusive(f"Desktop capture did not finish: {self.errors or 'capture timeout'}")
        if len(self.frames) < 10:
            raise Inconclusive("Too few screen samples to evaluate the transition.")
        return self.frames


def audit_capture(name, app, toggle, settle, expected_before, expected_after, output, max_gap_ms, native_marks):
    app.update_idletasks()
    x,y,w,h = app.winfo_rootx(),app.winfo_rooty(),app.winfo_width(),app.winfo_height()
    if min(w,h) < 100 or not app.winfo_viewable():
        raise Inconclusive("Tk client is not visible at a capturable size.")
    sampler = Sampler((x,y,x+w,y+h))
    native_marks.clear()
    sampler.start()
    try:
        settle(.32)
        switch_start = time.monotonic()
        toggle()
        switch_finish = time.monotonic()
        settle(.45)
    finally:
        frames = sampler.finish()
    prior = [frame for stamp,frame in frames if stamp < switch_start-.045]
    final = [frame for stamp,frame in frames if stamp > switch_finish+.16]
    if len(prior) < 3 or len(final) < 3:
        raise Inconclusive("Insufficient stable old/new screen samples.")
    old, new = prior[-1], final[-1]
    if not all(close_enough(old,f) for f in prior[-3:]) or not all(close_enough(new,f) for f in final[-3:]):
        raise Inconclusive(f"{name}: old/new reference frames were unstable.")
    if background_share(old,expected_before)<.03 or background_share(new,expected_after)<.03:
        raise Inconclusive(f"{name}: sampled screen does not contain expected theme backgrounds; desktop may be occluded.")
    if min(text_edge_share(old),text_edge_share(new))<.012 or compare(old,new)[0]<20:
        raise Inconclusive(f"{name}: reference screen lacks expected foreground detail or color change.")
    # Save desktop pixels only after verifying that both references belong to
    # the synthetic app. An occluding console/other desktop is not an artifact.
    old.save(output / f"{name}-old.png");new.save(output / f"{name}-new.png")
    timeline=[]
    first_new=False;reversal=False
    for index,(stamp,frame) in enumerate(frames):
        if close_enough(frame,old):label="OLD"
        elif close_enough(frame,new):label="NEW"
        else:label="PARTIAL"
        if label=="NEW":first_new=True
        elif label=="OLD" and first_new:reversal=True
        if label=="PARTIAL" and max(background_share(frame,expected_before),background_share(frame,expected_after))>=.03 and sum(item["phase"]=="PARTIAL" for item in timeline)<12:
            frame.save(output / f"{name}-partial-{index:03d}.png")
        timeline.append({"frame":index,"ms":round((stamp-switch_start)*1000,2),"phase":label,
                         "old_distance":tuple(round(v,3) for v in compare(frame,old)),
                         "new_distance":tuple(round(v,3) for v in compare(frame,new))})
    around = [stamp for stamp,_ in frames if switch_start-.08 <= stamp <= switch_finish+.16]
    gaps=[(b-a)*1000 for a,b in zip(around,around[1:])]
    gap=max(gaps) if gaps else float("inf")
    first_complete=next((item["ms"] for item in timeline if item["phase"]=="NEW" and item["ms"]>=0),None)
    result={"name":name,"first_complete_new_ms":first_complete,"callback_ms":round((switch_finish-switch_start)*1000,2),
            "samples":len(frames),"transition_samples":len(around),"max_transition_gap_ms":round(gap,2),
            "median_transition_gap_ms":round(statistics.median(gaps),2) if gaps else None,
            "native_guard_calls":list(native_marks), "partial_frames":sum(item["phase"]=="PARTIAL" for item in timeline),
            "reversal":reversal,"timeline":timeline}
    (output/f"{name}.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
    print(json.dumps({k:v for k,v in result.items() if k!="timeline"}),flush=True)
    if result["partial_frames"] or reversal:
        raise AssertionError(f"{name}: actual partial/reversing desktop frames detected.")
    if len(around)<4 or gap>max_gap_ms:
        raise Inconclusive(f"{name}: sampling gap {gap:.1f} ms exceeds {max_gap_ms:.1f} ms; cannot certify sampled-frame continuity.")
    if os.name=="nt" and not any(native_marks):
        raise AssertionError(f"{name}: the Windows redraw guard did not engage.")
    if not app.winfo_viewable():
        raise AssertionError(f"{name}: the Tk window disappeared after the theme switch.")
    return result


def run(args):
    if os.name!="nt" and not args.allow_linux:
        raise Inconclusive("This audit requires an interactive Windows desktop. Use --allow-linux only to test the capture harness.")
    output=Path(args.output_dir).resolve();output.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="bioseq-theme-frame-") as tmp:
        # A disposable config/database, never the user's real files.
        os.environ["BIOSEQ_THEME_FRAME_AUDIT"]="1"
        os.environ["XDG_CONFIG_HOME"]=tmp
        if os.name=="nt":os.environ["APPDATA"]=tmp
        prefs=Path(tmp)/"BioSeqAnalyzer";prefs.mkdir();(prefs/"ui-preferences.json").write_text('{"theme":"Dark"}',encoding="utf-8")
        import customtkinter as ctk
        from database.db_manager import DatabaseManager
        from core.auth import AuthManager
        from ui import theme_mode as theme
        import main as application
        db=DatabaseManager(Path(tmp)/"native-frame.db")
        db.setup_admin("Frame-QA-admin-pass!")
        auth=AuthManager(db)
        assert auth.register_user("Frame QA","frame_qa","frame@example.invalid","01000000000","Synthetic demo","","Frame-QA-user-pass!")[0]
        with patch.object(application,"DatabaseManager",return_value=db):app=application.BioSeqApp()
        native_marks=[]
        original_guard=application._atomic_windows_reveal
        @contextmanager
        def track_guard(*a,**kw):
            with original_guard(*a,**kw) as active:
                native_marks.append(bool(active));yield active
        errors=[];app.report_callback_exception=lambda kind,value,tb:errors.append(str(value))
        def settle(seconds=.08):
            deadline=time.monotonic()+seconds
            while time.monotonic()<deadline:
                app.update();time.sleep(.006)
            if errors:raise AssertionError(errors)
        def descendants(widget):
            for child in widget.winfo_children():yield child;yield from descendants(child)
        def button(text,widget):
            return next(w for w in descendants(widget) if isinstance(w,ctk.CTkButton) and w.cget("text")==text and w.winfo_ismapped())
        def sign_in(name,pw,admin=False):
            frame=app.current_frame
            if admin:button("Sign in as Admin",frame).invoke();settle()
            frame.login_user_entry.insert(0,name);frame.login_pass_entry.insert(0,pw);button("Sign in",frame).invoke();settle(.25)
            assert app.current_frame.active_tab=="dashboard"
        try:
            settle(.8)  # Let the startup reveal finish, including on Windows.
            screen_w,screen_h=app.winfo_screenwidth(),app.winfo_screenheight()
            if screen_w<1020 or screen_h<660:raise Inconclusive("Desktop resolution too small for the app's minimum client size.")
            app.geometry("1020x640+0+0");app.lift();settle(.25)
            if os.name=="nt":
                # Hosted runner desktops may be only 1024 pixels wide, while
                # Tk's 1020-pixel CLIENT has a surrounding OS resize border.
                # Move the actual test-only wrapper just enough that its client
                # lies inside the screen; never relax the application's capture
                # bounds or change the user's desktop/display resolution.
                import ctypes
                from ctypes import wintypes as w
                api=ctypes.WinDLL("user32",use_last_error=True)
                api.GetAncestor.argtypes=(w.HWND,w.UINT);api.GetAncestor.restype=w.HWND
                api.GetClientRect.argtypes=api.GetWindowRect.argtypes=(w.HWND,ctypes.POINTER(w.RECT))
                api.GetClientRect.restype=api.GetWindowRect.restype=w.BOOL
                api.ClientToScreen.argtypes=(w.HWND,ctypes.POINTER(w.POINT));api.ClientToScreen.restype=w.BOOL
                api.SetWindowPos.argtypes=(w.HWND,w.HWND,ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_int,w.UINT);api.SetWindowPos.restype=w.BOOL
                api.GetSystemMetrics.argtypes=(ctypes.c_int,);api.GetSystemMetrics.restype=ctypes.c_int
                owner=int(str(app.tk.call("wm","frame",app._w)),0);owner=api.GetAncestor(owner,2) or owner
                client=w.RECT();outer=w.RECT();origin=w.POINT(0,0)
                if not (api.GetClientRect(owner,ctypes.byref(client)) and api.GetWindowRect(owner,ctypes.byref(outer)) and api.ClientToScreen(owner,ctypes.byref(origin))):
                    raise Inconclusive("Could not locate native test window rectangle.")
                vx,vy,vw,vh=(api.GetSystemMetrics(i) for i in (76,77,78,79))
                cw,ch=client.right-client.left,client.bottom-client.top
                if cw>vw or ch>vh:raise Inconclusive("Client is larger than the hosted desktop.")
                nx=max(vx,min(origin.x,vx+vw-cw));ny=max(vy,min(origin.y,vy+vh-ch))
                if (nx,ny)!=(origin.x,origin.y):
                    if not api.SetWindowPos(owner,None,outer.left+nx-origin.x,outer.top+ny-origin.y,0,0,0x0001|0x0004|0x0010):raise Inconclusive("Could not fit the test-only client onto the desktop.")
                    settle(.15)
                # Test-only topmost app prevents the hosted runner agent's
                # console from covering the client during desktop capture.
                # Production does not force topmost; the shield remains an
                # ordinary nonactivating owned window.
                app.attributes("-topmost", True)
                app.focus_force();app.lift();settle(.15)
                print(f"Native test client {app.winfo_rootx()},{app.winfo_rooty()},{app.winfo_width()},{app.winfo_height()}; desktop {vx},{vy},{vw},{vh}",flush=True)
            assert theme.get_mode()=="Dark"
            with patch.object(application,"_atomic_windows_reveal",track_guard):
                sign_in("admin","Frame-QA-admin-pass!",True)
                cases=[];failures=[];inconclusives=[]
                def check(name):
                    before=theme.color("#f5f6fa","surface")
                    after="#f5f6fa" if theme.get_mode()=="Dark" else "#101726"
                    try:cases.append(audit_capture(name,app,app.toggle_theme,settle,before,after,output,args.max_gap_ms,native_marks))
                    except Inconclusive as error:inconclusives.append(str(error));print(f"INCONCLUSIVE: {error}",flush=True)
                    except AssertionError as error:failures.append(str(error));print(f"FAIL: {error}",flush=True)
                    # A visible native wrapper must be restored after each toggle.
                    assert app.winfo_viewable()
                    if os.name=="nt":
                        import ctypes
                        from ctypes import wintypes
                        api=ctypes.WinDLL("user32",use_last_error=True)
                        api.GetAncestor.argtypes=(wintypes.HWND,wintypes.UINT);api.GetAncestor.restype=wintypes.HWND
                        api.IsWindowVisible.argtypes=(wintypes.HWND,);api.IsWindowVisible.restype=wintypes.BOOL
                        hwnd=int(str(app.tk.call("wm","frame",app._w)),0);hwnd=api.GetAncestor(hwnd,2) or hwnd
                        assert api.IsWindowVisible(hwnd),"Native wrapper still hidden after reveal."
                check("admin-first-dark-light");check("admin-repeat-light-dark")
                button("Logout",app.current_frame).invoke();settle();sign_in("frame_qa","Frame-QA-user-pass!")
                app.current_frame.nav_buttons["analysis"].invoke();settle()
                frame=app.current_frame;state=list(frame.capture_view_state())
                state[0]="Frame QA RNA";state[1]="AUGGCCUAA";state[2]="Upload File"
                if len(state)>7:state[7]="RNA"
                frame.restore_view_state(tuple(state));settle()
                expected=frame.capture_view_state()
                check("user-analysis-first-dark-light")
                assert app.current_frame.capture_view_state()==expected,"Analysis input/tab changed on theme switch."
                check("user-analysis-repeat-light-dark")
                assert app.current_frame.capture_view_state()==expected,"Analysis input/tab changed on repeat switch."
            summary={"passed_cases":[case["name"] for case in cases],"failures":failures,"inconclusives":inconclusives}
            (output/"summary.json").write_text(json.dumps(summary,indent=2),encoding="utf-8")
            if failures:raise AssertionError(failures)
            if inconclusives:raise Inconclusive(str(inconclusives))
            print("SAMPLED FRAME AUDIT PASS (not a guarantee between samples)",flush=True)
        finally:app.destroy()


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir",default="theme-frame-audit")
    parser.add_argument("--max-gap-ms",type=float,default=35.0)
    parser.add_argument("--allow-linux",action="store_true",help="Harness test only; does not verify Windows.")
    try:run(parser.parse_args())
    except Inconclusive as error:print(f"INCONCLUSIVE: {error}",file=sys.stderr);raise SystemExit(2)
