"""Run: python3 -m unittest -q tests.test_rules   These say what the colors mean. Do not weaken or delete a test."""
import json,unittest,pathlib,copy
from datetime import datetime
import judge as J
from resort_note import mountain_note
RULES=json.loads((pathlib.Path(J.__file__).parent/"rules.json").read_text()); RENO=RULES["reno"]; SF=RULES["sf"]; RULES=RULES["rose"]
T=datetime(2027,1,2,11); CORE=RULES["core_lifts"]
def go(first=True,base=48,lifts=None,new=0,alerts=(),**k):
    h=dict(wind=8,gust=None,clouds=20,precip=0,liquid24=0,time=T); h.update(k)
    return J.score_hour(h,dict(base=base,lifts=lifts or {c:"open" for c in CORE},new_snow=new,alerts=list(alerts),first_day=first),RULES)
class Rules(unittest.TestCase):
    def color(self,want,**k): self.assertEqual(go(**k)[0],want,k)
    def test_good_day(self): self.color("green")
    def test_limits(self):
        for f,l in(("wind",RULES["limits"]["wind"]),("gust",RULES["limits"]["gusts"]),("clouds",RULES["limits"]["clouds"]),("precip",RULES["limits"]["precip"])):
            for v,w in((l["green_max"],"green"),(l["green_max"]+1,"yellow"),(l["red_min"]-1,"yellow"),(l["red_min"],"red")): self.color(w,**{f:v})
    def test_owner_limits(self):
        self.color("red",wind=25); self.color("green",wind=15); self.color("red",clouds=90); self.color("red",precip=80)
    def test_missing_is_never_green(self):
        for f in("wind","clouds","precip"): self.color("yellow",**{f:None})
        self.color("yellow",base=None); self.color("yellow",lifts={c:"unknown" for c in CORE})
    def test_blank_gust_uses_wind(self): self.color("green",gust=None,wind=10); self.color("yellow",gust=None,wind=20)
    def test_cold_does_not_count(self): self.color("green",chill=-20,temp=-5)
    def test_base(self): self.color("green",base=36); self.color("yellow",base=35); self.color("yellow",base=24); self.color("red",base=23)
    def test_lifts(self):
        a,b=CORE; self.color("yellow",lifts={a:"open",b:"closed"}); self.color("red",lifts={a:"closed",b:"closed"}); self.color("green",first=False,lifts={a:"closed",b:"closed"})
        s=J.lifts({"RESORT-LIFTS-SCHEDULED-TO-OPEN-9-00-AM":a+", Magic","RESORT-LIFTS-CLOSED":b,"RESORT-BASE":"48-60 in"},CORE); self.assertEqual(s,{a:"open",b:"closed"})
        self.assertEqual(J.lifts({"RESORT-LIFTS-ON-HOLD":a},CORE)[a],"closed"); self.assertEqual(J.lifts({},CORE)[a],"unknown")
    def test_blowing_snow(self): self.color("red",gust=32,liquid24=.5); self.color("yellow",gust=32); self.color("green",gust=20,liquid24=.5); self.color("red",gust=32,new=6); self.color("yellow",gust=32,new=6,first=False)
    def test_alerts(self):
        w=lambda n,s,e:[dict(name=n,start=s,end=e)]
        self.color("red",alerts=w("Blizzard Warning","2027-01-02T10:00:00-08:00","2027-01-02T18:00:00-08:00"))
        self.color("green",alerts=w("Blizzard Warning","2027-01-02T14:00:00-08:00","2027-01-02T18:00:00-08:00"))
        self.color("green",alerts=w("Blizzard Warning","2027-01-01T10:00:00-08:00","2027-01-02T04:00:00-08:00"))
        self.color("red",alerts=w("Avalanche Warning",None,None)); self.color("green",alerts=w("Avalanche Watch",None,None))
class Review(unittest.TestCase):
    F=dict(fetched="x",ids=["RESORT-NOTE"],resort={}); C=dict(places=dict(rose=dict(days=[dict(date="2027-01-02",hours=[dict(hour=9,color="green"),dict(hour=10,color="red"),dict(hour=11,color="yellow")])])))
    def errs(self,**k):
        r=dict(facts_fetched="x",verdict="adjusted",summary="A calm and sunny morning is likely.",changes=[],concerns=[],proposals=[]); r.update(k); return J.check_review(r,self.F,self.C)
    def ch(self,**k): c=dict(place="rose",day="2027-01-02",hours=[9],to="yellow",kind="judgment",why="Resort reports a wind hold",evidence=["RESORT-NOTE"]); c.update(k); return [c]
    def test_ok(self): self.assertEqual(self.errs(verdict="ok"),[]); self.assertEqual(self.errs(changes=self.ch()),[])
    def test_refuses(self):
        for c in(self.ch(evidence=["MADE-UP"]),self.ch(evidence=[]),self.ch(hours=[3]),self.ch(place="reno"),self.ch(hours=[10]),self.ch(hours=[11],to="green"),self.ch(hours=[11],to="green",kind="data_error"),self.ch(to="green"),self.ch(why="")): self.assertTrue(self.errs(changes=c),c)
        self.assertTrue(self.errs(facts_fetched="old")); self.assertTrue(self.errs(summary="Wind will reach 777 mph at the lodge.")); self.assertTrue(self.errs(verdict="problem")); self.assertTrue(self.errs(verdict="ok",changes=self.ch()))
    def test_data_error_can_raise_red_to_yellow(self): self.assertEqual(self.errs(changes=self.ch(hours=[10],kind="data_error")),[])
class Note(unittest.TestCase):
    P='<div id="mountain-notes" class="report-block mountain-notes"><div class="report-title"><h3>Mountain Notes</h3></div>\n<div class="report-data flexy">\n<div class="flex-cell pad-12">%s</div>\n</div>\n</div><p>Other text</p>'
    def test_heading_is_kept(self):
        self.assertEqual(mountain_note(self.P%"<h4>Example Lift is Closed for the day.</h4>\n<p>Park at the lodge.</p>"),"Example Lift is Closed for the day. Park at the lodge.")
    def test_paragraphs_and_empty(self):
        self.assertEqual(mountain_note(self.P%"<p>One &amp; two.</p><p>Three.</p>"),"One & two. Three.")
        self.assertIsNone(mountain_note(self.P%"")); self.assertIsNone(mountain_note("<p>No box</p>"))
class Drive(unittest.TestCase):
    def color(self,want,alerts=(),**k):
        h=dict(temp=50,wind=5,gust=None,precip=0,liquid=0.0,wet=0.0,weather="",time=T); h.update(k); r=J.score_drive(h,list(alerts),RENO); self.assertEqual(r[0],want,(k,r)); self.assertTrue(want=="green" or r[2])
    def test_dry_is_fine(self): self.color("green"); self.color("green",temp=5); self.color("green",temp=105); self.color("green",clouds=100)
    def test_light_rain_is_fine(self): self.color("green",liquid=.03,wet=.2,precip=90,weather="rain")
    def test_heavy_rain(self): self.color("yellow",liquid=.05,wet=.2,precip=90,weather="rain"); self.color("yellow",liquid=.5,wet=2.,precip=100,weather="rain")
    def test_black_ice_under_clear_sky(self): self.color("red",temp=30,wet=.05); self.color("yellow",temp=31,wet=.05); self.color("yellow",temp=35,wet=.05); self.color("green",temp=36,wet=.05); self.color("green",temp=20,wet=.04)
    def test_snow(self): self.color("red",temp=32,precip=50,weather="snow likely"); self.color("yellow",temp=33,precip=50,weather="rain; snow"); self.color("green",temp=40,precip=49,weather="chance of snow")
    def test_freezing_rain(self): self.color("red",temp=34,precip=60,weather="freezing rain likely")
    def test_wind(self): self.color("green",wind=29); self.color("yellow",wind=30); self.color("red",wind=40); self.color("green",gust=44); self.color("yellow",gust=45); self.color("red",gust=58)
    def test_missing(self):
        for f in("temp","wind","precip","liquid"): self.color("yellow",**{f:None})
        self.color("yellow",temp=33,wet=None); self.color("green",temp=50,wet=None)
    def test_alerts(self):
        w=lambda n:[dict(name=n,start="2027-01-02T10:00:00-08:00",end="2027-01-02T18:00:00-08:00")]
        self.color("yellow",w("Wind Advisory")); self.color("red",w("Winter Storm Warning")); self.color("green",w("Winter Storm Watch")); self.color("green",w("Lake Wind Advisory")); self.color("green",w("Wind Advisory"),time=datetime(2027,1,2,19))
class DriveSF(unittest.TestCase):
    def color(self,want,alerts=(),**k):
        h=dict(temp=55,wind=5,gust=None,precip=0,liquid=0.0,wet=None,weather="",time=T); h.update(k); r=J.score_drive(h,list(alerts),SF); self.assertEqual(r[0],want,(k,r)); self.assertTrue(want=="green" or r[2])
    def test_no_ice_rule(self): self.color("green",temp=30,wet=2.0); self.color("green",temp=None); self.color("green",temp=33,wet=None)
    def test_same_as_reno_otherwise(self):
        self.color("green",liquid=.03,precip=95,weather="rain"); self.color("yellow",liquid=.05,precip=95,weather="rain"); self.color("green",wind=29,gust=44); self.color("yellow",wind=30); self.color("yellow",gust=45); self.color("red",wind=40); self.color("red",gust=58)
        for k in("limits","heavy_rain_inches_per_hour","hours","snow"): self.assertEqual(SF[k],RENO[k])
    def test_missing(self):
        for f in("wind","precip","liquid"): self.color("yellow",**{f:None})
    def test_alerts(self):
        w=lambda n:[dict(name=n,start=None,end=None)]
        self.color("red",w("High Wind Warning")); self.color("yellow",w("Wind Advisory")); self.color("green",w("Coastal Flood Advisory")); self.color("green",w("Flood Watch"))
class Rain(unittest.TestCase):
    def rows(self,h0,v): 
        from datetime import timedelta
        return {"RENO":[{"Hour":(h0+timedelta(hours=i)).strftime("%Y-%m-%d %H:%M"),"Liquid in":str(x)} for i,x in enumerate(v)]}
    def test_overnight_rain_is_remembered(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)/"l.json"; J.remember(self.rows(datetime(2027,1,1,20),[.1]*4+[0]*8),("RENO",),p)
            m=J.remember(self.rows(datetime(2027,1,2,7),[0]*24),("RENO",),p)["RENO"]
            self.assertAlmostEqual(J.past(m,datetime(2027,1,2,7),12),.4); self.assertEqual(J.past(m,datetime(2027,1,2,12),12),0)
    def test_unknown_past(self): self.assertIsNone(J.past({"2027-01-02 07:00":0.0},datetime(2027,1,2,7),12))
if __name__=="__main__": unittest.main()
