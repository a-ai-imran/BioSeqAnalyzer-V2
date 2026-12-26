import sqlite3
import secrets
import hashlib
from database.db_manager import DatabaseManager


class AuthManager:
    def __init__(self, db: DatabaseManager):
        self.db = db

    @staticmethod
    def _public_user(row):
        return {key: row[key] for key in row.keys() if key != "password_hash"}

    def register_user(self, full_name, username, email, phone, organization, org_id, password):
        full_name, username, email, phone, organization, org_id = (
            str(value or "").strip() for value in (full_name, username, email, phone, organization, org_id)
        )
        if not all((full_name, username, email, phone)):
            return False, "All required fields must be filled!"
        if not self.db.valid_password(password):
            return False, "Password must contain at least 8 characters."
        if "@" not in email or email.startswith("@") or email.endswith("@"):
            return False, "Enter a valid email address."
        if username.lower() == "admin" or email.lower() == "admin@bioseq.local":
            return False, "This identifier is reserved."
        password_hash = self.db.hash_password(password)
        try:
            with self.db.transaction() as conn:
                conn.execute("BEGIN IMMEDIATE")
                duplicate = conn.execute(
                    "SELECT 1 FROM users WHERE lower(username) IN (lower(?),lower(?)) OR lower(email) IN (lower(?),lower(?))",
                    (username,email,username,email)
                ).fetchone()
                if duplicate:
                    return False, "Username or email already exists!"
                cursor = conn.execute("""INSERT INTO users (full_name,username,email,phone,organization,org_id,password_hash,role,status)
                    VALUES (?,?,?,?,?,?,?,'user','active')""",
                    (full_name,username,email,phone,organization,org_id,password_hash))
                conn.execute("INSERT INTO activity_logs (user_id, action, details) VALUES (?,?,?)",
                             (cursor.lastrowid,"SIGN_UP",f"New user registered: {username}"))
            return True, "Registration successful! Please login."
        except sqlite3.IntegrityError:
            return False, "Username or email already exists!"

    def login_user(self, username_or_email, password):
        identifier = str(username_or_email or "").strip()
        with self.db.transaction() as conn:
            rows = conn.execute("SELECT * FROM users WHERE lower(username)=lower(?) OR lower(email)=lower(?)",
                                (identifier,identifier)).fetchall()
            user = next((row for row in rows if self.db.verify_password(password,row["password_hash"])),None)
            if user is None:
                return False, "Invalid Username/Email or Password!", None
            if user["status"] != "active":
                return False, "Your account has been blocked by Admin.", None
            if user["role"] == "admin" and user["password_hash"] == hashlib.sha256(b"admin123").hexdigest():
                return False, "Complete the local Admin setup first.", None
            if not user["password_hash"].startswith("pbkdf2_sha256$"):
                conn.execute("UPDATE users SET password_hash=? WHERE user_id=? AND password_hash=?",
                             (self.db.hash_password(password), user["user_id"],user["password_hash"]))
            conn.execute("INSERT INTO activity_logs (user_id, action, details) VALUES (?,?,?)",
                         (user["user_id"],"LOGIN",f"User logged in: {user['username']}"))
            return True, "Login successful!", self._public_user(user)

    def change_password(self, user_id, old_password, new_password):
        if not self.db.valid_password(new_password) or new_password == old_password or new_password == "admin123":
            return False, "Choose a different password with at least 8 characters."
        with self.db.transaction() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT * FROM users WHERE user_id=?", (user_id,)).fetchone()
            if not row or row["status"] != "active" or not self.db.verify_password(old_password,row["password_hash"]):
                return False, "Current password is incorrect or account is unavailable."
            conn.execute("UPDATE users SET password_hash=?, must_change_password=0 WHERE user_id=?",
                         (self.db.hash_password(new_password), user_id))
            conn.execute("INSERT INTO activity_logs (user_id,action,details) VALUES (?,'PASSWORD_CHANGED','Password changed')",(user_id,))
        return True, "Password updated."

    @staticmethod
    def _require_admin(conn, actor_id):
        row = conn.execute("SELECT role,status,must_change_password FROM users WHERE user_id=?", (actor_id,)).fetchone()
        if not row or row["role"] != "admin" or row["status"] != "active" or row["must_change_password"]:
            raise PermissionError("An active administrator is required.")

    def request_password_reset(self, username_or_email, phone):
        identifier, phone = str(username_or_email or "").strip(), str(phone or "").strip()
        with self.db.transaction() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("""SELECT user_id FROM users WHERE (lower(username)=lower(?) OR lower(email)=lower(?))
                AND phone=? AND role='user' AND status='active'""",(identifier,identifier,phone)).fetchone()
            if not row:
                return False, "No matching active user found."
            if conn.execute("SELECT 1 FROM password_reset_requests WHERE user_id=? AND status='pending'",(row["user_id"],)).fetchone():
                return False, "A password reset request is already pending."
            conn.execute("INSERT INTO password_reset_requests (user_id,contact_info,status) VALUES (?,?,'pending')",(row["user_id"],phone))
            conn.execute("INSERT INTO activity_logs (user_id,action,details) VALUES (?,'RESET_REQUEST','Requested password reset')",(row["user_id"],))
        return True, "Password reset request sent to Admin!"

    def set_user_status(self, actor_id, user_id, status):
        if status not in ("active","blocked"):
            raise ValueError("Invalid status.")
        with self.db.transaction() as conn:
            conn.execute("BEGIN IMMEDIATE")
            self._require_admin(conn,actor_id)
            changed = conn.execute("UPDATE users SET status=? WHERE user_id=? AND role='user'",(status,user_id)).rowcount
            if not changed:
                raise ValueError("Only regular users can be managed.")
            conn.execute("INSERT INTO activity_logs (user_id,action,details) VALUES (?,'USER_STATUS',?)",(actor_id,f"User {user_id}: {status}"))

    def resolve_reset_request(self, actor_id, request_id, approve):
        with self.db.transaction() as conn:
            conn.execute("BEGIN IMMEDIATE")
            self._require_admin(conn,actor_id)
            row = conn.execute("""SELECT r.user_id FROM password_reset_requests r JOIN users u ON u.user_id=r.user_id
                WHERE r.request_id=? AND r.status='pending' AND u.role='user' AND u.status='active'""",(request_id,)).fetchone()
            if not row:
                raise ValueError("Request is unavailable or already resolved.")
            temporary = secrets.token_urlsafe(12) if approve else None
            if temporary:
                conn.execute("UPDATE users SET password_hash=?,must_change_password=1 WHERE user_id=?",
                             (self.db.hash_password(temporary),row["user_id"]))
            status="approved" if approve else "rejected"
            conn.execute("UPDATE password_reset_requests SET status=? WHERE request_id=? AND status='pending'",(status,request_id))
            conn.execute("INSERT INTO activity_logs (user_id,action,details) VALUES (?,'RESET_RESOLVED',?)",(actor_id,f"Request {request_id}: {status}"))
        return temporary


    def delete_user(self, actor_id, user_id):
        with self.db.transaction() as conn:
            conn.execute("BEGIN IMMEDIATE")
            self._require_admin(conn, actor_id)
            if actor_id == user_id:
                raise PermissionError("An administrator cannot delete their own account.")
            changed = conn.execute("DELETE FROM users WHERE user_id=? AND role='user'", (user_id,)).rowcount
            if not changed:
                raise ValueError("Only existing regular users can be deleted.")
            conn.execute("INSERT INTO activity_logs (user_id,action,details) VALUES (?,'USER_DELETED',?)",
                         (actor_id, f"Deleted user #{user_id}"))
