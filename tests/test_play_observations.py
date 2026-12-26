import unittest
from coapi.framework.play_observations import compare, outcome, summarize_samples


class Observations(unittest.TestCase):
    def test_distinct_outcomes(self):
        r=dict(authority="server",careerEligible=True,killerType="PLAYER",victimType="PLAYER",enemyKill=True,
               teamkill=False,killerFaction="US",victimFaction="USSR")
        for extra,label in [({},"pvpKill"),(dict(suicide=True),"suicide"),(dict(environmental=True),"environment"),
                            (dict(victimType="AI"),"pveKill"),(dict(killerType="AI"),"pveDeath"),
                            (dict(teamkill=True),"unknown"),(dict(enemyKill=False,teamkill=True),"friendly"),
                            (dict(authority="client"),"excluded"),(dict(gmAssisted=True),"excluded")]:
            self.assertEqual(outcome(dict(r,**extra)),label)

    def test_weak_exposure(self):
        a=dict(seconds=3600,pvpKill=27,unknown=1)
        b=dict(a,pvpKill=13)
        s=[dict(session=i+1,complete=True,US=a,USSR=b) for i in range(3)]
        self.assertEqual(compare([s[0]]*4)["matched"],1)
        self.assertEqual(compare(s)["action"],"review")
        self.assertFalse(compare(s)["automatic"])
        b["seconds"]=7100
        self.assertEqual(compare(s)["action"],"insufficient")

    def test_boundary_and_replay(self):
        r=dict(generation="a",at=10,fps=0,sequence=1)
        data=[r,r,dict(r,generation="b",fps=60),dict(r,at=20,sequence=2)]
        self.assertEqual(summarize_samples(data,"a",10,20)["below60"],1)
        data.append(dict(r,fps=99))
        self.assertIsNone(summarize_samples(data,"a",10,20)["median"])
