import sqlite3
import hashlib
import hmac
import secrets
from pathlib import Path
from contextlib import contextmanager


class DatabaseManager:
    def __init__(self, db_name=None):
        self.db_name = str(db_name or Path(__file__).resolve().parent / "bioseq.db")
        Path(self.db_name).parent.mkdir(parents=True, exist_ok=True)
        self.init_db()

    def get_connection(self):
        conn = sqlite3.connect(self.db_name)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 5000")
        return conn

    PASSWORD_ITERATIONS = 600_000

    @contextmanager
    def transaction(self):
        conn = self.get_connection()
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    @classmethod
    def hash_password(cls, password: str) -> str:
        salt = secrets.token_bytes(16)
        digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, cls.PASSWORD_ITERATIONS)
        return f"pbkdf2_sha256${cls.PASSWORD_ITERATIONS}${salt.hex()}${digest.hex()}"

    @classmethod
    def verify_password(cls, password: str, saved: str) -> bool:
        try:
            if saved.startswith("pbkdf2_sha256$"):
                _, rounds, salt, digest = saved.split("$")
                count = int(rounds)
                if not 100_000 <= count <= 2_000_000:
                    return False
                actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), count)
                return hmac.compare_digest(actual.hex(), digest)
            # Upgrade historical SHA-256 hashes after a successful login.
            return len(saved) == 64 and hmac.compare_digest(hashlib.sha256(password.encode("utf-8")).hexdigest(), saved)
        except (ValueError, TypeError, AttributeError):
            return False

    @staticmethod
    def valid_password(password):
        return isinstance(password, str) and len(password) >= 8 and bool(password.strip())

    def needs_admin_setup(self):
        with self.transaction() as conn:
            row = conn.execute("SELECT password_hash FROM users WHERE username='admin' AND role='admin'").fetchone()
        # Only a missing account or the old built-in demo credential permits local first-run setup.
        legacy_default = hashlib.sha256(b"admin123").hexdigest()
        return row is None or hmac.compare_digest(row["password_hash"], legacy_default)

    def setup_admin(self, password):
        if not self.valid_password(password) or password == "admin123":
            raise ValueError("Choose a new password with at least 8 characters, not the old demo password.")
        new_hash = self.hash_password(password)
        with self.transaction() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT user_id, role, password_hash FROM users WHERE username='admin'").fetchone()
            if row:
                legacy_default = hashlib.sha256(b"admin123").hexdigest()
                if row["role"] != "admin" or not hmac.compare_digest(row["password_hash"], legacy_default):
                    raise PermissionError("Admin is already configured.")
                conn.execute("UPDATE users SET password_hash=?, must_change_password=0 WHERE user_id=?", (new_hash,row["user_id"]))
            else:
                conn.execute("""INSERT INTO users (full_name,username,email,phone,organization,org_id,password_hash,role,status)
                             VALUES ('System Admin','admin','admin@bioseq.local','', 'BioSeq Admin','',?,'admin','active')""",(new_hash,))


    def init_db(self):
        conn = self.get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                username TEXT UNIQUE NOT NULL,
                email TEXT UNIQUE NOT NULL,
                phone TEXT NOT NULL,
                organization TEXT,
                org_id TEXT,
                password_hash TEXT NOT NULL,
                role TEXT DEFAULT 'user',
                status TEXT DEFAULT 'active',
                must_change_password INTEGER NOT NULL DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS password_reset_requests (
                request_id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                contact_info TEXT,
                status TEXT DEFAULT 'pending',
                requested_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users (user_id) ON DELETE CASCADE
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS sequence_analyses (
                analysis_id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                seq_type TEXT NOT NULL,
                raw_sequence TEXT NOT NULL,
                length INTEGER NOT NULL,
                gc_content REAL NOT NULL,
                at_content REAL NOT NULL,
                transcribed_rna TEXT,
                protein_seq TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users (user_id) ON DELETE CASCADE
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS orf_results (
                orf_id INTEGER PRIMARY KEY AUTOINCREMENT,
                analysis_id INTEGER NOT NULL,
                frame TEXT NOT NULL,
                start_pos INTEGER NOT NULL,
                end_pos INTEGER NOT NULL,
                orf_length INTEGER NOT NULL,
                orf_sequence TEXT NOT NULL,
                FOREIGN KEY (analysis_id) REFERENCES sequence_analyses (analysis_id) ON DELETE CASCADE
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS alignment_history (
                align_id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                seq1_name TEXT NOT NULL,
                seq1_raw TEXT NOT NULL,
                seq2_name TEXT NOT NULL,
                seq2_raw TEXT NOT NULL,
                aligned_seq1 TEXT NOT NULL,
                aligned_seq2 TEXT NOT NULL,
                score INTEGER NOT NULL,
                matches INTEGER NOT NULL,
                mismatches INTEGER NOT NULL,
                gaps INTEGER NOT NULL,
                similarity_percent REAL NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users (user_id) ON DELETE CASCADE
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS activity_logs (
                log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                action TEXT NOT NULL,
                details TEXT,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users (user_id) ON DELETE SET NULL
            )
        """)

        # Idempotent indexes for owner-scoped history, foreign keys and filters.
        for statement in (
            "CREATE INDEX IF NOT EXISTS idx_analysis_user ON sequence_analyses(user_id, analysis_id DESC)",
            "CREATE INDEX IF NOT EXISTS idx_alignment_user ON alignment_history(user_id, align_id DESC)",
            "CREATE INDEX IF NOT EXISTS idx_orf_analysis ON orf_results(analysis_id)",
            "CREATE INDEX IF NOT EXISTS idx_reset_user_status ON password_reset_requests(user_id, status)",
            "CREATE INDEX IF NOT EXISTS idx_reset_status ON password_reset_requests(status, request_id DESC)",
            "CREATE INDEX IF NOT EXISTS idx_activity_user ON activity_logs(user_id, log_id DESC)",
            "CREATE INDEX IF NOT EXISTS idx_users_role_status ON users(role, status)",
        ):
            cursor.execute(statement)

        columns = {row[1] for row in cursor.execute("PRAGMA table_info(users)")}
        if "must_change_password" not in columns:
            cursor.execute("ALTER TABLE users ADD COLUMN must_change_password INTEGER NOT NULL DEFAULT 0")

        conn.commit()
        conn.close()

    def log_activity(self, user_id, action, details=""):
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO activity_logs (user_id, action, details) VALUES (?, ?, ?)",
            (user_id, action, details)
        )
        conn.commit()
        conn.close()

    def delete_history(self, user_id, record_id, kind):
        with self.transaction() as conn:
            conn.execute("BEGIN IMMEDIATE")
            active = conn.execute("SELECT 1 FROM users WHERE user_id=? AND role='user' AND status='active' AND must_change_password=0", (user_id,)).fetchone()
            if not active:
                raise PermissionError("An active regular user is required.")
            if kind == "analysis":
                changed = conn.execute("DELETE FROM sequence_analyses WHERE analysis_id=? AND user_id=?", (record_id,user_id)).rowcount
            elif kind == "alignment":
                changed = conn.execute("DELETE FROM alignment_history WHERE align_id=? AND user_id=?", (record_id,user_id)).rowcount
            else:
                raise ValueError("Invalid record type.")
            if not changed:
                raise ValueError("Record not found or not owned by this account.")
            conn.execute("INSERT INTO activity_logs (user_id,action,details) VALUES (?,'HISTORY_DELETED',?)",
                         (user_id,f"Deleted {kind} #{record_id}"))
