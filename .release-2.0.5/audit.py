import base64,hashlib,json,subprocess,time,zipfile,tarfile
from pathlib import Path
from rdc_mac_update import make_manifest
RUN="53278742599"
SHA="e61ad11a1400eb294597238339c7e0d0e5bab9d3"
REPO="rizetngan/rdc-tools"
TAG="2.0.5"
def call(*args): return subprocess.check_output(list(args),text=True)
def api(path): return json.loads(call("gh","api",path))
def digest(p):
    with p.open("rb") as f: return hashlib.file_digest(f,"sha256").hexdigest()
for _ in range(100):
    run=api(f"repos/{REPO}/actions/runs/{RUN}")
    assert run["head_sha"]==SHA
    if run["status"]=="completed":
        assert run["conclusion"]=="success"
        break
    time.sleep(10)
else: raise RuntimeError("Formal build still pending")
jobs=api(f"repos/{REPO}/actions/runs/{RUN}/jobs?per_page=100")["jobs"]
assert len(jobs)==9 and all(j["conclusion"]=="success" for j in jobs)
subprocess.run(["gh","run","download",RUN,"--repo",REPO,"--dir","ci"],check=True)
dirs={"windows":"package-windows-latest","arm64":"package-macos-15","x64":"package-macos-15-intel"}
files={}
for arch,folder in dirs.items():
    root=Path("ci")/folder
    prefix=f"RDC-Tools-{TAG}-"+("windows-x64" if arch=="windows" else f"macos-{arch}")
    tails=(".zip",".zip.sha256","-setup.exe","-setup.exe.sha256") if arch=="windows" else (".zip",".zip.sha256",".dmg",".dmg.sha256",".app.tar.gz",".app.tar.gz.json")
    for tail in tails:
        p=root/(prefix+tail)
        assert p.is_file(),p.name
        files[p.name]=p
    if arch!="windows":
        p=files[prefix+".app.tar.gz"]
        manifest=files[p.name+".json"].read_bytes()
        assert make_manifest(p,TAG,arch)==manifest
        print("MANIFEST",arch,base64.b64encode(manifest).decode(),flush=True)
for p in Path("ci/browser-importer").iterdir():
    if p.name in ("RDC-GPT-Importer-0.3.1.zip","RDC-GPT-Importer-0.3.1.zip.sha256"): files[p.name]=p
assert len(files)==18,len(files)
for n,p in files.items():
    if n.endswith(".sha256"):
        assert digest(files[n[:-7]])==p.read_text().split()[0].lower(),n
    entries=[]
    if n.endswith(".zip"):
        with zipfile.ZipFile(p) as z: entries=z.namelist()
    elif n.endswith(".app.tar.gz"):
        with tarfile.open(p,"r:gz") as a: entries=a.getnames()
    for e in entries:
        low=e.lower().replace("\\","/")
        leaf=low.rsplit("/",1)[-1]
        assert leaf not in {"accounts.json","devices.json","quota-cache.json","update-private.dpapi","managed-remote.log","credentials.json",".env"} and not low.endswith((".key",".p12",".pfx")), f"Unexpected sensitive file name in {n}"
    print("AUDIT",n,len(entries),flush=True)
rows=[{"name":n,"size":p.stat().st_size,"sha256":digest(p)} for n,p in sorted(files.items())]
print("ASSETS_JSON",json.dumps(rows,separators=(",",":")),flush=True)
print("PASS: exact formal CI artifacts, archive paths, checksums and both manifests verified",flush=True)
