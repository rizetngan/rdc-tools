import hashlib,json,subprocess,os,shutil
from pathlib import Path
from rdc_mac_update import PUBLIC_KEY,make_manifest,verify_manifest
RUN="53278742599"
SHA="e61ad11a1400eb294597238339c7e0d0e5bab9d3"
TAG="v2.0.5"
REPO="rizetngan/rdc-tools"
expected=json.loads("[{\"name\":\"RDC-GPT-Importer-0.3.1.zip\",\"size\":27561,\"sha256\":\"d0a3b024bfcfa8aa881eb53cf67b996e23a3a41060f7b177bba757b52478ef31\"},{\"name\":\"RDC-GPT-Importer-0.3.1.zip.sha256\",\"size\":93,\"sha256\":\"6eae18e44282533f01d8445a2a0f31a39da266d868f1b67d0f4428378f9be051\"},{\"name\":\"RDC-Tools-2.0.5-macos-arm64.app.tar.gz\",\"size\":48372855,\"sha256\":\"13297ce607ade32d180662ea77f3cd447e47b7ddab22dce36ff59880bd69980d\"},{\"name\":\"RDC-Tools-2.0.5-macos-arm64.app.tar.gz.json\",\"size\":236,\"sha256\":\"2d28f7f460dde1052ff8314be74312beaf283bb479727e49c53cdfdf82048ab7\"},{\"name\":\"RDC-Tools-2.0.5-macos-arm64.dmg\",\"size\":52662791,\"sha256\":\"bfca09046d4523662a5501d0a7325163f871a582ef4f6c05f0a08976023c448c\"},{\"name\":\"RDC-Tools-2.0.5-macos-arm64.dmg.sha256\",\"size\":98,\"sha256\":\"2b7ec1cef059d56a1883b23a17933ad71a53c964ace17cb1a03cd2e5d6a56d9d\"},{\"name\":\"RDC-Tools-2.0.5-macos-arm64.zip\",\"size\":48519603,\"sha256\":\"cebffae438412cc09e6b3a580c2b449cfcd117993583c192aa290f6266a789d1\"},{\"name\":\"RDC-Tools-2.0.5-macos-arm64.zip.sha256\",\"size\":98,\"sha256\":\"8a2f4efc68edb674e003a7071f5a99054a050a555e6e1434929dbae1a1073def\"},{\"name\":\"RDC-Tools-2.0.5-macos-x64.app.tar.gz\",\"size\":51282362,\"sha256\":\"065401ab66c4dc552b43263a58057db23276f7ac13715b33740499e98484b31d\"},{\"name\":\"RDC-Tools-2.0.5-macos-x64.app.tar.gz.json\",\"size\":232,\"sha256\":\"347f158d500cfb8ec9b61c298920f524cdc01c3f12662bf454676270d380827e\"},{\"name\":\"RDC-Tools-2.0.5-macos-x64.dmg\",\"size\":55710920,\"sha256\":\"db5c6983b4d11eb13c85795ced682aa0b8b0f02f6847612b6b63367c84188f3c\"},{\"name\":\"RDC-Tools-2.0.5-macos-x64.dmg.sha256\",\"size\":96,\"sha256\":\"693842470d362c7c71404c8adaa4aadee3a131aba3c246e5eaa1ee274be140d5\"},{\"name\":\"RDC-Tools-2.0.5-macos-x64.zip\",\"size\":51460935,\"sha256\":\"a2d2f9e4dd4fcd6ac9009331f4c20b089898116b86c10f58385020c8e42fc504\"},{\"name\":\"RDC-Tools-2.0.5-macos-x64.zip.sha256\",\"size\":96,\"sha256\":\"bfae36af74a5561dbf34c8de4dee5b8d8a6d1eaf432c2c56a67452c125cf473a\"},{\"name\":\"RDC-Tools-2.0.5-windows-x64-setup.exe\",\"size\":32345175,\"sha256\":\"b4c50a587c3700064e31c846f7b2769e73b3639c4ad2648c7317482ac7d501b0\"},{\"name\":\"RDC-Tools-2.0.5-windows-x64-setup.exe.sha256\",\"size\":105,\"sha256\":\"ee33b25ee3f046418c501aebe2eb56c08be9e987e483acc2a2f4dd94aea538f5\"},{\"name\":\"RDC-Tools-2.0.5-windows-x64.zip\",\"size\":39363034,\"sha256\":\"286ae908c7ef54255a3339f258c2efd3d4a49c1e0c75520bd1725fc57afdaf2f\"},{\"name\":\"RDC-Tools-2.0.5-windows-x64.zip.sha256\",\"size\":99,\"sha256\":\"852757ffeddf004f23b7097435f84f30df793d750d4d448bd12a87bd48c0e950\"},{\"name\":\"RDC-Tools-2.0.5-macos-arm64.app.tar.gz.sig\",\"size\":89,\"sha256\":\"c6d5a922ec4d168bf31285dc6dbb9eca7c9a7068175f64c0f4127416903d85e6\"},{\"name\":\"RDC-Tools-2.0.5-macos-x64.app.tar.gz.sig\",\"size\":89,\"sha256\":\"7a37c2074bfbbd139ec17eaf78057b4c51c60534f8d6d063c6141d91779f0ac4\"}]")
signatures=json.loads("{\"arm64\":\"tkuvpWWyEYpCkh2fBB/UGf1jV2nw8l69zk2a+VHtIIJIsORWesi5aadFwHoIGKbsI3+lmRZ2qZS7FEKin7mvBA==\",\"x64\":\"j5RQDGJ/FDGCbN6KRZrYiNoAvFXKu9eVH7++ijyhAGVadvmmw6JbBz8sStPC0GpDZVBceYivdLYVzoJxEtL+BQ==\"}")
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
    pkg=out/f'RDC-Tools-2.0.5-macos-{arch}.app.tar.gz'
    raw=Path(str(pkg)+'.json').read_bytes();sig=Path(str(pkg)+'.sig').read_bytes().strip()
    assert make_manifest(pkg,'2.0.5',arch)==raw
    verify_manifest(raw,sig,'2.0.5',arch,PUBLIC_KEY)
for sumfile in out.glob('*.sha256'):
    p=out/sumfile.name[:-7]
    assert sha(p)==sumfile.read_text().split()[0].lower(),p.name
files=sorted(out.iterdir())
assert len(files)==20 and {p.name for p in files}=={r['name'] for r in expected}
print('Verified all 20 release assets; creating draft',flush=True)
subprocess.run(['gh','release','create',TAG,'--repo',REPO,'--target',SHA,'--draft','--title','RDC Tools 2.0.5','--notes-file','.release-2.0.5/notes.md']+[str(p) for p in files],check=True)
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
