"""
EmbITE MVP - Ethernet / networking validation (read-only).

Discovers Linux network interfaces, link/IP configuration, ethtool
link parameters, routing, DNS, and optional reachability checks.
Does not modify interfaces or firewall rules.
"""

from __future__ import annotations

import re


_ETHTOOL_BASH_HELPER = r'''
ethtool_bin() {
  if command -v ethtool >/dev/null 2>&1; then
    command -v ethtool
    return 0
  fi
  if [ -x /usr/sbin/ethtool ]; then
    echo /usr/sbin/ethtool
    return 0
  fi
  if [ -x /sbin/ethtool ]; then
    echo /sbin/ethtool
    return 0
  fi
  return 1
}
'''


_NET_DISCOVERY_SCRIPT = (
    _ETHTOOL_BASH_HELPER
    + r'''
set -eu

emit_iface() {
  name="$1"
  iface_path="/sys/class/net/$name"

  operstate="unknown"
  if [ -f "$iface_path/operstate" ]; then
    operstate=$(tr -d '\n' < "$iface_path/operstate")
  fi

  carrier=""
  if [ -f "$iface_path/carrier" ]; then
    carrier=$(tr -d '\n' < "$iface_path/carrier" 2>/dev/null || true)
  fi

  mtu=""
  if [ -f "$iface_path/mtu" ]; then
    mtu=$(tr -d '\n' < "$iface_path/mtu")
  fi

  mac=""
  if [ -f "$iface_path/address" ]; then
    mac=$(tr -d '\n' < "$iface_path/address")
  fi

  iface_type="ethernet"
  if [ -d "$iface_path/wireless" ] || [ -e "$iface_path/phy80211" ]; then
    iface_type="wireless"
  elif [ -f "$iface_path/type" ]; then
    t=$(tr -d '\n' < "$iface_path/type")
    case "$t" in
      1) iface_type="ethernet" ;;
      801) iface_type="wireless" ;;
      *) iface_type="type_${t}" ;;
    esac
  fi

  driver=""
  if [ -L "$iface_path/device/driver" ]; then
    driver=$(basename "$(readlink -f "$iface_path/device/driver")")
  fi

  speed=""
  duplex=""
  eb=$(ethtool_bin 2>/dev/null || true)
  if [ -n "$eb" ]; then
    "$eb" "$name" >/tmp/embite_ethtool.$$ 2>&1 || true
    speed=$(grep -E '^[[:space:]]*Speed:' /tmp/embite_ethtool.$$ | head -1 | awk -F: '{print $2}' | sed 's/^[[:space:]]*//;s/[[:space:]]*$//')
    duplex=$(grep -E '^[[:space:]]*Duplex:' /tmp/embite_ethtool.$$ | head -1 | awk -F: '{print $2}' | sed 's/^[[:space:]]*//;s/[[:space:]]*$//')
    rm -f /tmp/embite_ethtool.$$
  fi

  printf 'EMBITE_NET_IF_BEGIN\n'
  printf 'NAME=%s\n' "$name"
  printf 'TYPE=%s\n' "$iface_type"
  printf 'OPERSTATE=%s\n' "$operstate"
  printf 'CARRIER=%s\n' "$carrier"
  printf 'MTU=%s\n' "$mtu"
  printf 'MAC=%s\n' "$mac"
  printf 'DRIVER=%s\n' "$driver"
  printf 'SPEED=%s\n' "$speed"
  printf 'DUPLEX=%s\n' "$duplex"
  printf 'EMBITE_NET_IF_END\n'
}

collect_names() {
  for iface_path in /sys/class/net/*; do
    [ -d "$iface_path" ] || continue
    name=$(basename "$iface_path")
    [ "$name" = "lo" ] && continue
    printf '%s\n' "$name"
  done
}

names=$(collect_names)

for name in $names; do
  case "$name" in
    eth*|en*|eno*|enp*|ens*)
      emit_iface "$name"
      ;;
  esac
done

for name in $names; do
  case "$name" in
    eth*|en*|eno*|enp*|ens*)
      continue
      ;;
  esac
  emit_iface "$name"
done
'''
)


_BLOCK_IF = (
    "EMBITE_NET_IF_BEGIN",
    "EMBITE_NET_IF_END",
)

_TYPE_RANK = {
    "ethernet": 0,
    "wireless": 1,
}


class NetworkValidation:
    """Read-only network / Ethernet validation."""

    def __init__(
        self,
        board_actions,
        runtime_context,
        network_config=None,
    ):
        self.board = board_actions
        self.context = runtime_context
        self.config = network_config or {}

    def _run_bash_script(
        self,
        script,
        timeout=None,
    ):
        delimiter = "EMBITE_NET_BASH_END"
        command = (
            f"bash <<'{delimiter}'\n"
            f"{script}\n"
            f"{delimiter}"
        )

        return self.board.send_command(
            command,
            timeout=timeout,
        )

    @staticmethod
    def _parse_blocks(
        text: str,
        begin_marker: str,
        end_marker: str,
    ) -> list[dict[str, str]]:
        blocks: list[dict[str, str]] = []
        current: dict[str, str] | None = None

        for raw_line in text.splitlines():
            line = raw_line.strip()

            if line == begin_marker:
                current = {}
                continue

            if line == end_marker:
                if current is not None:
                    blocks.append(current)
                current = None
                continue

            if current is None or "=" not in line:
                continue

            key, value = line.split("=", 1)
            current[key.strip()] = value.strip()

        return blocks

    @staticmethod
    def _metadata_present(value) -> bool:
        if value is None:
            return False

        text = str(value).strip()

        if not text:
            return False

        lowered = text.lower()

        if lowered in {
            "n/a",
            "none",
            "unknown",
            "(null)",
        }:
            return False

        if lowered.startswith("unknown"):
            return False

        return True

    def _discover_interfaces(self) -> list[dict[str, str]]:
        output, error = self._run_bash_script(
            _NET_DISCOVERY_SCRIPT
        )

        if error and not output:
            raise RuntimeError(
                f"Network discovery failed: {error}"
            )

        blocks = self._parse_blocks(
            output,
            *_BLOCK_IF,
        )

        blocks.sort(
            key=lambda item: (
                _TYPE_RANK.get(
                    item.get(
                        "TYPE",
                        "other",
                    ),
                    9,
                ),
                item.get(
                    "NAME",
                    "",
                ),
            )
        )

        for index, block in enumerate(
            blocks,
            start=1,
        ):
            block["PORT"] = str(index)

        self.context.set(
            "net.interfaces",
            blocks,
        )

        return blocks

    def _require_selected(self) -> list[dict[str, str]]:
        selected = self.context.get(
            "net.selected",
            [],
        )

        if not selected:
            raise ValueError(
                "No interface selected. Run NET_DETECT then "
                "NET_SELECT <port> [port2...] first."
            )

        return selected

    def _format_iface_block(
        self,
        block: dict[str, str],
    ) -> list[str]:
        port = block.get(
            "PORT",
            "?",
        )
        name = block.get(
            "NAME",
            "?",
        )

        lines = [
            f"[PORT{port}] {name}",
        ]

        fields = [
            ("Type", block.get("TYPE")),
            ("Operstate", block.get("OPERSTATE")),
            ("Carrier", block.get("CARRIER")),
            ("MTU", block.get("MTU")),
            ("MAC", block.get("MAC")),
            ("Driver", block.get("DRIVER")),
            ("Speed", block.get("SPEED")),
            ("Duplex", block.get("DUPLEX")),
        ]

        for label, value in fields:
            if not self._metadata_present(value):
                continue

            if label == "Carrier":
                if value == "1":
                    value = "link present"
                elif value == "0":
                    value = "no link"

            lines.append(
                f"  {label:<12}: {value}"
            )

        return lines

    # ----------------------------------------------------------
    # NET_LIST
    # ----------------------------------------------------------

    def list_interfaces(self):
        """DSL: NET_LIST — inventory of network interfaces."""

        interfaces = self._discover_interfaces()

        if not interfaces:
            return "No network interfaces detected (except loopback)."

        lines = [
            f"[Network interfaces — {len(interfaces)}]",
        ]

        for block in interfaces:
            lines.append("")
            lines.extend(
                self._format_iface_block(
                    block
                )
            )

        return "\n".join(lines)

    # ----------------------------------------------------------
    # NET_DETECT
    # ----------------------------------------------------------

    def detect(self):
        """DSL: NET_DETECT — refresh interface list in RuntimeContext."""

        interfaces = self._discover_interfaces()

        expected_eth = self.config.get(
            "expected_ethernet",
        )

        if expected_eth:
            names = {
                item.get("NAME")
                for item in interfaces
            }

            if expected_eth not in names:
                raise RuntimeError(
                    f"Expected ethernet interface "
                    f"'{expected_eth}' not found. "
                    f"Detected: {sorted(names)}"
                )

        eth_count = sum(
            1
            for item in interfaces
            if item.get("TYPE") == "ethernet"
        )

        return (
            f"Detected {len(interfaces)} interface(s) "
            f"({eth_count} ethernet). "
            "Use NET_SELECT <port> for detail tests."
        )

    # ----------------------------------------------------------
    # NET_SELECT
    # ----------------------------------------------------------

    def select_interfaces(
        self,
        *port_arguments,
    ):
        """DSL: NET_SELECT <port> [port2...]"""

        if not port_arguments:
            raise ValueError(
                "NET_SELECT requires at least one port number."
            )

        interfaces = self.context.get(
            "net.interfaces",
        )

        if not interfaces:
            interfaces = self._discover_interfaces()

        by_port = {
            item["PORT"]: item
            for item in interfaces
            if "PORT" in item
        }

        selected = []

        for raw in port_arguments:
            port = str(raw).strip()

            if port not in by_port:
                raise ValueError(
                    f"Invalid NET port: {port}. "
                    f"Valid ports: {sorted(by_port)}"
                )

            selected.append(
                by_port[port]
            )

        self.context.set(
            "net.selected",
            selected,
        )

        names = [
            item.get(
                "NAME",
                "?",
            )
            for item in selected
        ]

        return (
            "Selected interface(s): "
            + ", ".join(names)
        )

    # ----------------------------------------------------------
    # NET_STATUS
    # ----------------------------------------------------------

    def status(self):
        """DSL: NET_STATUS — operstate, carrier, MTU for selected ports."""

        lines = ["[Interface status]"]

        for block in self._require_selected():
            lines.append("")
            lines.extend(
                self._format_iface_block(
                    block
                )
            )

        return "\n".join(lines)

    # ----------------------------------------------------------
    # NET_ADDRESSES
    # ----------------------------------------------------------

    def addresses(self):
        """DSL: NET_ADDRESSES — IPv4/IPv6 addresses (ip addr)."""

        lines = ["[IP addresses]"]

        for block in self._require_selected():
            name = block.get(
                "NAME",
                "",
            )
            lines.append("")
            lines.append(f"[{name}]")

            for family, flag in (
                ("IPv4", "-4"),
                ("IPv6", "-6"),
            ):
                output, _error = self.board.send_command(
                    f"ip {flag} -o addr show dev "
                    f"{name} 2>/dev/null || true"
                )

                if not output or not output.strip():
                    continue

                lines.append(f"  {family}:")

                for raw_line in output.splitlines():
                    line = raw_line.strip()

                    if not line:
                        continue

                    lines.append(
                        f"    {line}"
                    )

            if lines[-1] == f"[{name}]":
                lines.append(
                    "  (no addresses configured)"
                )

        return "\n".join(lines)

    # ----------------------------------------------------------
    # NET_ETHTOOL
    # ----------------------------------------------------------

    def ethtool_info(self):
        """DSL: NET_ETHTOOL — link partner speed/duplex (ethernet)."""

        lines = ["[Ethtool link]"]

        for block in self._require_selected():
            name = block.get(
                "NAME",
                "",
            )
            iface_type = block.get(
                "TYPE",
                "",
            )

            lines.append("")
            lines.append(f"[{name}]")

            if iface_type != "ethernet":
                lines.append(
                    "  (skipped — not an ethernet interface)"
                )
                continue

            script = (
                _ETHTOOL_BASH_HELPER
                + f"""
set -eu
eb=$(ethtool_bin 2>/dev/null || true)
if [ -z "$eb" ]; then
  echo 'ethtool: not installed'
  exit 0
fi
"$eb" {name} 2>&1 || true
"""
            )
            output, _error = self._run_bash_script(
                script
            )

            interesting = re.compile(
                r"^(Settings for|"
                r"\s*Speed|\s*Duplex|\s*Port|\s*Link detected|"
                r"\s*Auto-negotiation|\s*Wake-on)",
                re.IGNORECASE,
            )

            matched = False

            for raw_line in (output or "").splitlines():
                line = raw_line.rstrip()

                if not line:
                    continue

                if interesting.match(line):
                    matched = True
                    lines.append(
                        f"  {line.strip()}"
                    )

            if not matched:
                lines.append(
                    f"  {output.strip() if output else '(no data)'}"
                )

        return "\n".join(lines)

    # ----------------------------------------------------------
    # NET_STATS
    # ----------------------------------------------------------

    def statistics(self):
        """DSL: NET_STATS — sysfs rx/tx and error counters."""

        counter_names = [
            "rx_bytes",
            "tx_bytes",
            "rx_packets",
            "tx_packets",
            "rx_errors",
            "tx_errors",
            "rx_dropped",
            "tx_dropped",
        ]

        lines = ["[Interface statistics]"]

        for block in self._require_selected():
            name = block.get(
                "NAME",
                "",
            )
            lines.append("")
            lines.append(f"[{name}]")

            for counter in counter_names:
                output, _error = self.board.send_command(
                    f"tr -d '\\n' < "
                    f"/sys/class/net/{name}/statistics/"
                    f"{counter} 2>/dev/null || echo ''"
                )
                value = (output or "").strip()

                if not value:
                    continue

                lines.append(
                    f"  {counter:<12}: {value}"
                )

        return "\n".join(lines)

    # ----------------------------------------------------------
    # NET_ROUTES
    # ----------------------------------------------------------

    def routes(self):
        """DSL: NET_ROUTES — routing table highlights."""

        output, _error = self.board.send_command(
            "ip -4 route show table main 2>/dev/null; "
            "ip -6 route show table main 2>/dev/null"
        )

        lines = [
            "[Routing table]",
        ]

        if not output or not output.strip():
            lines.append("(empty)")
            return "\n".join(lines)

        for raw_line in output.splitlines():
            line = raw_line.strip()

            if line:
                lines.append(line)

        return "\n".join(lines)

    # ----------------------------------------------------------
    # NET_DNS
    # ----------------------------------------------------------

    def dns(self):
        """DSL: NET_DNS — resolver configuration."""

        output, _error = self.board.send_command(
            "if [ -f /etc/resolv.conf ]; then "
            "grep -v '^#' /etc/resolv.conf | sed '/^$/d'; "
            "fi; "
            "if command -v resolvectl >/dev/null 2>&1; then "
            "echo '--- resolvectl ---'; "
            "resolvectl status 2>/dev/null | head -40; "
            "fi"
        )

        lines = ["[DNS configuration]"]

        if not output or not output.strip():
            lines.append("(not found)")
            return "\n".join(lines)

        for raw_line in output.splitlines():
            lines.append(raw_line.rstrip())

        return "\n".join(lines)

    # ----------------------------------------------------------
    # NET_GATEWAY
    # ----------------------------------------------------------

    def gateway(self):
        """DSL: NET_GATEWAY — default gateways."""

        output_v4, _error = self.board.send_command(
            "ip -4 route show default 2>/dev/null || true"
        )
        output_v6, _error = self.board.send_command(
            "ip -6 route show default 2>/dev/null || true"
        )

        lines = ["[Default gateways]"]

        if output_v4 and output_v4.strip():
            lines.append("IPv4:")
            lines.extend(
                f"  {line.strip()}"
                for line in output_v4.splitlines()
                if line.strip()
            )

        if output_v6 and output_v6.strip():
            lines.append("IPv6:")
            lines.extend(
                f"  {line.strip()}"
                for line in output_v6.splitlines()
                if line.strip()
            )

        if len(lines) == 1:
            lines.append("(no default route)")

        return "\n".join(lines)

    # ----------------------------------------------------------
    # NET_PING
    # ----------------------------------------------------------

    def ping_check(self):
        """
        DSL: NET_PING

        Ping hosts from network.ping_hosts or the IPv4 default gateway.
        """

        hosts = self.config.get(
            "ping_hosts",
        )

        if isinstance(hosts, str):
            hosts = [hosts]

        if not hosts:
            gw_output, _error = self.board.send_command(
                "ip -4 route show default 2>/dev/null "
                "| awk '{print $3; exit}'"
            )
            gateway = (gw_output or "").strip()

            if gateway:
                hosts = [gateway]

        if not hosts:
            return (
                "No ping targets configured and no "
                "default IPv4 gateway found."
            )

        count = int(
            self.config.get(
                "ping_count",
                2,
            )
        )
        timeout = int(
            self.config.get(
                "ping_timeout_sec",
                3,
            )
        )

        lines = [
            f"[Reachability — {len(hosts)} target(s)]",
        ]

        for host in hosts:
            host = str(host).strip()

            if not host:
                continue

            output, error = self.board.send_command(
                f"ping -c {count} -W {timeout} "
                f"{host} 2>&1 || true",
                timeout=timeout * count + 10,
            )

            combined = (output or "") + (error or "")
            loss_match = re.search(
                r"(\d+)% packet loss",
                combined,
            )
            rtt_match = re.search(
                r"rtt min/avg/max/mdev = [^\n]+",
                combined,
            )

            lines.append("")
            lines.append(f"Target: {host}")

            if loss_match:
                lines.append(
                    f"  Packet loss : {loss_match.group(1)}%"
                )

            if rtt_match:
                lines.append(
                    f"  {rtt_match.group(0)}"
                )

            if not loss_match and not rtt_match:
                snippet = combined.strip().splitlines()

                for line in snippet[-3:]:
                    lines.append(f"  {line}")

        return "\n".join(lines)

    # ----------------------------------------------------------
    # NET_CAPABILITIES
    # ----------------------------------------------------------

    def capabilities(self):
        """DSL: NET_CAPABILITIES — userland tools available on DUT."""

        script = (
            _ETHTOOL_BASH_HELPER
            + r"""
set -eu
for cmd in ip ping ss nmcli; do
  if command -v "$cmd" >/dev/null 2>&1; then
    printf '%s=yes\n' "$cmd"
  else
    printf '%s=no\n' "$cmd"
  fi
done
if ethtool_bin >/dev/null 2>&1; then
  printf 'ethtool=yes\n'
else
  printf 'ethtool=no\n'
fi
"""
        )
        output, _error = self._run_bash_script(
            script
        )

        lines = ["[Network tools]"]

        for raw_line in (output or "").splitlines():
            line = raw_line.strip()

            if "=" not in line:
                continue

            tool, value = line.split("=", 1)

            if value.strip().lower() != "yes":
                continue

            lines.append(f"  {tool}: available")

        return "\n".join(lines)