"""Preserve exact independently replayed R1.6 evidence in NIMB Git custody."""
import hashlib,io,json,os,pathlib,subprocess,zipfile
def req(v,m):
    if not v:raise ValueError(m)
def h(b):return hashlib.sha256(b).hexdigest()
def api(path):return subprocess.check_output(["gh","api","--method","GET",path],timeout=30)
pins=json.loads(pathlib.Path("protocol/causal_immunity/r16-archive-pins.json").read_text())
root=pathlib.Path("research/causal_immunity/r16")
total=0
for p in pins["artifacts"]:
    base=f"repos/{p['repo']}/actions"
    r=json.loads(api(f"{base}/runs/{p['run']}"))
    a=json.loads(api(f"{base}/artifacts/{p['id']}"))
    req(r["status"]=="completed" and r["conclusion"]=="success" and r["event"]=="push","RUN")
    req(a["workflow_run"]["id"]==r["id"] and a["workflow_run"]["head_sha"]==r["head_sha"] and a["digest"]=="sha256:"+p["digest"] and not a["expired"] and a["size_in_bytes"]<=524288,"ARTIFACT")
    raw=api(f"{base}/artifacts/{p['id']}/zip");total+=len(raw)
    req(total<=2097152 and h(raw)==p["digest"],"ARCHIVE_HASH")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        req(set(z.namelist())=={"original.zip","state.json","receipt.json"} and len(z.namelist())==3 and all(i.file_size<=524288 for i in z.infolist()),"ZIP")
        f={n:z.read(n) for n in z.namelist()}
    q=json.loads(f["receipt.json"]);n=json.loads(f["state.json"])
    req(q["repository"]==p["repo"] and q["archive_run"]==str(p["run"]) and q["scientific_status"]=="HOLD" and q["authority"] is False and q["learning_authorized"] is False and q["gs_delta"]==0 and n["repository"]==p["repo"] and n["run_id"]==str(q["source_run"]),"RECEIPT")
    req(h(f["original.zip"])==q["original_zip_sha256"] and h(f["state.json"])==q["state_sha256"],"INNER_HASH")
    with zipfile.ZipFile(io.BytesIO(f["original.zip"])) as z:req(z.namelist()==["state.json"] and z.read("state.json")==f["state.json"],"INNER_BIND")
    dest=root/p["repo"].split("/")[1]/str(p["run"])
    dest.mkdir(parents=True,exist_ok=True)
    f["original-node-capture.zip"]=raw
    for name,content in f.items():
        d=dest/name;req(not d.is_symlink(),"LINK")
        if d.exists():req(d.read_bytes()==content,"IMMUTABLE_CONFLICT")
        else:d.write_bytes(content)
    print("NIMB_R16_CUSTODY_VERIFIED",p["repo"],p["run"])
print(f"NIMB_R16_ARCHIVES={len(pins['artifacts'])}/{len(pins['artifacts'])}; AUTHORITY=FALSE")
