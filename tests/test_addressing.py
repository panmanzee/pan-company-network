import pathlib, sys, yaml
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "scripts"))
from check_addressing import problems

def load(): return yaml.safe_load((pathlib.Path(__file__).parent.parent / "data/addressing.yml").read_text())

def test_real_file_clean(): assert problems(load()) == []

def test_overlap_detected():
    d = load(); d["sites"]["branch"]["vlans"][10]["net"] = "10.10.10.0/24"
    assert any("overlap" in e or "outside" in e for e in problems(d))

def test_bad_link_ip():
    d = load(); d["links"]["hq_isp"]["b"]["ip"] = "192.0.2.50"
    assert any("outside" in e for e in problems(d))
