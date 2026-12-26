"""Exercise real Tk widgets without touching the user's configuration/database.

Run with a graphical desktop: python tests/native_smoke.py
This is a functional smoke test, not a hardware-specific FPS benchmark.
"""
import os
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main():
    with tempfile.TemporaryDirectory(prefix="bioseq-native-") as tmp:
        os.environ["XDG_CONFIG_HOME"] = tmp
        if os.name == "nt":
            os.environ["APPDATA"] = tmp
        import tkinter as tk
        import customtkinter as ctk
        from database.db_manager import DatabaseManager
        from core.auth import AuthManager
        from ui import theme_mode
        import main as application

        db = DatabaseManager(Path(tmp) / "smoke.db")
        db.setup_admin("Native-QA-admin-pass!")
        auth = AuthManager(db)
        assert auth.register_user(
            "Synthetic QA", "native_test", "native_test@example.invalid",
            "01000000000", "Test only", "", "Native-QA-user-pass!"
        )[0]
        with patch.object(application, "DatabaseManager", return_value=db):
            app = application.BioSeqApp()
        errors = []
        app.report_callback_exception = lambda kind, value, tb: errors.append(str(value))

        def settle(seconds=0.08):
            deadline = time.monotonic() + seconds
            while time.monotonic() < deadline:
                app.update()
                time.sleep(0.01)
            assert not errors, errors

        def descendants(widget):
            for child in widget.winfo_children():
                yield child
                yield from descendants(child)

        def button(label, parent):
            return next(w for w in descendants(parent)
                        if isinstance(w, ctk.CTkButton) and w.cget("text") == label
                        and w.winfo_ismapped())

        def sign_in(username, password, admin=False):
            frame = app.current_frame
            if admin:
                button("Sign in as Admin", frame).invoke()
                settle()
            frame.login_user_entry.insert(0, username)
            frame.login_pass_entry.insert(0, password)
            button("Sign in", frame).invoke()
            settle(0.2)
            assert app.winfo_viewable()
            assert getattr(app.current_frame, "active_tab", None) == "dashboard"

        def timed(label, action):
            start = time.perf_counter()
            action()
            app.update_idletasks()
            idle_ms = 1000 * (time.perf_counter() - start)
            app.update()
            event_ms = 1000 * (time.perf_counter() - start)
            print(f"{label}: callback+idle {idle_ms:.1f} ms; event pump {event_ms:.1f} ms")

        def navigate(key):
            frame = app.current_frame
            timed("Navigate " + key, frame.nav_buttons[key].invoke)
            settle()
            assert frame.active_tab == key
            assert frame.content.winfo_ismapped()

        try:
            settle(0.8)  # Include the Windows startup reveal.
            assert app.winfo_viewable(), "Login window did not appear"
            if os.name == "nt":
                assert any(isinstance(w, ctk.CTkLabel) and w.cget("text") == "🧬"
                           for w in descendants(app.current_frame)), "Original DNA logo missing"
            sign_in("admin", "Native-QA-admin-pass!", admin=True)
            for mode in ("Light", "Dark"):
                if theme_mode.get_mode() != mode:
                    app.toggle_theme()
                    settle(0.2)
                for size in ("1020x640", "1400x850"):
                    timed("Resize " + size, lambda s=size: app.geometry(s))
                    settle(0.15)
                    for key in ("analysis", "matching", "dashboard", "users", "resets", "data", "logs", "dashboard"):
                        navigate(key)
                if os.name == "nt":
                    timed("Maximize", lambda: app.state("zoomed"))
                    settle(0.15)
                    timed("Restore", lambda: app.state("normal"))
                    settle(0.15)
                app.withdraw()
                settle()
                app.deiconify()
                settle()
                assert app.winfo_viewable()
            # Native ORF widget pagination: every row remains reachable.
            navigate("analysis")
            frame = app.current_frame
            seq = "".join("ATG" + "GCT" * i + "TAA" for i in range(16, -1, -1))
            frame.restore_view_state(("ORF paging QA", seq, "DNA", None, False))
            button("Analyze Sequence", frame.content).invoke()
            settle(0.2)
            orfs = frame.capture_view_state()[3]["orfs"]
            assert len(orfs) == 17
            label = next(w for w in descendants(frame.content)
                         if isinstance(w, ctk.CTkLabel) and "of 17 · Page 1/3" in str(w.cget("text")))
            table = label.master.master
            button("Next", table).invoke()
            button("Next", table).invoke()
            settle()
            assert "17–17 of 17" in label.cget("text")
            assert button("Next", table).cget("state") == "disabled"
            button("View", table).invoke()
            settle()
            dialog = next(w for w in descendants(frame) if isinstance(w, ctk.CTkToplevel)
                          and w.winfo_ismapped())
            full = next(w for w in descendants(dialog) if isinstance(w, ctk.CTkTextbox))
            assert full.get("1.0", "end-1c") == orfs[-1][4]
            dialog.destroy()
            button("Previous", table).invoke()
            settle()
            assert "9–16 of 17" in label.cget("text")
            jump = next(w for w in descendants(table) if isinstance(w, ctk.CTkEntry)
                        and w.cget("placeholder_text") == "Page")
            jump.insert(0, "1")
            button("Go", table).invoke()
            settle()
            assert "1–8 of 17" in label.cget("text")
            print("Native ORF pagination, page jump and full sequence viewer PASS")

            # A nontrivial alignment must keep exact difference navigation
            # after the native canvas reflows to a smaller window.
            navigate("matching")
            frame.restore_view_state((["ATGC" * 22 + "A", "AUGC" * 22 + "C"], None))
            button("Run matching", frame.content).invoke()
            deadline = time.monotonic() + 15
            while frame._busy_alignment and time.monotonic() < deadline:
                settle(.05)
            assert not frame._busy_alignment
            button("Next difference", frame.content).invoke()
            settle()
            app.geometry("1020x640")
            settle(.2)
            assert any(isinstance(w, ctk.CTkLabel) and "Difference 89" in str(w.cget("text"))
                       for w in descendants(frame.content))
            print("Native alignment difference navigation after resize PASS")
            button("Logout", app.current_frame).invoke()
            settle()
            sign_in("native_test", "Native-QA-user-pass!")
            for key in ("analysis", "matching", "history", "profile", "dashboard"):
                navigate(key)
            button("Logout", app.current_frame).invoke()
            settle()
            assert isinstance(app.current_frame, application.LoginWindow)
            assert not errors, errors
            print("Native desktop smoke PASS")
        finally:
            app.destroy()


if __name__ == "__main__":
    main()
