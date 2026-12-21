import socket

from goveehome.config import Config
from goveehome.manager import DeviceManager
from goveehome.models import Device
from goveehome.protocol import lan

from test_manager_engine import RecordingLan, make_manager


def neighbour_and_mine(m):
    m._on_lan_scan({"ip": "10.0.0.5", "device": "NB:01", "sku": "H6199"})
    m._on_lan_scan({"ip": "10.0.0.6", "device": "MY:01", "sku": "H6199"})
    m.lan.calls.clear()
    return m.get("NB:01"), m.get("MY:01")


def test_blocked_light_disappears_and_stays_away(tmp_path):
    m = make_manager(tmp_path)
    events = []
    m.subscribe(lambda e, d, msg: events.append(e))
    neighbour, mine = neighbour_and_mine(m)
    m.save_group("Room", ["NB:01", "MY:01"])
    m.block(neighbour)
    assert "removed" in events
    assert m.get("NB:01") is None and m.get("MY:01") is mine
    assert m.groups()[0]["members"] == ["MY:01"]
    # it answers the next search: ignored, nothing sent back
    m._on_lan_scan({"ip": "10.0.0.5", "device": "NB:01", "sku": "H6199"})
    assert m.get("NB:01") is None
    assert m.lan.calls == []


def test_nothing_is_sent_to_a_blocked_light(tmp_path):
    m = make_manager(tmp_path)
    neighbour, mine = neighbour_and_mine(m)
    neighbour.cloud = True
    m.block(neighbour)
    # an old reference (a running light show, a schedule) still can't reach it
    m.set_power(neighbour, True)
    m.set_color(neighbour, (255, 0, 0))
    m.stream(neighbour, [(255, 0, 0)])
    m.stream_plain(neighbour, (255, 0, 0), 50)
    m.stream_stop(neighbour)
    m.refresh(neighbour)
    assert m.paint_segments(neighbour, [(255, 0, 0)] * 10) is False
    assert m.lan.calls == []
    m.set_color(mine, (0, 0, 255))
    assert m.lan.calls and all(c[1] == "10.0.0.6" for c in m.lan.calls if len(c) > 1)


def test_block_survives_a_restart_and_follows_new_address(tmp_path):
    m = make_manager(tmp_path)
    neighbour, _ = neighbour_and_mine(m)
    m.block(neighbour)
    m2 = DeviceManager(Config(tmp_path / "c.json"))
    m2.lan = RecordingLan()
    assert m2.get("NB:01") is None and m2.get("MY:01") is not None
    m2._on_lan_scan({"ip": "10.0.0.9", "device": "NB:01", "sku": "H6199"})
    assert m2.get("NB:01") is None
    assert m2.blocked()[0]["ip"] == "10.0.0.9"
    assert m2._ip_blocked("10.0.0.9")


def test_address_guard_lets_your_own_light_through(tmp_path):
    m = make_manager(tmp_path)
    neighbour, _ = neighbour_and_mine(m)
    m.block(neighbour)
    assert m._ip_blocked("10.0.0.5")
    # the router later gives that address to one of your lights
    m.devices["MY:02"] = Device("MY:02", ip="10.0.0.5")
    assert not m._ip_blocked("10.0.0.5")


def test_unblock(tmp_path):
    m = make_manager(tmp_path)
    neighbour, _ = neighbour_and_mine(m)
    m.block(neighbour)
    m.unblock("NB:01")
    assert m.blocked() == []
    m._on_lan_scan({"ip": "10.0.0.5", "device": "NB:01", "sku": "H6199"})
    assert m.get("NB:01") is not None


def test_cloud_and_bluetooth_discovery_skip_blocked(tmp_path):
    m = make_manager(tmp_path)
    m.config.set("blocked_devices", [{"id": "NB:01", "ble_address": "AA:BB:CC:DD:EE:FF"}])

    class Cloud:
        def list_devices(self):
            return [{"device": "NB:01", "sku": "H6199", "deviceName": "Neighbour"},
                    {"device": "MY:01", "sku": "H6199", "deviceName": "Mine"}]

        def get_state(self, sku, did):
            return {}
    m.cloud = Cloud()
    m._discover_cloud()
    assert m.get("NB:01") is None and m.get("MY:01") is not None

    m.ble.scan = lambda: [("AA:BB:CC:DD:EE:FF", "ihoment_H6199_EEFF"), ("11:22:33:44:55:66", "ihoment_H6199_5566")]
    m._discover_ble()
    assert m.get("ble:AA:BB:CC:DD:EE:FF") is None
    assert m.get("ble:11:22:33:44:55:66") is not None


def test_lan_client_drops_packets_for_blocked_addresses():
    client = lan.LanClient()
    sent = []
    client._send = lambda payload, address: sent.append(address)
    client.blocked = lambda ip: ip == "10.0.0.5"
    client.color("10.0.0.5", (1, 2, 3))
    client.scan(["10.0.0.5", "10.0.0.7"])
    client.color("10.0.0.7", (1, 2, 3))
    assert ("10.0.0.5", lan.CONTROL_PORT) not in sent
    assert ("10.0.0.5", lan.SCAN_PORT) not in sent
    assert ("10.0.0.7", lan.SCAN_PORT) in sent and ("10.0.0.7", lan.CONTROL_PORT) in sent
