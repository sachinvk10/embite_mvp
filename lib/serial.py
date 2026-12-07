"""
EmbITE MVP - Serial / UART validation (read-only).

Discovers TTY and serial devices on the Linux DUT (GPIO UART, USB serial).
Optional host adapter check when EMBITE_HOST_SERIAL_PORT is set on the runner.
"""

from __future__ import annotations

import os
import re

_SERIAL_DISCOVERY_SCRIPT = r'''
set -eu

port=0

getty_for() {
  dev="$1"
  base=$(basename "$dev")
  if systemctl is-active "serial-getty@${base}.service" >/dev/null 2>&1; then
    echo active
    return
  fi
  if systemctl is-active "getty@${base}.service" >/dev/null 2>&1; then
    echo active
    return
  fi
  echo inactive
}

classify() {
  node="$1"
  base=$(basename "$node")
  case "$base" in
    ttyAMA*|ttyS*|serial*) echo gpio_uart ;;
    ttyUSB*|ttyACM*) echo usb_serial ;;
    *) echo serial_other ;;
  esac
}

emit_port() {
  node="$1"
  symlink="$2"
  kind="$3"

  port=$((port + 1))
  perms="missing"
  owner=""

  if [ -e "$node" ]; then
    perms=$(stat -c '%a %U:%G' "$node" 2>/dev/null || echo unknown)
  fi

  baud=""
  if stty -F "$node" 2>/dev/null | head -1 | grep -q baud; then
    baud=$(stty -F "$node" 2>/dev/null | head -1 | sed 's/;//')
  fi

  getty=$(getty_for "$node")

  printf 'EMBITE_SERIAL_PORT_BEGIN\n'
  printf 'PORT=%s\n' "$port"
  printf 'DEVNODE=%s\n' "$node"
  printf 'SYMLINK=%s\n' "$symlink"
  printf 'KIND=%s\n' "$kind"
  printf 'PERMS=%s\n' "$perms"
  printf 'GETTY=%s\n' "$getty"
  printf 'BAUD=%s\n' "$baud"
  printf 'EMBITE_SERIAL_PORT_END\n'
}

for pattern in /dev/ttyAMA* /dev/ttyS* /dev/ttyUSB* /dev/ttyACM*; do
  for node in $pattern; do
    [ -e "$node" ] || continue
  case "$node" in
    /dev/ttyAMA10) continue ;;
  esac
    sym=""
    if [ -L "/dev/serial0" ]; then
      target=$(readlink -f /dev/serial0)
      if [ "$target" = "$node" ]; then
        sym=serial0
      fi
    fi
  if [ -L "/dev/serial1" ]; then
      target=$(readlink -f /dev/serial1 2>/dev/null || true)
      if [ "$target" = "$node" ]; then
        sym=serial1
      fi
    fi
    emit_port "$node" "$sym" "$(classify "$node")"
  done
done
'''


_UART_POLICY_SCRIPT = r'''
set -eu
echo "EMBITE_SERIAL_META_BEGIN"
if [ -f /boot/firmware/config.txt ]; then
  grep -iE '^enable_uart|^dtoverlay=.*uart' /boot/firmware/config.txt 2>/dev/null || true
elif [ -f /boot/config.txt ]; then
  grep -iE '^enable_uart|^dtoverlay=.*uart' /boot/config.txt 2>/dev/null || true
fi
console=$(tr ' ' '\n' < /proc/cmdline | grep '^console=' || true)
echo "KERNEL_CONSOLE=$console"
groups=$(id -Gn 2>/dev/null || true)
echo "USER_GROUPS=$groups"
echo "EMBITE_SERIAL_META_END"
'''


class SerialValidation:
    """Read-only serial port discovery on the DUT."""

    def __init__(
        self,
        board_actions,
        runtime_context,
        serial_config=None,
    ):
        self.board = board_actions
        self.context = runtime_context
        self.config = serial_config or {}

    def _run_bash_script(
        self,
        script,
        timeout=None,
    ):
        delimiter = "EMBITE_SERIAL_BASH_END"
        command = (
            f"bash <<'{delimiter}'\n"
            f"{script}\n"
            f"{delimiter}"
        )

        return self.board.send_command(
            command,
            timeout=timeout,
        )

    def capabilities(self):
        """
        DSL: SERIAL_CAPABILITIES
        """
        lines = ["[Serial — runner and DUT]"]

        host_text = self._host_serial_summary()
        lines.append("")
        lines.append(host_text)

        meta_out, _ = self._run_bash_script(
            _UART_POLICY_SCRIPT,
        )
        meta = self._parse_meta(meta_out)

        lines.append("")
        lines.append("[DUT UART policy]")

        for key in (
            "enable_uart",
            "KERNEL_CONSOLE",
            "USER_GROUPS",
        ):
            if key in meta:
                lines.append(f"  {key}: {meta[key]}")

        for line in meta.get("_config_lines", []):
            lines.append(f"  config: {line}")

        return "\n".join(lines)

    def list_ports(self):
        """
        DSL: SERIAL_LIST
        """
        ports = self._discover_ports()
        return self._format_port_list(ports)

    def detect_ports(self):
        """
        DSL: SERIAL_DETECT
        """
        ports = self._discover_ports()

        self.context.set(
            "serial.ports",
            ports,
        )
        self.context.set(
            "serial.selected_ports",
            [],
        )
        self.context.set(
            "serial.detect_ran",
            True,
        )

        header = (
            f"Detected {len(ports)} serial port(s) on DUT. "
            "Use SERIAL_SELECT <port> for detail."
        )

        return header + "\n\n" + self._format_port_list(ports)

    def select_ports(self, *port_arguments):
        """
        DSL: SERIAL_SELECT <port> [port2...]
        """
        if not port_arguments:
            raise ValueError(
                "SERIAL_SELECT requires at least one port number."
            )

        if not self.context.get(
            "serial.detect_ran",
            False,
        ):
            raise RuntimeError(
                "Run SERIAL_DETECT before SERIAL_SELECT."
            )

        ports = self.context.get(
            "serial.ports",
            [],
        )

        if not ports:
            raise RuntimeError(
                "No serial ports detected on DUT."
            )

        requested = self._parse_port_numbers(
            port_arguments,
        )
        lookup = {p["port"]: p for p in ports}

        missing = [
            n for n in requested if n not in lookup
        ]

        if missing:
            available = ", ".join(
                str(p["port"]) for p in ports
            )
            raise ValueError(
                "Serial port(s) not found: "
                + ", ".join(str(m) for m in missing)
                + f". Available: {available}"
            )

        selected = [lookup[n] for n in requested]
        self.context.set(
            "serial.selected_ports",
            selected,
        )

        labels = ", ".join(
            f"PORT{p['port']}" for p in selected
        )
        return f"Selected serial port(s): {labels}"

    def status(self):
        """
        DSL: SERIAL_STATUS
        """
        return self._for_each_selected(
            self._status_one,
        )

    def _discover_ports(self):
        output, error = self._run_bash_script(
            _SERIAL_DISCOVERY_SCRIPT,
        )

        if error and "EMBITE_SERIAL_PORT_BEGIN" not in output:
            raise RuntimeError(
                f"Serial discovery failed: {error}"
            )

        return self._parse_port_blocks(output)

    def _parse_port_blocks(self, text):
        ports = []
        pattern = re.compile(
            r"EMBITE_SERIAL_PORT_BEGIN(.*?)EMBITE_SERIAL_PORT_END",
            re.DOTALL,
        )

        for block in pattern.findall(text):
            fields = {}
            for line in block.strip().splitlines():
                if "=" not in line:
                    continue
                key, value = line.split("=", 1)
                fields[key.strip()] = value.strip()

            try:
                port_num = int(fields.get("PORT", "0"))
            except ValueError:
                continue

            ports.append(
                {
                    "port": port_num,
                    "devnode": fields.get(
                        "DEVNODE",
                        "",
                    ),
                    "symlink": fields.get(
                        "SYMLINK",
                        "",
                    ),
                    "kind": fields.get(
                        "KIND",
                        "",
                    ),
                    "perms": fields.get(
                        "PERMS",
                        "",
                    ),
                    "getty": fields.get(
                        "GETTY",
                        "",
                    ),
                    "baud": fields.get(
                        "BAUD",
                        "",
                    ),
                }
            )

        return ports

    def _parse_meta(self, text):
        meta: dict[str, str] = {
            "_config_lines": [],
        }
        in_meta = False

        for raw_line in (text or "").splitlines():
            line = raw_line.strip()

            if line == "EMBITE_SERIAL_META_BEGIN":
                in_meta = True
                continue

            if line == "EMBITE_SERIAL_META_END":
                break

            if not in_meta:
                continue

            if line.startswith("enable_uart"):
                meta["enable_uart"] = line
                continue

            if line.startswith("KERNEL_CONSOLE="):
                meta["KERNEL_CONSOLE"] = line.split(
                    "=",
                    1,
                )[1]
                continue

            if line.startswith("USER_GROUPS="):
                meta["USER_GROUPS"] = line.split(
                    "=",
                    1,
                )[1]
                continue

            if line:
                meta["_config_lines"].append(line)

        return meta

    def _format_port_list(self, ports):
        if not ports:
            return (
                "No serial TTY devices found on DUT "
                "(GPIO UART or USB serial)."
            )

        lines = []

        for port in ports:
            if lines:
                lines.append("")

            lines.append(f"[PORT{port['port']}]")
            lines.append(
                f"  Device     : {port.get('devnode', '')}"
            )

            if port.get("symlink"):
                lines.append(
                    f"  Symlink    : /dev/{port['symlink']}"
                )

            lines.append(
                f"  Kind       : {port.get('kind', '')}"
            )
            lines.append(
                f"  Permissions: {port.get('perms', '')}"
            )
            lines.append(
                f"  Getty      : {port.get('getty', '')}"
            )

            if port.get("baud"):
                lines.append(
                    f"  Line       : {port['baud']}"
                )

        return "\n".join(lines)

    def _status_one(self, port):
        devnode = port.get("devnode", "")
        lines = [
            f"PORT{port['port']} ({devnode}):",
            f"  kind={port.get('kind')}",
            f"  getty={port.get('getty')}",
            f"  perms={port.get('perms')}",
        ]

        if port.get("baud"):
            lines.append(f"  {port['baud']}")

        if port.get("getty") == "active":
            lines.append(
                "  note=serial getty active; UART may be used "
                "for login console (conflicts with external device)"
            )

        return "\n".join(lines)

    def _selected_ports(self):
        selected = self.context.get(
            "serial.selected_ports",
            [],
        )

        if not selected:
            raise RuntimeError(
                "No serial port selected. Run SERIAL_DETECT "
                "then SERIAL_SELECT."
            )

        return selected

    def _for_each_selected(self, callback):
        lines = []

        for port in self._selected_ports():
            if lines:
                lines.append("")
            lines.append(callback(port))

        return "\n".join(lines)

    def _parse_port_numbers(self, port_arguments):
        requested = []

        for argument in port_arguments:
            token = str(argument).strip().upper()

            if token.startswith("PORT"):
                token = token[4:]

            try:
                port_number = int(token)
            except ValueError as exc:
                raise ValueError(
                    f"Invalid serial port number: {argument}"
                ) from exc

            if port_number not in requested:
                requested.append(port_number)

        return requested

    def _host_serial_summary(self):
        configured = os.environ.get(
            "EMBITE_HOST_SERIAL_PORT",
            "",
        ).strip() or str(
            self.config.get(
                "host_port",
                "",
            )
        ).strip()

        try:
            import serial.tools.list_ports
        except ImportError:
            base = (
                "Host adapter: install pyserial on EmbITE runner "
                "for local COM port checks"
            )
            if configured:
                return (
                    f"{base}\n"
                    f"  configured port: {configured}"
                )
            return base

        listed = [
            info
            for info in serial.tools.list_ports.comports()
            if self._interesting_host_port(info)
        ]

        lines = ["Host USB-UART (EmbITE runner):"]

        if not listed:
            lines.append(
                "  no USB-UART COM port visible from this runner"
            )
            if configured:
                lines.append(
                    f"  Windows Device Manager reports {configured}; "
                    "run EmbITE from Windows Python or attach COM "
                    "via usbipd for WSL"
                )
            return "\n".join(lines)

        for info in listed:
            desc = info.description or "serial"
            if info.vid is not None:
                lines.append(
                    f"  {info.device} — {desc} "
                    f"(VID:PID {info.vid:04x}:{info.pid:04x})"
                )
            else:
                lines.append(
                    f"  {info.device} — {desc}"
                )

        if configured:
            match = any(
                info.device.upper()
                == configured.upper()
                or info.device.upper().endswith(
                    configured.upper()
                )
                for info in listed
            )
            lines.append(
                f"  EMBITE_HOST_SERIAL_PORT={configured}: "
                + ("seen by runner" if match else "not seen (OK on Windows)")
            )

        return "\n".join(lines)

    @staticmethod
    def _interesting_host_port(info) -> bool:
        description = (info.description or "").lower()
        device = (info.device or "").lower()

        if info.vid is not None:
            return True

        if device.startswith("com"):
            return True

        markers = (
            "uart",
            "serial",
            "cp210",
            "ftdi",
            "ch340",
            "prolific",
            "usb serial",
        )

        return any(
            marker in description for marker in markers
        )