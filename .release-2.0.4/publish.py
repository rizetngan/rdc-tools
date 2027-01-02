import hashlib,json,subprocess,os,shutil
from pathlib import Path
from rdc_mac_update import PUBLIC_KEY,make_manifest,verify_manifest
RUN="53248145871"
SHA="dea239b92e6e26603846e7ae47c0da6c5eee02e1"
TAG="v2.0.4"
REPO="rizetngan/rdc-tools"
expected=json.loads("[{\"name\":\"RDC-2.0.4-01-Overview-light-1180.png\",\"size\":244603,\"sha256\":\"b1a363938f5ab87ec5b880169a409754789f877d18bb6bc10f7efb00913a6eae\"},{\"name\":\"RDC-2.0.4-11-Devices-light-1180.png\",\"size\":174181,\"sha256\":\"d755380c29fb27b64b1fc49c73b129beb03e91da10c08a26905496014f4abe14\"},{\"name\":\"RDC-2.0.4-12-Relations-light-1180.png\",\"size\":193713,\"sha256\":\"e4fba09af69b5f61a1340fb6b05f37a2d9d51cbf60ca2e590402e59224dd06d0\"},{\"name\":\"RDC-2.0.4-02-Accounts-dark-1180.png\",\"size\":197293,\"sha256\":\"45247e57a2424e5007b69332a5cf23a649310b40aae211b52d55c5a074eafb6e\"},{\"name\":\"RDC-2.0.4-04-Settings-light-1180.png\",\"size\":231240,\"sha256\":\"82f97a457cbb8987efdc003eea62edcf0fa7994c2670807f97f8af18e53ad765\"},{\"name\":\"RDC-GPT-Importer-0.3.1.zip\",\"size\":26574,\"sha256\":\"00ce1e9834b308b235de7437831447cb95bd672546271dc1ef5e63b29fe82f8c\"},{\"name\":\"RDC-GPT-Importer-0.3.1.zip.sha256\",\"size\":93,\"sha256\":\"af8c890a46e00d018e8136bbb08ff13f152aebd7553b2c3534569d4534f280b7\"},{\"name\":\"RDC-Tools-2.0.4-windows-x64-setup.exe\",\"size\":32329190,\"sha256\":\"510d0305de9c33aeb0618f5e497e8f51cb524fda9a46890b79372b9ce2609b5a\"},{\"name\":\"RDC-Tools-2.0.4-windows-x64.zip.sha256\",\"size\":99,\"sha256\":\"3c6c42aa32c12c8da256864d2e888a0165e52a4352b3e99a0fd2b894310b97c9\"},{\"name\":\"RDC-Tools-2.0.4-windows-x64-setup.exe.sha256\",\"size\":105,\"sha256\":\"b0a4d1c20438ff4829d6ccddf4690fe39f834a533e66a14f00a4c160d4d89c61\"},{\"name\":\"RDC-Tools-2.0.4-windows-x64.zip\",\"size\":39345648,\"sha256\":\"5bbc484350cc4d2d2946ba8c021428fa83a29bff45bf0db502b6df24bddb3db1\"},{\"name\":\"RDC-Tools-2.0.4-macos-arm64.app.tar.gz\",\"size\":48109314,\"sha256\":\"a0f1890640e19821d8bcbe328c1f5560aa5298b810b662b27080252fc829b7bc\"},{\"name\":\"RDC-Tools-2.0.4-macos-arm64.app.tar.gz.json\",\"size\":236,\"sha256\":\"329a405343a82ac729ee7822bddbf2daac47d498d677ca5fb7a47da5af06da2d\"},{\"name\":\"RDC-Tools-2.0.4-macos-arm64.dmg\",\"size\":52085396,\"sha256\":\"019d2c03ec30936b2b31d8b2625294f729c435dc3f529b51fd2b02ca02952d3f\"},{\"name\":\"RDC-Tools-2.0.4-macos-arm64.zip\",\"size\":48253107,\"sha256\":\"ef9ba465d02c0b2840faf151122433bb16464225022b5f9349d127f4c1159b6b\"},{\"name\":\"RDC-Tools-2.0.4-macos-arm64.dmg.sha256\",\"size\":98,\"sha256\":\"9d59ad4478de0cd5da1f09fbf1acde9eeefbcc4661d77d43c5f6474d5f6903b2\"},{\"name\":\"RDC-Tools-2.0.4-macos-arm64.zip.sha256\",\"size\":98,\"sha256\":\"6b14970bd8f41a35152c90cbdc8222e30d5097abc0a6bb9b080767e392ddcbcc\"},{\"name\":\"RDC-Tools-2.0.4-macos-x64.dmg.sha256\",\"size\":96,\"sha256\":\"d426eb8e439caccf1f4053966cfe69fdf164cc870b881379a6bf528499966084\"},{\"name\":\"RDC-Tools-2.0.4-macos-x64.zip\",\"size\":51201633,\"sha256\":\"d5447b039a7ad7a69935d2bf2397a48c0747b39c9fd13df02a5028f7a063c88b\"},{\"name\":\"RDC-Tools-2.0.4-macos-x64.app.tar.gz.json\",\"size\":232,\"sha256\":\"d73c2a850ff9d29e3a7e7e412fe49345dadc77301bf9d21a081202c05dc2ea10\"},{\"name\":\"RDC-Tools-2.0.4-macos-x64.dmg\",\"size\":55244706,\"sha256\":\"b955f84022fb46e3963d949ad0e51697c9367edc2d9267748496dc9fec10e57f\"},{\"name\":\"RDC-Tools-2.0.4-macos-x64.zip.sha256\",\"size\":96,\"sha256\":\"33fb25881a7a03a8f4d8837fdb9cfb1da027c687775df7b891c2e653c8916ce2\"},{\"name\":\"RDC-Tools-2.0.4-macos-x64.app.tar.gz\",\"size\":51033271,\"sha256\":\"8e03aaa277928fa40ab8933e507fc8bf090068ad360b0700ed3b97dd07e69e23\"},{\"name\":\"RDC-Tools-2.0.4-macos-arm64.app.tar.gz.sig\",\"size\":89,\"sha256\":\"2e71f87ddad234c2c0bf168c74795613a25fb35f5d251320a4b03c8657ceb849\"},{\"name\":\"RDC-Tools-2.0.4-macos-x64.app.tar.gz.sig\",\"size\":89,\"sha256\":\"3d70a6762908b0253f7511ac1d4dbf76e5120525a35ed93ae33c6c2400ebfb3f\"}]")
signatures=json.loads("{\"arm64\":\"xmAODqGwcWk3wpeiQNrCNC/U29nxJvgTng2gpD86vrtP78aDtOlZGo/91goYH9C6PMt6SsrmXtr5MRPeOAzpCQ==\",\"x64\":\"B4h8tbW+1BerUw6JpFV/VZEMKIR29ZkOKc8qKrbE06P/v4UqT/YUmAysLbDkIE1hO3XSWe8rO6DWQ6N+JMyEDQ==\"}")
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
    n=row['name']; dest=out/n
    if n.endswith('.sig'):
        arch='arm64' if '-arm64.' in n else 'x64'
        dest.write_text(signatures[arch]+'\n',encoding='ascii')
    elif n.startswith('RDC-GPT-Importer-'):
        shutil.copy2(Path('ci/browser-importer')/n,dest)
    elif n.endswith('.png'):
        assert n.startswith('RDC-2.0.4-')
        shutil.copy2(Path('ci/ui-preview-demo')/('RDC-RC15-'+n.removeprefix('RDC-2.0.4-')),dest)
    else:
        arch='windows' if '-windows-' in n else 'arm64' if '-arm64.' in n else 'x64'
        shutil.copy2(Path('ci')/dirs[arch]/n,dest)
    assert dest.stat().st_size==row['size'] and sha(dest)==row['sha256'],n
for arch in ('arm64','x64'):
    pkg=out/f'RDC-Tools-2.0.4-macos-{arch}.app.tar.gz'
    raw=Path(str(pkg)+'.json').read_bytes();sig=Path(str(pkg)+'.sig').read_bytes().strip()
    assert make_manifest(pkg,'2.0.4',arch)==raw
    verify_manifest(raw,sig,'2.0.4',arch,PUBLIC_KEY)
for sumfile in out.glob('*.sha256'):
    p=out/sumfile.name[:-7]
    assert sha(p)==sumfile.read_text().split()[0].lower(),p.name
files=sorted(out.iterdir())
assert len(files)==25 and {p.name for p in files}=={r['name'] for r in expected}
print('Verified all 25 release assets; creating draft',flush=True)
subprocess.run(['gh','release','create',TAG,'--repo',REPO,'--target',SHA,'--draft','--title','RDC Tools 2.0.4','--notes-file','.release-2.0.4/notes.md']+[str(p) for p in files],check=True)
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
