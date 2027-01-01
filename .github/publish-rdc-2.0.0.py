import hashlib, json, os, pathlib, shutil, subprocess, zipfile
P=pathlib.Path("release-files")
P.mkdir(exist_ok=True)
artifacts=[{"id":18381795415,"name":"ui-preview-demo","sha256":"8d9993c9747dbe4adc661c25ff70faf3ab6a28840eb280f6367dbb58c706e213"},{"id":18381171731,"name":"package-macos-15","sha256":"2b0e15e9b862cfc068cdc195fa1c50a650698ed25432a4339236ed3dc296cc92"},{"id":18381138227,"name":"package-macos-15-intel","sha256":"75646c2a4473e981bd92f45e9fdbbe1dda563eb0e032181501650825c922ed2d"},{"id":18380274312,"name":"browser-importer","sha256":"44817d16ff01f89a0613b8eebc18c1e5204657e6af7eca2905d59be6d59ac7d9"},{"id":18380059184,"name":"package-windows-latest","sha256":"17413f67649e96fc4b9f93da40ff1c1c2502cfc670def1e5a59ccdf945cc1168"}]
screens=["RDC-RC15-01-Overview-light-1180.png","RDC-RC15-02-Accounts-dark-1180.png","RDC-RC15-11-Devices-light-1180.png","RDC-RC15-12-Relations-light-1180.png","RDC-RC15-04-Settings-light-1180.png"]
def digest(p):
    with p.open("rb") as f: return hashlib.file_digest(f,"sha256").hexdigest()
def fetch(item):
    z=pathlib.Path(f'{item["id"]}.zip')
    subprocess.run(["curl","-fLsS","--retry","3","-H",f'Authorization: Bearer {os.environ["GH_TOKEN"]}',"-H","Accept: application/vnd.github+json",f'https://api.github.com/repos/rizetngan/rdc-tools/actions/artifacts/{item["id"]}/zip',"-o",str(z)],check=True)
    assert digest(z)==item["sha256"], "Artifact SHA mismatch"
    return z
expected_map={
"package-windows-latest":["RDC-Tools-2.0.0-windows-x64-setup.exe","RDC-Tools-2.0.0-windows-x64.zip"],
"package-macos-15":["RDC-Tools-2.0.0-macos-arm64.dmg","RDC-Tools-2.0.0-macos-arm64.zip"],
"package-macos-15-intel":["RDC-Tools-2.0.0-macos-x64.dmg","RDC-Tools-2.0.0-macos-x64.zip"],
"browser-importer":["RDC-GPT-Importer-0.3.0.zip"]}
for item in artifacts:
    name=item["name"]
    with zipfile.ZipFile(fetch(item)) as archive:
        assert archive.testzip() is None
        if name=="ui-preview-demo":
            for n in screens:
                assert n in archive.namelist()
                p=P/n.replace("RDC-RC15-", "RDC-2.0.0-")
                with archive.open(n) as source, p.open("wb") as dest: shutil.copyfileobj(source,dest)
            continue
        expected=expected_map[name]
        assert sorted(archive.namelist())==sorted(expected+[e+".sha256" for e in expected]), (name,archive.namelist())
        for n in expected:
            for entry in (n,n+".sha256"):
                with archive.open(entry) as source, (P/entry).open("wb") as dest: shutil.copyfileobj(source,dest)
            actual=digest(P/n)
            assert (P/(n+".sha256")).read_text().split()[0].lower()==actual
            print("Verified",n,actual)
assert digest(P/"RDC-Tools-2.0.0-windows-x64-setup.exe")=="2ee30a2a47cc78ced57778a822028e1b44b3487c846e2e320998304ccc1b0562"
assert digest(P/"RDC-Tools-2.0.0-windows-x64.zip")=="f941b76d821d219663f0b2e42312eb46f909566335da909219a32387ad2a2741"
print("All verified assets:",len(list(P.iterdir())))
