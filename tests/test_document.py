import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT))
import document as d

A = "hostname SW-1\nvlan 10\n name STAFF\ninterface GigabitEthernet0/1\n description P2P TO SW-2 G0/2\n ip address 10.0.0.1 255.255.255.252\n"
B = "hostname SW-2\ninterface GigabitEthernet0/2\n description P2P TO SW-1 G0/1\n ip address 10.0.0.2 255.255.255.252\n"


def facts(*texts):
    return {f["hostname"]: f for f in map(d.parse, texts)}


def test_clean_pair():
    f = facts(A, B)
    assert d.problems(f) == [] and len(d.links(f)) == 1


@pytest.mark.parametrize("a,b,expect", [
    (A, B.replace("10.0.0.2 ", "10.0.0.1 "), "used twice"),
    (A, B.replace("TO SW-1 G0/1", "SPARE"), "does not agree"),
    (A + "interface GigabitEthernet0/5\n switchport access vlan 77\n", B, "VLAN 77"),
])
def test_problems_are_found(a, b, expect):
    assert any(expect in p for p in d.problems(facts(a, b)))


def test_whole_sample_network():
    f, failed = d.collect(d.saved_hosts(ROOT / "sample-configs"), d.read_saved)
    assert len(f) == 12 and not failed
    assert d.problems(f) == [] and len(d.links(f)) == 20
    text = d.report(f)
    assert "| 10.10.255.0/30 | 10.10.255.1 | EDGE-R1 | G0/0/1 |" in text
    assert "LabOnly" not in text, "secrets must never reach the documentation"


def test_one_bad_device_does_not_stop_the_rest(tmp_path):
    (tmp_path / "a.cfg").write_text(A)
    (tmp_path / "b.cfg").write_bytes(b"\xff\xfe\xff")
    f, failed = d.collect(d.saved_hosts(tmp_path), d.read_saved)
    assert list(f) == ["SW-1"] and failed == ["b"]
