# Peripheral metadata — reference report

Captured from EmbITE **`peripheral_metadata`** suite on Raspberry Pi 5.

| Field | Value |
|-------|--------|
| Run log | `report/runs/raspberry_pi5_2026-12-06_182613.log` |
| Command | `python -m src.embite projects/raspberry_pi5 --suite peripheral_metadata` |
| HDMI port under test | **PORT1** (`HDMI-A-1` / micro-HDMI 1) |

---

## 1. DUT board profile

| Item | Value |
|------|--------|
| EmbITE DUT name | `raspberry_pi_5` |
| Board model | **Raspberry Pi 5 Model B Rev 1.0** |
| Hostname | `raspberrypi` |
| IPv4 | **192.168.29.234** |
| OS | Debian GNU/Linux 12 (bookworm) |
| Kernel | 6.12.96+rpt-rpi-2712 |
| Architecture | aarch64 |
| CPU cores | **4** |
| CPU | Model: Raspberry Pi 5 Model B Rev 1.0 |
| Memory | **4.0 GiB** total (~3.4 GiB available at scan) |

New DSL (also logged automatically at run start):  
`GET_BOARD_PROFILE`, `GET_BOARD_MODEL`, `GET_CPU_CORES`, `GET_CPU_INFO`

---

## 2. USB metadata

At scan time the DUT reported **only USB root hubs** (`lsusb` / sysfs). No external USB devices were enumerated.

| Action | Result |
|--------|--------|
| `USB_LIST` | No external USB devices detected |
| `USB_DETECT` | No external USB devices detected |

If devices were attached, `USB_LIST` would show per-device: path, VID/PID, manufacturer, product, serial, speed, type (HID, HUB, STORAGE, …), drivers.

**Check on bench:** cable, powered hub, `lsusb` on the Pi directly after plug-in.

Suite for USB-only inventory: `--suite usb_inventory`

---

## 3. HDMI metadata — PORT1 (display on HDMI-A-1)

| Item | Value |
|------|--------|
| Connector | `card1-HDMI-A-1` (EmbITE PORT1) |
| Link | **connected**, enabled |
| Link status | Good |
| Encoder | TMDS |
| Max bpc | 8 (up to 12) |
| PORT2 | disconnected |
| Active mode | **1920×1080 @ 60 Hz** |
| Pixel clock | **148.5 MHz** |
| Est. RGB24 data | **~3.56 Gbit/s** |
| DRM EDID blob | 256 bytes (kmsprint); sysfs EDID file empty |
| Modes enumerated | 21 (via kmsprint), incl. 1920×1080, 1680×1050, 1280×720, … |
| HDMI audio | **vc4hdmi0** (ALSA card 0) |

---

## 4. Overall status

**PASS** (board + HDMI; USB scan completed with no external devices present on DUT).

---

## Re-run

```bash
cd ~/workdir/embite_mvp
source .venv/bin/activate
export EMBITE_DUT_PASSWORD='…'
python -m src.embite projects/raspberry_pi5 --suite peripheral_metadata
```