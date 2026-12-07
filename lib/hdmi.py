"""
EmbITE MVP - HDMI Validation Library

File:
    lib/hdmi.py

Purpose:
    Generic HDMI port discovery and validation for Linux DUTs via DRM
    sysfs (/sys/class/drm) with automatic fallback to VideoCore
    tvservice when DRM reports no HDMI connectors.

    This module does not assume a specific board. HDMI connectors are
    discovered dynamically and exposed as EmbITE PORT numbers:

        PORT1, PORT2, ...

Architecture:

    HDMI_LIST
        Enumerate HDMI-related DRM connectors.

    HDMI_DETECT
        Store discovered ports in RuntimeContext.

    HDMI_SELECT <port> [port2...]
        Choose active ports for subsequent HDMI APIs.

    HDMI_STATUS / HDMI_EDID / HDMI_MODES / ...
        Operate only on selected ports.


RuntimeContext Keys:
    hdmi.ports
        Discovered HDMI port inventory.

    hdmi.selected_ports
        Currently selected ports.


Example DSL:

    HDMI_LIST
    HDMI_DETECT
    HDMI_SELECT 1

    HDMI_STATUS
    HDMI_EDID
    HDMI_MODES
    HDMI_CURRENT_MODE
"""

import re
import shlex
import struct

from utility.exceptions import BlockedActionError


_HDMI_DISCOVERY_SCRIPT = r'''
set -eu
shopt -s nullglob

emit_port() {
    port="$1"
    sysfs="$2"
    name="$3"
    card="$4"

  status="unknown"
  enabled="unknown"
  direction="output"

  if [ -f "$sysfs/status" ]; then
    status=$(tr -d '\n' < "$sysfs/status")
  fi

  if [ -f "$sysfs/enabled" ]; then
    enabled=$(tr -d '\n' < "$sysfs/enabled")
  fi

  connector_type=""
  if [ -f "$sysfs/connector_type" ]; then
    connector_type=$(tr -d '\n' < "$sysfs/connector_type")
  fi

  lc_name=$(printf '%s' "$name" | tr '[:upper:]' '[:lower:]')
  case "$lc_name" in
    *in*|*rx*|*input*)
      direction="input"
      ;;
  esac

  modes=""
  if [ -f "$sysfs/modes" ]; then
    modes=$(tr '\n' '|' < "$sysfs/modes" | sed 's/|$//')
  fi

  edid_hex=""
  if [ -f "$sysfs/edid" ] && [ -s "$sysfs/edid" ]; then
    edid_hex=$(hexdump -ve '1/1 "%02x"' "$sysfs/edid" 2>/dev/null || true)
  fi

  printf 'EMBITE_HDMI_PORT_BEGIN\n'
  printf 'PORT=%s\n' "$port"
  printf 'NAME=%s\n' "$name"
  printf 'CARD=%s\n' "$card"
  printf 'SYSFS=%s\n' "$sysfs"
  printf 'DIRECTION=%s\n' "$direction"
  printf 'STATUS=%s\n' "$status"
  printf 'ENABLED=%s\n' "$enabled"
  printf 'CONNECTOR_TYPE=%s\n' "$connector_type"
  printf 'MODES=%s\n' "$modes"
  printf 'EDID_HEX=%s\n' "$edid_hex"
  printf 'EMBITE_HDMI_PORT_END\n'
}

port=0
for entry in /sys/class/drm/card[0-9]*-*; do
  [ -d "$entry" ] || continue
  name=$(basename "$entry")

  # Skip cardN-INTEGER DRM nodes only (not card1-HDMI-A-1 style connectors).
  if [[ "$name" =~ ^card[0-9]+-[0-9]+$ ]]; then
    continue
  fi

  lc=$(printf '%s' "$name" | tr '[:upper:]' '[:lower:]')
  case "$lc" in
    *hdmi*) ;;
    *) continue ;;
  esac

  card=${name%%-*}
  port=$((port + 1))
  emit_port "$port" "$entry" "$name" "$card"
done
'''


_LEGACY_HDMI_DISCOVERY_SCRIPT = r'''
set -eu

tvservice_bin() {
  if [ -x /opt/vc/bin/tvservice ]; then
    echo /opt/vc/bin/tvservice
    return 0
  fi
  if command -v tvservice >/dev/null 2>&1; then
    command -v tvservice
    return 0
  fi
  return 1
}

TVS=$(tvservice_bin 2>/dev/null || true)
[ -n "$TVS" ] || exit 0

state=$($TVS -s 2>/dev/null || echo "unavailable")
power=""
if command -v vcgencmd >/dev/null 2>&1; then
  power=$(vcgencmd display_power 2>/dev/null | cut -d= -f2 || true)
fi

status="connected"
echo "$state" | grep -qiE 'off|unavailable|no display' && status="disconnected"

modes=""
modes=$($TVS -m CEA 2>/dev/null | head -40 | sed '/^[[:space:]]*$/d' | grep -vE 'Native modes|SRM modes|CEA modes|DMT modes' | tr '\n' '|' | sed 's/|$//' || true)

enabled="enabled"
if [ "$power" = "0" ]; then
  enabled="disabled"
fi

printf 'EMBITE_HDMI_PORT_BEGIN\n'
printf 'PORT=1\n'
printf 'NAME=HDMI-legacy\n'
printf 'CARD=legacy\n'
printf 'SYSFS=\n'
printf 'DIRECTION=output\n'
printf 'STATUS=%s\n' "$status"
printf 'ENABLED=%s\n' "$enabled"
printf 'CONNECTOR_TYPE=HDMI-Legacy\n'
printf 'MODES=%s\n' "$modes"
printf 'LEGACY_STATE=%s\n' "$state"
printf 'DISPLAY_POWER=%s\n' "$power"
printf 'BACKEND=legacy_tvservice\n'
printf 'EMBITE_HDMI_PORT_END\n'
'''


class HDMI:
    """
    Reusable EmbITE HDMI validation interface.
    """

    def __init__(
        self,
        board_actions,
        runtime_context,
        hdmi_config=None,
    ):
        self.board = board_actions
        self.context = runtime_context
        self.config = hdmi_config or {}

    def _run_bash_script(
        self,
        script,
        timeout=None,
    ):
        """
        Execute a bash script on the DUT.

        Pi OS often uses dash as /bin/sh over SSH; HDMI scripts need bash
        (shopt, [[, etc.).
        """

        delimiter = "EMBITE_HDMI_BASH_END"
        command = (
            f"bash <<'{delimiter}'\n"
            f"{script}\n"
            f"{delimiter}"
        )

        return self.board.send_command(
            command,
            timeout=timeout,
        )

    # ==========================================================
    # PUBLIC DSL APIs
    # ==========================================================

    def list_ports(self):
        """
        DSL:
            HDMI_LIST
        """
        ports = self._discover_ports()
        return self._format_port_list(ports)

    def detect_ports(self):
        """
        DSL:
            HDMI_DETECT
        """
        ports = self._discover_ports()
        self._enforce_expected_port_count(ports)

        self.context.set("hdmi.ports", ports)
        self.context.set("hdmi.selected_ports", [])
        self.context.set("hdmi.detect_ran", True)
        self.context.set(
            "hdmi.discovery_summary",
            self._discovery_backend_summary(ports),
        )

        return self._format_detected_ports(ports)

    def select_ports(self, *port_arguments):
        """
        DSL:
            HDMI_SELECT <port1> [port2...]
        """
        if not port_arguments:
            raise ValueError(
                "HDMI_SELECT requires at least one port number. "
                "Example: HDMI_SELECT 1 2"
            )

        skip_message = self._hdmi_skip_message()

        if skip_message:
            return skip_message

        detected_ports = self.context.get(
            "hdmi.ports",
            [],
        )

        if not detected_ports:
            raise RuntimeError(
                "HDMI_SELECT cannot run because HDMI_DETECT has not "
                "discovered any HDMI ports. Run HDMI_DETECT first."
            )

        requested_ports = self._parse_port_numbers(port_arguments)
        port_lookup = {p["port"]: p for p in detected_ports}

        missing = [
            n for n in requested_ports if n not in port_lookup
        ]
        if missing:
            available = ", ".join(
                str(p["port"]) for p in detected_ports
            )
            raise ValueError(
                "Requested HDMI port(s) not detected: "
                + ", ".join(str(p) for p in missing)
                + ". Available PORT numbers: "
                + available
            )

        selected = [port_lookup[n] for n in requested_ports]
        self.context.set("hdmi.selected_ports", selected)

        labels = ", ".join(f"PORT{p['port']}" for p in selected)
        return f"Selected HDMI port(s): {labels}"

    def status(self):
        """
        DSL:
            HDMI_STATUS
        """
        return self._for_each_selected(self._status_one)

    def edid(self):
        """
        DSL:
            HDMI_EDID
        """
        return self._for_each_selected(self._edid_one)

    def modes(self):
        """
        DSL:
            HDMI_MODES
        """
        return self._for_each_selected(self._modes_one)

    def current_mode(self):
        """
        DSL:
            HDMI_CURRENT_MODE
        """
        return self._for_each_selected(self._current_mode_one)

    def set_mode(self, *arguments):
        """
        DSL:
            HDMI_SET_MODE <width>x<height> [refresh_hz]

        Example:
            HDMI_SET_MODE 1920x1080 60
        """
        if not arguments:
            raise ValueError(
                "HDMI_SET_MODE requires a resolution. "
                "Example: HDMI_SET_MODE 1920x1080 60"
            )

        resolution = str(arguments[0]).strip()
        refresh = "60"
        if len(arguments) > 1:
            refresh = str(arguments[1]).strip()

        if not re.match(r"^\d+x\d+$", resolution):
            raise ValueError(
                f"Invalid resolution format: {resolution}. "
                "Expected WIDTHxHEIGHT, e.g. 1920x1080"
            )

        def apply_one(port):
            if port.get("direction") == "input":
                raise ValueError(
                    f"PORT{port['port']} is an input; "
                    "HDMI_SET_MODE applies to outputs only."
                )

            if port.get("status") != "connected":
                raise RuntimeError(
                    f"PORT{port['port']} is not connected; "
                    "cannot set mode."
                )

            self._set_mode_on_dut(port, resolution, refresh)
            refreshed = self._refresh_port_state(port)
            mode_line = self._current_mode_one(refreshed)
            return (
                f"Set {resolution}@{refresh}Hz on "
                f"PORT{port['port']} ({port.get('name')}); "
                f"{mode_line}"
            )

        return self._for_each_selected(apply_one)

    def audio(self):
        """
        DSL:
            HDMI_AUDIO
        """
        return self._for_each_selected(self._audio_one)

    def audio_detail(self):
        """
        DSL:
            HDMI_AUDIO_DETAIL
        """
        return self._for_each_selected(self._audio_detail_one)

    def edid_dump(self):
        """
        DSL:
            HDMI_EDID_DUMP
        """
        return self._for_each_selected(self._edid_dump_one)

    def timing(self):
        """
        DSL:
            HDMI_TIMING
        """
        return self._for_each_selected(self._timing_one)

    def bandwidth(self):
        """
        DSL:
            HDMI_BANDWIDTH
        """
        return self._for_each_selected(self._bandwidth_one)

    def link_info(self):
        """
        DSL:
            HDMI_LINK_INFO
        """
        return self._for_each_selected(self._link_info_one)

    def signal(self):
        """
        DSL:
            HDMI_SIGNAL

        For HDMI input ports: signal presence and reported mode.
        """
        return self._for_each_selected(self._signal_one)

    # ==========================================================
    # DISCOVERY
    # ==========================================================

    def _hdmi_backend_policy(self):
        raw = str(
            self.config.get("backend", "auto"),
        ).strip().lower()
        if raw in {"drm", "legacy", "auto"}:
            return raw
        raise ValueError(
            "hdmi.backend must be auto, drm, or legacy."
        )

    def _discover_ports(self):
        policy = self._hdmi_backend_policy()
        ports = []
        drm_tried = False
        legacy_tried = False

        if policy in {"auto", "drm"}:
            drm_tried = True
            output, error = self._run_bash_script(
                _HDMI_DISCOVERY_SCRIPT,
            )

            if error and "EMBITE_HDMI_PORT_BEGIN" not in output:
                raise RuntimeError(
                    f"HDMI DRM discovery failed on DUT: {error}"
                )

            ports = self._parse_discovery_output(output)

        if not ports and policy in {"auto", "legacy"}:
            legacy_tried = True
            legacy_output, legacy_error = self._run_bash_script(
                _LEGACY_HDMI_DISCOVERY_SCRIPT,
            )

            if legacy_output:
                ports = self._parse_discovery_output(
                    legacy_output,
                )

            if (
                not ports
                and legacy_error
                and "EMBITE_HDMI_PORT_BEGIN"
                not in (legacy_output or "")
            ):
                pass

        self._last_discovery_meta = {
            "policy": policy,
            "drm_tried": drm_tried,
            "legacy_tried": legacy_tried,
        }

        for port in ports:
            if self._is_legacy_port(port):
                port["backend"] = "legacy_tvservice"
            else:
                port["backend"] = "drm_sysfs"
            port["edid_parsed"] = self._parse_edid(
                port.get("edid_hex", "")
            )

        return ports

    def _enforce_expected_port_count(self, ports):
        expected = self.config.get("expected_ports")
        if expected is None:
            return

        try:
            expected_count = int(expected)
        except (TypeError, ValueError) as exc:
            raise ValueError(
                "hdmi.expected_ports must be an integer."
            ) from exc

        if len(ports) == expected_count:
            return

        if not self.config.get("strict_port_count", False):
            return

        raise RuntimeError(
            f"HDMI port count mismatch: detected "
            f"{len(ports)}, expected {expected_count}."
        )

    def _discovery_backend_summary(self, ports):
        drm_count = sum(
            1 for p in ports if not self._is_legacy_port(p)
        )
        legacy_count = sum(
            1 for p in ports if self._is_legacy_port(p)
        )
        parts = []
        if drm_count:
            parts.append(f"{drm_count} via DRM sysfs")
        if legacy_count:
            parts.append(
                f"{legacy_count} via legacy tvservice"
            )
        if not parts:
            meta = getattr(
                self,
                "_last_discovery_meta",
                {},
            )
            checked = []
            if meta.get("drm_tried"):
                checked.append("DRM sysfs")
            if meta.get("legacy_tried"):
                checked.append("legacy tvservice")
            if checked:
                return "none (" + " + ".join(checked) + ")"
            return "none"
        return ", ".join(parts)

    def _no_hdmi_ports_message(self):
        meta = getattr(
            self,
            "_last_discovery_meta",
            {},
        )
        policy = meta.get("policy", "auto")
        if policy == "drm":
            return "No HDMI DRM connectors found on DUT."
        if policy == "legacy":
            return (
                "No HDMI ports found via legacy tvservice on DUT."
            )
        checked = []
        if meta.get("drm_tried"):
            checked.append("DRM sysfs")
        if meta.get("legacy_tried"):
            checked.append("legacy tvservice")
        if len(checked) == 2:
            return (
                "No HDMI ports found on DUT "
                "(checked DRM sysfs and legacy tvservice)."
            )
        return "No HDMI ports found on DUT."

    @staticmethod
    def _is_legacy_port(port):
        return (
            port.get("backend")
            == "legacy_tvservice"
        )

    def _parse_discovery_output(self, text):
        ports = []
        blocks = re.findall(
            r"EMBITE_HDMI_PORT_BEGIN(.*?)EMBITE_HDMI_PORT_END",
            text,
            flags=re.DOTALL,
        )

        for block in blocks:
            fields = {}
            for line in block.strip().splitlines():
                line = line.strip()
                if not line or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                fields[key.strip()] = value.strip()

            try:
                port_number = int(fields.get("PORT", "0"))
            except ValueError:
                continue

            modes_raw = fields.get("MODES", "")
            modes_list = [
                m.strip()
                for m in modes_raw.split("|")
                if m.strip()
            ]

            ports.append(
                {
                    "port": port_number,
                    "name": fields.get("NAME", ""),
                    "card": fields.get("CARD", ""),
                    "sysfs": fields.get("SYSFS", ""),
                    "direction": fields.get(
                        "DIRECTION",
                        "output",
                    ),
                    "status": fields.get("STATUS", "unknown"),
                    "enabled": fields.get("ENABLED", "unknown"),
                    "connector_type": fields.get(
                        "CONNECTOR_TYPE",
                        "",
                    ),
                    "modes": modes_list,
                    "edid_hex": fields.get("EDID_HEX", ""),
                    "edid_parsed": {},
                    "backend": fields.get(
                        "BACKEND",
                        "drm",
                    ),
                    "legacy_state": fields.get(
                        "LEGACY_STATE",
                        "",
                    ),
                    "display_power": fields.get(
                        "DISPLAY_POWER",
                        "",
                    ),
                }
            )

        return ports

    def _refresh_port_state(self, port):
        """Re-read one port from DUT after a mode change."""
        ports = self._discover_ports()
        for updated in ports:
            if updated.get("name") == port.get("name"):
                self._merge_port_lists(updated)
                return updated
        return port

    def _merge_port_lists(self, updated_port):
        all_ports = self.context.get("hdmi.ports", [])
        selected = self.context.get("hdmi.selected_ports", [])

        for index, port in enumerate(all_ports):
            if port.get("name") == updated_port.get("name"):
                all_ports[index] = updated_port
                break

        for index, port in enumerate(selected):
            if port.get("name") == updated_port.get("name"):
                selected[index] = updated_port
                break

        self.context.set("hdmi.ports", all_ports)
        self.context.set("hdmi.selected_ports", selected)

    # ==========================================================
    # PER-PORT OPERATIONS
    # ==========================================================

    def _status_one(self, port):
        base = (
            f"PORT{port['port']} ({port.get('name')}): "
            f"direction={port.get('direction')}, "
            f"link={port.get('status')}, "
            f"enabled={port.get('enabled')}"
        )

        if self._is_legacy_port(port):
            extra = port.get(
                "legacy_state",
                "",
            )
            power = port.get(
                "display_power",
                "",
            )

            if extra:
                base += f", tvservice={extra}"

            if power:
                base += f", display_power={power}"

        return base

    def _edid_one(self, port):
        if self._is_legacy_port(port):
            return self._legacy_edid_one(
                port
            )

        if port.get("direction") == "input":
            raise ValueError(
                f"PORT{port['port']} is an input; "
                "HDMI_EDID applies to outputs."
            )

        parsed = port.get("edid_parsed") or {}
        if parsed.get("present"):
            return (
                f"PORT{port['port']} ({port.get('name')}): "
                f"source=sysfs, "
                f"manufacturer={parsed.get('manufacturer', 'N/A')}, "
                f"product={parsed.get('product_name', 'N/A')}, "
                f"serial={parsed.get('serial', 'N/A')}, "
                f"checksum_valid={parsed.get('checksum_valid')}"
            )

        if port.get("status") == "connected":
            timing = self._parse_active_kmsprint_mode(port)
            mode_count = len(
                self._parse_kmsprint_modes(port)
            )
            return (
                f"PORT{port['port']} ({port.get('name')}): "
                "sysfs EDID empty; display validated via DRM/kmsprint, "
                f"modes_enumerated={mode_count}, "
                f"active={timing.get('mode_label', 'unknown')}"
            )

        return (
            f"PORT{port['port']} ({port.get('name')}): "
            "no EDID (display not connected or unreadable)"
        )

    def _legacy_edid_one(self, port):
        output, _error = self.board.send_command(
            "TVS=$(command -v tvservice 2>/dev/null || "
            "echo /opt/vc/bin/tvservice); "
            "[ -x \"$TVS\" ] && \"$TVS\" -d 2>/dev/null | head -25 "
            "|| echo '(tvservice -d not available)'"
        )

        header = (
            f"PORT{port['port']} ({port.get('name')}): "
            "source=legacy_tvservice"
        )

        state = port.get(
            "legacy_state",
            "",
        )

        if state:
            header += f", active={state}"

        lines = [header]

        for line in (output or "").splitlines():
            text = line.strip()

            if text:
                lines.append(f"  {text}")

        return "\n".join(lines)

    def _modes_one(self, port):
        if port.get("direction") == "input":
            raise ValueError(
                f"PORT{port['port']} is an input; "
                "use HDMI_SIGNAL for input ports."
            )

        modes = port.get("modes") or []
        preferred = (
            (port.get("edid_parsed") or {}).get("preferred_mode")
        )

        if not modes:
            return (
                f"PORT{port['port']} ({port.get('name')}): "
                "no modes reported"
            )

        lines = [
            f"PORT{port['port']} ({port.get('name')}) modes:"
        ]
        for mode in modes:
            marker = " (preferred)" if mode == preferred else ""
            lines.append(f"  - {mode}{marker}")

        if preferred and preferred not in modes:
            lines.append(f"  - preferred from EDID: {preferred}")

        return "\n".join(lines)

    def _current_mode_one(self, port):
        if self._is_legacy_port(port):
            state = port.get(
                "legacy_state",
                "",
            )
            match = re.search(
                r"(\d+x\d+)\s*@\s*([\d.]+)Hz",
                state or "",
            )

            if match:
                active = (
                    f"{match.group(1)}@"
                    f"{match.group(2)}Hz"
                )
            else:
                active = state or "unknown"

            return (
                f"PORT{port['port']} ({port.get('name')}): "
                f"active_mode={active}"
            )

        active = self._query_active_mode(port)
        return (
            f"PORT{port['port']} ({port.get('name')}): "
            f"active_mode={active}"
        )

    def _audio_one(self, port):
        if port.get("direction") == "input":
            raise ValueError(
                f"PORT{port['port']} is an input; "
                "HDMI_AUDIO applies to outputs."
            )

        connector_hint = port.get("name", "").replace("-", "_")
        script = f'''
set -eu
hint=$(printf '%s' "{connector_hint}" | tr '[:upper:]' '[:lower:]')
found="no"
details=""

if command -v aplay >/dev/null 2>&1; then
  while IFS= read -r line; do
    lc=$(printf '%s' "$line" | tr '[:upper:]' '[:lower:]')
    case "$lc" in
      *hdmi*)
        found="yes"
        details="$line"
        break
        ;;
    esac
  done < <(aplay -l 2>/dev/null | grep -i card || true)
fi

if [ "$found" = "no" ] && [ -d /proc/asound ]; then
  for card in /proc/asound/card*; do
    [ -d "$card" ] || continue
    idf="$card/id"
    [ -f "$idf" ] || continue
    id=$(tr -d '\\n' < "$idf")
    lc=$(printf '%s' "$id" | tr '[:upper:]' '[:lower:]')
    case "$lc" in
      *hdmi*)
        found="yes"
        details="ALSA card $(basename "$card"): $id"
        break
        ;;
    esac
  done
fi

printf 'FOUND=%s\\n' "$found"
printf 'DETAILS=%s\\n' "$details"
'''

        output, error = self._run_bash_script(script)
        if error:
            raise RuntimeError(
                f"HDMI audio query failed: {error}"
            )

        fields = self._parse_key_value_block(output)
        found = fields.get("FOUND", "no")
        details = fields.get("DETAILS", "")

        if found == "yes":
            return (
                f"PORT{port['port']} ({port.get('name')}): "
                f"hdmi_audio=present ({details})"
            )

        return (
            f"PORT{port['port']} ({port.get('name')}): "
            "hdmi_audio=not_detected"
        )

    def _signal_one(self, port):
        if port.get("direction") != "input":
            link = port.get(
                "status",
                "unknown",
            )

            if link == "connected":
                active = self._query_active_mode(
                    port,
                )
                return (
                    f"PORT{port['port']} ({port.get('name')}): "
                    "output_link=connected, "
                    f"active_mode={active or 'unknown'}"
                )

            return (
                f"PORT{port['port']} ({port.get('name')}): "
                f"output_link={link}"
            )

        status = port.get("status", "unknown")
        modes = port.get("modes") or []

        if status != "connected" or not modes:
            return (
                f"PORT{port['port']} ({port.get('name')}): "
                "signal=no-signal"
            )

        primary = modes[0]
        return (
            f"PORT{port['port']} ({port.get('name')}): "
            f"signal=present, reported_mode={primary}"
        )

    def _drm_device_path(self, port):
        card = port.get("card") or "card0"
        return f"/dev/dri/{card}"

    def _connector_kms_name(self, port):
        """
        kmsprint uses connector names such as HDMI-A-2, while sysfs
        uses card1-HDMI-A-2.
        """

        name = port.get("name", "")
        match = re.match(
            r"card\d+-(.+)",
            name,
        )
        if match:
            return match.group(1)

        return name

    def _kmsprint_output(self, port, flag):
        device = shlex.quote(self._drm_device_path(port))
        flag = flag.strip("-")
        script = (
            "export PATH=/usr/local/sbin:/usr/local/bin:"
            "/usr/sbin:/usr/bin:/sbin:/bin\n"
            f"kmsprint -{flag} --device={device} 2>/dev/null || true"
        )
        output, _error = self._run_bash_script(script)
        return output or ""

    def _kmsprint_connector_block(self, port, flag="m"):
        text = self._kmsprint_output(port, flag)
        name = self._connector_kms_name(port)
        if not text or not name:
            return ""

        pattern = re.compile(
            rf"^Connector \d+ \(\d+\) {re.escape(name)} \(.*\)$",
            re.MULTILINE,
        )
        match = pattern.search(text)
        if not match:
            return ""

        start = match.start()
        next_connector = re.search(
            r"^Connector \d+ ",
            text[match.end() :],
            re.MULTILINE,
        )
        end = (
            match.end() + next_connector.start()
            if next_connector
            else len(text)
        )
        return text[start:end]

    _KMS_MODE_RE = re.compile(
        r"^\s*\d+\s+"
        r"(?P<res>\d+x\d+)@(?P<rated>[\d.]+)\s+"
        r"(?P<clock_mhz>[\d.]+)\s+"
        r"(?P<hpix>\d+)/(?P<hss>\d+)/(?P<hse>\d+)/(?P<hfl>\d+)/(?P<hsk>[-+])\s+"
        r"(?P<vpi>\d+)/(?P<vss>\d+)/(?P<vse>\d+)/(?P<vfl>\d+)/(?P<vsk>[-+])\s+"
        r"(?P<rr_int>\d+)\s+\((?P<rr_float>[\d.]+)\)"
        r"(?P<flags>\s+[D*]+)?\s*$"
    )

    def _parse_kmsprint_modes(self, port):
        block = self._kmsprint_connector_block(port, "m")
        modes = []
        if not block:
            return modes

        for line in block.splitlines():
            match = self._KMS_MODE_RE.match(line)
            if not match:
                continue
            data = match.groupdict()
            data["active"] = False
            data["mode_label"] = (
                f"{data['res']}@{data['rr_float']}Hz"
            )
            modes.append(data)

        return modes

    def _parse_active_kmsprint_mode(self, port):
        props = self._kmsprint_connector_block(port, "p")
        if props:
            crtc_re = re.compile(
                r"Crtc \d+ \(\d+\)\s+"
                r"(?P<res>\d+x\d+)@(?P<rated>[\d.]+)\s+"
                r"(?P<clock_mhz>[\d.]+)\s+"
                r"(?P<hpix>\d+)/(?P<hss>\d+)/(?P<hse>\d+)/(?P<hfl>\d+)/(?P<hsk>[-+])\s+"
                r"(?P<vpi>\d+)/(?P<vss>\d+)/(?P<vse>\d+)/(?P<vfl>\d+)/(?P<vsk>[-+])\s+"
                r"(?P<rr_int>\d+)\s+\((?P<rr_float>[\d.]+)\)"
                r"(?P<flags>\s+D)?"
            )
            match = crtc_re.search(props)
            if match:
                data = match.groupdict()
                data["active"] = True
                data["mode_label"] = (
                    f"{data['res']}@{data['rr_float']}Hz"
                )
                return data

        modes = self._parse_kmsprint_modes(port)
        if modes:
            return modes[0]

        return {}

    def _hdmi_alsa_index(self, port):
        name = port.get("name", "")
        match = re.search(r"HDMI-A-(\d+)", name)
        if match:
            return max(int(match.group(1)) - 1, 0)
        return port.get("port", 1) - 1

    def _audio_detail_one(self, port):
        if port.get("direction") == "input":
            raise ValueError(
                f"PORT{port['port']} is an input; "
                "HDMI_AUDIO_DETAIL applies to outputs."
            )

        index = self._hdmi_alsa_index(port)
        script = f'''
set -eu
index={index}
lines=$(aplay -l 2>/dev/null | grep -E "^card $index:" || true)
printf '%s\\n' "$lines"
'''
        output, error = self._run_bash_script(script)
        if error:
            raise RuntimeError(
                f"HDMI audio detail query failed: {error}"
            )

        line = (output or "").strip()
        if line:
            return (
                f"PORT{port['port']} ({port.get('name')}): "
                f"alsa_index={index}, device={line}"
            )

        return (
            f"PORT{port['port']} ({port.get('name')}): "
            f"alsa_index={index}, device=not_found"
        )

    def _edid_dump_one(self, port):
        if port.get("direction") == "input":
            raise ValueError(
                f"PORT{port['port']} is an input; "
                "HDMI_EDID_DUMP applies to outputs."
            )

        lines = [
            f"PORT{port['port']} ({port.get('name')}) EDID dump:",
            f"  sysfs_path={port.get('sysfs', '')}/edid",
            f"  link={port.get('status')}",
        ]

        edid_hex = port.get("edid_hex") or ""
        lines.append(f"  sysfs_edid_bytes={len(edid_hex) // 2}")

        if edid_hex:
            lines.append(f"  edid_hex_128={edid_hex[:256]}")
            parsed = port.get("edid_parsed") or {}
            lines.append(
                f"  parsed_manufacturer={parsed.get('manufacturer')}"
            )
            lines.append(
                f"  parsed_product={parsed.get('product_name')}"
            )
        else:
            lines.append(
                "  note=sysfs EDID empty on this DUT; "
                "using kmsprint display capability dump"
            )

        prop_block = self._kmsprint_connector_block(port, "p")
        if prop_block:
            for key in (
                "link-status",
                "max bpc",
                "Encoder",
                "Broadcast RGB",
                "EDID",
            ):
                for pline in prop_block.splitlines():
                    if key in pline:
                        lines.append(f"  drm_prop: {pline.strip()}")
                        break

        active = self._parse_active_kmsprint_mode(port)
        active_label = active.get("mode_label")

        for mode in self._parse_kmsprint_modes(port):
            flag = (
                " [ACTIVE]"
                if active_label == mode.get("mode_label")
                else ""
            )
            lines.append(
                "  kms_mode:"
                f" {mode['mode_label']},"
                f" pixel_clock_mhz={mode['clock_mhz']},"
                f" h={mode['hpix']}+{mode['hss']}+"
                f"{mode['hse']}+{mode['hfl']},"
                f" v={mode['vpi']}+{mode['vss']}+"
                f"{mode['vse']}+{mode['vfl']}"
                f"{flag}"
            )

        return "\n".join(lines)

    def _timing_one(self, port):
        if port.get("status") != "connected":
            return (
                f"PORT{port['port']} ({port.get('name')}): "
                "timing unavailable (not connected)"
            )

        timing = self._parse_active_kmsprint_mode(port)
        if not timing:
            return (
                f"PORT{port['port']} ({port.get('name')}): "
                "timing unavailable (install kmsprint on DUT)"
            )

        htotal = (
            int(timing["hpix"])
            + int(timing["hss"])
            + int(timing["hse"])
            + int(timing["hfl"])
        )
        vtotal = (
            int(timing["vpi"])
            + int(timing["vss"])
            + int(timing["vse"])
            + int(timing["vfl"])
        )

        return (
            f"PORT{port['port']} ({port.get('name')}): "
            f"mode={timing['mode_label']}, "
            f"pixel_clock_mhz={timing['clock_mhz']}, "
            f"refresh_hz={timing['rr_float']}, "
            f"horizontal={timing['hpix']}+{timing['hss']}+"
            f"{timing['hse']}+{timing['hfl']}={htotal}, "
            f"vertical={timing['vpi']}+{timing['vss']}+"
            f"{timing['vse']}+{timing['vfl']}={vtotal}, "
            f"sync_h={timing['hsk']}, sync_v={timing['vsk']}"
        )

    def _bandwidth_one(self, port, bits_per_pixel=24):
        if port.get("status") != "connected":
            return (
                f"PORT{port['port']} ({port.get('name')}): "
                "bandwidth unavailable (not connected)"
            )

        timing = self._parse_active_kmsprint_mode(port)
        if not timing:
            return (
                f"PORT{port['port']} ({port.get('name')}): "
                "bandwidth unavailable (no active timing)"
            )

        clock_mhz = float(timing["clock_mhz"])
        rgb_gbps = clock_mhz * bits_per_pixel / 1000.0

        htotal = (
            int(timing["hpix"])
            + int(timing["hss"])
            + int(timing["hse"])
            + int(timing["hfl"])
        )
        vtotal = (
            int(timing["vpi"])
            + int(timing["vss"])
            + int(timing["vse"])
            + int(timing["vfl"])
        )
        refresh = float(timing["rr_float"])
        link_clock_mhz = htotal * vtotal * refresh / 1_000_000.0

        return (
            f"PORT{port['port']} ({port.get('name')}): "
            f"bpp_assumed={bits_per_pixel}, "
            f"pixel_clock_mhz={clock_mhz:.3f}, "
            f"est_rgb_pixel_data_gbps={rgb_gbps:.3f}, "
            f"est_total_link_clock_mhz={link_clock_mhz:.3f}, "
            f"mode={timing['mode_label']}, "
            f"encoder=TMDS (from DRM)"
        )

    def _link_info_one(self, port):
        block = self._kmsprint_connector_block(port, "p")
        if not block:
            return (
                f"PORT{port['port']} ({port.get('name')}): "
                "link info unavailable (kmsprint missing)"
            )

        header = block.splitlines()[0].strip()
        fields = {
            "connector_header": header,
        }

        for line in block.splitlines():
            stripped = line.strip()
            if stripped.startswith("link-status"):
                fields["link_status"] = stripped
            elif "max bpc" in stripped:
                fields["max_bpc"] = stripped
            elif stripped.startswith("Encoder"):
                fields["encoder"] = stripped
            elif stripped.startswith("DPMS"):
                fields["dpms"] = stripped

        return (
            f"PORT{port['port']} ({port.get('name')}): "
            + ", ".join(
                f"{key}={value}"
                for key, value in fields.items()
            )
        )

    def _set_mode_on_dut(self, port, resolution, refresh):
        sysfs_q = shlex.quote(port.get("sysfs", ""))
        name_q = shlex.quote(port.get("name", ""))
        mode_q = shlex.quote(f"{resolution}@{refresh}")

        script = f"""
set -eu

if ! command -v modetest >/dev/null 2>&1; then
  echo 'EMBITE_ERROR=modetest not found on DUT (install libdrm-tests)' >&2
  exit 1
fi

sysfs={sysfs_q}
name={name_q}
mode_spec={mode_q}

card=$(basename "$(dirname "$sysfs")")
driver=$(sed -n 's/^DRIVER=//p' "/sys/class/drm/$card/device/uevent" 2>/dev/null | head -1)
if [ -z "$driver" ]; then
  driver=$(basename "$(readlink -f "/sys/class/drm/$card/device/driver")" 2>/dev/null || true)
fi

if [ -z "$driver" ] || [ "$driver" = "driver" ]; then
  echo 'EMBITE_ERROR=could not determine DRM driver' >&2
  exit 1
fi

list=$(modetest -M "$driver" -c 2>/dev/null)
connector_id=$(printf '%s\\n' "$list" | awk -v tgt="$name" '
  /^[[:space:]]*id/ {{ cid=$2; gsub(/,/,"",cid); cname="" }}
  /^[[:space:]]*name/ {{
    line=$0; sub(/^[[:space:]]*name[[:space:]]+/,"",line);
    cname=line
  }}
  cname==tgt && cid {{ print cid; exit }}
')

crtc_id=$(printf '%s\\n' "$list" | awk '
  /^CRTCs:/ {{ in_crtc=1; next }}
  /^[^[:space:]]/ && in_crtc {{ exit }}
  in_crtc && /^[[:space:]]*id/ {{ print $2; gsub(/,/,"",$2); exit }}
')

if [ -z "$connector_id" ]; then
  echo "EMBITE_ERROR=connector $name not found in modetest output" >&2
  exit 1
fi

if [ -z "$crtc_id" ]; then
  echo 'EMBITE_ERROR=no CRTC available' >&2
  exit 1
fi

modetest -M "$driver" -s "${{connector_id}}@${{crtc_id}}:$mode_spec" >/dev/null 2>&1
printf 'OK\\n'
"""

        output, error = self._run_bash_script(
            script,
            timeout=60,
        )
        combined = (error or "") + (output or "")
        if "EMBITE_ERROR=" in combined or "OK" not in output:
            message = error or output or "HDMI_SET_MODE failed"
            if port.get("status") == "connected":
                modes = port.get("modes") or []
                if resolution not in modes and not any(
                    m.startswith(resolution) for m in modes
                ):
                    raise BlockedActionError(
                        f"Mode {resolution} is not advertised for "
                        f"PORT{port['port']}. Available: "
                        + ", ".join(modes[:10])
                        + ("..." if len(modes) > 10 else "")
                    )
            raise RuntimeError(message.strip())

    def _query_active_mode(self, port):
        if port.get("status") != "connected":
            return "none (disconnected)"

        sysfs = port.get("sysfs", "")
        script = f'''
set -eu
sysfs="{sysfs}"
name="{port.get('name', '')}"

if command -v kmsprint >/dev/null 2>&1; then
  kmsprint 2>/dev/null | while IFS= read -r line; do
    case "$line" in
      *"$name"*)
        printf '%s\\n' "$line"
        exit 0
        ;;
    esac
  done
fi

if [ -f "$sysfs/enabled" ]; then
  en=$(tr -d '\\n' < "$sysfs/enabled")
  if [ "$en" = "enabled" ] && [ -f "$sysfs/modes" ]; then
    head -1 "$sysfs/modes" | tr -d '\\n'
    exit 0
  fi
fi

printf 'unknown\\n'
'''

        output, _error = self._run_bash_script(script)
        line = (output or "").strip().splitlines()
        if not line:
            return "unknown"
        return line[-1].strip() or "unknown"

    # ==========================================================
    # EDID PARSING (host-side, from hex captured on DUT)
    # ==========================================================

    def _parse_edid(self, edid_hex):
        result = {
            "present": False,
            "checksum_valid": False,
            "manufacturer": "",
            "product_name": "",
            "serial": "",
            "preferred_mode": "",
        }

        if not edid_hex or len(edid_hex) < 256:
            return result

        try:
            data = bytes.fromhex(edid_hex[:256])
        except ValueError:
            return result

        if data[:8] != bytes.fromhex("00ffffffffffff00"):
            return result

        result["present"] = True
        result["checksum_valid"] = (sum(data[:128]) % 256) == 0

        result["manufacturer"] = self._edid_manufacturer(data[8:10])
        product_code = struct.unpack("<H", data[10:12])[0]
        result["product_name"] = f"0x{product_code:04x}"

        serial_raw = struct.unpack("<I", data[12:16])[0]
        if serial_raw:
            result["serial"] = str(serial_raw)

        result["product_name"] = (
            self._edid_descriptor_text(data, 0xFC)
            or result["product_name"]
        )

        preferred = self._edid_preferred_mode(data)
        if preferred:
            result["preferred_mode"] = preferred

        return result

    def _edid_manufacturer(self, vendor_bytes):
        if len(vendor_bytes) < 2:
            return ""
        value = struct.unpack(">H", vendor_bytes)[0]
        c1 = chr(((value >> 10) & 0x1F) + ord("A") - 1)
        c2 = chr(((value >> 5) & 0x1F) + ord("A") - 1)
        c3 = chr((value & 0x1F) + ord("A") - 1)
        return f"{c1}{c2}{c3}"

    def _edid_descriptor_text(self, data, tag):
        for offset in (54, 72, 90, 108):
            block = data[offset : offset + 18]
            if len(block) < 18:
                continue
            if block[0] != 0 or block[1] != 0 or block[2] != 0:
                continue
            if block[3] != tag:
                continue
            text = block[5:18].decode("latin-1", errors="ignore")
            return text.strip()
        return ""

    def _edid_preferred_mode(self, data):
        dtd = data[38:54]
        if dtd[0] == 0 and dtd[1] == 0:
            return ""
        ha = ((dtd[4] & 0xF0) << 4) | dtd[2]
        va = ((dtd[7] & 0xF0) << 4) | dtd[5]
        if ha and va:
            return f"{ha}x{va}"
        return ""

    # ==========================================================
    # HELPERS
    # ==========================================================

    def _parse_port_numbers(self, port_arguments):
        requested = []
        for argument in port_arguments:
            try:
                port_number = int(str(argument))
            except ValueError as exc:
                raise ValueError(
                    f"Invalid HDMI port number: {argument}"
                ) from exc

            if port_number <= 0:
                raise ValueError(
                    f"HDMI port number must be greater than zero: "
                    f"{port_number}"
                )

            if port_number not in requested:
                requested.append(port_number)

        return requested

    def _hdmi_skip_message(self):
        if not self.context.get(
            "hdmi.detect_ran",
            False,
        ):
            return None

        if self.context.get(
            "hdmi.ports",
            [],
        ):
            return None

        return (
            "No HDMI ports on this DUT after discovery; skipped."
        )

    def _selected_ports(self):
        skip_message = self._hdmi_skip_message()

        if skip_message:
            return []

        selected = self.context.get(
            "hdmi.selected_ports",
            [],
        )

        if not selected:
            raise RuntimeError(
                "No HDMI port selected. Run HDMI_DETECT then "
                "HDMI_SELECT before this action."
            )

        return selected

    def _for_each_selected(self, callback):
        skip_message = self._hdmi_skip_message()

        if skip_message:
            return skip_message

        lines = []

        for port in self._selected_ports():
            if lines:
                lines.append("")
            lines.append(callback(port))
        return "\n".join(lines)

    def _parse_key_value_block(self, text):
        fields = {}
        for line in (text or "").splitlines():
            line = line.strip()
            if "=" not in line:
                continue
            key, value = line.split("=", 1)
            fields[key.strip()] = value.strip()
        return fields

    def _format_port_list(self, ports):
        if not ports:
            return self._no_hdmi_ports_message()

        lines = []
        for port in ports:
            if lines:
                lines.append("")
            block = [
                f"[PORT{port['port']}]",
                f"Connector  : {port.get('name')}",
                f"DRM card   : {port.get('card')}",
                f"Direction  : {port.get('direction')}",
                f"Link       : {port.get('status')}",
                f"Enabled    : {port.get('enabled')}",
            ]

            backend = port.get("backend", "")
            if backend:
                block.append(f"Backend    : {backend}")

            if self._is_legacy_port(port):
                legacy_state = port.get(
                    "legacy_state",
                )

                if legacy_state:
                    block.append(
                        f"TV service : {legacy_state}"
                    )

            lines.extend(block)
        return "\n".join(lines)

    def _format_detected_ports(self, ports):
        if not ports:
            return self._no_hdmi_ports_message()

        summary = self._discovery_backend_summary(ports)
        header = (
            f"Detected {len(ports)} HDMI port(s) ({summary}). "
            "Use HDMI_SELECT <port> for subsequent actions."
        )

        expected = self.config.get("expected_ports")
        if expected is not None and not self.config.get(
            "strict_port_count",
            False,
        ):
            try:
                expected_count = int(expected)
            except (TypeError, ValueError):
                expected_count = None
            if (
                expected_count is not None
                and len(ports) != expected_count
            ):
                header += (
                    f" Note: hdmi.expected_ports is "
                    f"{expected_count} but strict_port_count "
                    "is false (informational only)."
                )

        return header + "\n\n" + self._format_port_list(ports)