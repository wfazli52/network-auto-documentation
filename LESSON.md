# Lesson: Automatic network documentation

## The problem

Most networks have old diagrams or none. When something breaks at 2 AM, nobody knows what is plugged into what. Since every device's config already holds the truth, a program can write the documentation.

## How it works

1. **Inventory**: `saved_hosts` or `live_hosts` lists the devices.
2. **Collect**: Nornir reads up to 20 devices at once. If one fails, the rest still finish.
3. **Parse**: `parse` picks out the hostname, VLANs, addresses and descriptions.
4. **Check**: `problems` compares devices with each other. This is the valuable part, because no single device can see that its address is also used elsewhere.
5. **Report**: `report` writes the page. Passwords in the configs are never copied into it.

## Break it on purpose

1. In `sample-configs/DIST-A2.cfg`, change `10.10.10.3` to `10.10.10.2` and run it. It reports the address as used twice.
2. In `sample-configs/ACC-A1.cfg`, change `G1/0/3` in one uplink description to `G1/0/9`. It reports that the two ends disagree.

Undo both, then try adding a check of your own, such as devices with no `ntp server` line.

## Interview questions

**Why read many devices at the same time?** Most of the time is spent waiting on the network. Reading 100 devices one by one at 5 seconds each takes over 8 minutes.

**Why keep passwords in environment variables?** Files get shared and committed to Git by accident.

**What could make this report wrong?** It trusts descriptions. CDP or LLDP shows the real neighbor, so comparing both would be better.
