# USB peripheral detection (keyboard, mouse, Wi‑Fi, card reader)

EmbITE classifies **external** USB devices (not root hubs) and reports speed, USB classes, and metadata.

## DSL actions

| Action | Purpose |
|--------|---------|
| `USB_LIST` | Flat list of all external USB devices |
| `USB_PERIPHERALS` | Same metadata, grouped by **Role** |
| `USB_DETECT` | Topology ports (for storage workflows; optional for inventory) |

## Roles (EmbITE `Type` / Role field)

| Role | How it is detected |
|------|---------------------|
| `KEYBOARD_MOUSE` | HID class `03` + protocols `01` and `02` (combo dongle) |
| `KEYBOARD` | HID class `03` + protocol `01`, or product name |
| `MOUSE` | HID class `03` + protocol `02`, or product name |
| `WIFI_ADAPTER` | Wireless class `e0`, or drivers such as `rtl8xxxu`, `rtw_*`, `mt76*` |
| `NETWORK` | USB Ethernet (`r8152`, `cdc_ether`, `asix`, …) |
| `CARD_READER` | Mass storage `08` + product/manufacturer hints (“card reader”, …) |
| `STORAGE` | Mass storage disk / flash drive (not card-reader heuristic) |
| `HID` | Other HID devices |
| `HUB`, `SERIAL`, `VIDEO`, `AUDIO`, … | Other standard classes |

## Fields in the report

For each device:

- **Role** — KEYBOARD, MOUSE, WIFI_ADAPTER, etc.
- **USB Path** — Linux topology (e.g. `1-1`, `2-1.3`)
- **Vendor ID / Product ID** — hex IDs
- **Manufacturer / Product / Serial**
- **USB Version** — e.g. 2.00, 3.00
- **Speed** — negotiated speed in **Mbps** (1.5, 12, 480, 5000, …)
- **Device Class** — decoded (e.g. `00 (Composite / per-interface)`)
- **Interface Classes** — decoded (e.g. `03 (HID)`, `08 (Mass Storage)`)
- **Interface SubCls / HID Protocols** — raw hex from sysfs
- **Driver** — bound kernel drivers

HID protocols: `01` = keyboard, `02` = mouse.

## Example test file

`projects/<project>/tests/USB_inventory.tst`:

```text
USB_LIST
USB_PERIPHERALS
USB_DETECT
```

Run:

```bash
python -m src.embite projects/raspberry_pi5 --suite usb_inventory
```

Or full bench scan with HDMI:

```bash
python -m src.embite projects/raspberry_pi5 --suite peripheral_metadata
```

## If no devices appear

1. Confirm on the DUT: `lsusb` (should list more than root hubs).
2. Use a **powered hub** if needed.
3. Re-run after plug-in — no storage actions or `USB_SELECT` are required for inventory.