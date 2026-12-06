"""
EmbITE MVP - Power Management (PM) validation library.

Read-only PM inspection for Linux DUTs over SSH: CPU frequency scaling,
idle states, thermal zones, throttling flags, power supplies, and
suspend capabilities. Does not change governors or trigger suspend.
"""

from __future__ import annotations

import re
from typing import Any


_PM_DISCOVERY_SCRIPT = r'''
set -eu

printf 'EMBITE_PM_CAPS_BEGIN\n'

if [ -d /sys/devices/system/cpu/cpu0/cpufreq ]; then
  printf 'CPUFREQ=yes\n'
else
  printf 'CPUFREQ=no\n'
fi

if [ -d /sys/devices/system/cpu/cpu0/cpuidle ]; then
  printf 'CPUIDLE=yes\n'
else
  printf 'CPUIDLE=no\n'
fi

tz_count=0
for z in /sys/class/thermal/thermal_zone*; do
  [ -d "$z" ] || continue
  tz_count=$((tz_count + 1))
done
printf 'THERMAL_ZONES=%s\n' "$tz_count"

ps_count=0
for p in /sys/class/power_supply/*; do
  [ -d "$p" ] || continue
  ps_count=$((ps_count + 1))
done
printf 'POWER_SUPPLIES=%s\n' "$ps_count"

if command -v vcgencmd >/dev/null 2>&1; then
  printf 'VCGENCMD=yes\n'
else
  printf 'VCGENCMD=no\n'
fi

if [ -r /sys/power/state ]; then
  states=$(tr '\n' ' ' < /sys/power/state | sed 's/ $//')
  printf 'POWER_STATES=%s\n' "$states"
  printf 'SYS_POWER_STATE=yes\n'
else
  printf 'SYS_POWER_STATE=no\n'
fi

cpu_count=$(nproc 2>/dev/null || echo 0)
printf 'CPU_COUNT=%s\n' "$cpu_count"
printf 'EMBITE_PM_CAPS_END\n'
'''


_PM_CPU_SCRIPT = r'''
set -eu

for cpu_dir in /sys/devices/system/cpu/cpu[0-9]*; do
  [ -d "$cpu_dir" ] || continue
  cpu=$(basename "$cpu_dir")
  num=${cpu#cpu}

  printf 'EMBITE_PM_CPU_BEGIN\n'
  printf 'CPU=%s\n' "$num"

  if [ -d "$cpu_dir/cpufreq" ]; then
    printf 'CPUFREQ=yes\n'
    for key in scaling_governor scaling_cur_freq scaling_min_freq scaling_max_freq; do
      f="$cpu_dir/cpufreq/$key"
      if [ -f "$f" ]; then
        val=$(tr -d '\n' < "$f")
        printf '%s=%s\n' "$(echo "$key" | tr '[:lower:]' '[:upper:]')" "$val"
      fi
    done
    if [ -f "$cpu_dir/cpufreq/scaling_available_governors" ]; then
      gov=$(tr '\n' ' ' < "$cpu_dir/cpufreq/scaling_available_governors" | sed 's/ $//')
      printf 'AVAILABLE_GOVERNORS=%s\n' "$gov"
    fi
  else
    printf 'CPUFREQ=no\n'
  fi

  printf 'EMBITE_PM_CPU_END\n'
done
'''


_PM_IDLE_SCRIPT = r'''
set -eu

for cpu_dir in /sys/devices/system/cpu/cpu[0-9]*; do
  [ -d "$cpu_dir/cpuidle" ] || continue
  cpu=$(basename "$cpu_dir")
  num=${cpu#cpu}

  printf 'EMBITE_PM_IDLE_CPU_BEGIN\n'
  printf 'CPU=%s\n' "$num"

  state=0
  while [ -d "$cpu_dir/cpuidle/state${state}" ]; do
    sdir="$cpu_dir/cpuidle/state${state}"
  name=""
  if [ -f "$sdir/name" ]; then
    name=$(tr -d '\n' < "$sdir/name")
  fi
  lat=""
  if [ -f "$sdir/latency" ]; then
    lat=$(tr -d '\n' < "$sdir/latency")
  fi
  printf 'STATE_%s_NAME=%s\n' "$state" "$name"
  printf 'STATE_%s_LATENCY_US=%s\n' "$state" "$lat"
  state=$((state + 1))
  done

  printf 'EMBITE_PM_IDLE_CPU_END\n'
done
'''


_PM_THERMAL_SCRIPT = r'''
set -eu

for z in /sys/class/thermal/thermal_zone*; do
  [ -d "$z" ] || continue
  idx=$(basename "$z")
  idx=${idx#thermal_zone}

  printf 'EMBITE_PM_THERMAL_BEGIN\n'
  printf 'ZONE=%s\n' "$idx"

  for key in type temp; do
    f="$z/$key"
    if [ -f "$f" ]; then
      val=$(tr -d '\n' < "$f")
      printf '%s=%s\n' "$(echo "$key" | tr '[:lower:]' '[:upper:]')" "$val"
    fi
  done

  trip=0
  while [ -f "$z/trip_point_${trip}_temp" ]; do
    t=$(tr -d '\n' < "$z/trip_point_${trip}_temp")
    type_f="$z/trip_point_${trip}_type"
    tt=""
    if [ -f "$type_f" ]; then
      tt=$(tr -d '\n' < "$type_f")
    fi
    printf 'TRIP_%s_TEMP_MC=%s\n' "$trip" "$t"
    printf 'TRIP_%s_TYPE=%s\n' "$trip" "$tt"
    trip=$((trip + 1))
  done

  printf 'EMBITE_PM_THERMAL_END\n'
done
'''


_PM_POWER_SUPPLY_SCRIPT = r'''
set -eu

for p in /sys/class/power_supply/*; do
  [ -d "$p" ] || continue
  name=$(basename "$p")

  printf 'EMBITE_PM_SUPPLY_BEGIN\n'
  printf 'NAME=%s\n' "$name"

  for key in type status capacity level voltage_now current_now online; do
    f="$p/$key"
    if [ -f "$f" ]; then
      val=$(tr -d '\n' < "$f" 2>/dev/null || true)
      if [ -n "$val" ]; then
        printf '%s=%s\n' "$(echo "$key" | tr '[:lower:]' '[:upper:]')" "$val"
      fi
    fi
  done

  printf 'EMBITE_PM_SUPPLY_END\n'
done
'''


_BLOCK_PATTERNS = {
    "caps": (
        "EMBITE_PM_CAPS_BEGIN",
        "EMBITE_PM_CAPS_END",
    ),
    "cpu": (
        "EMBITE_PM_CPU_BEGIN",
        "EMBITE_PM_CPU_END",
    ),
    "idle_cpu": (
        "EMBITE_PM_IDLE_CPU_BEGIN",
        "EMBITE_PM_IDLE_CPU_END",
    ),
    "thermal": (
        "EMBITE_PM_THERMAL_BEGIN",
        "EMBITE_PM_THERMAL_END",
    ),
    "supply": (
        "EMBITE_PM_SUPPLY_BEGIN",
        "EMBITE_PM_SUPPLY_END",
    ),
}


class PowerManagement:
    """Power-management validation via Linux sysfs and platform tools."""

    def __init__(
        self,
        board_actions,
        runtime_context,
        pm_config=None,
    ):
        self.board = board_actions
        self.context = runtime_context
        self.config = pm_config or {}

    def _run_bash_script(
        self,
        script,
        timeout=None,
    ):
        delimiter = "EMBITE_PM_BASH_END"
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

    def _discover_capabilities(self) -> dict[str, str]:
        output, error = self._run_bash_script(
            _PM_DISCOVERY_SCRIPT
        )

        if error and not output:
            raise RuntimeError(
                f"PM discovery failed: {error}"
            )

        blocks = self._parse_blocks(
            output,
            *_BLOCK_PATTERNS["caps"],
        )

        if not blocks:
            raise RuntimeError(
                "PM discovery returned no capability data."
            )

        caps = blocks[0]
        self.context.set(
            "pm.caps",
            caps,
        )

        return caps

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
        }:
            return False

        return True

    @classmethod
    def _capability_value_present(
        cls,
        key: str,
        value,
    ) -> bool:
        if value is None:
            return False

        text = str(value).strip()

        if not text:
            return False

        if key in {
            "THERMAL_ZONES",
            "POWER_SUPPLIES",
            "CPU_COUNT",
        }:
            return True

        if text.lower() == "no":
            return False

        return True

    @staticmethod
    def _khz_to_mhz(
        khz: str,
    ) -> str:
        try:
            value = int(khz)
        except (TypeError, ValueError):
            return khz

        return f"{value / 1000:.0f} MHz"

    @staticmethod
    def _mc_to_celsius(
        millidegrees: str,
    ) -> str:
        try:
            value = int(millidegrees)
        except (TypeError, ValueError):
            return millidegrees

        return f"{value / 1000:.1f} °C"

    # ----------------------------------------------------------
    # DSL: PM_LIST
    # ----------------------------------------------------------

    def list_capabilities(self):
        """
        DSL: PM_LIST

        Enumerate power-management interfaces present on the DUT.
        """

        caps = self._discover_capabilities()

        lines = [
            "[PM capabilities]",
        ]

        field_labels = [
            (
                "CPUFREQ",
                "CPU frequency scaling (cpufreq)",
            ),
            (
                "CPUIDLE",
                "CPU idle states (cpuidle)",
            ),
            (
                "THERMAL_ZONES",
                "Thermal zones",
            ),
            (
                "POWER_SUPPLIES",
                "Power supply devices",
            ),
            (
                "VCGENCMD",
                "VideoCore PM tools (vcgencmd)",
            ),
            (
                "SYS_POWER_STATE",
                "Suspend/hibernate sysfs",
            ),
            (
                "CPU_COUNT",
                "Logical CPUs",
            ),
            (
                "POWER_STATES",
                "Available sleep states",
            ),
        ]

        for key, label in field_labels:
            value = caps.get(key)

            if not self._capability_value_present(
                key,
                value,
            ):
                continue

            lines.append(
                f"{label:<36}: {value}"
            )

        return "\n".join(lines)

    # ----------------------------------------------------------
    # DSL: PM_DETECT
    # ----------------------------------------------------------

    def detect(self):
        """
        DSL: PM_DETECT

        Refresh PM capability snapshot in RuntimeContext.
        """

        caps = self._discover_capabilities()

        return (
            "PM interfaces discovered: "
            f"cpufreq={caps.get('CPUFREQ', 'no')}, "
            f"thermal_zones={caps.get('THERMAL_ZONES', '0')}, "
            f"power_supplies={caps.get('POWER_SUPPLIES', '0')}, "
            f"vcgencmd={caps.get('VCGENCMD', 'no')}"
        )

    # ----------------------------------------------------------
    # DSL: PM_CPU_INFO
    # ----------------------------------------------------------

    def cpu_info(self):
        """DSL: PM_CPU_INFO — governors and scaling frequencies per CPU."""

        output, error = self._run_bash_script(
            _PM_CPU_SCRIPT
        )

        if error and not output:
            raise RuntimeError(
                f"PM_CPU_INFO failed: {error}"
            )

        blocks = self._parse_blocks(
            output,
            *_BLOCK_PATTERNS["cpu"],
        )

        if not blocks:
            return (
                "No cpufreq data (cpu0/cpufreq not exposed on this DUT)."
            )

        lines = [
            f"[CPU frequency scaling — {len(blocks)} CPU(s)]",
        ]

        for block in blocks:
            cpu = block.get("CPU", "?")

            if lines[-1] != "":
                lines.append("")

            lines.append(f"[CPU {cpu}]")

            if block.get("CPUFREQ") == "no":
                lines.append(
                    "  cpufreq not available on this CPU"
                )
                continue

            rows = [
                (
                    "Governor",
                    block.get("SCALING_GOVERNOR"),
                ),
                (
                    "Current freq",
                    self._khz_to_mhz(
                        block.get(
                            "SCALING_CUR_FREQ",
                            "",
                        )
                    ),
                ),
                (
                    "Min freq",
                    self._khz_to_mhz(
                        block.get(
                            "SCALING_MIN_FREQ",
                            "",
                        )
                    ),
                ),
                (
                    "Max freq",
                    self._khz_to_mhz(
                        block.get(
                            "SCALING_MAX_FREQ",
                            "",
                        )
                    ),
                ),
                (
                    "Available governors",
                    block.get(
                        "AVAILABLE_GOVERNORS",
                    ),
                ),
            ]

            for label, value in rows:
                if not self._metadata_present(value):
                    continue

                lines.append(
                    f"  {label:<22}: {value}"
                )

        return "\n".join(lines)

    # ----------------------------------------------------------
    # DSL: PM_CPU_IDLE
    # ----------------------------------------------------------

    def cpu_idle(self):
        """DSL: PM_CPU_IDLE — cpuidle state names and latencies."""

        output, error = self._run_bash_script(
            _PM_IDLE_SCRIPT
        )

        if error and not output:
            raise RuntimeError(
                f"PM_CPU_IDLE failed: {error}"
            )

        blocks = self._parse_blocks(
            output,
            *_BLOCK_PATTERNS["idle_cpu"],
        )

        if not blocks:
            return "No cpuidle data exposed on this DUT."

        lines = [
            "[CPU idle states]",
        ]

        for block in blocks:
            cpu = block.get("CPU", "?")
            lines.append("")
            lines.append(f"[CPU {cpu}]")

            state_index = 0

            while True:
                name_key = f"STATE_{state_index}_NAME"
                lat_key = f"STATE_{state_index}_LATENCY_US"

                if name_key not in block:
                    break

                name = block.get(name_key, "")
                lat = block.get(lat_key, "")

                detail = name

                if self._metadata_present(lat):
                    detail += f" (latency {lat} µs)"

                lines.append(
                    f"  C{state_index}: {detail}"
                )
                state_index += 1

            if state_index == 0:
                lines.append("  (no idle states listed)")

        return "\n".join(lines)

    # ----------------------------------------------------------
    # DSL: PM_THERMAL
    # ----------------------------------------------------------

    def thermal(self):
        """DSL: PM_THERMAL — thermal zone temperatures and trip points."""

        output, error = self._run_bash_script(
            _PM_THERMAL_SCRIPT
        )

        if error and not output:
            raise RuntimeError(
                f"PM_THERMAL failed: {error}"
            )

        blocks = self._parse_blocks(
            output,
            *_BLOCK_PATTERNS["thermal"],
        )

        if not blocks:
            return "No thermal zones under /sys/class/thermal."

        lines = [
            f"[Thermal — {len(blocks)} zone(s)]",
        ]

        for block in blocks:
            zone = block.get("ZONE", "?")
            lines.append("")
            lines.append(f"[Zone {zone}]")

            zone_fields = [
                (
                    "Type",
                    block.get("TYPE"),
                ),
                (
                    "Temperature",
                    self._mc_to_celsius(
                        block.get("TEMP", "")
                    ),
                ),
            ]

            for label, value in zone_fields:
                if not self._metadata_present(value):
                    continue

                lines.append(
                    f"  {label:<14}: {value}"
                )

            trip_index = 0

            while f"TRIP_{trip_index}_TEMP_MC" in block:
                temp = self._mc_to_celsius(
                    block.get(
                        f"TRIP_{trip_index}_TEMP_MC",
                        "",
                    )
                )
                trip_type = block.get(
                    f"TRIP_{trip_index}_TYPE",
                    "",
                )

                trip_line = (
                    f"  Trip {trip_index}      : {temp}"
                )

                if self._metadata_present(
                    trip_type
                ):
                    trip_line += f" ({trip_type})"

                lines.append(trip_line)
                trip_index += 1

        return "\n".join(lines)

    _PI_THROTTLE_FLAGS = [
        (0, "Under-voltage now"),
        (1, "ARM frequency capped now"),
        (2, "Currently throttled"),
        (3, "Soft temperature limit now"),
        (16, "Under-voltage occurred"),
        (17, "ARM frequency capped occurred"),
        (18, "Throttling occurred"),
        (19, "Soft temp limit occurred"),
    ]

    # ----------------------------------------------------------
    # DSL: PM_THROTTLE
    # ----------------------------------------------------------

    def throttle(self):
        """
        DSL: PM_THROTTLE

        Raspberry Pi: vcgencmd get_throttled.
        Other DUTs: cooling device max state summary when available.
        """

        output, error = self.board.send_command(
            "command -v vcgencmd >/dev/null 2>&1 "
            "&& vcgencmd get_throttled "
            "|| true; "
            "for c in /sys/class/thermal/cooling_device*; do "
            "[ -d \"$c\" ] || continue; "
            "type=$(cat \"$c/type\" 2>/dev/null || echo unknown); "
            "cur=$(cat \"$c/cur_state\" 2>/dev/null || echo ?); "
            "max=$(cat \"$c/max_state\" 2>/dev/null || echo ?); "
            "printf 'COOLING type=%s cur=%s max=%s\\n' "
            "\"$type\" \"$cur\" \"$max\"; "
            "done",
        )

        combined = (output or "") + "\n" + (error or "")

        lines = ["[Throttling / power limit status]"]

        throttle_match = re.search(
            r"throttled=(0x[0-9a-fA-F]+)",
            combined,
        )

        if throttle_match:
            raw = throttle_match.group(1)
            value = int(raw, 16)
            lines.append(
                f"vcgencmd throttled    : {raw}"
            )

            active = []

            for bit, label in self._PI_THROTTLE_FLAGS:
                if value & (1 << bit):
                    active.append(label)

            if active:
                lines.append("Active flags:")

                for item in active:
                    lines.append(f"  - {item}")
            else:
                lines.append(
                    "No under-voltage or throttling flags set."
                )

        cooling_lines = [
            line
            for line in combined.splitlines()
            if line.startswith("COOLING ")
        ]

        if cooling_lines:
            lines.append("")
            lines.append("Cooling devices:")

            for entry in cooling_lines:
                parts = dict(
                    item.split("=", 1)
                    for item in entry.replace(
                        "COOLING ",
                        "",
                    ).split()
                    if "=" in item
                )

                ctype = parts.get("type", "?")
                cur = parts.get("cur", "?")
                max_state = parts.get("max", "?")

                lines.append(
                    f"  {ctype}: state {cur}/{max_state}"
                )

        if len(lines) == 1:
            return (
                "No vcgencmd or thermal cooling sysfs "
                "throttle data on this DUT."
            )

        return "\n".join(lines)

    # ----------------------------------------------------------
    # DSL: PM_POWER_SUPPLY
    # ----------------------------------------------------------

    def power_supply(self):
        """DSL: PM_POWER_SUPPLY — power_supply class devices (if any)."""

        output, error = self._run_bash_script(
            _PM_POWER_SUPPLY_SCRIPT
        )

        if error and not output:
            raise RuntimeError(
                f"PM_POWER_SUPPLY failed: {error}"
            )

        blocks = self._parse_blocks(
            output,
            *_BLOCK_PATTERNS["supply"],
        )

        if not blocks:
            return (
                "No /sys/class/power_supply devices "
                "(mains-powered SBC — expected)."
            )

        lines = [
            f"[Power supplies — {len(blocks)} device(s)]",
        ]

        for block in blocks:
            name = block.get("NAME", "?")
            lines.append("")
            lines.append(f"[{name}]")

            preferred = [
                "TYPE",
                "STATUS",
                "ONLINE",
                "CAPACITY",
                "LEVEL",
                "VOLTAGE_NOW",
                "CURRENT_NOW",
            ]

            for key in preferred:
                value = block.get(key)

                if not self._metadata_present(value):
                    continue

                label = key.replace(
                    "_",
                    " ",
                ).title()

                lines.append(
                    f"  {label:<14}: {value}"
                )

        return "\n".join(lines)

    # ----------------------------------------------------------
    # DSL: PM_SUSPEND_INFO
    # ----------------------------------------------------------

    def suspend_info(self):
        """
        DSL: PM_SUSPEND_INFO

        Report suspend/hibernate support from sysfs (does not suspend).
        """

        caps = self.context.get("pm.caps")

        if not caps:
            caps = self._discover_capabilities()

        if caps.get("SYS_POWER_STATE") != "yes":
            return (
                "/sys/power/state not readable — "
                "suspend info unavailable."
            )

        states = caps.get(
            "POWER_STATES",
            "",
        )

        if not states:
            state_output, _state_err = (
                self.board.send_command(
                    "tr '\\n' ' ' < /sys/power/state "
                    "2>/dev/null | sed 's/ $//'"
                )
            )
            states = (state_output or "").strip()

        output, _error = self.board.send_command(
            "for key in mem_sleep disk; do "
            "f=\"/sys/power/$key\"; "
            "[ -f \"$f\" ] || continue; "
            "printf '%s=' \"$key\"; "
            "tr '\\n' ' ' < \"$f\" | sed 's/ $//'; "
            "printf '\\n'; "
            "done"
        )

        lines = [
            "[Suspend capabilities]",
            f"Sysfs states          : {states or '(unknown)'}",
        ]

        for raw_line in (output or "").splitlines():
            if "=" not in raw_line:
                continue

            key, value = raw_line.split("=", 1)

            if not value.strip():
                continue

            lines.append(
                f"{key:<22}: {value.strip()}"
            )

        return "\n".join(lines)