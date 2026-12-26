# BioSeqAnalyzer V2 – DNA & RNA Analyzer

**Course:** SDP 200 (Software Development Project II)

An offline Python desktop application for introductory DNA/RNA analysis, global sequence alignment and a SQLite-backed user/admin workflow. It is an academic tool, not a validated clinical or research pipeline.

[Live Demo](https://a-ai-imran.github.io/BioSeqAnalyzer-V2/live-demo.html)

## Application preview
Login screenshots were captured from the native Windows desktop application; the other screenshots are native Linux desktop captures. All use fictional sample records or demonstration sequences, not mockups. Window appearance may differ slightly across operating systems.

| Windows Login — Light mode | Windows Login — Dark mode |
| --- | --- |
| ![Login screen in Light mode](assets/screenshots/current-login-windows-light.png) | ![Login screen in Dark mode](assets/screenshots/current-login-windows-dark.png) |

| Admin dashboard — Light mode | Admin dashboard — Dark mode |
| --- | --- |
| ![Admin dashboard in Light mode](assets/screenshots/current-admin-dashboard-light.png) | ![Admin dashboard in Dark mode](assets/screenshots/current-admin-dashboard-dark.png) |

| Admin sequence analysis, DNA selected — Light mode | Admin sequence analysis, DNA selected — Dark mode |
| --- | --- |
| ![Admin sequence analysis with DNA input type selected, Light mode](assets/screenshots/current-admin-analysis-light.png) | ![Admin sequence analysis with DNA input type selected, Dark mode](assets/screenshots/current-admin-analysis-dark.png) |

| User Upload File tab — Light mode | User Upload File tab — Dark mode |
| --- | --- |
| ![User Upload File tab and input type selector, Light mode](assets/screenshots/current-user-upload-light.png) | ![User Upload File tab and input type selector, Dark mode](assets/screenshots/current-user-upload-dark.png) |

| Clean Paste Text tab with RNA selected | RNA sequence analysis result |
| --- | --- |
| ![User Paste Text tab and input type selector](assets/screenshots/current-user-paste-rna.png) | ![RNA analysis metrics and nucleotide distribution](assets/screenshots/current-user-rna-result.png) |

The input type selector supports Auto, DNA and RNA. Paste Text and Upload File are separate workspace tabs.

## Setup (Windows, macOS and Linux)
1. Install Python 3.10+ with Tk support (on Linux your distribution may require python3-tk). On Windows, use the standard python.org CPython distribution when possible; other Tk builds may exhibit different window-manager behavior.
2. Open a terminal in this folder and create an isolated environment:
   - `python -m venv .venv`
   - Windows: `.venv\Scripts\activate`; macOS/Linux: `source .venv/bin/activate`
3. `python -m pip install -r requirements.txt`
4. `python main.py`

On the first Admin sign-in, choose and confirm your own admin password (at least eight characters). Then sign in using the admin username. Regular users register separately. No active default password or database is shipped. The database is created in the database folder.

Existing database: back it up before replacing the app. The app preserves historical tables, adds the temporary-password flag and upgrades legacy password hashes when a user signs in. The old built-in admin password must be replaced via the local first-run setup. Existing non-default admin credentials remain valid.

## Features and fixes
- DNA/RNA validation, GC and AT/AU content, reverse complement, transcription and translation; complete ORFs across six frames with original-sequence coordinates.
- Exact Needleman-Wunsch alignment with explicit capacity limit; no silently approximate score. DNA-DNA, RNA-RNA, DNA-RNA, and RNA-DNA comparisons treat T/U as equivalent for scoring while preserving original letters. Core defaults: +1 match, -1 mismatch, -1 gap; GUI scoring: +2/-1/-2.
- Single-record TXT/FASTA/CSV import, full TXT/CSV/PDF/FASTA reports, idempotent save of each current analysis/match.
- Salted PBKDF2-SHA256 passwords, foreign keys, authorized user deletion, password reset approval/rejection and mandatory temporary-password replacement.
- Searchable, owner-scoped history, detail dialogs, profiles, recent analyses, and paginated management/activity views.
- Coordinated Light/Dark desktop themes, lazy rounded blue hover, responsive metrics, high-density donut charts, and a color-coded native canvas alignment overview with difference navigation.
- Cached workspaces with native scrollbars, stable header geometry, and no added page or resize transitions. Inactive pages retain their dimensions so window resizing does not redraw them all.
- Background alignment calculation (large exact jobs run in a separate local process), paginated complete ORF tables with page jump and full-sequence viewers, explicit clear-draft controls, and keyboard navigation (Ctrl+1 through the last sidebar item; Ctrl+F for the admin search).
- Analysis and alignment reports can be exported locally. The app remains offline; theme preference stores only Light/Dark, and switching themes preserves draft input and saved-result state without duplicate records.

Admin must independently verify a user's identity before issuing a temporary password and communicate it privately. Do not publish real databases, credentials or private data.

## Scientific assumptions and references
- Input sequences are limited to the four canonical bases for each alphabet (no IUPAC ambiguity codes). Length is the supplied strand length; RNA is displayed in nucleotides.
- ORFs are complete start-to-stop intervals in six frames under the standard genetic code; this is not a gene prediction or annotation pipeline. [NCBI ORFfinder](https://www.ncbi.nlm.nih.gov/orffinder/).
- Global alignment uses the Needleman–Wunsch dynamic-programming method, with the scoring and T/U normalization described above. It is not a local-alignment database search.
- GUI performance decisions follow the [Tkinter threading model](https://docs.python.org/3/library/tkinter.html#threading-model) and the [CustomTkinter scrollable-frame behavior](https://customtkinter.tomschimansky.com/documentation/widgets/scrollableframe/). CSV cells containing user-supplied text are protected against formula injection in spreadsheet programs.

## Credits
The Windows login icon uses the installed Segoe UI Emoji glyph. The non-Windows fallback is rendered from Google's [Noto Emoji](https://github.com/googlefonts/noto-emoji#license), which is released under its published open-source license.

## Tests
`python -m unittest discover -s tests -v`

Optional native desktop smoke test (requires a graphical desktop): `python tests/native_smoke.py`. It uses a disposable database and temporary theme preferences.

No external network service is required. Exporting PDF requires ReportLab. Native Linux/Tk QA uses a disposable database; Windows-specific visual and refresh performance still need a local run.

See [verification and limitations](docs/verification.md) for the desktop QA scope.
