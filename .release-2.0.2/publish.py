import hashlib,json,subprocess,os,shutil
from pathlib import Path
from rdc_mac_update import PUBLIC_KEY,make_manifest,verify_manifest
ROOT=Path.cwd()
RUN="53146010854"
SHA="fe60141b9f6a4f524c590e3c73da1ba9f4f9ce8e"
TAG="v2.0.2"
REPO="rizetngan/rdc-tools"
expected=[{"name":"RDC-Tools-2.0.2-windows-x64-setup.exe","size":32214291,"sha256":"df81735fb50426e94e1a145fb00f2cbd44fcca712ac42cb0cb94a68eff6ea363"},{"name":"RDC-Tools-2.0.2-windows-x64-setup.exe.sha256","size":105,"sha256":"d978deefa99c8e4de3ad1ba8d87f5d402f197ad98983b58e1819e9b2ed215638"},{"name":"RDC-Tools-2.0.2-windows-x64.zip","size":39265083,"sha256":"c1119163175beba49e86bad6f617bf053cf1b36fd412670fe647d42e0bbeadf4"},{"name":"RDC-Tools-2.0.2-windows-x64.zip.sha256","size":99,"sha256":"fe4aa71cea6d3d4701c0c1b1edd97e63f8629571a0041670ede97373afd4d579"},{"name":"RDC-Tools-2.0.2-macos-arm64.app.tar.gz","size":47899476,"sha256":"b7f0418f9194c0e2b331af92117766428182fb721641640e7030690342d656fb"},{"name":"RDC-Tools-2.0.2-macos-arm64.app.tar.gz.json","size":236,"sha256":"559e47d36fca831e6fe7f29ce1534390973a8f1868892674f7616b98e0fb0833"},{"name":"RDC-Tools-2.0.2-macos-arm64.app.tar.gz.sig","size":89,"sha256":"fda24a98d931a62236520873658bb1a4cd7dd5bed7f30142519fc3583e59d99c"},{"name":"RDC-Tools-2.0.2-macos-arm64.dmg","size":52021691,"sha256":"6bb4939228e89b3c1fcdc56a877645d63c57f8e5cb8f57df764bcc3280e674bb"},{"name":"RDC-Tools-2.0.2-macos-arm64.dmg.sha256","size":98,"sha256":"d006cc31e52adb7005fdb056c36cf64df9b850478985e43b0e2a8ad2c1d04aca"},{"name":"RDC-Tools-2.0.2-macos-arm64.zip","size":48041823,"sha256":"8f3f17e4d0266bca617082a0a5df8c649df7695f29a972c87f64bc4b64bec7f3"},{"name":"RDC-Tools-2.0.2-macos-arm64.zip.sha256","size":98,"sha256":"0a00d1b613622cbce47035013bfd8d956dd250d9c318ac69c7aafb86b9d3be30"},{"name":"RDC-Tools-2.0.2-macos-x64.app.tar.gz","size":50827995,"sha256":"1b8e91f9243a28dc7732a19ac51928a4f6619f135545770ae86bbca0e6d004a3"},{"name":"RDC-Tools-2.0.2-macos-x64.app.tar.gz.json","size":232,"sha256":"98f2ec98632e7f967418fd8615c0dd5e6aeac6a4af9c0210c69b4954b1410a6c"},{"name":"RDC-Tools-2.0.2-macos-x64.app.tar.gz.sig","size":89,"sha256":"3e8b8be0cc9aa4da5ce8ce6e416b1abf3a4f67ba51303f39208bc772263e548c"},{"name":"RDC-Tools-2.0.2-macos-x64.dmg","size":55329983,"sha256":"65dfcbdee55fc2bd799ffbb91b78b484522487e280d535c0f7279c65dc809564"},{"name":"RDC-Tools-2.0.2-macos-x64.dmg.sha256","size":96,"sha256":"c807913c0635e55a593e27f2de654c5013e43a2e1c56b004fd62165fd1387d8f"},{"name":"RDC-Tools-2.0.2-macos-x64.zip","size":50990767,"sha256":"817414d4a3848ce874c95a6d93e4c50f3cac2a362e8f8d798209ed3ee86d475c"},{"name":"RDC-Tools-2.0.2-macos-x64.zip.sha256","size":96,"sha256":"47d87e0cafe798901cc505b8345ec42a83a9bfa5b95881c590736276c1b5ba1b"}]
signatures={"arm64":"/tGzISYBzEt3hvw/HAuTcb/cEoYZ3DqAmsDDV4BwSPlJViuyLGjKARvZyI2Q6pPU8CjmshwkvQ+HuRZAqB0LBw==","x64":"vwvjwFsb4Xg4dWszzsdKlYQ3T2rQS9XabZn94B3fIKCxtJ583x+i1dUUJ7XjrcJmYsR64aTpKur9LOCKSVLSDg=="}
def call(*args): return subprocess.check_output(list(args),text=True)
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def api(path):return json.loads(call('gh','api',path))
run=api(f'repos/{REPO}/actions/runs/{RUN}')
assert run['head_sha']==SHA and run['conclusion']=='success'
jobs=api(f'repos/{REPO}/actions/runs/{RUN}/jobs?per_page=100')['jobs']
assert len(jobs)==5 and all(j['conclusion']=='success' for j in jobs)
assert not any(r['tag_name']==TAG for r in api(f'repos/{REPO}/releases?per_page=100')),"Release already exists; refusing duplicate"
subprocess.run(['gh','run','download',RUN,'--repo',REPO,'--dir','ci'],check=True)
out=Path('release-assets');out.mkdir()
dirs={'windows':'package-windows-latest','arm64':'package-macos-15','x64':'package-macos-15-intel'}
for row in expected:
    n=row['name'];arch='windows' if '-windows-' in n else 'arm64' if '-arm64.' in n else 'x64'
    dest=out/n
    if n.endswith('.sig'):
        dest.write_text(signatures[arch]+'\n',encoding='ascii')
    else:shutil.copy2(Path('ci')/dirs[arch]/n,dest)
    assert dest.stat().st_size==row['size'] and sha(dest)==row['sha256'],n
for arch in ('arm64','x64'):
    pkg=out/f'RDC-Tools-2.0.2-macos-{arch}.app.tar.gz'
    raw=Path(str(pkg)+'.json').read_bytes();sig=Path(str(pkg)+'.sig').read_bytes().strip()
    assert make_manifest(pkg,'2.0.2',arch)==raw
    verify_manifest(raw,sig,'2.0.2',arch,PUBLIC_KEY)
for n in ('RDC-GPT-Importer-0.3.1.zip','RDC-GPT-Importer-0.3.1.zip.sha256'):
    shutil.copy2(Path('ci/browser-importer')/n,out/n)
for sumfile in out.glob('*.sha256'):
    p=out/sumfile.name[:-7]
    assert sha(p)==sumfile.read_text().split()[0].lower(),p.name
for old in ('01-Overview-light-1180.png','02-Accounts-dark-1180.png','04-Settings-light-1180.png','11-Devices-light-1180.png','12-Relations-light-1180.png'):
    shutil.copy2(Path('ci/ui-preview-demo')/('RDC-RC15-'+old),out/('RDC-2.0.2-'+old))
files=sorted(out.iterdir())
assert len(files)==25
print('Verified all 25 release assets; creating draft',flush=True)
subprocess.run(['gh','release','create',TAG,'--repo',REPO,'--target',SHA,'--draft','--title','RDC Tools 2.0.2','--notes-file','.release-2.0.2/notes.md']+[str(p) for p in files],check=True)
drafts=[r for r in api(f'repos/{REPO}/releases?per_page=100') if r['tag_name']==TAG]
assert len(drafts)==1 and drafts[0]['draft'] and drafts[0]['target_commitish']==SHA
rid=drafts[0]['id']
uploaded=api(f'repos/{REPO}/releases/{rid}/assets?per_page=100')
assert {a['name'] for a in uploaded}=={p.name for p in files}
for a in uploaded:
    p=out/a['name']
    assert a['size']==p.stat().st_size and a['digest']=='sha256:'+sha(p),a['name']
    if '.app.tar.gz' in p.name:
        tmp=Path('roundtrip-'+p.name)
        with tmp.open('wb') as f:subprocess.run(['gh','api',f'repos/{REPO}/releases/assets/{a["id"]}','--header','Accept: application/octet-stream'],stdout=f,check=True)
        assert sha(tmp)==sha(p),p.name
        tmp.unlink()
print('Draft assets and signed update triplets verified after upload',flush=True)
subprocess.run(['gh','release','edit',TAG,'--repo',REPO,'--draft=false','--latest'],check=True)
r=api(f'repos/{REPO}/releases/tags/{TAG}')
assert not r['draft'] and not r['prerelease'] and len(r['assets'])==25
ref=api(f'repos/{REPO}/git/ref/tags/{TAG}')['object']
if ref['type']=='tag':ref=api(f'repos/{REPO}/git/tags/{ref["sha"]}')['object']
assert ref['sha']==SHA
print('PUBLISHED',r['html_url'],flush=True)
