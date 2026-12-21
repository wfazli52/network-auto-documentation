# Automatic network documentation

Reads device configs and writes a diagram, an address table, a VLAN table and a list of problems. [See the output for a 12-device campus](NETWORK.md).

It finds duplicate addresses, ports in VLANs that do not exist, and links where the two ends disagree.

## Run it

```powershell
python -m venv .venv
```
```powershell
.venv\Scripts\python -m pip install -r requirements.txt
```
```powershell
.venv\Scripts\python document.py
```

For your own network, save each `show running-config` as a `.cfg` file and add `--configs your-folder`. To read real Cisco devices, copy `hosts.example.yaml` to `hosts.yaml`, set `NET_USER` and `NET_PASSWORD`, and add `--live hosts.yaml`. It only runs `show running-config`.

## Test it

```powershell
.venv\Scripts\python -m pytest
```

## Limits

- Reads Cisco IOS style configs only.
- Finds links from port descriptions that end like `CORE-SW1 G1/0/3`.
- Skips `interface range` blocks.
- **Live mode has not been tried on a real device yet.**

## Learn it

[LESSON.md](LESSON.md) explains how it works, with exercises and interview questions.

## Credits

[Nornir](https://github.com/nornir-automation/nornir) (Apache-2.0) runs the work on many devices at once, and [nornir-netmiko](https://github.com/ktbyers/nornir_netmiko) logs in to them.

Built with AI assistance.
