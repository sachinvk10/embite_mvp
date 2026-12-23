#!/usr/bin/env python3
"""Build EmbITE Android RK TFT feasibility presentation (5–6 slides)."""

from __future__ import annotations

from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

MANUAL = Path(__file__).resolve().parent
OUTPUT = MANUAL / "EmbITE_Android_RK_TFT_Feasibility.pptx"

ACCENT = RGBColor(0x1A, 0x56, 0x8E)  # deep blue
BODY = RGBColor(0x33, 0x33, 0x33)
MUTED = RGBColor(0x66, 0x66, 0x66)


def _set_title(shape, text: str, *, size: int = 32) -> None:
    tf = shape.text_frame
    tf.clear()
    p = tf.paragraphs[0]
    p.text = text
    p.font.size = Pt(size)
    p.font.bold = True
    p.font.color.rgb = ACCENT
    p.alignment = PP_ALIGN.LEFT


def _add_bullets(shape, lines: list[str], *, size: int = 18) -> None:
    tf = shape.text_frame
    tf.word_wrap = True
    tf.margin_left = Inches(0.1)
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.text = line
        p.level = 0
        p.font.size = Pt(size)
        p.font.color.rgb = BODY
        p.space_after = Pt(8)


def _content_slide(prs: Presentation, title: str, bullets: list[str]) -> None:
    layout = prs.slide_layouts[1]  # Title and Content
    slide = prs.slides.add_slide(layout)
    _set_title(slide.shapes.title, title, size=28)
    body = slide.placeholders[1]
    _add_bullets(body, bullets)


def main() -> None:
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    # Slide 1 — Title
    slide = prs.slides.add_slide(prs.slide_layouts[0])
    _set_title(slide.shapes.title, "EmbITE on Android\nRK TFT Display Panels", size=36)
    sub = slide.placeholders[1]
    tf = sub.text_frame
    tf.text = "Feasibility & path from Linux EmbITE"
    tf.paragraphs[0].font.size = Pt(22)
    tf.paragraphs[0].font.color.rgb = MUTED
    p2 = tf.add_paragraph()
    p2.text = "Validation framework • Interactive panels • Rockchip RK series"
    p2.font.size = Pt(16)
    p2.font.color.rgb = MUTED

    _content_slide(
        prs,
        "Executive summary",
        [
            "Feasible: factory/lab validation on RK Android panels (userdebug/eng + ADB).",
            "Approach: extend current EmbITE — same CLI, project.yaml, .tst suites, HTML reports.",
            "Connection: ADB (USB or TCP); SSH only if OEM image provides it.",
            "High parity: system info, display/TFT, USB inventory, Ethernet (read-only).",
            "New for TFT: touch/input checks; limited parity on destructive USB storage.",
        ],
    )

    _content_slide(
        prs,
        "Target vs today’s Linux EmbITE",
        [
            "Today: SSH → Linux shell → sysfs, DRM, ip, parted (Pi 5, RK3588 Linux).",
            "Target: RK SoC + Android on MIPI/eDP TFT, touch, USB, Ethernet.",
            "Keep: python -m src.embite, ActionRegistry, RuntimeContext, reporting.",
            "Replace behind the scenes: BoardActions + lib/* collectors for Android.",
            "Same validation intent; different OS APIs (dumpsys, getprop, optional DRM sysfs).",
        ],
    )

    _content_slide(
        prs,
        "Feature parity (summary)",
        [
            "GET_* system DSL — reimplement via getprop / proc (same DSL names).",
            "Display / HDMI — dumpsys display, SurfaceFlinger; RK DRM when shell allows.",
            "USB inventory — sysfs / dumpsys usb (root/userdebug for full detail).",
            "NET read-only — ip, ping, connectivity (ethtool may be reduced).",
            "Storage partition/format — not on eMMC; optional OTG-only with safety flags.",
            "Touch / input — new DSL for interactive TFT (not in Linux MVP today).",
        ],
    )

    _content_slide(
        prs,
        "Changes required",
        [
            "project.yaml: connection.type adb, platform rk3588_android, capabilities block.",
            "New AdbBoardActions: connect, send_command, Android environment detection.",
            "Platform factory in embite.py — register same DSL, Android library backends.",
            "New project: e.g. projects/rk3588_android_tft/ + validation/display/touch suites.",
            "Host: Android platform-tools (adb); WSL may use Windows adb.exe for USB.",
            "Optional later: on-device agent APK if production shell is locked down.",
        ],
    )

    _content_slide(
        prs,
        "Roadmap & recommendation",
        [
            "Phase 1: ADB + GET_* + HTML report on one bench panel.",
            "Phase 2: Display/TFT suite (resolution, outputs, connected state).",
            "Phase 3: USB inventory + NET read-only (validation suite breadth).",
            "Phase 4: Touch smoke + OEM BSP hardening across SKUs.",
            "Recommendation: multi-platform EmbITE (not a full rewrite); release as “Android RK panel support”.",
            "Detail: manual/EmbITE_Android_RK_TFT_Feasibility.docx",
        ],
    )

    prs.save(OUTPUT)
    print(f"Wrote {OUTPUT} ({OUTPUT.stat().st_size} bytes)")


if __name__ == "__main__":
    main()