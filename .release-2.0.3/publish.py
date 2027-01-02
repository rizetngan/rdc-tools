import hashlib,json,subprocess,os,shutil
from pathlib import Path
from rdc_mac_update import PUBLIC_KEY,make_manifest,verify_manifest
RUN="53240822728"
SHA="41290b3558fecbe97653865e37539b3121d30a71"
TAG="v2.0.3"
REPO="rizetngan/rdc-tools"
expected=json.loads("[{\"name\":\"RDC-Tools-2.0.3-windows-x64-setup.exe\",\"size\":32249841,\"sha256\":\"630574ef83f8894684ed210669fd01def470f9342171910f9ebd56c9cf3eb78e\"},{\"name\":\"RDC-Tools-2.0.3-windows-x64-setup.exe.sha256\",\"size\":105,\"sha256\":\"bfdad607599db60ff98c1d87037db2b78bc630e4f6c34983b31be2f713c831ca\"},{\"name\":\"RDC-Tools-2.0.3-windows-x64.zip\",\"size\":39293735,\"sha256\":\"1ca865d5d3e400cdc8a622e17cdace4359f8efc1b7c0935276feca689fda5965\"},{\"name\":\"RDC-Tools-2.0.3-windows-x64.zip.sha256\",\"size\":99,\"sha256\":\"c7ad33eea719160c9a111d7b0a39722dc7ff7999255568a036cc4c4aeb41b964\"},{\"name\":\"RDC-Tools-2.0.3-macos-arm64.app.tar.gz\",\"size\":47925205,\"sha256\":\"09123362ebadb1605a47784b4e5333e841cd49e8012971262814f1f12db7e8ae\"},{\"name\":\"RDC-Tools-2.0.3-macos-arm64.app.tar.gz.json\",\"size\":236,\"sha256\":\"bd73cf2b5792a5207399390c4201b0b0cd62739adbc2afab979168cccddda996\"},{\"name\":\"RDC-Tools-2.0.3-macos-arm64.dmg\",\"size\":51957050,\"sha256\":\"200d46d423abd18711596ea0d006302001691b7ff7cb89afaefd68d05109bc2c\"},{\"name\":\"RDC-Tools-2.0.3-macos-arm64.dmg.sha256\",\"size\":98,\"sha256\":\"482ee379aa94652480a6c6bf15919e9048a227e11ad62098db0aaa583bd3a43a\"},{\"name\":\"RDC-Tools-2.0.3-macos-arm64.zip\",\"size\":48069979,\"sha256\":\"f4e58ac758a5066e9900e290e124cc19bc1f9dba0008630158febd414efba365\"},{\"name\":\"RDC-Tools-2.0.3-macos-arm64.zip.sha256\",\"size\":98,\"sha256\":\"b6588befbad0a34b17f2c1137a4e6fb93c8572f5c36bf32e00ff4076caf80750\"},{\"name\":\"RDC-Tools-2.0.3-macos-x64.app.tar.gz\",\"size\":50853136,\"sha256\":\"cb12d23a0f0fde1a23e647cd17c601400ab708b9c5c064d5bee33d18ee368fc3\"},{\"name\":\"RDC-Tools-2.0.3-macos-x64.app.tar.gz.json\",\"size\":232,\"sha256\":\"7499ffa391bf6f19e027df85830dc7550c5f728e5e0fe291cb3e25a2afb9e187\"},{\"name\":\"RDC-Tools-2.0.3-macos-x64.dmg\",\"size\":55258554,\"sha256\":\"97891f28ae356f104d7047dfa61b987a312d607035333ce9310113db3f4bd917\"},{\"name\":\"RDC-Tools-2.0.3-macos-x64.dmg.sha256\",\"size\":96,\"sha256\":\"7efde6cba38107089af2d85f0757ff9bea2258d3311511aecd722188972e63fd\"},{\"name\":\"RDC-Tools-2.0.3-macos-x64.zip\",\"size\":51019361,\"sha256\":\"4e5086874885d8f5661d362e2cfa30d588ccce616168e51387988d8bb4287e5f\"},{\"name\":\"RDC-Tools-2.0.3-macos-x64.zip.sha256\",\"size\":96,\"sha256\":\"df97b0234e431724f229165d8bc955d22f5294b623bf6e822f2f5795ea48c072\"},{\"name\":\"RDC-GPT-Importer-0.3.1.zip\",\"size\":26574,\"sha256\":\"3988b59cf5fdebf3be264f33b3b94ffacc2b81494b4a0b61aedcdb0a17e892e8\"},{\"name\":\"RDC-GPT-Importer-0.3.1.zip.sha256\",\"size\":93,\"sha256\":\"0fccda5e5b4038d64854cfbd58177b20f07c9a8315c265253f183cc2ed4a471b\"},{\"name\":\"RDC-2.0.3-01-Overview-light-1180.png\",\"size\":244603,\"sha256\":\"b1a363938f5ab87ec5b880169a409754789f877d18bb6bc10f7efb00913a6eae\"},{\"name\":\"RDC-2.0.3-02-Accounts-dark-1180.png\",\"size\":195022,\"sha256\":\"e914d07512e62a8e69233f272ec3e64da8527d344f09ce5e196e2cc573a3b1ea\"},{\"name\":\"RDC-2.0.3-04-Settings-light-1180.png\",\"size\":231240,\"sha256\":\"82f97a457cbb8987efdc003eea62edcf0fa7994c2670807f97f8af18e53ad765\"},{\"name\":\"RDC-2.0.3-11-Devices-light-1180.png\",\"size\":174181,\"sha256\":\"d755380c29fb27b64b1fc49c73b129beb03e91da10c08a26905496014f4abe14\"},{\"name\":\"RDC-2.0.3-12-Relations-light-1180.png\",\"size\":191027,\"sha256\":\"28c1a8d4ca56bbd120813fa164858a7c6b158a5b795441f4535e7fdedc9e63c3\"},{\"name\":\"RDC-Tools-2.0.3-macos-arm64.app.tar.gz.sig\",\"size\":89,\"sha256\":\"46e82c6c0de7959f1fa2e74c9e31feeb8ed260ac693e6585fd4c9165bf2240e7\"},{\"name\":\"RDC-Tools-2.0.3-macos-x64.app.tar.gz.sig\",\"size\":89,\"sha256\":\"3bfc648cb2c9deeb1c273f45ab445572d2cfe81babf64db9cdcfe1c23051dc5a\"}]")
signatures=json.loads("{\"arm64\":\"ujPw8HStlH4CYcgPTUo+Siw+6vSF1+qbaXB7KwlPTy076u7ljSmEReyHkBxKfuII5y9+zC0QlRgbt5t2toz8AA==\",\"x64\":\"zVAmDCl8kVHF6wvDU8gfUCv/dyQLtayDpE0o0NsPwF4HFxIELOF1WCQ8h3Kskk7RDEDXKzbfsTAy4S4kjXdNBA==\"}")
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
        assert n.startswith('RDC-2.0.3-')
        shutil.copy2(Path('ci/ui-preview-demo')/('RDC-RC15-'+n.removeprefix('RDC-2.0.3-')),dest)
    else:
        arch='windows' if '-windows-' in n else 'arm64' if '-arm64.' in n else 'x64'
        shutil.copy2(Path('ci')/dirs[arch]/n,dest)
    assert dest.stat().st_size==row['size'] and sha(dest)==row['sha256'],n
for arch in ('arm64','x64'):
    pkg=out/f'RDC-Tools-2.0.3-macos-{arch}.app.tar.gz'
    raw=Path(str(pkg)+'.json').read_bytes();sig=Path(str(pkg)+'.sig').read_bytes().strip()
    assert make_manifest(pkg,'2.0.3',arch)==raw
    verify_manifest(raw,sig,'2.0.3',arch,PUBLIC_KEY)
for sumfile in out.glob('*.sha256'):
    p=out/sumfile.name[:-7]
    assert sha(p)==sumfile.read_text().split()[0].lower(),p.name
files=sorted(out.iterdir())
assert len(files)==25 and {p.name for p in files}=={r['name'] for r in expected}
print('Verified all 25 release assets; creating draft',flush=True)
subprocess.run(['gh','release','create',TAG,'--repo',REPO,'--target',SHA,'--draft','--title','RDC Tools 2.0.3','--notes-file','.release-2.0.3/notes.md']+[str(p) for p in files],check=True)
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
