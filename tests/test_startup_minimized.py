import unittest
from rdc_startup import hide_on_login

class StartupMinimizedTests(unittest.TestCase):
    def test_legacy_and_manual_launch(self):
        self.assertTrue(hide_on_login(True, {}))
        self.assertFalse(hide_on_login(False, {}))
        self.assertFalse(hide_on_login(False, {"startup_minimized":True}))
    def test_login_toggle(self):
        self.assertTrue(hide_on_login(True, {"startup_minimized":True}))
        self.assertFalse(hide_on_login(True, {"startup_minimized":False}))
        self.assertFalse(hide_on_login(False, {"startup_minimized":False}))


class StartupGateTests(unittest.TestCase):
    def test_exact_interface_and_port(self):
        from rdc_startup import StartupNetworkGate
        from types import SimpleNamespace
        from unittest.mock import patch
        with patch("psutil.net_if_stats",return_value={"other":SimpleNamespace(isup=True)}), patch("socket.create_connection") as tcp:
            self.assertEqual(StartupNetworkGate.local_ready(),(False,"tun"))
            tcp.assert_not_called()
        with patch("psutil.net_if_stats",return_value={"singbox_tun":SimpleNamespace(isup=True)}), patch("socket.create_connection",side_effect=OSError):
            self.assertEqual(StartupNetworkGate.local_ready(),(False,"port"))
        with patch("psutil.net_if_stats",return_value={"SINGBOX_TUN":SimpleNamespace(isup=True)}), patch("socket.create_connection") as tcp:
            self.assertEqual(StartupNetworkGate.local_ready(),(True,""))
            tcp.assert_called_once_with(("127.0.0.1",10808),timeout=1)

    def test_backoff_uses_exact_200_and_resets_on_success(self):
        from rdc_startup import StartupNetworkGate
        from unittest.mock import Mock
        gate=StartupNetworkGate();gate.local_ready=Mock(return_value=(False,"tun"))
        probe=Mock(return_value=200)
        self.assertFalse(gate.allow(0,probe));self.assertEqual(gate.next_check,5)
        self.assertFalse(gate.allow(2,probe));gate.local_ready.assert_called_once()
        probe.assert_not_called()
        gate.local_ready.return_value=(True,"")
        probe.return_value=302
        self.assertFalse(gate.allow(5,probe));self.assertEqual(gate.next_check,15)
        probe.return_value=200
        self.assertFalse(gate.allow(14,probe))
        self.assertTrue(gate.allow(15,probe));self.assertFalse(gate.waiting);self.assertEqual(gate.failures,0)
