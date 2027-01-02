"""Windows current-user DPAPI vault for large OAuth grants.

The Win32 Generic Credential store limits each blob to 2560 bytes, which
can be smaller than a complete OAuth token/client registration. This vault
uses Windows DPAPI to encrypt the entire grant before writing any bytes.
No plaintext fallback, machine-wide protection, or external credentials.
"""
from __future__ import annotations

import ctypes
import hashlib
import json
import os
from pathlib import Path
import tempfile

_SERVICE = b"RDC Tools official quota grant v1\x00"
_UI_FORBIDDEN = 0x1
_MAX_PLAINTEXT = 1024 * 1024


class _Blob(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint32), ("data", ctypes.POINTER(ctypes.c_ubyte))]


def _input_blob(value):
    buf = (ctypes.c_ubyte * len(value)).from_buffer_copy(value)
    return _Blob(len(value), ctypes.cast(buf, ctypes.POINTER(ctypes.c_ubyte))), buf


def _crypt(value: bytes, entropy: bytes, decrypt: bool = False) -> bytes:
    """Call Windows DPAPI in current-user/noninteractive mode."""
    source, source_buf = _input_blob(value)
    salt, salt_buf = _input_blob(entropy)
    output = _Blob()
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    local_free = kernel32.LocalFree
    local_free.argtypes = [ctypes.c_void_p]
    local_free.restype = ctypes.c_void_p
    if decrypt:
        operation = crypt32.CryptUnprotectData
        operation.argtypes = [ctypes.POINTER(_Blob), ctypes.c_void_p, ctypes.POINTER(_Blob),
                              ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32,
                              ctypes.POINTER(_Blob)]
        description = None
    else:
        operation = crypt32.CryptProtectData
        operation.argtypes = [ctypes.POINTER(_Blob), ctypes.c_wchar_p, ctypes.POINTER(_Blob),
                              ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32,
                              ctypes.POINTER(_Blob)]
        description = "RDC Tools OAuth grant"
    operation.restype = ctypes.c_int
    try:
        if not operation(ctypes.byref(source), description, ctypes.byref(salt),
                         None, None, _UI_FORBIDDEN, ctypes.byref(output)):
            raise OSError(ctypes.get_last_error(), "Windows DPAPI operation failed")
        if not output.data or not output.size:
            raise OSError("Windows DPAPI returned an empty blob")
        return ctypes.string_at(output.data, output.size)
    finally:
        ctypes.memset(source_buf, 0, len(value))
        ctypes.memset(salt_buf, 0, len(entropy))
        if output.data:
            if decrypt:
                ctypes.memset(output.data, 0, output.size)
            local_free(output.data)


class WindowsDPAPIVault:
    def __init__(self, directory=None, protector=None):
        local_dir = os.environ.get("LOCALAPPDATA")
        base = Path(local_dir) if local_dir else Path.home() / "AppData" / "Local"
        self.directory = Path(directory) if directory is not None else base / "RDC Tools" / "quota-vault"
        self._crypt = _crypt if protector is None else protector

    @staticmethod
    def _key(account):
        canonical = account.strip().casefold()
        if not canonical or "@" not in canonical:
            raise ValueError("Invalid account")
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def _record(self, account):
        key = self._key(account)
        return self.directory / (key + ".dpapi"), _SERVICE + key.encode("ascii")

    def read(self, account):
        path, entropy = self._record(account)
        try:
            encrypted = path.read_bytes()
        except FileNotFoundError:
            return None
        if not encrypted or len(encrypted) > _MAX_PLAINTEXT * 2:
            raise ValueError("Invalid encrypted grant length")
        plain = self._crypt(encrypted, entropy, True)
        data = json.loads(plain.decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("Invalid grant structure")
        return data

    def write(self, account, data):
        if not isinstance(data, dict):
            raise ValueError("Invalid grant structure")
        path, entropy = self._record(account)
        plain = json.dumps(data, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
        if len(plain) > _MAX_PLAINTEXT:
            raise ValueError("Grant exceeds supported size")
        encrypted = self._crypt(plain, entropy, False)
        # Encryption and decryption must both succeed before replacing a grant.
        if not encrypted or encrypted == plain or self._crypt(encrypted, entropy, True) != plain:
            raise OSError("Windows DPAPI roundtrip failed")
        self.directory.mkdir(parents=True, exist_ok=True)
        tmp = None
        try:
            with tempfile.NamedTemporaryFile(mode="wb", dir=self.directory,
                                             prefix=path.stem + ".", suffix=".tmp", delete=False) as f:
                tmp = Path(f.name)
                f.write(encrypted)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, path)
            tmp = None
        finally:
            if tmp is not None:
                tmp.unlink(missing_ok=True)

    def delete(self, account):
        path, _ = self._record(account)
        path.unlink(missing_ok=True)
