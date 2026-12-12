"""DEMI HEAD: GitHub hosted CPU resource observer, HELIOS budget contraction.
No human telemetry, host thermal claims, runner cancellation or quota expansion.
"""
import hashlib,json,math,os,shutil,subprocess,time
from pathlib import Path
RESERVE=2*1024**3
WORKER_BYTES=1536*1024**2
def read(path):
    try:return Path(path).read_text().strip()
    except OSError:return None
def number(path):
    x=read(path)
    return int(x) if x and x.isdigit() else None
def fields(path):
    s=read(path)
    return {k.rstrip(":"):int(v[0]) for line in (s or "").splitlines() if len((v:=line.split()[1:])) and v[0].isdigit() for k in [line.split()[0]]}
def pressure(kind):
    s=read("/proc/pressure/"+kind)
    if not s:return None
    for line in s.splitlines():
        if line.startswith("some "):return float(next(v.split("=")[1] for v in line.split() if v.startswith("avg10=")))
    return None
def sample():
    mem=fields("/proc/meminfo")
    affinity=len(os.sched_getaffinity(0))
    cg=read("/proc/self/cgroup") or ""
    rel=next((x.split(":",2)[2] for x in cg.splitlines() if x.startswith("0::")),None)
    root=Path("/sys/fs/cgroup")/rel.lstrip("/") if rel is not None else None
    # Apply the tightest visible ancestor CPU and memory limits.
    limits=[];heads=[];currents=[];quotas=[]
    if root is not None and root.is_dir():
        for p in [root,*root.parents]:
            if not p.is_relative_to("/sys/fs/cgroup"):break
            lim=number(p/"memory.max");cur=number(p/"memory.current")
            if lim is not None and cur is not None:limits.append(lim);heads.append(max(0,lim-cur));currents.append(cur)
            c=read(p/"cpu.max")
            if c:
                a,b=c.split()
                if a.isdigit() and b.isdigit() and int(b)>0:quotas.append(int(a)/int(b))
    avail=mem.get("MemAvailable")
    head=min([avail*1024]+heads) if avail is not None else None
    quota=min([float(affinity)]+quotas)
    stat=read("/proc/stat") or ""
    ticks=next((line.split()[1:9] for line in stat.splitlines() if line.startswith("cpu ")),[])
    cpu_ticks=[int(v) for v in ticks] if len(ticks)==8 and all(v.isdigit() for v in ticks) else None
    cpu_stat=fields(root/"cpu.stat") if root is not None else {}
    # Hosted VM sensors are intentionally UNKNOWN; do not guess host temperature.
    return {"monotonic_ns":time.monotonic_ns(),"utc_ns":time.time_ns(),"cpu_affinity":affinity,"cpu_ticks":cpu_ticks,"cgroup_cpu_usage_usec":cpu_stat.get("usage_usec"),"cgroup_cpu_throttled_usec":cpu_stat.get("throttled_usec"),"effective_cpu_quota":quota,"visible_memory_available_bytes":head,"guest_memory_total_bytes":mem.get("MemTotal",0)*1024 or None,"cgroup_memory_limit_bytes":min(limits) if limits else None,"cgroup_memory_current_bytes":currents[0] if currents else None,"cpu_pressure_avg10":pressure("cpu"),"memory_pressure_avg10":pressure("memory"),"disk_free_bytes":shutil.disk_usage(".").free,"temperature_c":None,"power_w":None,"physical_host_health":"UNKNOWN","source":"LINUX_GUEST_PROC_CGROUP"}
def decide(s,helios,ceiling=4):
    # HELIOS is an upper bound; DEMI HEAD may only tighten it.
    if type(ceiling) is not int or not 1<=ceiling<=4:raise ValueError("CEILING")
    scale=helios["allowed_load_scale"]
    if not isinstance(scale,(float,int)) or not math.isfinite(scale) or not 0<=scale<=1:raise ValueError("HELIOS_SCALE")
    m=s["visible_memory_available_bytes"];q=s["effective_cpu_quota"]
    reasons=[]
    if m is None or q is None:reasons.append("REQUIRED_TELEMETRY_UNKNOWN")
    if m is not None and m<RESERVE+WORKER_BYTES:reasons.append("MEMORY_RESERVE")
    if s["disk_free_bytes"]<1024**3:reasons.append("DISK_RESERVE")
    if not helios["allow_execution"]:reasons.append("HELIOS_BLOCK")
    if reasons:return {"state":"HOLD","workers":0,"reasons":reasons}
    cap=min(ceiling,math.floor(q),math.floor((m-RESERVE)/WORKER_BYTES),math.floor(ceiling*scale))
    if s["memory_pressure_avg10"] is not None and s["memory_pressure_avg10"]>=10:cap=min(cap,1);reasons.append("MEMORY_PSI")
    if s["cpu_pressure_avg10"] is not None and s["cpu_pressure_avg10"]>=30:cap=min(cap,1);reasons.append("CPU_PSI")
    return {"state":"OPEN" if cap>0 else "HOLD","workers":max(0,cap),"reasons":reasons or ["BOUNDED_GUEST_HEADROOM"],"helios_state":helios["state"]}
def helios_decision(s,module):
    p=Path(module).resolve()
    # Load original reviewed ESM as a data URL, no user-supplied paths.
    code="""import fs from 'node:fs';const m=await import('data:text/javascript;base64,'+fs.readFileSync(process.argv[1]).toString('base64'));const s=JSON.parse(fs.readFileSync(0,'utf8'));const d=m.evaluateHardwareSnapshot({available_memory_mb:s.visible_memory_available_bytes===null?null:s.visible_memory_available_bytes/1048576},{missing_thermal_sensor_action:'LIMIT',unknown_sensor_scale:0.75,min_available_memory_mb:2048},{resource_class:'CPU'});console.log(JSON.stringify(d));"""
    return json.loads(subprocess.check_output(["node","--input-type=module","-e",code,str(p)],input=json.dumps(s).encode(),timeout=15))
def seal(v):
    raw=json.dumps(v,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
    return {**v,"sha256":hashlib.sha256(raw).hexdigest()}
