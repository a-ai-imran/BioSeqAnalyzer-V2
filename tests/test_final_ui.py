"""Headless UI-wiring, rendering and state tests. These are not native-window screenshots."""
import tempfile
import time
import unittest
from pathlib import Path
from contextlib import ExitStack
from unittest.mock import patch
from types import SimpleNamespace
from core.auth import AuthManager
from core.aligner import SequenceAligner
from core.sequence import DNASequence,RNASequence
from database.db_manager import DatabaseManager
from ui import theme_mode as theme
from ui import admin_dashboard as ad
from ui import user_dashboard as ud
from ui import login_window as lw
from utils.exporter import export_analysis_pdf,export_analysis_fasta,export_alignment_txt
import main

class Widget:
    """Small Tk-independent widget double for executing actual page builders."""
    def __init__(self,master=None,*args,**kwargs):
        self.master=master;self.kw=dict(kwargs);self.children=[];self.alive=True
        self.value="";self.manager="";self.events=[];self.callbacks={};self.tab="";self.tabs={};self._parent_canvas=self
        if hasattr(master,"children"):master.children.append(self)
    def pack(self,*args,**kw):self._manager("pack")
    def grid(self,*args,**kw):self._manager("grid")
    def place(self,*args,**kw):self.manager="place"
    def _manager(self,manager):
        if manager!="place" and self.master is not None and hasattr(self.master,"children"):
            conflict=[w for w in self.master.children if w is not self and w.alive and w.manager in ("grid","pack") and w.manager!=manager]
            if conflict:raise AssertionError(f"Mixed geometry managers in one parent: {manager} vs {conflict[0].manager}")
        self.manager=manager
    def pack_forget(self):self.manager=""
    def grid_forget(self):self.manager=""
    def grid_columnconfigure(self,*a,**k):pass
    def grid_rowconfigure(self,*a,**k):pass
    def grid_propagate(self,*a,**k):pass
    def pack_propagate(self,*a,**k):pass
    def configure(self,**kw):self.kw.update(kw)
    config=configure
    def cget(self,key):return self.kw.get(key)
    def destroy(self):
        self.alive=False
        for child in self.children:child.destroy()
    def winfo_children(self):return [c for c in self.children if c.alive]
    def winfo_exists(self):return self.alive
    def winfo_manager(self):return self.manager
    def winfo_width(self):return 1000
    def winfo_height(self):return 800
    def winfo_y(self):return 0
    def yview_moveto(self,*a):pass
    def yview(self):return (0.0,1.0)
    def _get_widget_scaling(self):return 1.0
    def bind(self,event,callback,**kw):self.callbacks[event]=callback
    def after_idle(self,callback):callback();return "idle"
    def after(self,ms,callback):self.events.append(callback);return len(self.events)
    def after_cancel(self,job):pass
    def set(self,value):self.value=value;self.tab=value
    def get(self,*args):return self.value
    def insert(self,index,value,*args):self.value=str(value)
    def delete(self,*args):self.value=""
    def add(self,name):
        w=Widget(self);self.tabs[name]=w
        if not self.tab:self.tab=name;self.value=name
        return w
    def invoke(self):
        command=self.kw.get("command")
        if command:command()
    def winfo_toplevel(self):return self.master.winfo_toplevel() if hasattr(self.master,"winfo_toplevel") else self
    def create_text(self,*a,**k):pass
    def create_image(self,*a,**k):pass
    def create_rectangle(self,*a,**k):pass
    def create_oval(self,*a,**k):pass
    def create_arc(self,*a,**k):pass
    def create_line(self,*a,**k):pass
    def title(self,*a):pass
    def geometry(self,*a):pass
    def minsize(self,*a):pass
    def transient(self,*a):pass
    def grab_set(self):pass
    def clipboard_clear(self):pass
    def clipboard_append(self,*a):pass
    def focus_set(self):pass
    def lower(self,*a):pass
    def lift(self):pass
    def update_idletasks(self):pass

class Var:
    def __init__(self,value=None,**kw):self.value=value
    def get(self):return self.value
    def set(self,value):self.value=value

class FakeGlow(Widget):
    def __init__(self,master,*args,**kwargs):
        super().__init__(master,*args,**kwargs);self.body=Widget(self);self.body.pack()

class AdminHarness(Widget,ad.AdminDashboard):
    def __init__(self,db,user):
        Widget.__init__(self);self.db=db;self.user=user;self.auth=AuthManager(db);self.active_tab="dashboard";self.nav_buttons={};self.on_logout=lambda:None
        self.content=Widget(self)

class UserHarness(Widget,ud.UserDashboard):
    def __init__(self,db,user):
        Widget.__init__(self);self.db=db;self.user=user;self.active_tab="dashboard";self.nav_buttons={};self.on_logout=lambda:None
        self.content=Widget(self);self.last_analysis=None;self.last_alignment=None
        self._saved_analysis=self._saved_alignment=None;self._saved_analysis_id=self._saved_alignment_id=None

def children(w):
    result=[w]
    for child in w.winfo_children():result.extend(children(child))
    return result
def find(w,text):
    return next(x for x in children(w) if x.kw.get("text")==text)
def entries(w,placeholder):
    return next(x for x in children(w) if x.kw.get("placeholder_text")==placeholder)

class FinalUITests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.path=Path(self.temp.name)
        self.db=DatabaseManager(self.path/"test.db");self.auth=AuthManager(self.db)
        self.db.setup_admin("qa-admin-password")
        self.admin=self.auth.login_user("admin","qa-admin-password")[2]
        for n in ("first","second"):
            assert self.auth.register_user(n,n,n+"@example.invalid","01000000000","","","qa-user-password")[0]
        self.one=self.auth.login_user("first","qa-user-password")[2]
        self.two=self.auth.login_user("second","qa-user-password")[2]
        self.d={"title":"Test sequence","type":"DNA","sequence":"ATGGCCTAA","gc":100*4/9,"at":100*5/9,
                "transcript":"AUGGCCUAA","protein":"MA","reverse":"TTAGGCCAT","orfs":[("+1",1,9,9,"ATGGCCTAA")]}
        admin=object.__new__(ad.AdminDashboard);admin.db=self.db;admin.user=self.admin
        admin._admin_workspace_save(self.d,"analysis")
        self.result=ad.AdminDashboard._cross_type_alignment("ATGC","AUGC")
        self.result.update(seq1="ATGC",seq2="AUGC",type1="DNA",type2="RNA")
        admin._admin_workspace_save(self.result,"alignment")
        with self.db.transaction() as c:
            self.user_record=c.execute("""INSERT INTO sequence_analyses(user_id,title,seq_type,raw_sequence,length,gc_content,at_content)
              VALUES(?, 'Private test','DNA','ATG',3,33.3,66.7)""",(self.one['user_id'],)).lastrowid
            for i in range(36):c.execute("INSERT INTO activity_logs(user_id,action,details) VALUES(?,?,?)",(self.admin["user_id"],"TEST","Synthetic event"))
        self.original_mode=theme.get_mode()
    def tearDown(self):
        theme._mode=self.original_mode;theme.refresh();self.temp.cleanup()
    def patches(self):
        stack=ExitStack()
        for name in ("CTkButton","CTkEntry","CTkFrame","CTkLabel","CTkOptionMenu","CTkProgressBar","CTkScrollableFrame","CTkTabview","CTkTextbox","CTkToplevel"):
            stack.enter_context(patch.object(ad.ctk,name,Widget))
        stack.enter_context(patch.object(ad.ctk,"StringVar",Var))
        stack.enter_context(patch.object(ad,"GlowMetric",FakeGlow))
        stack.enter_context(patch.object(ad.tk.Misc,"bind",lambda widget,event,cb,**kw:widget.bind(event,cb,**kw)))
        stack.enter_context(patch.object(ad.tk,"Canvas",Widget))
        stack.enter_context(patch.object(ad.tk,"PhotoImage",lambda **kwargs:object()))
        return stack
    def test_cross_type_and_export_payload(self):
        for a,b in (("ATGC","ATGC"),("AUGC","AUGC"),("ATGC","AUGC"),("AUGC","ATGC")):
            d=SequenceAligner(a,b,match=2,mismatch=-1,gap=-2).align()
            self.assertEqual(d["matches"],4);self.assertEqual(d["score"],8)
            self.assertEqual(d["aligned_seq1"],a);self.assertEqual(d["aligned_seq2"],b)
        payload,orfs=ad.AdminDashboard._analysis_export_payload(self.d)
        export_analysis_pdf(self.path/"analysis.pdf",payload,orfs)
        export_analysis_fasta(self.path/"sequence.fasta",payload["title"],payload["raw_sequence"])
        export_alignment_txt(self.path/"alignment.txt",ad.AdminDashboard._matching_export_payload(self.result))
        self.assertTrue((self.path/"analysis.pdf").read_bytes().startswith(b"%PDF"))
        self.assertIn("ATGGCCTAA",(self.path/"sequence.fasta").read_text())
        self.assertIn("AUGC",(self.path/"alignment.txt").read_text())
    def test_private_history_view_and_pagination(self):
        a=object.__new__(ud.UserDashboard);a.db=self.db;a.user=self.one
        self.assertIn("ATG",a._read_history_detail("analysis",self.user_record)[1])
        a.user=self.two
        with self.assertRaises(ValueError):a._read_history_detail("analysis",self.user_record)
        self.assertEqual(ad.AdminDashboard._slice_page(list(range(65)),99,30),([60,61,62,63,64],2,3,60))
        bins=ad.AdminDashboard._alignment_overview_bins("ATGC-","AUGAC",3)
        self.assertEqual(sum(r[2] for r in bins),3)
        self.assertEqual(sum(r[3] for r in bins),1)
        self.assertEqual(sum(r[4] for r in bins),1)
    def test_admin_pages_both_themes_and_state(self):
        with self.patches():
            for mode in ("Light","Dark"):
                theme._mode=mode;theme.refresh()
                a=AdminHarness(self.db,self.admin)
                a.build_layout()
                for method in (a.show_dashboard,a.show_manage_users,a.show_reset_requests,a.show_stored_data,a.show_activity_logs):
                    method()
                    self.assertTrue(a.content.winfo_children(),method.__name__)
                a.show_sequence_analysis()
                data=("Sample draft","ATGC","DNA",None,False)
                a.restore_view_state(data);self.assertEqual(a.capture_view_state(),data)
                a._render_admin_analysis(Widget(a.content),self.d)
                a.show_sequence_matching()
                draft=(["ATGC","AUGC"],self.result)
                a.restore_view_state(draft);self.assertEqual(a.capture_view_state(),draft)
                self.assertEqual(find(a.content,"No differences").kw["state"],"disabled")
                diff=ad.AdminDashboard._cross_type_alignment("ATGC","AUGA");diff.update(seq1="ATGC",seq2="AUGA",type1="DNA",type2="RNA")
                a.restore_view_state((["ATGC","AUGA"],diff))
                find(a.content,"Next difference").invoke()
                self.assertTrue(any("Difference 4" in str(x.kw.get("text")) for x in children(a.content)))
    def test_user_pages_both_themes(self):
        with self.patches():
            for mode in ("Light","Dark"):
                theme._mode=mode;theme.refresh()
                u=UserHarness(self.db,self.one)
                u.build_layout()
                for method in (u.show_dashboard,u.show_history,u.show_profile,u.show_sequence_analysis,u.show_sequence_matching):
                    method();self.assertTrue(u.content.winfo_children(),method.__name__)
                u.restore_view_state(("ATGC","AUGC",self.result,None,None,None))
                self.assertEqual(u.capture_view_state()[0:2],("ATGC","AUGC"))
    def test_analysis_and_matching_callbacks_save_once(self):
        def count(table,uid):
            with self.db.transaction() as c:return c.execute("SELECT COUNT(*) FROM "+table+" WHERE user_id=?",(uid,)).fetchone()[0]
        def finish(widget,dashboard):
            for _ in range(100):
                callbacks=[(w,w.events.pop(0)) for w in children(widget) if w.events]
                for _,cb in callbacks:cb()
                if not dashboard._busy_alignment:return
                time.sleep(.01)
            self.fail("Matching did not complete")
        with self.patches(),patch.object(ad.messagebox,"showerror") as error:
            a=AdminHarness(self.db,self.admin);a.show_sequence_analysis()
            a.restore_view_state(("New draft","ATGGCCTAA","DNA",None))
            before=count("sequence_analyses",self.admin["user_id"])
            find(a.content,"Analyze Sequence").invoke()
            self.assertEqual(count("sequence_analyses",self.admin["user_id"]),before+1)
            snapshot=a.capture_view_state();a.show_sequence_analysis();a.restore_view_state(snapshot)
            self.assertEqual(count("sequence_analyses",self.admin["user_id"]),before+1)
            a.show_sequence_matching();a.restore_view_state((["ATGC","AUGA"],None))
            before=count("alignment_history",self.admin["user_id"])
            find(a.content,"Run matching").invoke();finish(a.content,a)
            self.assertEqual(count("alignment_history",self.admin["user_id"]),before+1)
            snapshot=a.capture_view_state();a.show_sequence_matching();a.restore_view_state(snapshot)
            self.assertEqual(count("alignment_history",self.admin["user_id"]),before+1)
            u=UserHarness(self.db,self.one);u.show_sequence_analysis()
            state=("My draft","ATGGCCTAA","Paste Text",None,None,None,None)
            u.restore_view_state(state);before=count("sequence_analyses",self.one["user_id"])
            find(u.content,"Analyze Sequence").invoke()
            self.assertEqual(count("sequence_analyses",self.one["user_id"]),before+1)
            snapshot=u.capture_view_state();u.show_sequence_analysis();u.restore_view_state(snapshot)
            self.assertEqual(count("sequence_analyses",self.one["user_id"]),before+1)
            u.show_sequence_matching();u.restore_view_state(("ATGC","AUGA",None,None,None,None))
            before=count("alignment_history",self.one["user_id"])
            find(u.content,"Run Alignment").invoke();finish(u.content,u)
            self.assertEqual(count("alignment_history",self.one["user_id"]),before+1)
            self.assertFalse(error.called,str(error.call_args_list))
    def test_analysis_type_conversion_requires_confirmation(self):
        with self.patches(),patch.object(ad.messagebox,"askyesno",return_value=False) as ask:
            a=AdminHarness(self.db,self.admin);a.show_sequence_analysis()
            a.restore_view_state(("Mixed DNA","ATGGCCUAA","DNA",None,False))
            find(a.content,"Analyze Sequence").invoke()
            self.assertIsNone(a.capture_view_state()[3])
            self.assertEqual(a.capture_view_state()[1],"ATGGCCUAA")
            ask.return_value=True
            find(a.content,"Analyze Sequence").invoke()
            self.assertEqual(a.capture_view_state()[3]["sequence"],"ATGGCCTAA")
            u=UserHarness(self.db,self.one);u.show_sequence_analysis()
            u.restore_view_state(("Mixed RNA","ATGGCCUAA","Paste Text",None,None,None,None,"RNA"))
            find(u.content,"Upload File").invoke()
            self.assertEqual(u.capture_view_state()[2],"Upload File")
            find(u.content,"Paste Text").invoke()
            self.assertEqual(u.capture_view_state()[1:3],("ATGGCCUAA","Paste Text"))
            ask.return_value=False
            find(u.content,"Analyze Sequence").invoke()
            self.assertIsNone(u.capture_view_state()[3])
            ask.return_value=True
            find(u.content,"Analyze Sequence").invoke()
            result=u.capture_view_state()[3]
            self.assertEqual(result["sequence"],"AUGGCCUAA")
            self.assertEqual(result["seq_type"],"RNA")
            self.assertEqual(u.capture_view_state()[7],"RNA")
            saved=u.capture_view_state()
            u.show_sequence_analysis();u.restore_view_state(saved)
            self.assertEqual(u.capture_view_state(),saved)

    def test_rna_orfs_clear_draft_and_blocked_save(self):
        with self.patches(),patch.object(ad.messagebox,"askyesno",return_value=True),patch.object(ad.messagebox,"showerror") as error:
            a=AdminHarness(self.db,self.admin);a.show_sequence_analysis()
            a.restore_view_state(("RNA test","AUGGCCUAA","RNA",None,False))
            find(a.content,"Analyze Sequence").invoke()
            result=a.capture_view_state()[3]
            self.assertTrue(result['orfs'])
            self.assertTrue(all('T' not in x[4] for x in result['orfs']))
            before=0
            with self.db.transaction() as c:before=c.execute("SELECT COUNT(*) FROM sequence_analyses WHERE user_id=?",(self.admin['user_id'],)).fetchone()[0]
            # The compact input summary hides the input controls until Edit.
            find(a.content,"Edit input").invoke();find(a.content,"Clear draft").invoke()
            self.assertEqual(a.capture_view_state()[:4],("","","DNA",None))
            with self.db.transaction() as c:self.assertEqual(c.execute("SELECT COUNT(*) FROM sequence_analyses WHERE user_id=?",(self.admin['user_id'],)).fetchone()[0],before)
            u=UserHarness(self.db,self.one);u.show_sequence_analysis()
            u.restore_view_state(("RNA test","AUGGCCUAA","Paste Text",None,None,None,None));find(u.content,"Analyze Sequence").invoke()
            d=u.capture_view_state()[3];self.assertTrue(d['orfs']);self.assertTrue(all('T' not in x[4] for x in d['orfs']))
            with self.db.transaction() as c:
                c.execute("UPDATE users SET status='blocked' WHERE user_id=?",(self.one['user_id'],))
                old=c.execute("SELECT COUNT(*) FROM sequence_analyses WHERE user_id=?",(self.one['user_id'],)).fetchone()[0]
            self.assertFalse(u._safe_save_analysis(dict(d,name="Unauthorized")))
            with self.db.transaction() as c:self.assertEqual(c.execute("SELECT COUNT(*) FROM sequence_analyses WHERE user_id=?",(self.one['user_id'],)).fetchone()[0],old)
            self.assertTrue(error.called)

    def test_safe_csv_and_rna_report_units(self):
        from utils.exporter import export_analysis_txt,export_analysis_csv,export_alignment_csv
        import csv
        d={"title":"=2+2","seq_type":"RNA","length":9,"gc_content":44.44,"at_content":55.56,"raw_sequence":"AUGGCCUAA","transcribed_rna":"AUGGCCUAA","protein_seq":"MA"}
        orfs=[dict(frame="+1",start=1,end=9,length=9,sequence="AUGGCCUAA")]
        export_analysis_txt(self.path/"rna.txt",d,orfs);export_analysis_csv(self.path/"rna.csv",d,orfs)
        report=(self.path/"rna.txt").read_text();self.assertIn("Length: 9 nt",report);self.assertIn("AUGGCCUAA",report);self.assertIn("1-based",report)
        with (self.path/"rna.csv").open() as f:rows=list(csv.reader(f))
        self.assertIn(["Title","'=2+2"],rows);self.assertIn(["Length unit","nt"],rows)
        payload=ad.AdminDashboard._matching_export_payload(self.result);payload["seq1_name"]="@formula"
        export_alignment_csv(self.path/"align.csv",payload)
        with (self.path/"align.csv").open() as f:self.assertIn(["seq1_name","'@formula"],list(csv.reader(f)))

    def test_login_form_state_and_sign_in_callback(self):
        class LoginHarness(Widget,lw.LoginWindow):
            def __init__(self,db):
                Widget.__init__(self);self.db=db;self.auth=AuthManager(db);self.selected_role="user"
                self.show_login_pass=False;self.show_reg_pass=False;self.signed_in=[]
                self.on_login_success=self.signed_in.append
                self.build_shell();self.build_login_ui()
        with self.patches(),patch.object(ad.messagebox,"showerror") as errors:
            l=LoginHarness(self.db)
            l.login_user_entry.insert(0,"first");l.login_pass_entry.insert(0,"qa-user-password")
            state=l.capture_view_state()
            l.restore_view_state(state)
            self.assertEqual(l.capture_view_state(),state)
            find(l.card,"Sign in").invoke()
            self.assertEqual(l.signed_in[0]["username"],"first")
            l.toggle_role();l.login_user_entry.insert(0,"admin");l.login_pass_entry.insert(0,"qa-admin-password")
            find(l.card,"Sign in").invoke()
            self.assertEqual(l.signed_in[-1]["role"],"admin")
            l.toggle_role();l.build_signup_ui();l.reg_name.insert(0,"Sample draft")
            s=l.capture_view_state();l.restore_view_state(s);self.assertEqual(l.capture_view_state(),s)
            self.assertFalse(errors.called)

    def test_actual_glow_and_contrast(self):
        def luminance(h):
            rgb=[int(h[i:i+2],16)/255 for i in (1,3,5)]
            return sum(w*(v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4) for w,v in zip((.2126,.7152,.0722),rgb))
        for mode in ("Light","Dark"):
            theme._mode=mode;theme.refresh()
            for i in range(4):
                face,ink=ad.glass_palette(i)
                self.assertGreater((max(luminance(face),luminance(ink))+.05)/(min(luminance(face),luminance(ink))+.05),4.5)
                geometry=ad.GlowMetric._rim_geometry(180,104,1,ad.BG_MAIN,face)
                data=ad.GlowMetric._render_rim(geometry,(5,4),1)[len(geometry[-1]):]
                for x,y in ((0,0),(179,0),(0,103),(179,103)):
                    pos=(y*180+x)*3;self.assertEqual(data[pos:pos+3],bytes.fromhex(ad.BG_MAIN[1:]))
    def test_login_colors(self):
        for mode in ("Light","Dark"):
            theme._mode=mode
            for method in (lw.LoginWindow.make_primary_button,lw.LoginWindow.make_secondary_button):
                with patch.object(lw.ctk,"CTkButton") as factory:
                    method(None,None,"Sign in",lambda:None)
                    kw=factory.call_args.kwargs
                    if mode=="Dark":
                        self.assertNotEqual(kw["fg_color"],"#ffffff");self.assertNotEqual(kw["hover_color"],"#ffffff")
    def test_double_buffer_keeps_previous_until_ready(self):
        events=[]
        class Host(Widget):
            def lower(self,old):events.append("lower")
            def lift(self):events.append("lift")
        class Old(Widget):
            def destroy(self):events.append("old-destroy");super().destroy()
        old=Old();root=Widget()
        root._host=old;root._build_frame=lambda *args:SimpleNamespace(restore_view_state=lambda state:events.append(("restore",state)))
        with patch.object(main.ctk,"CTkFrame",Host):
            main.BioSeqApp._present(root,self.admin,state="draft")
        self.assertEqual(events,["lower",("restore","draft"),"lift","old-destroy"])
        old2=root._host;root._build_frame=lambda *args:(_ for _ in ()).throw(ValueError("synthetic failure"))
        with patch.object(main.ctk,"CTkFrame",Host),self.assertRaises(ValueError):
            main.BioSeqApp._present(root,self.admin)
        self.assertTrue(old2.alive)

    def test_dashboard_page_staging_preserves_old_content(self):
        events=[]
        class Stage(Widget):
            def lower(self,old):events.append("lower")
            def lift(self):events.append("lift")
        class Old(Widget):
            def destroy(self):events.append("old-destroy");super().destroy()
        root=Widget();root.content=Old(root);Widget(root.content)
        @ad.staged_page
        def render(self):
            events.append("render")
            Widget(self.content)
        with patch.object(ad.ctk,"CTkFrame",Stage):render(root)
        self.assertEqual(events,["lower","render","lift","old-destroy"])
        previous=root.content
        @ad.staged_page
        def failing(self):raise ValueError("test failed render")
        with patch.object(ad.ctk,"CTkFrame",Stage),self.assertRaises(ValueError):failing(root)
        self.assertIs(root.content,previous)
        self.assertTrue(previous.alive)


if __name__=="__main__":unittest.main()
