# Ethernet / networking validation

Read-only network inspection over SSH. EmbITE does not run `ip link set`, `ifconfig`, or change routes.

## DSL reference

| Action | Purpose |
|--------|---------|
| `NET_CAPABILITIES` | `ip`, `ethtool`, `ping`, etc. on DUT |
| `NET_LIST` | All interfaces (ethernet first), link + driver + ethtool snapshot |
| `NET_DETECT` | Store interfaces in runtime context; optional `expected_ethernet` check |
| `NET_SELECT <port>` | Choose PORT from `NET_LIST` for detailed tests |
| `NET_STATUS` | Operstate, carrier, MTU, MAC, speed/duplex |
| `NET_ADDRESSES` | `ip -4/-6 addr` for selected interface(s) |
| `NET_ETHTOOL` | `ethtool` link details (ethernet only) |
| `NET_STATS` | sysfs RX/TX and error counters |
| `NET_ROUTES` | Main routing table (IPv4 + IPv6) |
| `NET_GATEWAY` | Default routes |
| `NET_DNS` | `resolv.conf` / `resolvectl` snippet |
| `NET_PING` | Ping `network.ping_hosts` or default IPv4 gateway |

## Port numbering

After `NET_DETECT`, interfaces are numbered **ethernet interfaces first** (by name), then wireless/USB NICs. On Pi 5, built-in **`eth0` is usually PORT1**.

## Suites (raspberry_pi5)

| Suite | File |
|-------|------|
| `net` | `NET.tst` |
| `net_inventory` | `NET_inventory.tst` |
| `net_ethernet` | `NET_ethernet.tst` |
| `net_read_only` | `NET_read_only.tst` |

```bash
python -m src.embite projects/raspberry_pi5 --suite net
python -m src.embite projects/raspberry_pi5 --suite validation   # includes net_read_only
```

## `project.yaml`

```yaml
network:
  expected_ethernet: eth0
  ping_hosts:
    - 192.168.29.1
  ping_count: 2
  ping_timeout_sec: 3
```

If `ping_hosts` is omitted, `NET_PING` uses the default IPv4 gateway from `ip route`.