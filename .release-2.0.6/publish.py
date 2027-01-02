import hashlib,json,subprocess,os,shutil
from pathlib import Path
from rdc_mac_update import PUBLIC_KEY,make_manifest,verify_manifest
RUN="53282104991"
SHA="211233e3aae6b41f025c2560852914b1d14f5267"
TAG="v2.0.6"
REPO="rizetngan/rdc-tools"
expected=json.loads("[{\"name\":\"RDC-GPT-Importer-0.3.1.zip\",\"size\":27561,\"sha256\":\"02f1631f00786bff112e1e4bfbfbf7f2f42d1483c2f0d0173ebe3e2443a15898\"},{\"name\":\"RDC-GPT-Importer-0.3.1.zip.sha256\",\"size\":93,\"sha256\":\"a64ca4bc4f5cdf98748cd10498948304d000800fd37e0763a7e455989c18a384\"},{\"name\":\"RDC-Tools-2.0.6-macos-arm64.app.tar.gz\",\"size\":98033941,\"sha256\":\"f44d296eadc3bab0cd8d2af3c437111dbe1953b841875c71abce13b83360bd36\"},{\"name\":\"RDC-Tools-2.0.6-macos-arm64.app.tar.gz.json\",\"size\":236,\"sha256\":\"d0c818ed41c1414eb39575421ac4438821b52cb1ad0a806289f42861194e7852\"},{\"name\":\"RDC-Tools-2.0.6-macos-arm64.dmg\",\"size\":103532967,\"sha256\":\"b4a21a7f87fa3dd814e3861a630446646bd9889fde1286055f4835731be4ce2e\"},{\"name\":\"RDC-Tools-2.0.6-macos-arm64.dmg.sha256\",\"size\":98,\"sha256\":\"878748f162a36292420e52f7589300a5ffb9a21be014300a2307e6377d3bfd8d\"},{\"name\":\"RDC-Tools-2.0.6-macos-arm64.zip\",\"size\":98180156,\"sha256\":\"6451f2b423120872aaf8dce09a7506bef974f171c11029f8674d5fe476c8d24f\"},{\"name\":\"RDC-Tools-2.0.6-macos-arm64.zip.sha256\",\"size\":98,\"sha256\":\"a03352851a773cff66fb121ee2c710f3ee230ebbf3b11ea484e0b4beea67eccc\"},{\"name\":\"RDC-Tools-2.0.6-macos-x64.app.tar.gz\",\"size\":102210753,\"sha256\":\"3e18999fe059d1dd769886607056607ab4868d7c962aa3dd6bf20f22e3e23b76\"},{\"name\":\"RDC-Tools-2.0.6-macos-x64.app.tar.gz.json\",\"size\":233,\"sha256\":\"613402fa9e29ea18857dbdd8784602a8645d674f0e75e260a62a7b6bc4c36092\"},{\"name\":\"RDC-Tools-2.0.6-macos-x64.dmg\",\"size\":107914342,\"sha256\":\"6eb57cc2e00ecd5e377c2ab806bb35f608ebc1db886154e52dfd4d809dde9c40\"},{\"name\":\"RDC-Tools-2.0.6-macos-x64.dmg.sha256\",\"size\":96,\"sha256\":\"c95e332727b9277ca7a232d8cf0b6ba12a427197971d7fcabb8b302fc19d023a\"},{\"name\":\"RDC-Tools-2.0.6-macos-x64.zip\",\"size\":102388970,\"sha256\":\"dcd2d0ff32c451617471acc8be1ce7f9de2cac44e708509e219ab6ba9c60ada4\"},{\"name\":\"RDC-Tools-2.0.6-macos-x64.zip.sha256\",\"size\":96,\"sha256\":\"a0ff4314d449dce8eb3185069d571c31aa34b1af8ce6f76a90620e4373176861\"},{\"name\":\"RDC-Tools-2.0.6-windows-x64-setup.exe\",\"size\":66780706,\"sha256\":\"8582bdddee6e93a762dbb93d4a14926c552b5d1b12eeebbed22fd79a8bdb1de7\"},{\"name\":\"RDC-Tools-2.0.6-windows-x64-setup.exe.sha256\",\"size\":105,\"sha256\":\"15f3a35764ecbd835f43f336ba89c6ae9b499954736ad3e6abaef579f4a558c8\"},{\"name\":\"RDC-Tools-2.0.6-windows-x64.zip\",\"size\":74103097,\"sha256\":\"356e02eede4c3977c46939704558140b4b49af952d61afa3f9f911a5cc160468\"},{\"name\":\"RDC-Tools-2.0.6-windows-x64.zip.sha256\",\"size\":99,\"sha256\":\"b0e8633a97f43d95f76663d1b9a7d222434e76b662590593a3975fa33d5b2c39\"},{\"name\":\"RDC-Tools-2.0.6-macos-arm64.app.tar.gz.sig\",\"size\":89,\"sha256\":\"dd7576265f674737eff623518c4f97988da66e2a176996ac44b9ea28a25dffb6\"},{\"name\":\"RDC-Tools-2.0.6-macos-x64.app.tar.gz.sig\",\"size\":89,\"sha256\":\"e4331bf335b4e5399de8a5262230379d6f868032014e29f6358433e4876cd5ae\"}]")
signatures=json.loads("{\"arm64\":\"MBNHstHr8kFpU/WYEhDzhh2sX8/aNE/c4a3OaOwhj+9HGahOayGrGybFqfV+jp/8c7RVv+ybruvQDhGsDI8YBw==\",\"x64\":\"tuL0TFgo3j90NsE1thJjTKuoxo5M1B3m8E0jHuzNBYX8SlJivYMpK3U625rAS/m5L8alCkzq6mYs3q8jDV2CAA==\"}")
def call(*args): return subprocess.check_output(list(args),text=True)
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def api(path):return json.loads(call('gh','api',path))
run=api(f'repos/{REPO}/actions/runs/{RUN}')
assert run['head_sha']==SHA and run['conclusion']=='success'
jobs=api(f'repos/{REPO}/actions/runs/{RUN}/jobs?per_page=100')['jobs']
assert len(jobs)==9 and all(j['conclusion']=='success' for j in jobs)
assert not any(r['tag_name']==TAG for r in api(f'repos/{REPO}/releases?per_page=100')),"Release already exists; refusing duplicate"
subprocess.run(['gh','run','download',RUN,'--repo',REPO,'--dir','ci'],check=True)
out=Path('release-assets');out.mkdir()
dirs={'windows':'package-windows-latest','arm64':'package-macos-15','x64':'package-macos-15-intel'}
for row in expected:
    n=row['name']; dest=out/n
    if n.endswith('.sig'):
        arch='arm64' if '-arm64.' in n else 'x64'
        dest.write_text(signatures[arch]+'\n',encoding='ascii')
    elif n.startswith('RDC-GPT-Importer-'):
        shutil.copy2(Path('ci/browser-importer')/n,dest)
    else:
        arch='windows' if '-windows-' in n else 'arm64' if '-arm64.' in n else 'x64'
        shutil.copy2(Path('ci')/dirs[arch]/n,dest)
    assert dest.stat().st_size==row['size'] and sha(dest)==row['sha256'],n
for arch in ('arm64','x64'):
    pkg=out/f'RDC-Tools-2.0.6-macos-{arch}.app.tar.gz'
    raw=Path(str(pkg)+'.json').read_bytes();sig=Path(str(pkg)+'.sig').read_bytes().strip()
    assert make_manifest(pkg,'2.0.6',arch)==raw
    verify_manifest(raw,sig,'2.0.6',arch,PUBLIC_KEY)
for sumfile in out.glob('*.sha256'):
    p=out/sumfile.name[:-7]
    assert sha(p)==sumfile.read_text().split()[0].lower(),p.name
files=sorted(out.iterdir())
assert len(files)==20 and {p.name for p in files}=={r['name'] for r in expected}
print('Verified all 20 release assets; creating draft',flush=True)
subprocess.run(['gh','release','create',TAG,'--repo',REPO,'--target',SHA,'--draft','--title','RDC Tools 2.0.6','--notes-file','.release-2.0.6/notes.md']+[str(p) for p in files],check=True)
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
assert not r['draft'] and not r['prerelease'] and len(r['assets'])==20
ref=api(f'repos/{REPO}/git/ref/tags/{TAG}')['object']
if ref['type']=='tag':ref=api(f'repos/{REPO}/git/tags/{ref["sha"]}')['object']
assert ref['sha']==SHA
print('PUBLISHED',r['html_url'],flush=True)
