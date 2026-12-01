"""AXLE CHRONOS R7 clock sidecar. Calendar phase is not a physical time standard."""
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
import calendar, hashlib, json, math, time
UTC=timezone.utc
KYIV=ZoneInfo("Europe/Kyiv")
PARENT="932ba0ce0164c4826ea644ab19e7e0e8919a1a41"
def phase(t,continuous=False):
    d=(t.hour*3600+t.minute*60+t.second+t.microsecond/1e6)/86400 if continuous else 0.
    return ((t.timetuple().tm_yday-1+d)/(365+calendar.isleap(t.year)),
            (t.day-1+d)/calendar.monthrange(t.year,t.month)[1],(t.weekday()+d)/7)
def vector(ph):
    return [v for p in ph for v in (math.cos(math.tau*p),math.sin(math.tau*p))]
def civil(t):
    if t.tzinfo is None or t.utcoffset() is None:raise ValueError("NAIVE_TIME")
    u=t.astimezone(UTC);k=u.astimezone(KYIV)
    daily=(k.hour*3600+k.minute*60+k.second+k.microsecond/1e6)/86400
    return dict(utc=u.isoformat(),kyiv=k.isoformat(),timezone="Europe/Kyiv",
       offset_seconds=int(k.utcoffset().total_seconds()),fold=k.fold,weekday=k.isoweekday(),
       utc_original_phase=phase(u),kyiv_continuous_phase=phase(k,True),kyiv_day_phase=daily,
       axle_utc_e7=vector(phase(u))+[u.date().toordinal()],
       axle_kyiv_e9=vector((*phase(k,True),daily))+[u.timestamp()])
def capture():
    a=time.monotonic_ns();wall=time.time_ns();b=time.monotonic_ns()
    u=datetime.fromtimestamp(wall//10**9,UTC)+timedelta(microseconds=(wall%10**9)//1000)
    r=dict(schema="janus.axle.chronos.kyiv.clock.v1",**civil(u),unix_ns=wall,
       monotonic_ns=(a+b)//2,monotonic_bracket_ns=b-a,source="runner_system_realtime",
       accuracy="UNKNOWN_NOT_INDEPENDENTLY_CALIBRATED",monotonic_scope="same_runner_only",
       source_parent=PARENT,knowledge_generation_changed=False,physical_retrocausality=False)
    r["sha256"]=hashlib.sha256(json.dumps(r,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    return r
def elapsed(a,b):
    dt=b["monotonic_ns"]-a["monotonic_ns"]
    if dt<0:raise ValueError("MONOTONIC_REVERSED")
    return dict(elapsed_ns=dt,wall_delta_ns=b["unix_ns"]-a["unix_ns"],wall_minus_monotonic_ns=b["unix_ns"]-a["unix_ns"]-dt)
def self_test():
    winter=civil(datetime(2026,12,1,0,0,tzinfo=UTC));assert winter["kyiv"].startswith("2026-12-01T02:00")
    summer=civil(datetime(2026,7,1,0,0,tzinfo=UTC));assert summer["offset_seconds"]==10800
    a=civil(datetime(2026,10,25,0,30,tzinfo=UTC));b=civil(datetime(2026,10,25,1,30,tzinfo=UTC))
    assert a["fold"]==0 and b["fold"]==1 and a["kyiv"][:19]==b["kyiv"][:19]
    assert a["axle_kyiv_e9"][-1]!=b["axle_kyiv_e9"][-1]
    leap=civil(datetime(2028,2,29,12,tzinfo=UTC));assert len(leap["axle_kyiv_e9"])==9
    midnight=civil(datetime(2026,12,31,22,tzinfo=UTC));assert midnight["kyiv"].startswith("2027-01-01T00:00")
    assert midnight["kyiv_day_phase"]==0
    for v in (winter,summer,a,b,leap,midnight):
        assert all(abs(v["axle_kyiv_e9"][i]**2+v["axle_kyiv_e9"][i+1]**2-1)<1e-12 for i in range(0,8,2))
    try:civil(datetime(2026,1,1))
    except ValueError:pass
    else:raise AssertionError("naive accepted")
    x=capture();y=capture();assert elapsed(x,y)["elapsed_ns"]>=0
    assert not x["knowledge_generation_changed"]
    return {"status":"PASS","scope":"civil time and monotonic controls, not absolute metrology","clock":y}
if __name__=="__main__":
    print(json.dumps(self_test(),ensure_ascii=False,indent=2))
