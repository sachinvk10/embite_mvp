#!/usr/bin/env python3
"""Generate consolidated EmbITE requirements matrix (SoC IP + Phase 1/2/3 test plan)."""

from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

MANUAL = Path(__file__).resolve().parent
OUTPUT = MANUAL / "EmbITE_Requirements_Matrix.xlsx"

# Row: (Req_ID, Validation_Phase, Topic, Subtopic, Requirement, Test_Action,
#        Command_or_Method, Pass_Criteria, Status_EmbITE_MVP, Notes,
#        Program_Scope_Future, DSL_or_Suite_Reference, Dev_Tracking_Status,
#        Priority, Owner, Target_Date, Comments)

HEADERS = [
    "Req_ID",
    "Validation_Phase",
    "Topic",
    "Subtopic",
    "Requirement",
    "Test_Action",
    "Command_or_Method",
    "Pass_Criteria",
    "Status_EmbITE_MVP",
    "Notes",
    "Program_Scope_Future",
    "DSL_or_Suite_Reference",
    "Dev_Tracking_Status",
    "Priority",
    "Owner",
    "Target_Date",
    "Comments",
]


def R(
    rid: str,
    phase: str,
    topic: str,
    sub: str,
    req: str,
    action: str = "",
    cmd: str = "",
    criteria: str = "",
    status: str = "Not Covered",
    notes: str = "",
    future: str = "",
    dsl: str = "",
    dev: str = "Not Started",
    pri: str = "",
) -> tuple:
    return (
        rid,
        phase,
        topic,
        sub,
        req,
        action,
        cmd,
        criteria,
        status,
        notes,
        future,
        dsl,
        dev,
        pri,
        "",
        "",
        "",
    )


ROWS: list[tuple] = []

# ----- Electrical / SI -----
ROWS += [
    R("VAL-001", "Electrical / SI", "Physical layer", "Signal integrity", "DDR, PCIe, HDMI, USB3 eye diagrams", "", "Lab scope/BERT", "Meet SI spec", "Not Covered", "No instruments in EmbITE", "Partner/lab", "", "N/A", "Low"),
    R("VAL-002", "Electrical / SI", "Power integrity", "Rails", "Ripple and load transient response", "", "PMIC scope", "Within datasheet", "Not Covered", "", "Partner/lab", "", "N/A", "Low"),
]

# ----- Phase 1: Bootloader -----
ROWS += [
    R("P1-001", "Phase 1 — Bootloader", "DRAM / Memory", "Integrity", "Walking-ones, address/data bus test before Linux", "mtest DRAM range", "mtest 0x80000000 0x81000000 0xaa55aa55 10", "0 errors all iterations", "Not Covered", "U-Boot console; not in EmbITE", "In Scope", "Future: bootloader stage", "Planned", "High"),
    R("P1-002", "Phase 1 — Bootloader", "Storage", "SD/eMMC", "Detect controller, bus width, raw sector read", "mmc discovery + read", "mmc list; mmc dev 0; mmc info; mmc read 0x82000000 0 0x100", "Capacity, 4/8-bit width, speed mode correct", "Not Covered", "", "In Scope", "", "Planned", "High"),
    R("P1-003", "Phase 1 — Bootloader", "PCIe & NVMe", "Enumeration", "Root complex, link width/gen, NVMe namespaces", "pci + nvme scan", "pci enum; pci long; nvme scan; nvme info", "Gen/lanes negotiated; NVMe model & LBA visible", "Not Covered", "", "In Scope", "Future PCIE.tst", "Planned", "High"),
    R("P1-004", "Phase 1 — Bootloader", "USB Host", "Enumeration", "xHCI/EHCI init and mass storage enum", "usb tree", "usb start; usb tree; usb storage", "Hubs/drives enum without timeout", "Not Covered", "Partial overlap P2 usb", "In Scope", "", "Planned", "High"),
    R("P1-005", "Phase 1 — Bootloader", "Ethernet", "PHY/TFTP", "MDIO link, MAC, TFTP transfer", "dhcp/tftp", "mii info; dhcp; tftpboot 0x82000000 test.bin", "Link 1G/2.5G; TFTP 0 drops", "Not Covered", "", "In Scope", "", "Planned", "High"),
    R("P1-006", "Phase 1 — Bootloader", "I2C / SPI / GPIO", "Low-speed buses", "PMIC/EEPROM probe; GPIO toggle", "i2c probe; gpio", "i2c bus; i2c dev 0; i2c probe; gpio toggle <pin>", "Slaves respond; scope/meter confirms GPIO", "Not Covered", "", "In Scope", "", "Planned", "Medium"),
    R("P1-007", "Phase 1 — Bootloader", "Framework", "EDK2/U-Boot", "Arch-agnostic bootloader validation harness", "Bootloader prompt automation", "U-Boot / EDK2 shell", "Repeatable script/log", "Not Covered", "JTAG/U-Boot not wired", "In Scope", "EmbITE stage=bootloader", "Planned", "High"),
]

# ----- Phase 2: Debian Linux functional -----
ROWS += [
    R("P2-001", "Phase 2 — Linux Stack", "Storage", "NVMe/SATA SMART", "Link speed and SMART health", "nvme/sd smart", "nvme smart-log /dev/nvme0; smartctl -a /dev/sda", "Health OK; link at rated speed", "Not Covered", "", "In Scope", "", "Planned", "Medium"),
    R("P2-002", "Phase 2 — Linux Stack", "Storage", "SD/eMMC timing", "Bus timing SDR104/HS400 etc.", "mmc debug ios", "cat /sys/kernel/debug/mmc0/ios", "Timing matches design", "Not Covered", "", "In Scope", "", "Planned", "High"),
    R("P2-003", "Phase 2 — Linux Stack", "Storage", "mdadm RAID", "Create RAID1/5; fail/rebuild", "mdadm manage", "mdadm --create ...; fail/remove; re-add; /proc/mdstat", "Rebuild completes", "Not Covered", "Destructive", "Optional", "", "Not Started", "Low"),
    R("P2-004", "Phase 2 — Linux Stack", "Storage", "LVM", "PV/VG/LV snapshot resize", "lvm stack", "pvcreate; vgcreate; lvcreate; lvextend", "Snapshot/resize succeed", "Not Covered", "Destructive", "Optional", "", "Not Started", "Low"),
    R("P2-005", "Phase 2 — Linux Stack", "PCIe", "Link cap vs status", "Negotiated width/speed vs capability", "lspci LnkCap/LnkSta", "lspci -vvv | grep LnkCap/LnkSta", "LnkSta matches LnkCap", "Not Covered", "", "In Scope", "Future PCIe DSL", "Planned", "High"),
    R("P2-006", "Phase 2 — Linux Stack", "USB", "Topology UAS SS", "lsusb tree SuperSpeed binding", "lsusb -t", "lsusb -t", "5000M/10000M where expected", "Partial", "EmbITE USB inventory/speed", "Enhance", "USB_LIST, USB_PERIPHERALS", "In Progress", "Medium"),
    R("P2-007", "Phase 2 — Linux Stack", "Ethernet", "Link & offload", "ethtool link and -k flags", "ethtool", "ethtool eth0; ethtool -k eth0", "Expected link and offloads", "Partial", "Read-only in EmbITE", "Enhance", "NET_ETHTOOL", "In Progress", "High"),
    R("P2-008", "Phase 2 — Linux Stack", "Ethernet", "VLAN", "VLAN subinterface create", "ip vlan", "ip link add link eth0 name eth0.100 type vlan id 100", "Interface up", "Not Covered", "Config change", "Optional", "", "Not Started", "Low"),
    R("P2-009", "Phase 2 — Linux Stack", "Ethernet", "Bonding", "Bond interface test", "ip bonding", "bonding driver config", "Failover works", "Not Covered", "", "Optional", "", "Not Started", "Low"),
    R("P2-010", "Phase 2 — Linux Stack", "Wireless", "Wi-Fi scan/regdom", "SSID scan + regulatory", "iw", "iw dev wlan0 scan; iw reg get", "Expected regulatory", "Not Covered", "", "In Scope", "net_wireless partial", "Planned", "Medium"),
    R("P2-011", "Phase 2 — Linux Stack", "Bluetooth", "BLE scan", "HCI scan", "bluetoothctl", "bluetoothctl --timeout 10 scan on", "Devices seen", "Not Covered", "", "In Scope", "", "Planned", "Medium"),
    R("P2-012", "Phase 2 — Linux Stack", "I2C", "Bus scan", "Detect slaves", "i2cdetect", "i2cdetect -y -r 1", "Expected map", "Not Covered", "", "In Scope", "", "Planned", "Medium"),
    R("P2-013", "Phase 2 — Linux Stack", "GPIO", "libgpiod", "Detect/get/set", "gpiod", "gpiodetect; gpioget; gpioset", "Pin behavior correct", "Not Covered", "", "In Scope", "", "Planned", "Medium"),
    R("P2-014", "Phase 2 — Linux Stack", "SPI", "spidev loopback", "MOSI-MISO loopback", "spidev_test", "spidev_test -D /dev/spidev0.0 -v", "Loopback pass", "Not Covered", "", "In Scope", "", "Planned", "Medium"),
    R("P2-015", "Phase 2 — Linux Stack", "UART", "Serial functional", "Beyond discovery", "serial transfer", "EmbITE SERIAL_* + app test", "Reliable comms", "Partial", "Discovery only MVP", "Enhance", "SERIAL_*", "In Progress", "Medium"),
    R("P2-016", "Phase 2 — Linux Stack", "RTC", "Clock drift", "hwclock verbose", "hwclock", "hwclock --show --verbose", "Within tolerance", "Not Covered", "", "In Scope", "", "Planned", "Low"),
    R("P2-017", "Phase 2 — Linux Stack", "Watchdog", "Hardware WDT reset", "Trigger reboot", "watchdog dev", "echo 1 > /dev/watchdog", "Hard reboot after timeout", "Not Covered", "Destructive/dangerous", "Manual only", "", "Not Started", "Low"),
    # EmbITE Phase 2 overlap (read-only integration)
    R("P2-E01", "Phase 2 — Linux Stack", "EmbITE integration", "System identity", "OS/kernel/arch/memory on DUT", "GET_* DSL", "python -m src.embite --suite os", "All PASS", "Covered", "", "", "GET_*", "Done", "High"),
    R("P2-E02", "Phase 2 — Linux Stack", "EmbITE integration", "USB inventory", "External USB devices metadata", "USB DSL", "--suite usb_inventory", "PASS", "Covered", "", "", "USB_*", "Done", "High"),
    R("P2-E03", "Phase 2 — Linux Stack", "EmbITE integration", "HDMI/display", "EDID modes link signal", "HDMI DSL", "hdmi_connected / validation", "PASS", "Partial", "No HDCP/CEC", "", "HDMI_*", "In Progress", "High"),
    R("P2-E04", "Phase 2 — Linux Stack", "EmbITE integration", "Network read-only", "Eth status routes ping DNS", "NET DSL", "net_read_only / validation", "PASS", "Covered", "", "", "NET_*", "Done", "High"),
    R("P2-E05", "Phase 2 — Linux Stack", "EmbITE integration", "PM read-only", "Thermal CPU throttle sysfs", "PM DSL", "pm_read_only / validation", "PASS", "Partial", "No stress", "", "PM_*", "In Progress", "Medium"),
    R("P2-E06", "Phase 2 — Linux Stack", "EmbITE integration", "USB storage policy", "Partition/FS on USB_SELECT only", "Storage DSL", "USB.tst + allow_overwrite", "Policy enforced", "Partial", "Disposable media only", "", "storage DSL", "In Progress", "Medium"),
]

# ----- Phase 3: Performance -----
ROWS += [
    R("P3-001", "Phase 3 — Performance", "CPU / Memory", "stress-ng thermal", "CPU stress + freq/temp monitor", "stress-ng matrixprod", "stress-ng --cpu 0 --cpu-method matrixprod --timeout 300s; watch cpufreq/temp", "Document throttle curve", "Not Covered", "", "In Scope", "", "Planned", "High"),
    R("P3-002", "Phase 3 — Performance", "CPU / Memory", "CoreMark / Geekbench / 7z", "Cross-arch compute compare", "7z b; coremark", "7z b", "Baseline recorded", "Not Covered", "", "Optional", "", "Not Started", "Low"),
    R("P3-003", "Phase 3 — Performance", "CPU / Memory", "STREAM", "RAM bandwidth Copy/Scale/Add/Triad", "STREAM build/run", "STREAM benchmark", "MB/s targets", "Not Covered", "", "In Scope", "", "Planned", "Medium"),
    R("P3-004", "Phase 3 — Performance", "CPU / Memory", "sysbench", "CPU prime + memory", "sysbench", "sysbench cpu ...; sysbench memory ...", "Scores logged", "Not Covered", "", "In Scope", "", "Planned", "Medium"),
    R("P3-005", "Phase 3 — Performance", "Storage", "fio sequential", "1M seq read/write bandwidth", "fio seq", "fio --name=seq_rw --filename=/dev/nvme0n1 --rw=readwrite --bs=1M ...", "Meet design MB/s", "Not Covered", "Raw device", "In Scope", "", "Planned", "High"),
    R("P3-006", "Phase 3 — Performance", "Storage", "fio random 4K", "IOPS latency mixed rw", "fio rand 4k", "fio --name=rand_4k --bs=4k --rwmixread=70 ...", "IOPS/latency targets", "Not Covered", "", "In Scope", "", "Planned", "High"),
    R("P3-007", "Phase 3 — Performance", "Storage", "iozone", "FS block size profile", "iozone", "iozone -a -n 512M -g 4G ... -Rb results.xls", "Exported results", "Not Covered", "", "Optional", "", "Not Started", "Low"),
    R("P3-008", "Phase 3 — Performance", "Storage", "Iometer dynamo", "Cross-platform IO worker", "dynamo", "./dynamo -i <Windows_IP> -m <Board_IP>", "Connected to GUI", "Not Covered", "", "Optional", "", "Not Started", "Low"),
    R("P3-009", "Phase 3 — Performance", "Network", "iperf3 TCP", "Bidirectional parallel streams", "iperf3", "iperf3 -s; iperf3 -c <host> -t 60 -P 4 --bidir", "Line-rate or target Gbps", "Not Covered", "EmbITE only pings", "In Scope", "NET_PING only today", "Planned", "High"),
    R("P3-010", "Phase 3 — Performance", "Network", "iperf3 UDP", "Loss and jitter", "iperf3 udp", "iperf3 -c <host> -u -b 1000M -t 30", "Loss within spec", "Not Covered", "", "In Scope", "", "Planned", "Medium"),
    R("P3-011", "Phase 3 — Performance", "Network", "netperf", "Additional net perf", "netperf", "netperf -H host", "Per test plan", "Not Covered", "", "Optional", "", "Not Started", "Low"),
]

# ----- SoC IP taxonomy (architecture reference — merged from earlier matrix) -----
ROWS += [
    R("CPU-001", "SoC IP Taxonomy", "1. Core Compute", "CPU", "Multi-core cluster topology", "", "GET_ARCHITECTURE", "Identified", "Partial", "", "Enhance", "GET_*", "In Progress", "Medium"),
    R("CPU-002", "SoC IP Taxonomy", "1. Core Compute", "CPU", "L1/L2/L3 cache coherency", "", "", "", "Not Covered", "", "TBD", "", "Not Started", "Low"),
    R("CPU-003", "SoC IP Taxonomy", "1. Core Compute", "CPU", "DVFS", "", "PM_CPU_INFO", "Governors visible", "Partial", "Read-only", "stress P3", "PM_CPU_INFO", "In Progress", "Medium"),
    R("GPU-001", "SoC IP Taxonomy", "1. Core Compute", "GPU", "3D / VideoCore / codecs / ISP", "", "", "", "Not Covered", "", "TBD", "", "Not Started", "Low"),
    R("MEM-001", "SoC IP Taxonomy", "1. Core Compute", "LPDDR", "PHY training eye refresh", "", "Lab / P1 mtest", "", "Not Covered", "P1 mtest partial DRAM", "In Scope", "P1-001", "Planned", "High"),
    R("SEC-001", "SoC IP Taxonomy", "1. Core Compute", "Security", "Boot ROM OTP TRNG crypto", "", "", "", "Not Covered", "", "In Scope", "", "Planned", "Medium"),
    R("PCIE-001", "SoC IP Taxonomy", "2. High-Speed", "PCIe", "Root/endpoint NVMe", "", "P1 pci; P2 lspci", "See Phase 1/2", "Not Covered", "", "In Scope", "P1-003 P2-005", "Planned", "High"),
    R("USB-001", "SoC IP Taxonomy", "2. High-Speed", "USB", "Host enumeration inventory", "", "USB DSL", "Devices listed", "Covered", "", "", "USB_*", "Done", "High"),
    R("USB-003", "SoC IP Taxonomy", "2. High-Speed", "USB", "Type-C PD", "", "", "", "Not Covered", "", "TBD", "", "Not Started", "Low"),
    R("HDMI-001", "SoC IP Taxonomy", "2. High-Speed", "HDMI", "EDID modes link 4K", "", "HDMI DSL", "Display validated", "Partial", "", "", "HDMI_*", "In Progress", "High"),
    R("HDMI-003", "SoC IP Taxonomy", "2. High-Speed", "HDMI", "HDCP CEC", "", "", "", "Not Covered", "", "TBD", "", "Not Started", "Low"),
    R("MIPI-001", "SoC IP Taxonomy", "2. High-Speed", "MIPI", "DSI CSI-2", "", "", "", "Not Covered", "TFT panels", "In Scope", "", "Planned", "High"),
    R("GPIO-001", "SoC IP Taxonomy", "3. Low-Speed", "GPIO", "Mux pull drive IRQ", "", "P1 gpio; P2 gpiod", "", "Not Covered", "", "In Scope", "P1-006 P2-013", "Planned", "Medium"),
    R("STOR-001", "SoC IP Taxonomy", "3. Low-Speed", "eMMC", "SDR104 HS400 boot order", "", "P1 mmc P2 ios", "", "Not Covered", "", "In Scope", "P1-002 P2-002", "Planned", "High"),
    R("AUD-002", "SoC IP Taxonomy", "3. Low-Speed", "Audio", "HDMI audio", "", "HDMI_AUDIO", "", "Partial", "", "", "HDMI_AUDIO", "In Progress", "Medium"),
    R("ETH-001", "SoC IP Taxonomy", "4. Networking", "Ethernet", "GbE MAC PHY ping", "", "NET DSL", "Link + ping", "Covered", "", "", "NET_*", "Done", "High"),
    R("ETH-005", "SoC IP Taxonomy", "4. Networking", "Ethernet", "PoE", "", "", "", "Not Covered", "", "TBD", "", "Not Started", "Low"),
    R("WIFI-001", "SoC IP Taxonomy", "4. Networking", "Wi-Fi", "Interface snapshot", "", "net_wireless", "", "Partial", "", "P2-010", "net_wireless", "In Progress", "Medium"),
    R("BT-001", "SoC IP Taxonomy", "4. Networking", "Bluetooth", "BLE", "", "P2-011", "", "Not Covered", "", "In Scope", "P2-011", "Planned", "Medium"),
    R("PMIC-001", "SoC IP Taxonomy", "5. Power Thermal", "PMIC", "Rails sequencing", "", "PM_POWER_SUPPLY", "If sysfs", "Partial", "", "P1 I2C PMIC", "PM_*", "In Progress", "Medium"),
    R("THM-001", "SoC IP Taxonomy", "5. Power Thermal", "Thermal", "Sensors throttle soak", "", "PM_THERMAL; P3 stress", "", "Partial", "No soak in MVP", "P3-001", "PM_*", "In Progress", "Medium"),
    R("CLK-001", "SoC IP Taxonomy", "5. Power Thermal", "Clock WDT", "PLL spread-spectrum WDT", "", "P2-017", "", "Not Covered", "", "In Scope", "P2-017", "Planned", "Low"),
]

# ----- EmbITE platform -----
ROWS += [
    R("PLT-001", "EmbITE Platform", "Orchestration", "CLI", "project.yaml suites DSL SSH automation", "EmbITE run", "python -m src.embite", "Reports generated", "Covered", "", "", "src/embite", "Done", "High"),
    R("PLT-002", "EmbITE Platform", "Orchestration", "validation suite", "OS USB HDMI PM NET serial read-only", "Full bench", "--suite validation", "Overall PASS", "Covered", "Pi 5", "", "validation", "Done", "High"),
    R("PLT-003", "EmbITE Platform", "Orchestration", "RK3588", "Parity with Pi 5 network/HDMI suites", "Extend project", "projects/rk3588", "Suites aligned", "Partial", "", "In Scope", "rk3588", "In Progress", "High"),
    R("PLT-004", "EmbITE Platform", "Roadmap", "StageManager shell detect", "U-Boot vs Linux prompt detect; run stage-tagged suites; boot transition", "See architecture doc", "manual/EmbITE_Stage_and_Shell_Architecture.md", "linux flag+uboot shell→boot→linux", "Not Covered", "Design done", "In Scope", "StageManager", "Planned", "High"),
    R("PLT-005", "EmbITE Platform", "Roadmap", "Performance stage", "fio/iperf/stress-ng orchestration", "Phase 3 hook", "DSL or sidecar", "Results in HTML", "Not Covered", "", "In Scope", "P3-*", "Planned", "High"),
]

STATUS_FILL = {
    "Covered": PatternFill(start_color="C6EFCE", end_color="C6EFCE", fill_type="solid"),
    "Partial": PatternFill(start_color="FFEB9C", end_color="FFEB9C", fill_type="solid"),
    "Not Covered": PatternFill(start_color="FFC7CE", end_color="FFC7CE", fill_type="solid"),
}

PHASE_SHEETS = [
    ("All_Requirements", None),
    ("Phase1_Bootloader", "Phase 1 — Bootloader"),
    ("Phase2_Linux_Stack", "Phase 2 — Linux Stack"),
    ("Phase3_Performance", "Phase 3 — Performance"),
    ("SoC_IP_Taxonomy", "SoC IP Taxonomy"),
    ("EmbITE_Platform", "EmbITE Platform"),
    ("Electrical_SI", "Electrical / SI"),
]


def write_sheet(ws, rows: list[tuple], title: str) -> None:
    ws.title = title[:31]
    ws.append(HEADERS)
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
        cell.alignment = Alignment(wrap_text=True, vertical="top")
    for row in rows:
        ws.append(row)
    for r_idx in range(2, ws.max_row + 1):
        status = ws.cell(r_idx, 9).value
        if status in STATUS_FILL:
            ws.cell(r_idx, 9).fill = STATUS_FILL[status]
        for c in range(1, len(HEADERS) + 1):
            ws.cell(r_idx, c).alignment = Alignment(wrap_text=True, vertical="top")
    widths = {
        1: 10,
        2: 22,
        3: 18,
        4: 14,
        5: 36,
        6: 28,
        7: 40,
        8: 32,
        9: 14,
    }
    for col, w in widths.items():
        ws.column_dimensions[get_column_letter(col)].width = w
    for col in range(10, len(HEADERS) + 1):
        ws.column_dimensions[get_column_letter(col)].width = 16
    ws.freeze_panes = "A2"
    if ws.max_row > 1:
        ws.auto_filter.ref = ws.dimensions

    dv_status = DataValidation(type="list", formula1='"Covered,Partial,Not Covered"', allow_blank=True)
    dv_dev = DataValidation(
        type="list",
        formula1='"Not Started,Planned,In Progress,Done,N/A"',
        allow_blank=True,
    )
    dv_pri = DataValidation(type="list", formula1='"High,Medium,Low"', allow_blank=True)
    dv_phase = DataValidation(
        type="list",
        formula1='"Electrical / SI,Phase 1 — Bootloader,Phase 2 — Linux Stack,Phase 3 — Performance,SoC IP Taxonomy,EmbITE Platform"',
        allow_blank=True,
    )
    for dv in (dv_status, dv_dev, dv_pri, dv_phase):
        ws.add_data_validation(dv)
    max_r = max(ws.max_row, 2)
    dv_status.add(f"I2:I{max_r}")
    dv_dev.add(f"M2:M{max_r}")
    dv_pri.add(f"N2:N{max_r}")
    dv_phase.add(f"B2:B{max_r}")


def main() -> None:
    wb = Workbook()
    readme = wb.active
    readme.title = "README"
    readme["A1"] = "EmbITE Consolidated Requirements Matrix"
    readme["A1"].font = Font(bold=True, size=14)
    intro = [
        "Combines: SoC IP taxonomy + Phase 1 (U-Boot/EDK2) + Phase 2 (Debian Linux) + Phase 3 (performance).",
        "Status_EmbITE_MVP = what the current Linux SSH EmbITE implements today.",
        "Phase 1/3 rows are mostly Program_Scope_Future until bootloader/perf hooks exist.",
        "Cross-reference Req_ID: P1-* P2-* P3-* map to detailed test commands in sheet columns.",
        "Regenerate: python manual/build_requirements_matrix.py",
    ]
    for i, line in enumerate(intro, start=3):
        readme[f"A{i}"] = line
    readme.column_dimensions["A"].width = 90

    for sheet_name, phase_filter in PHASE_SHEETS:
        if phase_filter is None:
            subset = ROWS
        else:
            subset = [r for r in ROWS if r[1] == phase_filter]
        write_sheet(wb.create_sheet(), subset, sheet_name)

    sm = wb.create_sheet("Summary")
    sm.append(["Validation_Phase", "Covered", "Partial", "Not Covered", "Total"])
    phases = sorted({r[1] for r in ROWS})
    for ph in phases:
        sub = [r for r in ROWS if r[1] == ph]
        sm.append([
            ph,
            sum(1 for r in sub if r[8] == "Covered"),
            sum(1 for r in sub if r[8] == "Partial"),
            sum(1 for r in sub if r[8] == "Not Covered"),
            len(sub),
        ])
    sm.append([])
    sm.append(["GRAND TOTAL", sum(1 for r in ROWS if r[8] == "Covered"),
               sum(1 for r in ROWS if r[8] == "Partial"),
               sum(1 for r in ROWS if r[8] == "Not Covered"), len(ROWS)])
    for c in "ABCDE":
        sm[f"{c}1"].font = Font(bold=True)

    wb.save(OUTPUT)
    print(f"Wrote {OUTPUT} — {len(ROWS)} requirements, {len(PHASE_SHEETS)+2} sheets")


if __name__ == "__main__":
    main()