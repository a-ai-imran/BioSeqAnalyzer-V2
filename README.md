# BioSeqAnalyzer V2 – DNA & RNA Analyzer

**Course:** SDP 200 (Software Development Project II)

An offline Python desktop application for introductory DNA/RNA analysis, global sequence alignment and a SQLite-backed user/admin workflow. It is an academic tool, not a validated clinical or research pipeline.

## Setup (Windows, macOS and Linux)
1. Install Python 3.10+ with Tk support (on Linux your distribution may require python3-tk).
2. Open a terminal in this folder and create an isolated environment:
   - `python -m venv .venv`
   - Windows: `.venv\Scripts\activate`; macOS/Linux: `source .venv/bin/activate`
3. `python -m pip install -r requirements.txt`
4. `python main.py`

On first launch, choose and confirm your own admin password (at least eight characters). Then sign in using the admin username. Regular users register separately. No active default password or database is shipped. The database is created in the database folder.

Existing database: back it up before replacing the app. The app preserves historical tables, adds the temporary-password flag and upgrades legacy password hashes when a user signs in. The old built-in admin password must be replaced via the local first-run setup. Existing non-default admin credentials remain valid.

## Features and fixes
- DNA/RNA validation, GC and AT/AU content, reverse complement, transcription and translation; complete ORFs across six frames with original-sequence coordinates.
- Exact Needleman-Wunsch alignment with explicit capacity limit; no silently approximate score. Core defaults: +1 match, -1 mismatch, -1 gap; GUI scoring: +2/-1/-2.
- Single-record TXT/FASTA/CSV import, full TXT/CSV/PDF/FASTA reports, idempotent save of each current analysis/match.
- Salted PBKDF2-SHA256 passwords, foreign keys, role-based user blocking, password reset approval/rejection and mandatory temporary-password replacement.
- View history, profile, change password, admin overview and activity logs.

Admin must independently verify a user's identity before issuing a temporary password and communicate it privately. Do not publish real databases, credentials or private data.

## Tests
`python -m unittest discover -s tests -v`

No external network service is required. Exporting PDF requires ReportLab.
