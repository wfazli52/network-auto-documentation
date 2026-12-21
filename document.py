"""Turn device configs into network documentation: a diagram, an address table and a list of problems.

  python document.py                      use the saved configs in sample-configs/
  python document.py --configs my-folder  use your own saved configs
  python document.py --live hosts.yaml    log in to real devices (read only)
"""
import argparse
import os
import re
from collections import defaultdict
from ipaddress import ip_interface
from pathlib import Path

from nornir.core import Nornir
from nornir.core.configuration import Config
from nornir.core.inventory import Defaults, Groups, Host, Hosts, Inventory
from nornir.core.task import Result
from nornir.plugins.runners import ThreadedRunner

HERE = Path(__file__).parent
SHORT = {"GigabitEthernet": "G", "FastEthernet": "F", "TenGigabitEthernet": "T", "Port-channel": "Po"}
LINK = re.compile(r"\b([A-Z][\w-]*\d) ([A-Z][a-z]?\d[\d/]*)$")  # "... CORE-SW1 G1/0/3" at the end


def short(name):
    for long, s in SHORT.items():
        name = name.replace(long, s)
    return name


def parse(text):
    """Pull the facts we document out of one IOS running-config."""
    facts = {"hostname": None, "vlans": {}, "interfaces": {}}
    current = vlan = None
    for raw in text.splitlines():
        line = raw.strip()
        if not raw.startswith(" "):
            current = vlan = None
            if line.startswith("hostname "):
                facts["hostname"] = line.split()[1]
            elif re.fullmatch(r"vlan \d+", line):
                vlan = int(line.split()[1])
                facts["vlans"][vlan] = ""
            elif line.startswith("interface ") and " range " not in line:
                current = {"description": "", "ip": None, "vlan": None, "trunk": False, "shutdown": False}
                facts["interfaces"][line.split(None, 1)[1]] = current
        elif vlan is not None and line.startswith("name "):
            facts["vlans"][vlan] = line[5:]
        elif current is not None:
            if line.startswith("description "):
                current["description"] = line[12:]
            elif m := re.match(r"ip address (\d\S+) (\d\S+)$", line):
                current["ip"] = ip_interface(f"{m[1]}/{m[2]}")
            elif line.startswith("switchport access vlan "):
                current["vlan"] = int(line.split()[-1])
            elif line == "switchport mode trunk":
                current["trunk"] = True
            elif line == "shutdown":
                current["shutdown"] = True
    return facts


def read_saved(task):
    return Result(host=task.host, result=parse(Path(task.host["file"]).read_text(encoding="utf-8")))


def read_live(task):
    from nornir_netmiko.tasks import netmiko_send_command
    r = task.run(netmiko_send_command, command_string="show running-config")
    return Result(host=task.host, result=parse(r.result))


def make_nornir(hosts):
    inventory = Inventory(hosts=hosts, groups=Groups(), defaults=Defaults())
    return Nornir(inventory=inventory, runner=ThreadedRunner(num_workers=20), config=Config())


def saved_hosts(folder):
    files = sorted(Path(folder).glob("*.cfg"))
    if not files:
        raise SystemExit(f"No .cfg files in {folder}")
    return Hosts({f.stem: Host(name=f.stem, data={"file": str(f)}) for f in files})


def live_hosts(path):
    import yaml
    user, password = os.environ.get("NET_USER"), os.environ.get("NET_PASSWORD")
    if not (user and password):
        raise SystemExit("Set NET_USER and NET_PASSWORD first. Passwords never go in a file.")
    entries = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    return Hosts({n: Host(name=n, hostname=e["address"], username=user, password=password,
                          platform=e.get("platform", "cisco_ios")) for n, e in entries.items()})


def collect(hosts, task):
    results = make_nornir(hosts).run(task=task)
    facts, failed = {}, []
    for name, r in results.items():
        if r.failed:
            failed.append(name)
        else:
            facts[r[0].result["hostname"] or name] = r[0].result
    return dict(sorted(facts.items())), sorted(failed)


def links(facts):
    """Links claimed by descriptions that end like 'CORE-SW1 G1/0/3'. Key is the unordered pair of ends."""
    found = defaultdict(set)
    for dev, f in facts.items():
        for name, i in f["interfaces"].items():
            m = LINK.search(i["description"])
            if m and not i["shutdown"]:
                found[frozenset([(dev, short(name)), (m[1], m[2])])].add(dev)
    return found


def problems(facts, failed=()):
    out = [f"{d}: could not be read" for d in failed]
    seen = defaultdict(list)
    for dev, f in facts.items():
        for name, i in f["interfaces"].items():
            if i["ip"]:
                seen[i["ip"].ip].append(f"{dev} {short(name)}")
            if i["vlan"] and i["vlan"] not in f["vlans"]:
                out.append(f"{dev} {short(name)}: uses VLAN {i['vlan']}, which is not defined on this switch")
    out += [f"{ip} is used twice: {', '.join(w)}" for ip, w in sorted(seen.items()) if len(w) > 1]
    for ends, claimed_by in links(facts).items():
        for dev, port in sorted(ends):
            if dev in facts and dev not in claimed_by:
                other = next(e for e in ends if e != (dev, port))
                out.append(f"{other[0]} {other[1]} says it connects to {dev} {port}, but {dev} does not agree")
    return out


def report(facts, failed=()):
    node = lambda d: re.sub(r"\W", "_", d)
    o = ["# Network documentation", "", f"{len(facts)} devices. Generated from device configs, so do not edit by hand.",
         "", "## Diagram", "", "```mermaid", "graph TD"]
    for ends in sorted(links(facts), key=sorted):
        a, b = sorted(ends)
        o.append(f'  {node(a[0])}["{a[0]}"] ---|"{a[1]} to {b[1]}"| {node(b[0])}["{b[0]}"]')
    o += ["```", "", "## Problems found", ""]
    o += [f"- {p}" for p in problems(facts, failed)] or ["None."]
    o += ["", "## IP addresses", "", "| Network | Address | Device | Interface | Description |", "|---|---|---|---|---|"]
    rows = [(i["ip"], d, n, i["description"]) for d, f in facts.items() for n, i in f["interfaces"].items() if i["ip"]]
    o += [f"| {ip.network} | {ip.ip} | {d} | {short(n)} | {t} |" for ip, d, n, t in sorted(rows, key=lambda r: r[0].ip)]
    vlans = defaultdict(lambda: defaultdict(list))
    for d, f in facts.items():
        for v, name in f["vlans"].items():
            vlans[v][name].append(d)
    o += ["", "## VLANs", "", "| VLAN | Name | Devices |", "|---|---|---|"]
    o += [f"| {v} | {n or '(no name)'} | {', '.join(ds)} |" for v in sorted(vlans) for n, ds in vlans[v].items()]
    return "\n".join(o) + "\n"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--configs", default=HERE / "sample-configs")
    p.add_argument("--live", metavar="HOSTS.YAML")
    p.add_argument("--out", default=HERE / "NETWORK.md")
    a = p.parse_args()
    facts, failed = collect(live_hosts(a.live), read_live) if a.live else collect(saved_hosts(a.configs), read_saved)
    Path(a.out).write_text(report(facts, failed), encoding="utf-8")
    print(f"Wrote {a.out}: {len(facts)} devices, {len(links(facts))} links, {len(problems(facts, failed))} problems")


if __name__ == "__main__":
    main()
