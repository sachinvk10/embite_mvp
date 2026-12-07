"""
HTML report helpers — board profile tables and USB inventory layout.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any


_PROFILE_LABELS = {
    "hostname": "Hostname",
    "board_model": "Board model",
    "ip_address": "IP address",
    "os": "Operating system",
    "kernel": "Kernel",
    "architecture": "Architecture",
    "cpu_cores": "CPU cores",
    "cpu_info": "CPU",
    "memory": "Memory",
}


def metadata_value_present(value) -> bool:
    if value is None:
        return False

    text = str(value).strip()

    if not text:
        return False

    if text.upper() in {
        "N/A",
        "NONE",
        "UNKNOWN",
    }:
        return False

    return True


def parse_board_profile_rows(
    profile_text: str,
) -> list[tuple[str, str]]:
    rows = []

    for line in profile_text.splitlines():
        if "=" not in line:
            continue

        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()

        if not metadata_value_present(value):
            continue

        label = _PROFILE_LABELS.get(
            key,
            key.replace("_", " ").title(),
        )
        rows.append((label, value))

    return rows


def _escape_html(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


_VALIDATION_HEADING_BY_STEM = {
    "system": "System Validation",
    "USB": "USB Storage Validation",
    "USB_inventory": "USB Validation",
    "peripheral_metadata": "Peripheral Metadata Validation",
    "HDMI": "HDMI Validation",
    "HDMI_connected": "HDMI Validation (display connected)",
    "HDMI_display_board": "HDMI Display Validation",
    "PM": "Power Management Validation",
    "PM_read_only": "Power Management Validation",
    "PM_inventory": "Power Management Validation",
    "PM_cpu": "Power Management Validation",
    "PM_thermal": "Power Management Validation",
    "NET": "Network Validation",
    "NET_read_only": "Network Validation",
    "NET_inventory": "Network Validation",
    "NET_ethernet": "Network Validation",
    "NET_wireless": "Network Validation",
    "PCIe": "PCIe Validation",
    "NVMe": "NVMe Validation",
    "Storage": "Storage Validation",
    "serial_read_only": "Serial Validation",
}


def test_file_validation_heading(file_path: str) -> str:
    """
    Map a ``tests/*.tst`` path to a report section title
    (e.g. USB Validation, Network Validation).
    """

    stem = Path(file_path).stem

    if stem in _VALIDATION_HEADING_BY_STEM:
        return _VALIDATION_HEADING_BY_STEM[stem]

    stem_lower = stem.lower()

    if stem_lower.startswith("usb"):
        return "USB Validation"

    if stem_lower.startswith("net"):
        return "Network Validation"

    if stem_lower.startswith("hdmi"):
        return "HDMI Validation"

    if stem_lower.startswith("pm"):
        return "Power Management Validation"

    if "pcie" in stem_lower:
        return "PCIe Validation"

    if "nvme" in stem_lower:
        return "NVMe Validation"

    words = stem.replace("_", " ").strip()

    if not words:
        return "Test Validation"

    return words.title() + " Validation"


def test_file_display_path(file_path: str) -> str:
    """Short relative-style path for subtitles under validation headings."""

    text = str(file_path).replace("\\", "/")
    marker = "/tests/"

    if marker in text:
        return "tests/" + text.split(marker, 1)[1]

    name = Path(text).name

    if name.endswith(".tst"):
        return "tests/" + name

    return text


def html_board_profile_table(
    profile_text: str,
) -> str:
    rows = parse_board_profile_rows(profile_text)

    if not rows:
        return "<p class='muted'>(not collected)</p>"

    body = []

    for label, value in rows:
        body.append(
            "<tr><th>"
            + _escape_html(label)
            + "</th><td>"
            + _escape_html(value)
            + "</td></tr>"
        )

    return (
        "<div class='table-scroll'><table class='profile-table table-compact'><tbody>"
        + "".join(body)
        + "</tbody></table></div>"
    )


_USB_DEVICE_HEADER = re.compile(
    r"^\[USB DEVICE \d+\]\s*$",
    re.IGNORECASE,
)


def parse_usb_device_blocks(text: str) -> list[dict[str, str]]:
    """
    Parse USB_LIST / USB_PERIPHERALS text into per-device metadata dicts.
    Only fields with available values are kept.
    """

    devices: list[dict[str, str]] = []
    current: dict[str, str] | None = None

    for raw_line in text.splitlines():
        line = raw_line.strip()

        if not line:
            continue

        if line.startswith("==="):
            continue

        if line.startswith("USB peripherals summary"):
            continue

        if _USB_DEVICE_HEADER.match(line):
            if current:
                devices.append(current)

            current = {}
            continue

        if line in {"(none)",}:
            continue

        if ":" not in line:
            continue

        if current is None:
            continue

        key, value = line.split(":", 1)
        key = key.strip()
        value = value.strip()

        if not metadata_value_present(value):
            continue

        current[key] = value

    if current:
        devices.append(current)

    return devices


def collect_usb_inventory_from_runs(
    test_runs: list[dict],
) -> list[dict[str, str]]:
    """
    Prefer USB_LIST output; fall back to USB_PERIPHERALS if needed.
    De-dupe by USB Path.
    """

    merged: list[dict[str, str]] = []
    seen_paths: set[str] = set()

    def ingest(action_name: str) -> bool:
        found = False

        for test_run in test_runs:
            for result in test_run.get("results", []):
                token = _action_token(result)

                if token != action_name:
                    continue

                if result.get("status") != "PASS":
                    continue

                text = str(result.get("result") or "")
                blocks = parse_usb_device_blocks(text)

                if not blocks:
                    continue

                found = True

                for block in blocks:
                    path = block.get(
                        "USB Path",
                        "",
                    )

                    if path and path in seen_paths:
                        continue

                    if path:
                        seen_paths.add(path)

                    merged.append(block)

        return found

    if ingest("USB_LIST"):
        return merged

    ingest("USB_PERIPHERALS")
    return merged


def _action_token(result: dict) -> str:
    raw = result.get("raw") or result.get("action") or ""
    return str(raw).split()[0].upper()


def html_usb_inventory_section(
    devices: list[dict[str, str]],
) -> str:
    if not devices:
        return ""

    parts = [
        "<section id='usb-inventory'>",
        "<h2>USB inventory</h2>",
        "<p class='muted'>Detected external USB devices "
        f"({len(devices)}) — available metadata only.</p>",
    ]

    field_order = [
        "Role",
        "Product",
        "Manufacturer",
        "USB Path",
        "Vendor ID",
        "Product ID",
        "Serial",
        "Speed",
        "USB Version",
        "Device Class",
        "Interface Classes",
        "Interface SubCls",
        "HID Protocols",
        "Driver",
        "Bus",
        "Device",
    ]

    for index, device in enumerate(devices, start=1):
        title_role = device.get("Role", "Device")
        title_product = device.get("Product", "")

        title = f"Device {index} — {title_role}"

        if title_product:
            title += f" ({title_product})"

        parts.append(
            "<div class='usb-device'>"
            "<h4>"
            + _escape_html(title)
            + "</h4>"
        )
        parts.append(
            "<div class='table-scroll'><table class='meta-table table-compact'><tbody>"
        )

        used_keys = set()

        for field in field_order:
            if field not in device:
                continue

            used_keys.add(field)
            parts.append(
                "<tr><th>"
                + _escape_html(field)
                + "</th><td>"
                + _escape_html(device[field])
                + "</td></tr>"
            )

        for field, value in device.items():
            if field in used_keys:
                continue

            parts.append(
                "<tr><th>"
                + _escape_html(field)
                + "</th><td>"
                + _escape_html(value)
                + "</td></tr>"
            )

        parts.append("</tbody></table></div>")

    parts.append("</section>")

    return "\n".join(parts)


def summarize_usb_action_for_report(
    result: dict,
    has_inventory_section: bool,
) -> str | None:
    """
    Return HTML detail cell for USB inventory-related DSL rows.

    When None, caller uses default full detail rendering.
    """

    token = _action_token(result)

    if token not in {
        "USB_LIST",
        "USB_PERIPHERALS",
    }:
        return None

    text = ""

    if result.get("status") == "PASS":
        text = str(result.get("result") or "")

    count = len(parse_usb_device_blocks(text))

    if has_inventory_section and count:
        return (
            "<span class='muted'>"
            + _escape_html(
                f"{count} device(s) — see USB inventory section."
            )
            + "</span>"
        )

    if count:
        return _escape_html(f"{count} device(s) detected.")

    return _escape_html(text or "No devices detected.")


def _first_pass_result_text(
    test_runs: list[dict],
    action_name: str,
) -> str:
    for test_run in test_runs:
        for result in test_run.get("results", []):
            if _action_token(result) != action_name:
                continue

            if result.get("status") != "PASS":
                continue

            return str(result.get("result") or "")

    return ""


def parse_pm_capability_rows(
    text: str,
) -> list[tuple[str, str]]:
    rows = []

    for raw_line in text.splitlines():
        line = raw_line.strip()

        if not line or line.startswith("["):
            continue

        if ":" not in line:
            continue

        label, value = line.split(":", 1)
        label = label.strip()
        value = value.strip()

        if not metadata_value_present(value):
            continue

        if value.lower() == "no":
            continue

        rows.append((label, value))

    return rows


def parse_pm_cpu_summary(
    text: str,
) -> dict[str, str]:
    summary: dict[str, str] = {}
    in_cpu0 = False

    for raw_line in text.splitlines():
        line = raw_line.strip()

        if line == "[CPU 0]":
            in_cpu0 = True
            continue

        if line.startswith("[CPU ") and line != "[CPU 0]":
            break

        if not in_cpu0 or ":" not in line:
            continue

        label, value = line.split(":", 1)
        label = label.strip()
        value = value.strip()

        if label in {
            "Governor",
            "Current freq",
            "Max freq",
        }:
            summary[label] = value

    return summary


def parse_pm_thermal_rows(
    text: str,
) -> list[tuple[str, str]]:
    rows = []
    zone_label = ""

    for raw_line in text.splitlines():
        line = raw_line.strip()

        if line.startswith("[Zone "):
            zone_label = line.strip("[]")
            continue

        if ":" not in line or not zone_label:
            continue

        label, value = line.split(":", 1)
        label = label.strip()
        value = value.strip()

        if label in {"Type", "Temperature"}:
            rows.append(
                (f"{zone_label} {label}", value)
            )

    return rows


def parse_pm_throttle_summary(
    text: str,
) -> str:
    for raw_line in text.splitlines():
        line = raw_line.strip()

        if line.startswith("vcgencmd throttled"):
            return line.split(":", 1)[-1].strip()

    for raw_line in text.splitlines():
        line = raw_line.strip()

        if "throttl" in line.lower() and ":" in line:
            return line

    return ""


def parse_hdmi_port_blocks(
    text: str,
) -> list[dict[str, str]]:
    ports: list[dict[str, str]] = []
    current: dict[str, str] | None = None

    for raw_line in text.splitlines():
        line = raw_line.strip()

        if line.startswith("[PORT") and line.endswith("]"):
            if current:
                ports.append(current)

            current = {
                "Port": line.strip("[]"),
            }
            continue

        if current is None or ":" not in line:
            continue

        label, value = line.split(":", 1)
        current[label.strip()] = value.strip()

    if current:
        ports.append(current)

    return ports


def html_pm_summary_section(
    test_runs: list[dict],
) -> str:
    cap_text = _first_pass_result_text(
        test_runs,
        "PM_LIST",
    )
    cpu_text = _first_pass_result_text(
        test_runs,
        "PM_CPU_INFO",
    )
    thermal_text = _first_pass_result_text(
        test_runs,
        "PM_THERMAL",
    )
    throttle_text = _first_pass_result_text(
        test_runs,
        "PM_THROTTLE",
    )

    if not any(
        [
            cap_text,
            cpu_text,
            thermal_text,
            throttle_text,
        ]
    ):
        return ""

    parts = [
        "<section id='pm-summary'>",
        "<h2>Power management</h2>",
        "<p class='muted'>Read-only PM snapshot (no P/C-state validation).</p>",
    ]

    cap_rows = parse_pm_capability_rows(cap_text)

    if cap_rows:
        parts.append("<h3>Capabilities</h3>")
        parts.append(
            "<div class='table-scroll'><table class='meta-table table-compact'><tbody>"
        )

        for label, value in cap_rows:
            parts.append(
                "<tr><th>"
                + _escape_html(label)
                + "</th><td>"
                + _escape_html(value)
                + "</td></tr>"
            )

        parts.append("</tbody></table></div>")

    cpu = parse_pm_cpu_summary(cpu_text)

    if cpu:
        parts.append("<h3>CPU (core 0)</h3>")
        parts.append(
            "<div class='table-scroll'><table class='meta-table table-compact'><tbody>"
        )

        for label, value in cpu.items():
            parts.append(
                "<tr><th>"
                + _escape_html(label)
                + "</th><td>"
                + _escape_html(value)
                + "</td></tr>"
            )

        parts.append("</tbody></table></div>")

    thermal_rows = parse_pm_thermal_rows(
        thermal_text
    )

    if thermal_rows:
        parts.append("<h3>Thermal</h3>")
        parts.append(
            "<div class='table-scroll'><table class='meta-table table-compact'><tbody>"
        )

        for label, value in thermal_rows:
            parts.append(
                "<tr><th>"
                + _escape_html(label)
                + "</th><td>"
                + _escape_html(value)
                + "</td></tr>"
            )

        parts.append("</tbody></table></div>")

    throttle = parse_pm_throttle_summary(
        throttle_text
    )

    if throttle:
        parts.append("<h3>Throttling</h3>")
        parts.append(
            "<div class='table-scroll'><table class='meta-table table-compact'><tbody><tr><th>"
            "Status</th><td>"
            + _escape_html(throttle)
            + "</td></tr></tbody></table></div>"
        )

    parts.append("</section>")

    return "\n".join(parts)


def html_hdmi_summary_section(
    test_runs: list[dict],
) -> str:
    text = _first_pass_result_text(
        test_runs,
        "HDMI_LIST",
    )

    if not text:
        text = _first_pass_result_text(
            test_runs,
            "HDMI_DETECT",
        )

    ports = parse_hdmi_port_blocks(text)

    if not ports:
        return ""

    parts = [
        "<section id='hdmi-summary'>",
        "<h2>HDMI ports</h2>",
        "<div class='table-scroll'><table class='summary-table table-compact'><thead><tr>"
        "<th>Port</th><th>Connector</th><th>Link</th>"
        "<th>Enabled</th><th>Direction</th>"
        "</tr></thead><tbody>",
    ]

    for port in ports:
        parts.append(
            "<tr><td>"
            + _escape_html(port.get("Port", ""))
            + "</td><td>"
            + _escape_html(port.get("Connector", ""))
            + "</td><td>"
            + _escape_html(port.get("Link", ""))
            + "</td><td>"
            + _escape_html(port.get("Enabled", ""))
            + "</td><td>"
            + _escape_html(port.get("Direction", ""))
            + "</td></tr>"
        )

    parts.append("</tbody></table></div></section>")

    return "\n".join(parts)


def summarize_pm_action_for_report(
    result: dict,
    has_pm_section: bool,
) -> str | None:
    token = _action_token(result)

    if token not in {
        "PM_LIST",
        "PM_CPU_INFO",
        "PM_THERMAL",
        "PM_THROTTLE",
        "PM_DETECT",
        "PM_POWER_SUPPLY",
        "PM_SUSPEND_INFO",
    }:
        return None

    if not has_pm_section:
        return None

    if result.get("status") != "PASS":
        return _escape_html(
            str(result.get("error") or "")
        )

    return (
        "<span class='muted'>"
        + _escape_html(
            "Summarized in Power management section."
        )
        + "</span>"
    )


_NET_PORT_HEADER = re.compile(
    r"^\[PORT(\d+)\]\s+(\S+)\s*$",
)


def parse_net_interface_blocks(
    text: str,
) -> list[dict[str, str]]:
    interfaces: list[dict[str, str]] = []
    current: dict[str, str] | None = None

    for raw_line in text.splitlines():
        line = raw_line.strip()
        header = _NET_PORT_HEADER.match(line)

        if header:
            if current:
                interfaces.append(current)

            current = {
                "Port": f"PORT{header.group(1)}",
                "Name": header.group(2),
            }
            continue

        if current is None or ":" not in line:
            continue

        label, value = line.split(":", 1)
        label = label.strip()
        value = value.strip()

        if not metadata_value_present(value):
            continue

        current[label] = value

    if current:
        interfaces.append(current)

    return interfaces


def html_network_summary_section(
    test_runs: list[dict],
) -> str:
    text = _first_pass_result_text(
        test_runs,
        "NET_LIST",
    )
    interfaces = parse_net_interface_blocks(text)

    if not interfaces:
        return ""

    parts = [
        "<section id='network-summary'>",
        "<h2>Networking</h2>",
        "<p class='muted'>Ethernet and other interfaces "
        f"({len(interfaces)}) — read-only snapshot.</p>",
        "<div class='table-scroll'><table class='summary-table table-compact'><thead><tr>"
        "<th>Port</th><th>Interface</th><th>Type</th>"
        "<th>Link</th><th>Operstate</th><th>MAC</th>"
        "<th>Speed</th><th>Driver</th>"
        "</tr></thead><tbody>",
    ]

    for iface in interfaces:
        carrier = iface.get("Carrier", "")

        if carrier == "link present":
            link = "up"
        elif carrier == "no link":
            link = "down"
        else:
            link = carrier or "—"

        parts.append(
            "<tr><td>"
            + _escape_html(iface.get("Port", ""))
            + "</td><td>"
            + _escape_html(iface.get("Name", ""))
            + "</td><td>"
            + _escape_html(iface.get("Type", ""))
            + "</td><td>"
            + _escape_html(link)
            + "</td><td>"
            + _escape_html(iface.get("Operstate", ""))
            + "</td><td>"
            + _escape_html(iface.get("MAC", ""))
            + "</td><td>"
            + _escape_html(iface.get("Speed", "—"))
            + "</td><td>"
            + _escape_html(iface.get("Driver", "—"))
            + "</td></tr>"
        )

    parts.append("</tbody></table></div></section>")

    return "\n".join(parts)


def summarize_net_action_for_report(
    result: dict,
    has_network_section: bool,
) -> str | None:
    token = _action_token(result)

    if token not in {
        "NET_LIST",
        "NET_DETECT",
        "NET_STATUS",
        "NET_ADDRESSES",
        "NET_ETHTOOL",
        "NET_STATS",
        "NET_ROUTES",
        "NET_GATEWAY",
        "NET_DNS",
        "NET_CAPABILITIES",
    }:
        return None

    if token == "NET_PING":
        return None

    if not has_network_section:
        return None

    if result.get("status") != "PASS":
        return _escape_html(
            str(result.get("error") or "")
        )

    if token == "NET_LIST":
        text = str(result.get("result") or "")
        count = len(parse_net_interface_blocks(text))

        if count:
            return (
                "<span class='muted'>"
                + _escape_html(
                    f"{count} interface(s) — see Networking section."
                )
                + "</span>"
            )

    return (
        "<span class='muted'>"
        + _escape_html(
            "Summarized in Networking section or test log."
        )
        + "</span>"
    )


def summarize_hdmi_list_for_report(
    result: dict,
    has_hdmi_section: bool,
) -> str | None:
    token = _action_token(result)

    if token not in {"HDMI_LIST", "HDMI_DETECT"}:
        return None

    if not has_hdmi_section:
        return None

    text = str(result.get("result") or "")
    ports = parse_hdmi_port_blocks(text)

    if ports and result.get("status") == "PASS":
        return (
            "<span class='muted'>"
            + _escape_html(
                f"{len(ports)} port(s) — see HDMI ports section."
            )
            + "</span>"
        )

    return None