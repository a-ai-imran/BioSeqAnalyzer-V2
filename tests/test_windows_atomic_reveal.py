"""Contract tests for an owned layered snapshot's bounded lifecycle."""
import unittest
from main import BioSeqApp, _atomic_windows_reveal
from types import SimpleNamespace


class FakeWindow:
    def __init__(self,viewable=True):self.viewable=viewable
    def winfo_viewable(self):return self.viewable


class FakeShield:
    def __init__(self,actions,paint_error=False):self.actions=actions;self.paint_error=paint_error
    def finish_paint(self):
        self.actions.append("paint")
        if self.paint_error:raise OSError("paint interrupted")
    def close(self):self.actions.append("close")


class WindowsAtomicRevealTests(unittest.TestCase):
    def test_inplace_theme_drain_restores_same_dashboard_navigation(self):
        frame=SimpleNamespace(nav_buttons={},_switching_tab=False)
        seen=[]
        root=SimpleNamespace(current_frame=frame,update=lambda:seen.append(frame._switching_tab))
        BioSeqApp._flush_theme_reveal(root,frame)
        self.assertEqual(seen,[True])
        self.assertFalse(frame._switching_tab)

    def test_cover_paints_then_closes(self):
        events=[]
        def factory(window):events.append("create");return FakeShield(events)
        with _atomic_windows_reveal(FakeWindow(),factory=factory) as active:
            self.assertTrue(active);events.append("swap")
        self.assertEqual(events,["create","swap","paint","close"])

    def test_exception_always_destroys_cover(self):
        events=[]
        with self.assertRaisesRegex(ValueError,"body failed"):
            with _atomic_windows_reveal(FakeWindow(),factory=lambda w:FakeShield(events)):
                raise ValueError("body failed")
        self.assertEqual(events,["close"])

    def test_hidden_window_never_creates_cover(self):
        with _atomic_windows_reveal(FakeWindow(False),factory=lambda w:self.fail("must not capture hidden window")) as active:
            self.assertFalse(active)

    def test_unavailable_capture_falls_back(self):
        def factory(w):raise OSError("capture failed")
        with _atomic_windows_reveal(FakeWindow(),factory=factory) as active:self.assertFalse(active)
        with _atomic_windows_reveal(FakeWindow(),factory=lambda w:None) as active:self.assertFalse(active)

    def test_paint_failure_still_removes_cover(self):
        events=[]
        with _atomic_windows_reveal(FakeWindow(),factory=lambda w:FakeShield(events,True)) as active:self.assertTrue(active)
        self.assertEqual(events,["paint","close"])


if __name__=="__main__":unittest.main()
