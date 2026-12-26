# Desktop verification

This is a software-development course project and an educational DNA/RNA tool. The checks below use fictional accounts and sequences in disposable SQLite databases. No production user database, password, or personal record is included.

## Scope

- Python compilation of the application, core, database, UI, utilities and tests.
- 27 automated regression tests, including account isolation, first-run authentication, password migration and reset, foreign keys, idempotent history, RNA ORF alphabet/units, CSV formula protection, exact alignment, database indexes, ORF pagination, and the local exact alignment worker (including active cancellation).
- A real Tk desktop smoke test, including login/logout, two themes, window resizing, all workspaces, 17-ORF pagination, page jump and the last row's full sequence, alignment difference navigation after resize, and callback error monitoring.
- A comprehensive native Linux/Tk run: 224 workspace switches across both roles, Light/Dark, four window sizes and two widget scales. Actual pointer navigation, hidden editor focus, draft restoration across theme changes, background alignment, native wheel-event routing, and withdraw/reveal were exercised. No Tk callback errors were observed.
- Final exact-source layout matrix: 576 native screenshots (24 screen states × 2 themes × 4 window sizes × 3 widget scales). The automated checks found no card/control text clipping, header overlap, incorrect capture size, or Tk callback error within their audited conditions. Representative high-DPI/small-window screens were visually reviewed; vertically scrollable content may legitimately extend below the viewport.

## Measured responsiveness

The comprehensive Linux virtual-display run measured **callback/idle processing**, not monitor frame presentation. Median cached navigation across role/theme/scale groups was approximately 20–40 ms; occasional operations took longer (worst observed about 126 ms). Median dashboard resize event processing was approximately 41–144 ms, with occasional much slower first/scale-change events (up to about 500 ms). These measurements depend on the machine and display system.

A separate active-result benchmark (90 aligned positions) identified the old per-base widget grid as a major cost. After the native Canvas replacement, median matching resize time in the sampled runs decreased from roughly 201 ms to 148 ms and median cached navigation from 26 ms to 19 ms. This was an exploratory comparison, not a controlled hardware benchmark. Individual resize operations were still sometimes slower. The application has no added page, maximize or minimize transition animations.

In a real Tk stress test, a 99,996-base synthetic DNA sequence produced 16,666 complete ORFs, all persisted; the bounded table could jump directly to its final page. An exact 1,800 × 1,800 alignment completed with the original T/U alphabets retained. Before the process isolation change, a dashboard switch while that computation ran took about 904 ms in the test; afterward the observed switch took about 12–19 ms in two runs (19 ms on the final release source). This is a single comparative stress observation, not a guarantee on every machine.

The revised UI retains the original Windows DNA login glyph, stable header, bounded ORF rows, full sequence and alignment export, and user-selectable theme. The published images are captured from the running native app on Linux using sample data; the non-Windows glyph may differ from Windows.

## Run the checks

```bash
python -m compileall -q main.py ui core database utils tests
python -m unittest discover -s tests -v
python tests/native_smoke.py
```

The last command requires a graphical desktop; real window-manager and display behavior varies. CI, where enabled, checks standard CPython builds on Linux and Windows. A hosted Windows runner is not equivalent to an individual user's MSYS2/Python/Tk configuration or GPU/monitor.

## Limitations

The alignment and analysis methods are documented in the README. No clinical validation is claimed. Theme changes deliberately keep the previous screen intact while the matching palette is prepared; they may take about one second or longer on some systems. The user's own Windows maximize/restore behavior and perceived rendering latency still require local verification. This is an improvement release, not a claim of universal zero-lag behavior.
