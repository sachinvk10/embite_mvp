# HDMI display board — reference validation report

Example captured from EmbITE on **Raspberry Pi 5** with a display board on **micro-HDMI 2** (PORT2).

| Field | Value |
|-------|--------|
| Project | `raspberry_pi5` |
| DUT | `192.168.29.234` (SSH user `pi`) |
| Suite | `display_board` → `tests/HDMI_display_board.tst` |
| EmbITE run log | `report/runs/raspberry_pi5_2026-12-06_182127.log` |
| Overall result | **PASS** |

## Command

```bash
cd ~/workdir/embite_mvp
source .venv/bin/activate
export EMBITE_DUT_PASSWORD='…'   # or interactive prompt
python -m src.embite projects/raspberry_pi5 --suite display_board
```

## HDMI port map (this DUT)

| EmbITE port | Kernel connector | Pi physical | State (reference run) |
|-------------|------------------|-------------|------------------------|
| PORT1 | `card1-HDMI-A-1` | micro-HDMI 1 | disconnected |
| PORT2 | `card1-HDMI-A-2` | micro-HDMI 2 | **connected** (display board) |

## PORT2 — link and display path

| Check | Reference value |
|-------|-----------------|
| Link | `connected` |
| Enabled | `enabled` |
| DRM connector | `HDMI-A-2` (id 42) |
| DPMS | On |
| Link status | Good |
| Encoder | TMDS |
| Max bits per pixel | 8 (12 max) |
| ALSA | `card 1: vc4hdmi1 [vc4-hdmi-1]` |

## Active video (data transfer)

| Metric | Value |
|--------|--------|
| Active mode | **1024×768 @ 60.00 Hz** |
| Pixel clock | **65.000 MHz** |
| Horizontal total | 1024 + 24 + 136 + 160 = **1344** |
| Vertical total | 768 + 3 + 6 + 29 = **806** |
| Est. RGB24 pixel data | **~1.56 Gbit/s** (24 bpp × 65 MHz) |
| Est. total link clock | **~65.0 MHz** (htotal × vtotal × refresh) |

## Display capabilities (from kmsprint)

Sysfs EDID file was **0 bytes** on this Pi OS build; modes/timing were taken from **kmsprint** (install `mesa-utils` on DUT).

| Mode | Pixel clock (MHz) | Notes |
|------|-------------------|--------|
| 1024×768 @ 60.00 | 65.000 | **Active** |
| 800×600 @ 60.32 | 40.000 | Listed |
| 800×600 @ 56.25 | 36.000 | Listed |
| 848×480 @ 60.00 | 33.750 | Listed |
| 640×480 @ 59.94 | 25.175 | Listed |

## DSL actions in this suite

```
HDMI_DETECT
HDMI_SELECT 2
HDMI_STATUS
HDMI_LINK_INFO
HDMI_EDID
HDMI_EDID_DUMP
HDMI_MODES
HDMI_TIMING
HDMI_BANDWIDTH
HDMI_CURRENT_MODE
HDMI_AUDIO_DETAIL
```

## Notes for other boards

- Replace `HDMI_SELECT 2` if the display board uses PORT1.
- Set `hdmi.expected_ports` in `project.yaml` to match the DUT.
- For full sysfs EDID (manufacturer/serial), ensure the DRM driver exposes `/sys/class/drm/.../edid`; otherwise use `HDMI_EDID_DUMP` kmsprint section as capability evidence.
- `HDMI_SET_MODE` still requires `modetest` (`libdrm-tests`) when you add mode-switch tests.