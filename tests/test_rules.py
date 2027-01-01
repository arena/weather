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
        r=dict(facts_fetched="x",verdict="adjusted",captions={"2027-01-02":"Sunny start\nRose: caution by 11am (wind)"},changes=[],concerns=[],proposals=[]); r.update(k); return J.check_review(r,self.F,self.C)
    def ch(self,**k): c=dict(place="rose",day="2027-01-02",hours=[9],to="yellow",kind="judgment",why="Resort reports a wind hold",evidence=["RESORT-NOTE"]); c.update(k); return [c]
    def test_ok(self): self.assertEqual(self.errs(verdict="ok"),[]); self.assertEqual(self.errs(changes=self.ch()),[])
    def test_refuses(self):
        for c in(self.ch(evidence=["MADE-UP"]),self.ch(evidence=[]),self.ch(hours=[3]),self.ch(place="reno"),self.ch(hours=[10]),self.ch(hours=[11],to="green"),self.ch(hours=[11],to="green",kind="data_error"),self.ch(to="green"),self.ch(why="")): self.assertTrue(self.errs(changes=c),c)
        self.assertTrue(self.errs(facts_fetched="old")); self.assertTrue(self.errs(captions={"2027-01-02":"Rose: caution by 11am (wind to 777 mph)"})); self.assertTrue(self.errs(verdict="problem")); self.assertTrue(self.errs(verdict="ok",changes=self.ch()))
    def test_captions(self):
        d="2027-01-02"
        for c in(None,{},"text",{d:"Short"},{d:"Rose: caution by 11am ("+"x"*300+")"},{d:"Rose: caution by 11am (wind)","2027-01-03":"Rose: caution by 11am (wind)"}): self.assertTrue(self.errs(captions=c),c)
    def test_praise_must_be_earned(self):
        c={"2027-01-02":"Sunny break\nRose: bluebird day"}; self.assertTrue(self.errs(captions=c)); good=dict(places=dict(rose=dict(days=[dict(date="2027-01-02",hours=[dict(hour=h,color="green") for h in(9,10)])])))
        self.assertEqual(J.check_review(dict(facts_fetched="x",verdict="ok",captions=c,changes=[],concerns=[],proposals=[]),self.F,good),[])
    def test_caption_style(self):
        day=dict(reno=["green","yellow"],rose=["red"]*3,donner=["red"]*3,sf=["green"]*3); err=lambda s:J.caption_errors(s,day)
        for s in("Severe storm\nReno: good until 5pm, then caution (rain, snow)\nRose and Donner: bad all day (snow, wind)\nSF: good all day (sunny)","Reno: good until 5pm\nRose: bad all day\nDonner: bad all day (chains required)\nSF: good"): self.assertEqual(err(s),[],s)
        tail="\nRose and Donner: bad all day (snow)\nSF: good all day (sunny)"; self.assertEqual(err("Reno: good early (dry)"+tail),[])
        for s in("Heavy snow buries Rose and Donner. SF is fine.","Reno: good all day (dry)"+tail,"Reno: bad early (ice)"+tail,"Reno: wet with snow"+tail,"Reno: good early\nRose and Donner: bad all day (snow)","Reno: good early\nRose and Donner: caution (snow)\nSF: good all day","Reno: good early\nReno: caution later"+tail,"Reno: good early - dry"+tail,"Reno: good early (dry+calm)"+tail,"Reno: good early (R2 chains)"+tail,"Reno: ok later (wet)"+tail,"Two\nheadlines\nReno: good early"+tail,"Reno: good early ("+"x"*90+")"+tail): self.assertTrue(err(s),s)
    def test_caption_follows_the_review(self):
        c={"2027-01-02":"Rose: caution early (wind hold), then bad"}; x=dict(changes=self.ch(),captions=c); self.assertEqual(self.errs(**x),[]); g={"2027-01-02":"Rose: good early (sunny), then bad"}; self.assertEqual(self.errs(captions=g),[]); self.assertTrue(self.errs(changes=self.ch(),captions=g))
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
    def test_chance_of_snow_in_the_cold(self): self.color("yellow",temp=26,precip=41,weather="chance of snow"); self.color("yellow",temp=32,precip=30,weather="chance of snow"); self.color("green",temp=32,precip=29,weather="chance of snow"); self.color("green",temp=33,precip=41,weather="chance of snow"); self.color("red",temp=32,precip=50,weather="snow likely")
    def test_freezing_rain(self): self.color("red",temp=34,precip=60,weather="freezing rain likely")
    def test_wind(self): self.color("green",wind=29); self.color("yellow",wind=30); self.color("red",wind=40); self.color("green",gust=44); self.color("yellow",gust=45); self.color("red",gust=58)
    def test_missing(self):
        for f in("temp","wind","precip","liquid"): self.color("yellow",**{f:None})
        self.color("yellow",temp=33,wet=None); self.color("green",temp=50,wet=None)
    def test_alerts(self):
        w=lambda n:[dict(name=n,start="2027-01-02T10:00:00-08:00",end="2027-01-02T18:00:00-08:00")]
        self.color("yellow",w("Wind Advisory")); self.color("red",w("Blizzard Warning")); self.color("green",w("Winter Storm Watch")); self.color("green",w("Lake Wind Advisory")); self.color("green",w("Wind Advisory"),time=datetime(2027,1,2,19))
class StormWarning(unittest.TestCase):
    W=[dict(name="Winter Storm Warning",start=None,end=None)]
    def go(self,**k): h=dict(temp=38,wind=5,gust=None,precip=90,liquid=.02,wet=.3,weather="rain; snow",time=T); h.update(k); return J.score_drive(h,self.W,RENO)[0]
    def test_alone_is_yellow(self): self.assertEqual(self.go(),"yellow"); self.assertEqual(self.go(precip=0,liquid=0.,wet=0.,weather=""),"yellow")
    def test_red_with_likely_snow_or_ice(self): self.assertEqual(self.go(temp=32),"red"); self.assertEqual(self.go(temp=30,precip=0,liquid=0.,weather=""),"red")
class DriveSF(unittest.TestCase):
    def color(self,want,alerts=(),**k):
        h=dict(temp=55,wind=5,gust=None,precip=0,liquid=0.0,wet=None,weather="",time=T); h.update(k); r=J.score_drive(h,list(alerts),SF); self.assertEqual(r[0],want,(k,r)); self.assertTrue(want=="green" or r[2])
    def test_no_ice_rule(self): self.color("green",temp=30,wet=2.0); self.color("green",temp=None); self.color("green",temp=33,wet=None)
    def test_same_as_reno_otherwise(self):
        self.color("green",liquid=.03,precip=95,weather="rain"); self.color("yellow",liquid=.05,precip=95,weather="rain"); self.color("green",wind=29,gust=44); self.color("yellow",wind=30); self.color("yellow",gust=45); self.color("red",wind=40); self.color("red",gust=58)
        for k in("limits","heavy_rain_inches_per_hour","hours"): self.assertEqual(SF[k],RENO[k])
        self.assertEqual({**SF["snow"],"cold_chance_percent":30},RENO["snow"])   # The owner asked for this one limit in Reno only.
    def test_missing(self):
        for f in("wind","precip","liquid"): self.color("yellow",**{f:None})
    def test_alerts(self):
        w=lambda n:[dict(name=n,start=None,end=None)]
        self.color("red",w("High Wind Warning")); self.color("yellow",w("Wind Advisory")); self.color("green",w("Coastal Flood Advisory")); self.color("green",w("Flood Watch"))
class DrivePass(unittest.TestCase):
    Q=json.loads((pathlib.Path(J.__file__).parent/"rules.json").read_text())["donner"]; CLEAR={"ROAD-I80-STATUS":"Open","ROAD-I80-EB-CHAINS":"None","ROAD-I80-WB-CHAINS":"None"}
    def h(self,**k): return {**dict(temp=45,wind=5,gust=None,precip=0,liquid=0.0,wet12=0.0,wet24=0.0,weather="",clouds=0,time=T),**k}
    def color(self,want,alerts=(),**k): r=J.score_pass(self.h(**k),list(alerts),self.Q); self.assertEqual(r[0],want,(k,r)); self.assertTrue(want=="green" or r[2])
    def test_dry_is_green(self): self.color("green"); self.color("green",clouds=100); self.color("green",temp=10); self.color("green",precip=14); self.color("yellow",precip=15,weather="slight chance of rain"); self.color("yellow",liquid=.002)
    def test_rain(self): self.color("yellow",temp=45,precip=95,liquid=.05,wet12=.4,weather="rain"); self.color("yellow",precip=95,liquid=.14,weather="rain"); self.color("red",precip=95,liquid=.15,weather="rain")
    def test_only_flurries_are_yellow(self):
        self.color("yellow",temp=25,precip=49,liquid=.009,weather="chance of snow"); self.color("red",temp=25,precip=49,liquid=.01,weather="chance of snow"); self.color("red",temp=25,precip=50,liquid=.001,weather="snow likely"); self.color("red",temp=34,precip=60,liquid=.02,weather="rain; snow"); self.color("yellow",temp=35,precip=60,liquid=.02,weather="rain; snow"); self.color("red",temp=36,precip=60,liquid=.1,weather="snow")
        self.color("red",temp=30,precip=60,liquid=.02,weather="")
    def test_ice(self):
        self.color("red",temp=32,wet12=.05,wet24=.05); self.color("yellow",temp=33,wet12=.05,wet24=.05); self.color("yellow",temp=32,wet12=.04,wet24=.04)
        self.color("yellow",temp=36,wet24=1.); self.color("green",temp=37,wet24=1.); self.color("yellow",temp=60,wet12=.01,wet24=.01)
        self.color("red",temp=35,precip=20,weather="chance of freezing rain"); self.color("yellow",temp=30,weather="patchy freezing fog"); self.color("yellow",temp=20,weather="areas of blowing snow")
    def test_wind(self):
        self.color("green",wind=29,gust=44); self.color("yellow",wind=30); self.color("yellow",gust=45); self.color("red",wind=40); self.color("red",gust=58); w=dict(precip=80,liquid=.03,weather="rain")
        self.color("yellow",wind=29,gust=44,**w); self.color("red",wind=30,**w); self.color("red",gust=45,**w)
    def test_missing(self):
        for f in("temp","wind","precip","liquid"): self.color("yellow",**{f:None})
        self.color("yellow",temp=30,wet12=None,wet24=None); self.color("yellow",temp=30,wet24=None); self.assertEqual(J.score_pass(None,[],self.Q)[0],"yellow")
    def test_alerts(self):
        w=lambda n:[dict(name=n,start=None,end=None)]
        for n in("Winter Weather Advisory","Winter Storm Warning","Blizzard Warning","High Wind Warning"): self.color("red",w(n))
        self.color("yellow",w("Winter Storm Watch")); self.color("green",w("Avalanche Watch"))
    def test_chain_report(self):
        c=lambda **k:J.chain_level({**self.CLEAR,**{"ROAD-I80-"+a.replace("_","-"):b for a,b in k.items()}})[0]
        self.assertEqual(c(),"green"); self.assertEqual(J.chain_level({})[0],"yellow"); self.assertEqual(c(EB_CHAINS="Unknown"),"yellow"); self.assertEqual(c(STATUS="Closed eastbound"),"red"); self.assertEqual(c(EB_CHAINS="Open: No chain controls"),"green"); self.assertEqual(c(EB_CHAINS="Open"),"yellow"); self.assertEqual(c(EB_CHAINS="Held: no chain controls when released"),"red")
        for v in("R1: Truckee to Alta","R2","Held: Traffic held","Closed"): self.assertEqual(c(WB_CHAINS=v),"red")
    def at(self,hr,roads=None,bad=None,place="SUMMIT"):
        from datetime import timedelta
        t0=datetime(2027,1,2,7); mk=lambda p:{t0+timedelta(hours=i):self.h(time=t0+timedelta(hours=i),**(dict(precip=90,liquid=.05,temp=30,weather="snow") if p==place and i==bad else {})) for i in range(24)}
        return J.pass_hour(t0+timedelta(hours=hr),{p:mk(p) for p in self.Q["points"]},[],roads or self.CLEAR,t0,self.Q)
    def test_looks_ahead_and_at_both_places(self):
        self.assertEqual(self.at(3)[0],"green"); self.assertEqual([self.at(i,bad=8)[0] for i in(5,6,7,8,9)],["green","red","red","red","green"])
        k,w=self.at(8,bad=8,place="BLUE"); self.assertEqual(k,"red"); self.assertIn("Blue Canyon",w[0]); self.assertEqual(self.at(23)[0],"yellow")
    def test_chain_report_lasts(self): r={**self.CLEAR,"ROAD-I80-EB-CHAINS":"R1"}; self.assertEqual([self.at(i,r)[0] for i in(0,5,6,17,18)],["red","red","yellow","yellow","green"])
class Glance(unittest.TestCase):
    ALL=json.loads((pathlib.Path(J.__file__).parent/"rules.json").read_text())
    P=dict(days=[dict(date="2027-01-02",hours=[dict(hour=h,color="green",why=[]) for h in(9,10)])])
    def test_blank_where_it_does_not_matter(self):
        g=J.glance(self.P,"2027-01-02",lambda d,h:h["color"]); self.assertEqual(len(g),24); self.assertEqual([i for i,x in enumerate(g) if x],[9,10]); self.assertEqual(J.glance(self.P,"2027-01-03",None),[None]*24)
    def test_uses_the_reviewed_color(self): self.assertEqual([x[0] for x in J.glance(self.P,"2027-01-02",lambda d,h:"red" if h["hour"]==9 else h["color"]) if x],["red","green"])
    def test_night(self): self.assertEqual([h for h in range(24) if not J.night(h)],list(range(8,20)))
    def test_hours_covered(self):
        for k in("reno","donner","sf"): self.assertEqual(self.ALL[k]["color_hours"],[0,24])
        self.assertNotIn("color_hours",self.ALL["rose"])
    def test_section_keeps_its_hours(self): self.assertEqual([h["hour"] for h in J.shown(dict(hours=[dict(hour=i) for i in range(24)]),self.ALL["reno"])],list(range(6,22)))
class Week(unittest.TestCase):
    def go(self,**hours):
        P=dict(days=[dict(date=d.replace("_","-")[1:],hours=[dict(hour=h,color=c) for h,c in x.items()]) for d,x in hours.items()]); return {(d,n):x for d,n,_,_,x in J.week(P,"2027-01-02",lambda d,h:h["color"])}
    def test_worst_hour_wins(self):
        w=self.go(d2027_01_02={**{h:"green" for h in range(24)},11:"red",19:"yellow"}); self.assertEqual([w["2027-01-02",n][0] for n in("Night","AM","PM")],["green","red","yellow"]); self.assertEqual([h["hour"] for _,h in w["2027-01-02","AM"][1]],[11])
    def test_night_starts_the_evening_before(self):
        w=self.go(d2027_01_02={19:"yellow",20:"red"},d2027_01_03={7:"green",8:"yellow"}); self.assertEqual(w["2027-01-02","PM"][0],"yellow"); self.assertEqual(w["2027-01-03","Night"][0],"red"); self.assertEqual(w["2027-01-03","AM"][0],"yellow")
    def test_blank_where_nothing_was_colored(self): w=self.go(d2027_01_02={h:"green" for h in range(9,16)}); self.assertEqual(len(w),21); self.assertIsNone(w["2027-01-02","Night"]); self.assertIsNone(w["2027-01-08","PM"])
class Later(unittest.TestCase):
    Q=json.loads((pathlib.Path(J.__file__).parent/"rules.json").read_text())
    def slots(self,s): return [None if c=="." else ({"g":"green","y":"yellow","r":"red"}[c],dict(hour=i)) for i,c in enumerate(s)]
    def test_block_takes_its_worst_hour(self):
        b=J.blocks(self.slots("r"*9+"y"+"g"*14)); self.assertEqual([(a,z,x[0]) for a,z,x in b],[(0,4,"red"),(4,10,"red"),(10,16,"green"),(16,22,"green"),(22,24,"green")]); self.assertEqual([h["hour"] for h in b[1][2][1]],[4,5,6,7,8])
    def test_blank_hours_stay_blank(self):
        b=J.blocks(self.slots("."*9+"y"+"g"*6+"."*8)); self.assertEqual([(a,z,x[0]) for a,z,x in b if x],[(9,10,"yellow"),(10,16,"green")]); self.assertEqual(sum(z-a for a,z,_ in b),24)
    def test_days_shown(self):
        mk=lambda *n:dict(places=dict(reno=dict(days=[dict(date=f"2027-01-0{i+1}",hours=[0]*k) for i,k in enumerate(n)]))); self.assertEqual(J.days_shown(mk(2,24,22,7)),["2027-01-01","2027-01-02","2027-01-03"])
    def al(self,*a): return J.day_alerts([dict(place=p,name=n,start=s,end=e) for p,n,s,e in a],self.Q,["2027-01-01","2027-01-02","2027-01-03"])
    def test_alerts_by_day(self):
        z="-08:00"; g=self.al(("SUMMIT","Blizzard Warning","2027-01-01T04:00:00"+z,"2027-01-02T04:00:00"+z),("BLUE","Blizzard Warning","2027-01-01T06:00:00"+z,"2027-01-02T04:00:00"+z),("LODGE","Blizzard Warning","2027-01-01T10:00:00"+z,"2027-01-02T04:00:00"+z),("DONNER","Flood Watch",None,None))
        self.assertEqual(g["2027-01-01"],[("warning","Mt. Rose","Blizzard Warning","from 10 am"),("warning","Donner","Blizzard Warning","from 4 am")]); self.assertEqual(g["2027-01-02"],[("warning","Mt. Rose and Donner","Blizzard Warning","until 4 am")]); self.assertEqual(g["2027-01-03"],[])
    def test_shore_alerts_share_one_entry(self):
        g=self.al(("SF","High Surf Warning",None,"2027-01-02T10:00:00-08:00"),("SF","Coastal Flood Watch",None,"2027-01-01T10:00:00-08:00"),("SF","High Wind Warning",None,"2027-01-01T10:00:00-08:00")); self.assertEqual([x[0] for x in g["2027-01-01"]],["warning","shore"])
    def test_alert_with_no_times(self): g=J.day_alerts(J.bounded([dict(place="LODGE",name="Avalanche Watch",start=None,end=None)],datetime.fromisoformat("2027-01-01T07:30:00-08:00")),self.Q,["2027-01-01","2027-01-02","2027-01-03"]); self.assertEqual([len(g[d]) for d in sorted(g)],[1,1,0]); self.assertEqual(g["2027-01-01"][0][1:3],("Mt. Rose","Avalanche Watch"))
    def test_advisory_gives_way_only_where_a_warning_covers_it(self):
        g=self.al(("SUMMIT","Winter Weather Advisory",None,"2027-01-01T04:00:00-08:00"),("RENO","Winter Weather Advisory",None,"2027-01-01T04:00:00-08:00"),("SUMMIT","Blizzard Warning","2027-01-01T04:00:00-08:00","2027-01-02T04:00:00-08:00"))["2027-01-01"]
        self.assertEqual(g,[("advisory","Reno","Winter Weather Advisory","until 4 am"),("warning","Donner","Blizzard Warning","from 4 am")])
class Frozen(unittest.TestCase):
    def go(self,temps,wet=(0,),**k):
        from datetime import timedelta
        n=lambda i:(datetime(2027,1,1)+timedelta(hours=i)).strftime("%Y-%m-%d %H:%M"); L={n(i):(.1 if i in wet else 0.) for i in range(-12,len(temps))}; r=J.frozen(L,{n(i):t for i,t in enumerate(temps) if t is not None},.05,12,32,**k); return [n(i) in r for i in range(len(temps))]
    def test_holds_until_it_thaws(self): self.assertEqual(self.go([28]*30+[33]+[28]*3),[True]*30+[False]*4)
    def test_rain_that_freezes_later(self): self.assertEqual(self.go([40]*10+[30]*20),[False]*10+[True]*20)
    def test_road_that_dried_before_the_cold(self): self.assertFalse(any(self.go([40]*13+[20]*20)))
    def test_dry_cold_is_not_ice(self): self.assertFalse(any(self.go([10]*40,wet=())))
    def test_cap(self): self.assertEqual(self.go([20]*40,at_most=24),[True]*25+[False]*15)
    def test_unknown_temperature_does_not_end_it(self): self.assertTrue(all(self.go([28]*15+[None]*3+[28]*5)))
    def test_colors(self):
        h=lambda t,**k:{**dict(temp=t,wind=5,gust=None,precip=0,liquid=0.,wet=0.,wet12=0.,wet24=0.,weather="",time=T,frozen=True),**k}
        self.assertEqual([J.score_drive(h(t),[],RENO)[0] for t in(28,30,31)],["red","red","yellow"]); self.assertEqual(J.score_drive(h(28,wet=None),[],RENO)[0],"red"); self.assertEqual(J.score_drive(h(28,frozen=False),[],RENO)[0],"green")
        self.assertEqual(J.score_pass(h(28),[],DrivePass.Q)[0],"red")
    def test_temperatures_are_remembered(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)/"t.json"; J.remember({"RENO":[{"Hour":"2027-01-01 20:00","Temp °F":"28"}]},("RENO",),p,col="Temp °F"); m=J.remember({"RENO":[{"Hour":"2027-01-02 07:00","Temp °F":""},{"Hour":"2027-01-02 08:00","Temp °F":"31"}]},("RENO",),p,col="Temp °F")["RENO"]
            self.assertEqual(m,{"2027-01-01 20:00":28.,"2027-01-02 08:00":31.})
class AlertEnds(unittest.TestCase):
    PAGE='<ul class="cc-list cc-list--alerts"><li><strong>Blizzard Warning</strong> until Sat 4:00 AM PT &mdash; Sierra (NWS Sacramento)</li><li><strong>Avalanche Warning</strong> until Thu 7:00 AM PT &mdash; Greater Lake Tahoe area (NWS Reno)</li></ul>'
    def end(self,now,place="LODGE",name="Avalanche Warning"): import alert_ends as A; return A.end_for(A.inn_ends(self.PAGE,now),place,name)
    def test_reads_the_end(self):
        w=datetime(2026,12,30,7,40); self.assertEqual(self.end(w),datetime(2026,12,31,7)); self.assertEqual(self.end(w,"SUMMIT","Blizzard Warning"),datetime(2027,1,2,4)); self.assertIsNone(self.end(w,"SUMMIT")); self.assertIsNone(self.end(w,"RENO"))
    def test_one_that_just_ended(self): self.assertEqual(self.end(datetime(2026,12,31,7,40)),datetime(2026,12,31,7))
    def test_no_list(self): import alert_ends as A; self.assertEqual(A.inn_ends("<p>None</p>",T),{})
    def test_no_times_counts_through_tomorrow(self):
        a=J.bounded([dict(name="Avalanche Warning",place="LODGE",start=None,end=None),dict(name="Flood Watch",place="LODGE",start=None,end="2027-01-09T04:00:00-08:00")],datetime.fromisoformat("2027-01-02T07:30:00-08:00"))
        n=["Avalanche Warning"]; self.assertTrue(J.active(a,n,datetime(2027,1,3,23))); self.assertFalse(J.active(a,n,datetime(2027,1,4,0))); self.assertEqual(a[1]["end"],"2027-01-09T04:00:00-08:00")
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
