"""Synthetic credentials only; native DPAPI assertions run on Windows."""
import hashlib
import hmac
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from rdc_dpapi import WindowsDPAPIVault
from rdc_quota import NativeVault, QuotaManager


def fake_protector(value, entropy, decrypt=False):
    """Authenticated fixture for file/atomicity logic; not production encryption."""
    key = hashlib.sha256(b"fixture-only" + entropy).digest()
    if decrypt:
        tag, payload = value[:32], value[32:]
        if not hmac.compare_digest(tag, hmac.digest(key, payload, "sha256")):
            raise OSError("synthetic wrong account")
        return bytes(x ^ key[i % len(key)] for i, x in enumerate(payload))
    payload = bytes(x ^ key[i % len(key)] for i, x in enumerate(value))
    return hmac.digest(key, payload, "sha256") + payload


class VaultTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name)
        self.vault = WindowsDPAPIVault(self.path, fake_protector)
        self.a, self.b = "alpha@example.test", "beta@example.test"
        self.grant = {"tokens": {"access_token": "synthetic-access-" + "a" * 6500,
                                  "refresh_token": "synthetic-refresh-" + "b" * 6500},
                      "client_info": {"client_id": "fixture"}}

    def tearDown(self):
        self.tmp.cleanup()

    def test_large_record_reopened_without_plaintext(self):
        self.vault.write(self.a, self.grant)
        new_vault = WindowsDPAPIVault(self.path, fake_protector)
        self.assertEqual(new_vault.read(self.a), self.grant)
        self.assertIsNone(new_vault.read(self.b))
        files = list(self.path.iterdir())
        self.assertEqual(len(files), 1)
        self.assertNotIn(b"synthetic-access-", files[0].read_bytes())
        self.assertNotIn(b"synthetic-refresh-", files[0].read_bytes())

    def test_account_identity_binding_rejects_swapped_file(self):
        self.vault.write(self.a, self.grant)
        a, _ = self.vault._record(self.a)
        b, _ = self.vault._record(self.b)
        b.write_bytes(a.read_bytes())
        with self.assertRaises(OSError):
            self.vault.read(self.b)

    def test_failed_replace_keeps_existing_token_and_no_temp_file(self):
        self.vault.write(self.a, self.grant)
        with patch("rdc_dpapi.os.replace", side_effect=PermissionError("fixture")):
            with self.assertRaises(PermissionError):
                self.vault.write(self.a, {"tokens": {"access_token": "rotation"}})
        self.assertEqual(self.vault.read(self.a), self.grant)
        self.assertEqual(len(list(self.path.iterdir())), 1)

    def test_delete_only_target_and_rotation(self):
        self.vault.write(self.a, self.grant)
        self.vault.write(self.b, {"b": True})
        self.vault.write(self.a, {"rotated": True})
        self.assertEqual(self.vault.read(self.a), {"rotated": True})
        self.vault.delete(self.a)
        self.assertIsNone(self.vault.read(self.a))
        self.assertEqual(self.vault.read(self.b), {"b": True})

    def test_native_vault_windows_uses_dpapi_and_legacy_read_only(self):
        native = NativeVault(self.vault)
        old = Mock()
        old.get_password.return_value = '{"legacy":true}'
        with patch.object(native, "_windows", return_value=self.vault), patch.object(native, "_backend", return_value=old):
            self.assertEqual(native.read(self.a), {"legacy": True})
            native.write(self.a, self.grant)
            self.assertEqual(native.read(self.a), self.grant)
            old.set_password.assert_not_called()
            native.delete(self.a)
            old.delete_password.assert_called_once()
            self.assertIsNone(self.vault.read(self.a))

    def test_quota_refresh_grant_survives_new_manager(self):
        calls = []
        async def query(account, stored, interactive):
            calls.append((stored is not None, interactive))
            return {"official_ok": True, "account": account, "remaining_percent": 19}, self.grant
        first = QuotaManager(vault=self.vault, query=query)
        self.assertTrue(first.refresh(self.a, True)["official_ok"])
        second = QuotaManager(vault=WindowsDPAPIVault(self.path, fake_protector), query=query)
        self.assertTrue(second.refresh(self.a, False)["official_ok"])
        self.assertEqual(calls, [(False, True), (True, False)])


@unittest.skipUnless(sys.platform == "win32", "native Windows DPAPI integration")
class NativeDPAPITests(unittest.TestCase):
    def test_native_large_encrypted_grant(self):
        with tempfile.TemporaryDirectory() as directory:
            vault = WindowsDPAPIVault(directory)
            account, wrong = "native-test@example.test", "wrong@example.test"
            fake = {"access_token": "synthetic-test-" + ("x" * 15000), "refresh_token": "fake"}
            vault.write(account, fake)
            self.assertEqual(WindowsDPAPIVault(directory).read(account), fake)
            path, _ = vault._record(account)
            wrong_path, _ = vault._record(wrong)
            self.assertNotIn(b"synthetic-test-", path.read_bytes())
            wrong_path.write_bytes(path.read_bytes())
            with self.assertRaises(OSError):
                vault.read(wrong)
            vault.delete(account)
            self.assertIsNone(vault.read(account))
