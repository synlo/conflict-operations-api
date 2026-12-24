import sqlite3
import unittest
from hashlib import sha256

from coapi.framework import assurance as qa
from coapi.framework.incident_windows import captures, compare, profile
from coapi.framework.provider_trials import check_packages, check_roster


class DiagnosticEvents(unittest.TestCase):
    def test_rolling_capture_is_bounded_and_strips_text(self):
        samples = (dict(session="opaque", second=i, fps=70, player="nobody",
                        frameMaxMs=270 if i in (100,101) else 20) for i in range(180))
        trace, = captures(samples)
        events = trace["traceEvents"]
        self.assertEqual((events[0]["ts"],events[-1]["ts"]),(0,90000000))
        self.assertNotIn("nobody",str(trace))
        self.assertNotIn("opaque",str(trace))
        self.assertEqual(trace["metadata"]["triggerReasons"],["frame-stall"])
        self.assertFalse(trace["metadata"]["incompleteRecovery"])
        self.assertFalse(trace["metadata"]["sampleLimitReached"])

    def test_stream_limits_and_pressure(self):
        def frames(n):
            return [dict(session="one",second=i,fps=29) for i in range(n)]
        self.assertEqual(list(captures(frames(10))),[])
        trace, = captures(frames(12),limit=4)
        self.assertTrue(trace["metadata"]["sampleLimitReached"])
        self.assertTrue(trace["metadata"]["incompleteRecovery"])
        self.assertIn("below-30",trace["metadata"]["triggerReasons"])
        with self.assertRaises(ValueError):
            list(captures(frames(1)+[dict(session="two",second=6)]))
        with self.assertRaises(ValueError):
            list(captures(frames(1),limit=20000))

    def test_recorder_faults_start_critical_windows(self):
        for code in ("script-compile", "unknown-class", "replication-layout"):
            trace = profile([dict(session="one", second=100, event=code)])
            self.assertTrue(trace["metadata"]["windows"][0]["critical"])
            self.assertEqual(trace["traceEvents"][0]["name"], code)


class Packages(unittest.TestCase):
    def setUp(self):
        self.a, self.core = "A"*16, "B"*16
        self.raw = ('GameProject {\n GUID "'+self.core+'"\n Dependencies {\n "'+self.a+'"\n }\n}').encode()
        self.old = {self.a:("1.0.0","0"*64,"1"*64), self.core:("1.0.0","2"*64,"3"*64)}
        self.new = {**self.old,self.core:("1.0.1","4"*64,sha256(self.raw).hexdigest())}
        self.row = ["1.0.1","4"*64,self.raw,[self.a]]

    def check(self, record):
        pins = lambda items:[(k,v[0]) for k,v in items.items()]
        return check_packages(pins(self.old),pins(self.new),self.old,self.new,record)

    def test_valid_project_and_false_root(self):
        self.assertEqual(self.check({self.core:self.row}), [self.core])
        for idx, value in enumerate(["1.0.0","2"*64,b"stale",[]]):
            mutated = self.row[:]
            mutated[idx]=value
            with self.assertRaises(ValueError):
                self.check({self.core:mutated})

    def test_same_version_change(self):
        self.new[self.core] = ("1.0.0",*self.new[self.core][1:])
        with self.assertRaises(ValueError):
            self.check({})

    def test_missing_revised_record(self):
        old = [(self.a,"1.0.0"),(self.core,"1.0.0")]
        new = [(self.a,"1.0.1"),old[1]]
        with self.assertRaises(ValueError):
            check_roster(old,new,[],dict(new),{})
        check_roster(old,new,[],dict(new),{self.a:[]})

    def test_disabled_override_does_not_mask_base(self):
        ref = "{"+self.a+"}vehicle.et"
        result = qa.inspect_catalogs([("base",'m_sEntityPrefab "'+ref+'"'),
                                      ("overlay",'m_sEntityPrefab ""\nm_bEnabled 0')],{})
        self.assertEqual(result,[dict(layer="base",ref=ref,status="missing")])
        self.assertEqual(qa.inspect_catalogs([("base",'m_sEntityPrefab "'+ref+'"')],
                         {self.a:{"wrong.et"}})[0]["status"],"mismatch")


class Evidence(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript(qa.SCHEMA)
        self.graph = qa.install_graph(self.db,[("provider","catalog"),("catalog","spawn"),("hud","draw")])
        self.inputs = {k:k+"1" for k in qa.DIMENSIONS}
        self.cases = {k:dict(seconds=10,inputs=self.inputs) for k in ("spawn","draw")}
        self.artifacts = {"a"*64:"a"*64}
        for key in self.cases:
            qa.record(self.db,key,self.inputs,"pass","a"*64)

    def plan(self,changes=()):
        return qa.plan(self.db,self.graph,changes,self.cases,self.artifacts)

    def test_reuse_and_indirect_changes(self):
        self.assertEqual(self.plan(), self.plan())
        self.assertIsNone(self.plan()["next"])
        self.assertEqual(self.plan(["provider"])["seconds"],10)
        self.assertEqual(self.plan(["unknown"])["seconds"],20)
        self.cases["spawn"]["inputs"] = dict(self.inputs,engine="next")
        self.assertEqual(self.plan()["next"],"spawn")
        self.artifacts["a"*64]="b"*64
        self.assertEqual(self.plan()["seconds"],20)
        self.assertFalse(self.plan()["authorizesRelease"])

    def test_prior_failure_preserved(self):
        failed = qa.record(self.db,"draw",self.inputs,"fail","b"*64)
        with self.assertRaises(ValueError):
            qa.record(self.db,"draw",self.inputs,"pass","c"*64)
        qa.record(self.db,"draw",self.inputs,"pass","c"*64,failed)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM qa_observation").fetchone()[0],4)
        self.assertEqual(self.plan()["next"],"draw")
        self.artifacts["c"*64]="c"*64
        self.assertIsNone(self.plan()["next"])

    def test_governor(self):
        self.assertEqual(qa.admit(5400,24,True,False),"ready")
        self.assertEqual(qa.admit(5399,24,True,False),"disk")
        self.assertEqual(qa.admit(5400,24,False,False),"memory")
        self.assertEqual(qa.admit(5400,24,True,True),"busy")

    def test_changed_edges(self):
        self.db.execute("DELETE FROM qa_link WHERE consumer='draw'")
        with self.assertRaises(ValueError):
            self.plan()


class Timeline(unittest.TestCase):
    def test_windows(self):
        rows = [dict(session="internal",second=t,fps=20 if 130<=t<=150 else 80,
                     frameMs={130:251,141:467}.get(t,12),name="sensitive") for t in range(200)]
        data=profile(rows,cadence=1)
        window,=data["metadata"]["windows"]
        self.assertEqual(window["worstMs"],467)
        self.assertFalse(window["truncated"])
        self.assertTrue(window["critical"])
        self.assertNotIn("sensitive",str(data))
        self.assertNotIn("gpuMs",str(data))
        with self.assertRaises(ValueError):
            profile(rows+[dict(session="other",second=300)])

    def test_gaps_do_not_invent_pressure(self):
        self.assertFalse(profile([dict(session=1,second=t,fps=25) for t in (0,25,50)])["metadata"]["windows"])
        with self.assertRaises(ValueError):
            profile([dict(session=1,second=0,fps=float("nan"))])

    def test_workload_and_overhead(self):
        row=dict(engine="A", order="123",hardware="h",settings="s",scenario="control",cache="warm",
                 windows=[1,5,10],players=3,activeAI=100,movingVehicles=5,shots=100,framesMs=[20,21,100])
        self.assertTrue(compare(row,row)["withinBudget"])
        self.assertFalse(compare(row,dict(row,framesMs=[21,22,100]))["withinBudget"])
        self.assertEqual(compare(row,dict(row,shots=89))["status"],"unmatched")
        self.assertEqual(compare(row,dict(row,order="213"))["status"],"unmatched")
