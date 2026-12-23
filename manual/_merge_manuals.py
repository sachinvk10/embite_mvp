#!/usr/bin/env python3
"""Merge manual/*.md into EmbITE_Complete_Manual.md for Word export."""

from __future__ import annotations

from datetime import date
from pathlib import Path

MANUAL = Path(__file__).resolve().parent

SECTIONS: list[tuple[str, Path]] = [
    ("CLI User Guide", MANUAL / "CLI_User_Guide.md"),
    ("Test Suites", MANUAL / "Test_suites.md"),
    ("HDMI DSL", MANUAL / "HDMI_DSL.md"),
    ("USB Peripherals", MANUAL / "USB_peripherals.md"),
    ("Networking", MANUAL / "NET_networking.md"),
    ("Power Management", MANUAL / "PM_power_management.md"),
    ("Email Reports", MANUAL / "Email_report.md"),
    ("Execution Steps (MVP Walkthrough)", MANUAL / "Execution steps.md"),
]


def main() -> None:
    out: list[str] = [
        f"% EmbITE MVP Complete Manual\n",
        f"% EmbITE Validation Framework\n",
        f"% {date.today().isoformat()}\n\n",
        "# EmbITE MVP — Complete Manual\n\n",
        "Combined manuals: Python CLI, configuration, suites, HDMI/USB/network/PM "
        "DSL, email reporting, and MVP walkthrough.\n\n---\n\n",
    ]

    for title, path in SECTIONS:
        text = path.read_text(encoding="utf-8")
        lines = text.splitlines()
        if lines and lines[0].startswith("# "):
            lines = lines[1:]
            while lines and not lines[0].strip():
                lines.pop(0)
        out.append(f"\n\n# Part: {title}\n\n")
        out.append("\n".join(lines))
        out.append("\n\n---\n\n")

    merged = MANUAL / "EmbITE_Complete_Manual.md"
    merged.write_text("".join(out), encoding="utf-8")
    print(f"Wrote {merged} ({merged.stat().st_size} bytes)")


if __name__ == "__main__":
    main()