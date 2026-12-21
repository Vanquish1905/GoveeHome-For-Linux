"""Starting with the computer, one running copy, and finding lights on PCs
with several network adapters."""

import socket
import sys
import threading

import pytest

import goveehome.__main__ as entry
from goveehome import single_instance
from goveehome.protocol import lan


def _route(monkeypatch, argv):
    called = []
    monkeypatch.setattr(sys, "argv", ["goveehome", *argv])
    import goveehome.cli
    import goveehome.ui.app

    monkeypatch.setattr(goveehome.cli, "main", lambda: called.append("cli") or 0)
    monkeypatch.setattr(goveehome.ui.app, "main", lambda: called.append("gui") or 0)
    entry.main()
    return called


def test_background_start_opens_the_app(monkeypatch):
    pytest.importorskip("gi")
    assert _route(monkeypatch, ["--background"]) == ["gui"]
    assert _route(monkeypatch, []) == ["gui"]


def test_commands_still_go_to_the_cli(monkeypatch):
    pytest.importorskip("gi")
    assert _route(monkeypatch, ["list"]) == ["cli"]


def test_second_start_shows_the_first_window(monkeypatch):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        free = probe.getsockname()[1]
    monkeypatch.setattr(single_instance, "port", lambda: free)
    assert not single_instance.ask_running_copy()

    shown = threading.Event()
    listener = single_instance.Listener(shown.set)
    assert listener.start()
    try:
        assert not single_instance.Listener(lambda: None).start()
        assert single_instance.ask_running_copy()
        assert shown.wait(2)
    finally:
        listener.stop()


def test_port_is_stable_and_in_range():
    assert single_instance.port() == single_instance.port()
    assert 47000 <= single_instance.port() < 49000


def test_local_addresses_skip_loopback_and_link_local(monkeypatch):
    infos = [(socket.AF_INET, socket.SOCK_DGRAM, 0, "", (a, 0))
             for a in ("127.0.0.1", "169.254.3.4", "192.168.1.20", "10.0.0.5", "192.168.1.20")]
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: infos)
    found = lan.local_addresses()
    assert found[:2] == ["192.168.1.20", "10.0.0.5"]
    assert not any(a.startswith(("127.", "169.254.")) for a in found)


def test_scan_asks_on_every_adapter(monkeypatch):
    client = lan.LanClient.__new__(lan.LanClient)
    client.blocked = None
    sent, via = [], []
    monkeypatch.setattr(lan, "local_addresses", lambda: ["192.168.1.20", "10.0.0.5"])
    client._send = lambda payload, addr: sent.append(addr)
    client._send_from = lambda payload, iface: via.append(iface)
    client.scan(["192.168.1.50"])
    assert (lan.MULTICAST_GROUP, lan.SCAN_PORT) in sent
    assert ("192.168.1.50", lan.SCAN_PORT) in sent
    assert via == ["192.168.1.20", "10.0.0.5"]
