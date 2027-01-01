"""Offline maintainer signing. Read the Ed25519 secret from stdin, never print it."""
import argparse
import base64
import json
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from cryptography.hazmat.primitives import serialization
from rdc_mac_update import PUBLIC_KEY,make_manifest,verify_manifest

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("package",type=Path)
    args=parser.parse_args()
    package=args.package.resolve(strict=True)
    manifest=Path(str(package)+".json")
    raw=manifest.read_bytes()
    data=json.loads(raw)
    if make_manifest(package,data["version"],data["arch"])!=raw:
        raise ValueError("Manifest does not match package.")
    secret=sys.stdin.buffer.read(8193)
    if len(secret)>8192:raise ValueError("Invalid signing key")
    private=serialization.load_pem_private_key(secret,password=None)
    sig=base64.b64encode(private.sign(raw))
    verify_manifest(raw,sig,data["version"],data["arch"],PUBLIC_KEY)
    path=Path(str(package)+".sig")
    with path.open("xb") as f:f.write(sig+b"\n")
    print("Signed and verified:",package.name)
if __name__=="__main__":main()
