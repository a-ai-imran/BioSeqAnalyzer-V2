"""Platform-independent contract tests for the guarded Win32 paint bracket."""
import unittest
import tkinter as tk
from main import _atomic_windows_reveal, _WM_SETREDRAW, _RDW_ATOMIC


class FakeWindow:
    def __init__(self, viewable=True, frame="0x100", broken_frame=False):
        self.tk = self
        self._w = "."
        self.viewable = viewable
        self.frame = frame
        self.broken_frame = broken_frame

    def winfo_viewable(self):
        return self.viewable

    def winfo_id(self):
        return 0x200

    def call(self, *args):
        if self.broken_frame:
            raise tk.TclError("invalid frame")
        return self.frame


class FakeUser32:
    def __init__(self, visible=True, valid=True, fail_disable=False):
        self.visible, self.valid, self.fail_disable = visible, valid, fail_disable
        self.actions = []

    def GetAncestor(self, hwnd, flag):
        self.actions.append(("ancestor", hwnd, flag))
        return 0x300

    def IsWindow(self, hwnd):
        return self.valid

    def IsWindowVisible(self, hwnd):
        return self.visible

    def SendMessageW(self, hwnd, message, flag, _):
        self.actions.append(("redraw", hwnd, message, flag))
        # Model the documented WS_VISIBLE change, including restoration after
        # failure. A valid native return is zero, not a Boolean success flag.
        self.visible = bool(flag)
        if self.fail_disable and flag == 0:
            raise OSError("simulated native failure")
        return 0

    def RedrawWindow(self, hwnd, rect, region, flags):
        self.actions.append(("paint", hwnd, flags))
        return 1


class WindowsAtomicRevealTests(unittest.TestCase):
    def test_visible_wrapper_pause_and_repaint(self):
        api = FakeUser32()
        with _atomic_windows_reveal(FakeWindow(), api=api) as active:
            self.assertTrue(active)
            self.assertFalse(api.visible)
        self.assertTrue(api.visible)
        self.assertEqual(api.actions, [("ancestor", 0x100, 2),
                                       ("redraw", 0x300, _WM_SETREDRAW, 0),
                                       ("redraw", 0x300, _WM_SETREDRAW, 1),
                                       ("paint", 0x300, _RDW_ATOMIC)])

    def test_restores_redraw_after_body_failure(self):
        api = FakeUser32()
        with self.assertRaisesRegex(ValueError, "body failed"):
            with _atomic_windows_reveal(FakeWindow(), api=api) as active:
                self.assertTrue(active)
                raise ValueError("body failed")
        self.assertTrue(api.visible)
        self.assertEqual(api.actions[-2:], [("redraw", 0x300, _WM_SETREDRAW, 1),
                                           ("paint", 0x300, _RDW_ATOMIC)])

    def test_does_not_reveal_already_hidden_or_invalid_window(self):
        for api, window in ((FakeUser32(visible=False), FakeWindow()),
                            (FakeUser32(valid=False), FakeWindow()),
                            (FakeUser32(), FakeWindow(viewable=False))):
            with self.subTest(api=api):
                with _atomic_windows_reveal(window, api=api) as active:
                    self.assertFalse(active)
                self.assertFalse(any(action[0] in ("redraw", "paint") for action in api.actions))

    def test_fallback_to_native_client_ancestor(self):
        api = FakeUser32()
        with _atomic_windows_reveal(FakeWindow(broken_frame=True), api=api) as active:
            self.assertTrue(active)
        self.assertEqual(api.actions[0], ("ancestor", 0x200, 2))

    def test_setup_failure_restores_then_uses_normal_path(self):
        api = FakeUser32(fail_disable=True)
        with _atomic_windows_reveal(FakeWindow(), api=api) as active:
            self.assertFalse(active)
            self.assertTrue(api.visible)
        self.assertEqual(api.actions[-2:], [("redraw", 0x300, _WM_SETREDRAW, 1),
                                           ("paint", 0x300, _RDW_ATOMIC)])


if __name__ == "__main__":
    unittest.main()
