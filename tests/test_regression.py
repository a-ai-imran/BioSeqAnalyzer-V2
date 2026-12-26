import hashlib
import random
import sqlite3
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from core.sequence import DNASequence, RNASequence
from core.aligner import SequenceAligner
from core.orf_finder import ORFFinder
from core.auth import AuthManager
from database.db_manager import DatabaseManager
from utils.file_handler import read_sequence_file, detect_sequence_type
from utils.exporter import export_analysis_pdf
from ui.user_dashboard import UserDashboard
from ui.admin_dashboard import AdminDashboard


class RegressionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name)
        self.db = DatabaseManager(self.path / "test.db")
        self.auth = AuthManager(self.db)
    def tearDown(self):
        self.temp.cleanup()
    def admin(self):
        self.db.setup_admin("sample-Admin-Password!")
        ok, _, user = self.auth.login_user("admin", "sample-Admin-Password!")
        self.assertTrue(ok)
        return user
    def user(self):
        self.assertTrue(self.auth.register_user("QA User","testuser","test@example.invalid","01000000000","","","sample-user-pass!")[0])
        ok,_,u=self.auth.login_user("testuser","sample-user-pass!")
        self.assertTrue(ok)
        return u
    def test_first_run_and_salted_passwords(self):
        self.assertTrue(self.db.needs_admin_setup())
        self.assertFalse(self.auth.login_user("admin","admin123")[0])
        with self.assertRaises(ValueError):
            self.db.setup_admin("admin123")
        admin=self.admin()
        self.assertFalse(self.db.needs_admin_setup())
        with self.assertRaises(PermissionError):
            self.db.setup_admin("other-password")
        self.assertNotIn("password_hash",admin)
        self.assertNotEqual(self.db.hash_password("same-password"),self.db.hash_password("same-password"))
        self.assertFalse(self.auth.login_user("admin","bad")[0])
    def test_legacy_migration(self):
        with self.db.transaction() as c:
            c.execute("INSERT INTO users(full_name,username,email,phone,password_hash,role,status) VALUES(?,?,?,?,?,'user','active')",
                      ("Old","legacy","legacy@example.invalid","01",hashlib.sha256(b"old-pass").hexdigest()))
        self.assertTrue(self.auth.login_user("legacy","old-pass")[0])
        with self.db.transaction() as c:
            self.assertTrue(c.execute("SELECT password_hash FROM users WHERE username='legacy'").fetchone()[0].startswith("pbkdf2_sha256$"))
    def test_registration_validation(self):
        self.assertFalse(self.auth.register_user(" ","x","x@example.invalid"," ","","","testpassword")[0])
        self.assertFalse(self.auth.register_user("X","x","x@example.invalid","01","","","short")[0])
        self.user()
        self.assertFalse(self.auth.register_user("Other","TESTUSER","other@example.invalid","01","","","testpassword")[0])
    def test_admin_reset_status_and_password_change(self):
        admin=self.admin();u=self.user()
        self.assertFalse(self.auth.request_password_reset("admin","")[0])
        self.assertTrue(self.auth.request_password_reset("testuser","01000000000")[0])
        self.assertFalse(self.auth.request_password_reset("testuser","01000000000")[0])
        with self.db.transaction() as c:
            rid=c.execute("SELECT request_id FROM password_reset_requests").fetchone()[0]
        with self.assertRaises(PermissionError):
            self.auth.resolve_reset_request(u["user_id"],rid,True)
        temp=self.auth.resolve_reset_request(admin["user_id"],rid,True)
        self.assertTrue(temp)
        self.assertFalse(self.auth.login_user("testuser","sample-user-pass!")[0])
        ok,_,new=self.auth.login_user("testuser",temp); self.assertTrue(ok);self.assertEqual(new["must_change_password"],1)
        self.assertTrue(self.auth.change_password(u["user_id"],temp,"new-user-password")[0])
        self.assertFalse(self.auth.login_user("testuser",temp)[0])
        self.assertTrue(self.auth.login_user("testuser","new-user-password")[0])
        with self.assertRaises(ValueError):
            self.auth.resolve_reset_request(admin["user_id"],rid,True)
        self.auth.set_user_status(admin["user_id"],u["user_id"],"blocked")
        self.assertFalse(self.auth.login_user("testuser","new-user-password")[0])
        self.auth.set_user_status(admin["user_id"],u["user_id"],"active")
        self.assertTrue(self.auth.login_user("testuser","new-user-password")[0])
        with self.assertRaises(ValueError):
            self.auth.set_user_status(admin["user_id"],admin["user_id"],"blocked")
    def test_local_large_alignment_worker(self):
        from core.aligner import align_off_ui
        import threading
        first, second = "ATGC" * 120, "AUGC" * 120
        expected = SequenceAligner(first, second, match=2, mismatch=-1, gap=-2).align()
        self.assertEqual(align_off_ui(first, second), expected)
        self.assertEqual(expected["matches"], len(first))
        self.assertEqual(expected["aligned_seq2"], second)
        second = second[:-3] + "CC"
        self.assertEqual(align_off_ui(first, second),
                         SequenceAligner(first, second, match=2, mismatch=-1, gap=-2).align())
        cancel = threading.Event()
        cancel.set()
        with self.assertRaisesRegex(RuntimeError, "cancelled"):
            align_off_ui(first, second, cancel=cancel)
        cancel.clear()
        timer = threading.Timer(0.05, cancel.set)
        timer.start()
        try:
            with self.assertRaisesRegex(RuntimeError, "cancelled"):
                align_off_ui("ATGC" * 450, "AUGC" * 450, cancel=cancel)
        finally:
            timer.cancel()

    def test_orf_page_bounds(self):
        from ui.orf_table import page_bounds
        self.assertEqual(page_bounds(0, 99), (0, 0, 0, 1))
        self.assertEqual(page_bounds(17, 0), (0, 0, 8, 3))
        self.assertEqual(page_bounds(17, 1), (1, 8, 16, 3))
        self.assertEqual(page_bounds(17, 99), (2, 16, 17, 3))
        self.assertEqual(page_bounds(17, -1), (0, 0, 8, 3))

    def test_history_indexes(self):
        with self.db.transaction() as conn:
            indexes = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='index'")}
            self.assertTrue({"idx_analysis_user", "idx_alignment_user", "idx_orf_analysis", "idx_reset_user_status", "idx_reset_status", "idx_activity_user", "idx_users_role_status"} <= indexes)

    def test_foreign_keys_and_activity(self):
        u=self.user()
        with self.db.transaction() as c:
            self.assertEqual(c.execute("PRAGMA foreign_keys").fetchone()[0],1)
            self.assertTrue(c.execute("SELECT action, details, timestamp AS created_at FROM activity_logs").fetchall())
        with self.assertRaises(sqlite3.IntegrityError):
            with self.db.transaction() as c:
                c.execute("INSERT INTO password_reset_requests(user_id) VALUES(99999)")
    def test_dna_rna_orf(self):
        dna=DNASequence(" atg\tgcctaa\n")
        self.assertTrue(dna.validate());self.assertEqual(dna.get_length(),9)
        self.assertEqual(dna.calculate_gc_content(),44.44);self.assertEqual(dna.reverse_complement(),"TTAGGCCAT")
        self.assertEqual(RNASequence(dna.transcribe()).translate(),"MA")
        self.assertEqual(UserDashboard._translate(None,"ATGTAAGCC"),"M")
        self.assertEqual(ORFFinder("ATGGCCTAA").find_all_orfs()[0]["length"],9)
        rev=ORFFinder("CTATTAGGCCATGG").find_all_orfs()
        self.assertTrue(all(1<=r["start"]<=r["end"]<=14 for r in rev))
        self.assertEqual(ORFFinder("ATG"*1000).find_all_orfs(),[])
    def test_large_exact_alignment(self):
        self.assertEqual(SequenceAligner("ACGT","AGT").align()["score"],2)
        a,b,score=UserDashboard._needleman_wunsch(None,"AC"*251,"CA"*251)
        self.assertEqual(score,998)
        self.assertEqual(a.replace("-",""),"AC"*251)
        self.assertEqual(b.replace("-",""),"CA"*251)
        with self.assertRaises(ValueError):
            SequenceAligner("A"*2000,"C"*2000).align()
        with self.assertRaises(ValueError):
            SequenceAligner("AX","AC").align()
    def test_explicit_analysis_sequence_type(self):
        from utils.file_handler import resolve_analysis_sequence
        self.assertEqual(resolve_analysis_sequence("ATGU", "DNA"), ("ATGT", "DNA", 1))
        self.assertEqual(resolve_analysis_sequence("ATGU", "RNA"), ("AUGU", "RNA", 1))
        self.assertEqual(resolve_analysis_sequence("AUG", "Auto"), ("AUG", "RNA", 0))
        self.assertEqual(resolve_analysis_sequence("ACG", "DNA"), ("ACG", "DNA", 0))
        for invalid in ("ATGU", "ACG", "ACGX"):
            with self.assertRaises(ValueError):
                resolve_analysis_sequence(invalid, "Auto")
        p=self.path/"mixed.fa";p.write_text(">mixed\nATGU\n")
        self.assertFalse(read_sequence_file(str(p))[0])
        self.assertEqual(read_sequence_file(str(p), allow_mixed=True)[2],"ATGU")

    def test_file_validation_and_pdf(self):
        p=self.path/"one.fa";p.write_text(">demo\nATG\nGCC\nTAA\n")
        self.assertEqual(read_sequence_file(str(p))[2],"ATGGCCTAA")
        p.write_text(">one\nAAA\n>two\nCCC\n")
        self.assertFalse(read_sequence_file(str(p))[0])
        p=self.path/"one.csv";p.write_text("title,sequence\nsample,ATGGCCTAA\n")
        self.assertEqual(read_sequence_file(str(p))[2],"ATGGCCTAA")
        p.write_text("sequence\nAAA\nCCC\n");self.assertFalse(read_sequence_file(str(p))[0])
        self.assertEqual(detect_sequence_type("ACG"),"AMBIGUOUS")
        data={"title":"Test","seq_type":"DNA","length":9,"raw_sequence":"ATGGCCTAA","gc_content":44.44,"at_content":55.56}
        dest=self.path/"report.pdf";export_analysis_pdf(dest,data,[]);self.assertTrue(dest.read_bytes().startswith(b"%PDF"))
    def test_idempotent_history_and_gui_export_handler(self):
        u=self.user();d=object.__new__(UserDashboard)
        d.db=self.db;d.user=u;d._saved_analysis=None;d._saved_alignment=None
        data={"name":"Sample","seq_type":"DNA","sequence":"ATGGCCTAA","length":9,"gc":44.44,"at":55.56,
              "transcript":"AUGGCCUAA","protein":"MA","rev_comp":"TTAGGCCAT","orfs":[]}
        self.assertTrue(d._safe_save_analysis(data));self.assertTrue(d._safe_save_analysis(data))
        a,b,score=d._needleman_wunsch("ACGT","AGT")
        match={"seq1":"ACGT","seq2":"AGT","aligned1":a,"aligned2":b,"score":score,"matches":3,"mismatches":0,"gaps":1,"similarity":75}
        self.assertTrue(d._safe_save_alignment(match));self.assertTrue(d._safe_save_alignment(match))
        with self.db.transaction() as c:
            self.assertEqual(c.execute("SELECT count(*) FROM sequence_analyses").fetchone()[0],1)
            self.assertEqual(c.execute("SELECT count(*) FROM alignment_history").fetchone()[0],1)
        for fmt in ("TXT","CSV","FASTA","PDF"):
            dest=self.path/f"gui-export.{fmt.lower()}"
            with patch("ui.user_dashboard.filedialog.asksaveasfilename",return_value=str(dest)),patch("ui.user_dashboard.messagebox.showinfo"),patch("ui.user_dashboard.messagebox.showerror") as error:
                d._export_data(fmt,data)
                self.assertTrue(dest.is_file(),fmt);self.assertFalse(error.called,error.call_args)
