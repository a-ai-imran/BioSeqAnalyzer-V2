import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from database.db_manager import DatabaseManager
from core.auth import AuthManager
from ui.user_dashboard import UserDashboard
from ui.admin_dashboard import AdminDashboard

class MergeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = DatabaseManager(Path(self.temp.name)/'test.db')
        self.auth = AuthManager(self.db)
        self.db.setup_admin('test-admin-password')
        self.admin = self.auth.login_user('admin','test-admin-password')[2]
        for name in ('one','two'):
            self.assertTrue(self.auth.register_user(name,name,name+'@example.invalid','01234567890','','','test-user-password')[0])
        self.one = self.auth.login_user('one','test-user-password')[2]
        self.two = self.auth.login_user('two','test-user-password')[2]
    def tearDown(self): self.temp.cleanup()
    def seed(self, uid):
        with self.db.transaction() as c:
            aid=c.execute("""INSERT INTO sequence_analyses(user_id,title,seq_type,raw_sequence,length,gc_content,at_content)
              VALUES(?, 'demo','DNA','ATG',3,33.3,66.7)""",(uid,)).lastrowid
            c.execute("""INSERT INTO orf_results(analysis_id,frame,start_pos,end_pos,orf_length,orf_sequence)
                VALUES(?,'+1',1,3,3,'ATG')""",(aid,))
            mid=c.execute("""INSERT INTO alignment_history(user_id,seq1_name,seq1_raw,seq2_name,seq2_raw,
                            aligned_seq1,aligned_seq2,score,matches,mismatches,gaps,similarity_percent)
                      VALUES(?,'a','A','b','A','A','A',1,1,0,0,100)""",(uid,)).lastrowid
        return aid,mid
    def test_owner_scoped_history_delete_cascades(self):
        a,m=self.seed(self.one['user_id'])
        d=object.__new__(UserDashboard);d.db=self.db;d.user=self.two
        with patch.object(d,'show_history'),patch('ui.user_dashboard.messagebox.askyesno',return_value=True),patch('ui.user_dashboard.messagebox.showerror') as error:
            d._delete_analysis_item(a);self.assertTrue(error.called)
            error.reset_mock();d._delete_alignment_item(m);self.assertTrue(error.called)
        with self.db.transaction() as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM orf_results').fetchone()[0],1)
            self.assertEqual(c.execute('SELECT COUNT(*) FROM alignment_history').fetchone()[0],1)
        d.user=self.one
        with patch.object(d,'show_history'),patch('ui.user_dashboard.messagebox.askyesno',return_value=True),patch('ui.user_dashboard.messagebox.showerror') as error:
            d._delete_analysis_item(a);d._delete_alignment_item(m);self.assertFalse(error.called)
        with self.db.transaction() as c:
            for table in ('sequence_analyses','orf_results','alignment_history'):
                self.assertEqual(c.execute('SELECT COUNT(*) FROM '+table).fetchone()[0],0)
    def test_admin_delete_authorization_and_cascade(self):
        self.seed(self.one['user_id'])
        with self.assertRaises(PermissionError):
            self.auth.delete_user(self.two['user_id'],self.one['user_id'])
        with self.assertRaises(PermissionError):
            self.auth.delete_user(self.admin['user_id'],self.admin['user_id'])
        d=object.__new__(AdminDashboard);d.db=self.db;d.auth=self.auth;d.user=self.admin
        with patch.object(d,'show_manage_users'),patch('ui.admin_dashboard.messagebox.askyesno',return_value=True),patch('ui.admin_dashboard.messagebox.showinfo'),patch('ui.admin_dashboard.messagebox.showerror') as err:
            d._delete_user(self.one['user_id'],'one');self.assertFalse(err.called)
        with self.db.transaction() as c:
            self.assertIsNone(c.execute('SELECT 1 FROM users WHERE user_id=?',(self.one['user_id'],)).fetchone())
            for table in ('sequence_analyses','orf_results','alignment_history'):
                self.assertEqual(c.execute('SELECT COUNT(*) FROM '+table).fetchone()[0],0)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM activity_logs WHERE action='USER_DELETED'").fetchone()[0],1)
    def test_ui_reset_button_issues_temporary_password(self):
        self.assertTrue(self.auth.request_password_reset('one','01234567890')[0])
        with self.db.transaction() as c:rid=c.execute('SELECT request_id FROM password_reset_requests').fetchone()[0]
        d=object.__new__(AdminDashboard);d.db=self.db;d.auth=self.auth;d.user=self.admin
        with patch.object(d,'show_reset_requests'),patch('ui.admin_dashboard.messagebox.askyesno',return_value=True),patch('ui.admin_dashboard.messagebox.showinfo') as info,patch('ui.admin_dashboard.messagebox.showerror') as err:
            d._update_reset_status(rid,'approved');self.assertFalse(err.called)
        secret=info.call_args.args[1].split('\n\n')[1]
        self.assertTrue(self.auth.login_user('one',secret)[0])
        self.assertFalse(self.auth.login_user('one','test-user-password')[0])
