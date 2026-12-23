# EmbITE Feasibility Study: Android on Rockchip (RK) TFT / Interactive Display Panels

**Document version:** 1.0  
**Audience:** Validation engineering, firmware, test automation  
**Scope:** Running EmbITE-style validation against **Android-based RK boards** used in **TFT / interactive display panels** (kiosk, signage, industrial HMI), compared with the **existing Linux SSH EmbITE MVP**.

---

## 1. Executive summary

| Item | Conclusion |
|------|------------|
| **Feasibility** | **Yes** — technically feasible for factory/lab validation on typical RK panel images (userdebug/eng, ADB enabled). |
| **Recommended approach** | **Extend current EmbITE** (same CLI, `project.yaml`, `.tst`, suites, HTML reports) with an **Android + RK platform layer**, not a full rewrite. |
| **Branding** | A release name such as **“EmbITE for Android RK Panels”** is appropriate; architecture = **multi-platform EmbITE**. |
| **Parity with Linux** | **High** for read-only: system info, display/output checks, USB inventory, Ethernet/ping. **Partial** for HDMI deep mode control. **Low** for destructive USB storage/partition workflows on internal flash. **New** capabilities needed for **touch / input** (interactive TFT). |
| **Primary connection** | **ADB** (USB or TCP). SSH optional only if the OEM image provides it. |

---

## 2. Background: existing Linux EmbITE (baseline)

### 2.1 Architecture (unchanged conceptually)

```text
project.yaml → test selection → .tst DSL → Parser/Executor → ActionRegistry
    → lib/* (USB, HDMI, NET, PM, Storage, Serial) → BoardActions → DUT
    → Run log + HTML report (+ optional email)
```

### 2.2 Linux-specific assumptions today

| Component | Linux assumption |
|-----------|------------------|
| `board_actions/board_actions.py` | `connection.type: ssh` only; Paramiko; `send_command()` via SSH `exec_command` |
| System DSL (`GET_*`) | `hostname`, `/etc/os-release`, `hostname -I`, `/proc/meminfo`, etc. |
| `lib/usb.py` | USB topology and metadata via **Linux sysfs** |
| `lib/hdmi.py` | **bash** scripts, **`/sys/class/drm`**, optional VideoCore `tvservice`; Rockchip DRM on Linux fits this model |
| `lib/network.py` | `ip`, `ethtool`, `ping` |
| `lib/pm.py` | sysfs cpufreq, thermal, power supply |
| `lib/storage.py` | `parted`, `mkfs`, mount on **block devices** from `USB_SELECT` |
| `lib/serial.py` | DUT UART via SSH + optional host `EMBITE_HOST_SERIAL_PORT` |
| `projects/rk3588/` | Example RK target configured as **SSH Linux** (e.g. Firefly), not Android |

### 2.3 What transfers without change

- Command-line: `python -m src.embite <project> [--suite …]`
- Project model: `config/project.yaml`, `tests/*.tst`, `suites:`, reporting, storage safety policy semantics
- Parser, executor, `RuntimeContext`, action registration pattern
- HTML report pipeline, suite naming, environment variable pattern (`EMBITE_*`)

---

## 3. Target: Android on RK TFT / interactive display panels

### 3.1 Typical product context

- **SoC:** Rockchip RK35xx / RK3588 class (panel reference designs).
- **Display:** MIPI/eDP/LVDS **TFT**; often secondary **HDMI out** for monitoring.
- **Interaction:** Capacitive touch, USB HID, sometimes RS-232/USB-serial for peripherals.
- **Connectivity:** **Ethernet** common; Wi‑Fi optional.
- **Firmware:** Vendor Android or AOSP-derived; factory builds often **userdebug/eng** with **ADB** and sometimes `adb root`.

### 3.2 Validation goals (aligned with current EmbITE `validation` suite concept)

| Goal | Linux EmbITE today | Android RK panel need |
|------|--------------------|------------------------|
| Board identity | `GET_*` | Build fingerprint, model, serial (policy permitting) |
| Display / TFT | HDMI_connected-style checks | Resolution, refresh, display port connected, multi-display |
| Touch / input | Not in MVP | Touch controller present, input devices, basic sanity |
| USB peripherals | USB_inventory | Touch, hub, keyboard, storage dongle |
| Network | NET_read_only | Ethernet link, IP, gateway ping |
| Power / thermal | PM_read_only | Optional throttling / thermal zones |
| Storage stress | USB partition/format | Usually **excluded** for eMMC; optional OTG-only |

---

## 4. Android-specific requirements

### 4.1 Host (where EmbITE runs)

| Requirement | Detail |
|-------------|--------|
| Python 3 + existing EmbITE venv | Same as Linux EmbITE host setup |
| **Android platform-tools (`adb`)** | On PATH; version compatible with device API level |
| Device visibility | `adb devices` shows serial or `host:5555` for network ADB |
| **WSL2 / Windows** | USB ADB often requires **Windows `adb.exe`** or `usbipd`; document per bench (same class of issue as COM3/serial today) |
| Network | Host reaches DUT IP for TCP ADB and ping tests |
| Credentials | No passwords in YAML; use env vars (e.g. `ADB_SERIAL`, `ANDROID_SERIAL`) |

### 4.2 DUT (RK panel, Android)

| Requirement | Detail |
|-------------|--------|
| **Developer mode + USB debugging** or **network ADB** enabled | Mandatory for automation |
| **Build type** | **userdebug/eng** strongly preferred for sysfs, root, full dumpsys |
| **Root / `adb root`** | Required for deep USB sysfs and some display nodes; define per project policy |
| **SELinux** | Permissive or targeted policies may block shell commands; failures must map to **BLOCKED** with clear reason |
| **OEM stability** | Rockchip/vendor properties and paths differ; project YAML must capture **image ID / BSP version** |
| **No Google Play dependency** | Factory images are typically GMS-free; use shell/dumpsys only |

### 4.3 Legal / security / manufacturing

| Requirement | Detail |
|-------------|--------|
| Read-only factory suite default | Avoid wiping user data or repartitioning eMMC |
| Serial numbers / PII | Report only what manufacturing policy allows |
| Signed production images | User builds may restrict checks; document **capability matrix** per SKU |

### 4.4 Android software interfaces (implementation reference)

| Area | Typical Android interfaces (not exhaustive) |
|------|---------------------------------------------|
| System identity | `getprop ro.*`, `settings`, `uname` |
| Display / TFT / HDMI | `dumpsys display`, `dumpsys SurfaceFlinger`, `wm size`, `wm density`; optional `/sys/class/drm` if shell can read |
| Touch / input | `dumpsys input`, `/proc/bus/input/devices`, `getevent` (use carefully in automation) |
| USB | `/sys/bus/usb/devices/*`, `dumpsys usb`, `ls /dev/bus/usb` |
| Network | `ip addr`, `ip route`, `ping`, `dumpsys connectivity` |
| Thermal / CPU | `/sys/class/thermal/*`, `/sys/devices/system/cpu/*` (if readable) |
| Storage (OTG only) | Block devices under `/dev/block` — **OEM-specific**; high risk |

### 4.5 Optional: on-device EmbITE agent

If production user images block shell:

- Small **system/privileged APK** or **bound service** exposing JSON RPC over `adb forward`
- Keeps host DSL stable; agent maps verbs to Android APIs (`DisplayManager`, `UsbManager`, etc.)

**Decision:** Defer until shell-only path fails on shipping image.

---

## 5. Feature parity matrix: Linux EmbITE vs Android RK TFT

| DSL / feature | Linux EmbITE | Android RK TFT | Notes |
|---------------|--------------|------------------|--------|
| `GET_HOSTNAME` … `GET_MEMORY` | Supported | **Reimplement** | Same DSL names, Android collectors |
| `USB_LIST` / `USB_PERIPHERALS` | sysfs | **Reimplement** | Needs root/userdebug for full parity |
| `USB_DETECT` / `USB_SELECT` | Topology ports | **Adapt** | Port model may differ; OTG-focused |
| `STORAGE_*` / `PARTITION_*` / `FILESYSTEM_*` | Supported | **Not recommended** on internal flash | Optional **OTG-only** suite with strict safety |
| `HDMI_*` / display | DRM sysfs | **Reimplement** (display backend) | RK may expose DRM in shell on eng builds |
| `NET_*` | Supported | **Mostly reimplement** | `NET_ETHTOOL` may degrade to link up/down |
| `PM_*` | sysfs | **Partial** | Thermal often OK; CPU idle limited |
| `SERIAL_*` | SSH + UART | **Partial** | Host serial unchanged; DUT discovery Android-specific |
| **Touch / panel interactive** | N/A | **New DSL** | Required for TFT product positioning |
| HTML report / suites / CLI | Supported | **Reuse** | Board profile shows Android props |

**Legend:** *Reimplement* = same EmbITE DSL contract, new code path behind `platform`.

---

## 6. Changes required vs existing Linux EmbITE

### 6.1 Configuration (`project.yaml`)

**Add / extend (example):**

```yaml
dut:
  name: rk_tft_panel
  platform: rk3588_android

  connection:
    type: adb
    serial: "192.168.x.x:5555"

  android:
    api_level: 34
    build_type: userdebug
    expect_root: true

  capabilities:
    display: true
    touch: true
    usb_inventory: true
    usb_storage_otg: false
    hdmi_out: true
```

**New project (example):** `projects/rk3588_android_tft/` with panel-specific `.tst` and suites (`validation`, `display`, `touch_smoke`).

### 6.2 Board connection layer

| Change | Description |
|--------|-------------|
| **`AdbBoardActions`** (or extend `BoardActions`) | `connect()` via `adb connect` / verify serial; `send_command(cmd)` → `adb -s <serial> shell …` |
| **Quoting & timeouts** | Android shell (`mksh`/`toybox`); handle quoting and truncated output |
| **`detect_environment()`** | `os=Android`, API level from `getprop`; no reliance on `$SHELL` / `getent` |
| **Optional SSH** | Keep existing SSH for Linux RK; select by `connection.type` |

### 6.3 Orchestration (`src/embite.py`)

| Change | Description |
|--------|-------------|
| **Platform factory** | `dut.platform` or `connection.type` selects Linux vs Android implementations |
| **Conditional registration** | Same DSL names; bind to Linux or Android module implementations |
| **Capability gates** | Skip/block unsupported actions with explicit **BLOCKED** messages |

### 6.4 Domain libraries

| Module | Linux (today) | Android RK TFT work |
|--------|---------------|---------------------|
| System | `board_actions` | Android `getprop` / meminfo helpers |
| Display | `lib/hdmi.py` | Android display module: dumpsys + RK DRM when available |
| USB | `lib/usb.py` | `lib/usb_android.py` or platform strategy |
| Network | `lib/network.py` | Android network collectors |
| PM | `lib/pm.py` | Reduced-scope Android thermal/CPU |
| Storage | `lib/storage.py` | OTG-only with safety; or disable on Android |
| Serial | `lib/serial.py` | DUT discovery via Android |
| Touch | — | **New** module + DSL (e.g. `TOUCH_LIST`, `TOUCH_STATUS`) |

### 6.5 Tests, suites, reporting

| Change | Description |
|--------|-------------|
| New `.tst` files | e.g. `display_panel.tst`, `touch_read_only.tst` |
| Suite `validation` | Read-only parity without destructive storage on eMMC |
| HTML report | Sections for Display/TFT and Touch/Input; Android props in board profile |

### 6.6 Environment variables (Android-specific)

| Variable | Purpose |
|----------|---------|
| `ANDROID_SERIAL` / `ADB_SERIAL` | Default device when multiple panels connected |
| `EMBITE_ADB_PATH` | Path to `adb` binary |
| `EMBITE_ANDROID_EXPECT_ROOT` | Fail fast if `adb root` unavailable |

Linux SSH variables (e.g. `EMBITE_DUT_PASSWORD`) apply only to SSH projects.

---

## 7. Implementation phases (recommended)

| Phase | Deliverable | Success criteria |
|-------|-------------|------------------|
| **0** | Bench feasibility | ADB shell, `getprop`, manual `dumpsys display` |
| **1** | ADB `BoardActions` + Android `GET_*` + HTML | One panel, suite `os` |
| **2** | Display/TFT suite | Resolution, display count, HDMI out if applicable |
| **3** | USB inventory + NET read-only | Breadth similar to Linux `validation` (minus storage) |
| **4** | Touch / input smoke | New DSL for interactive TFT |
| **5** | OTG storage (optional) | Only with `allow_overwrite` and explicit capability |
| **6** | OEM hardening | Multiple RK BSP versions, repeatable CI |

---

## 8. Risks and mitigations

| Risk | Impact | Mitigation |
|------|--------|------------|
| User (non-debug) production build | Checks **BLOCKED** | Standardize factory **userdebug** image; SKU capability matrix |
| SELinux denials | False **FAIL** | Classify as **BLOCKED**; work with OEM sepolicy |
| Fragmented RK BSP paths | Scripts break | Versioned `project.yaml` per BSP; probe + fallback |
| ADB flakiness on USB hubs | Intermittent runs | Powered hub, TCP ADB, fixed serial |
| Touch automation | Limited without jig | Touch jig or optional agent APK |
| Full storage parity scope | Safety / schedule | **Out of scope** for Android eMMC |

---

## 9. Extend EmbITE vs new version

| Criterion | Extend current EmbITE | New standalone “EmbITE-Android” |
|-----------|----------------------|----------------------------------|
| Shared DSL & reports | Yes | Duplication |
| Linux + Android benches | Natural | Awkward |
| **Recommendation** | **Extend**; release tag **EmbITE x.y + Android RK Panel Support** | Only if mandated to separate products |

---

## 10. Conclusion

EmbITE on **Android RK TFT / interactive display panels** is **feasible** and aligned with the current framework. Keep the **runner, configuration model, suites, and reporting**; add **ADB connection**, **Android/RK library implementations**, and **touch/display DSL** for TFT products. Do not assume **Linux USB storage destructive** workflows on Android internal flash. Start with **ADB + system + display**, then expand to a full read-only **validation** suite.

---

## 11. Appendix: mapping to current repository

| Artifact | Linux today | Android RK TFT |
|----------|-------------|----------------|
| `projects/raspberry_pi5/` | Pi 5 SSH | Suite reference |
| `projects/rk3588/` | RK SSH Linux | Same silicon; different OS stack |
| `manual/CLI_User_Guide.md` | Host setup | Add Android/ADB chapter when implemented |
| `lib/hdmi.py` | Linux DRM | Android display counterpart |
| `board_actions/board_actions.py` | SSH only | Add `adb` connection type |

---

*EmbITE MVP — internal feasibility document. Generated for download as Word (`.docx` / `.doc`) from the same source file.*