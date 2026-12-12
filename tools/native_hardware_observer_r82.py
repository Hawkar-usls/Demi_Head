"""R8.2 hardware-only observer budget, adapted from original System Monitor V9.1.
Guest counters are not physical sensor readings. No user input observation.
"""
from collections import deque
import math,resource,statistics,time
from github_runner_guardian_r1 import sample
def cpu_seconds():
    c=resource.getrusage(resource.RUSAGE_CHILDREN)
    return time.process_time()+c.ru_utime+c.ru_stime
def utilization(a,b):
    x,y=a.get("cpu_ticks"),b.get("cpu_ticks")
    if not x or not y or len(x)!=8 or len(y)!=8:return None
    d=[v-u for u,v in zip(x,y)]
    if min(d)<0 or sum(d)<=0:return None
    return (sum(d)-d[3]-d[4])/sum(d)
class NativeObserver:
    def __init__(self,adaptive):
        self.adaptive=adaptive
        self.history=deque(maxlen=100)
        self.rows=[]
        self.cpu=0.
        self.start=time.monotonic()
        self.interval=1.
        self.prev=None
        self.predictions=[]
    def observe(self):
        start=time.monotonic();c=cpu_seconds()
        s=sample()
        use=utilization(self.prev,s) if self.prev else None
        # Original predictor: recent five mean after ten observations.
        # Only actual guest CPU utilization, no fabricated thermal/GPU values.
        prediction=statistics.mean(list(self.history)[-5:]) if len(self.history)>=10 else None
        naive=self.history[-1] if self.history else None
        if prediction is not None and use is not None:
            self.predictions.append({"forecast":prediction,"persistence":naive,"actual":use,"abs_error":abs(prediction-use),"persistence_abs_error":abs(naive-use)})
        if use is not None:self.history.append(use)
        self.prev=s
        elapsed=time.monotonic()-start;cost=cpu_seconds()-c;self.cpu+=cost
        psi=s.get("cpu_pressure_avg10");mem=s.get("memory_pressure_avg10")
        # Observer budget contraction only. Safety gates remain separate.
        ratio=self.cpu/max(time.monotonic()-self.start,.001)
        if self.adaptive:
            if psi is None or mem is None or psi>=30 or mem>=10:
                self.interval=1.
            elif len(self.rows)>=3 and ratio<.005:
                self.interval=min(10.,self.interval*2)
            elif ratio>=.01:
                self.interval=min(10.,max(2.,self.interval*2))
        self.rows.append({"sample":s,"utilization_fraction":use,"prediction":prediction,"sample_cpu_seconds":cost,"sample_wall_seconds":elapsed,"observer_cpu_fraction_of_one_core":ratio,"next_interval_seconds":self.interval})
        return s
    def summary(self):
        return {"adaptive":self.adaptive,"samples":len(self.rows),"observer_cpu_seconds":self.cpu,"observer_wall_seconds":sum(r["sample_wall_seconds"] for r in self.rows),"prediction_count":len(self.predictions),"prediction_mae":statistics.mean(x["abs_error"] for x in self.predictions) if self.predictions else None,"persistence_mae":statistics.mean(x["persistence_abs_error"] for x in self.predictions) if self.predictions else None,"predictions":self.predictions,"rows":self.rows,"physical_temperature":None,"physical_power":None}
