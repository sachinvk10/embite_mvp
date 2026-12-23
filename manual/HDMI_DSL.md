# EmbITE HDMI DSL

EmbITE discovers HDMI on any Linux DUT using **`hdmi.backend: auto`** (default):

1. **DRM sysfs** — `/sys/class/drm` HDMI connectors (Pi 5, RK3588, modern kernels).
2. **Legacy tvservice** — when auto mode finds zero DRM HDMI ports (e.g. Pi 2 / wheezy).

Board-specific connector names are mapped to EmbITE **PORT** numbers at runtime. `HDMI_LIST` / `HDMI_DETECT` output includes **`Backend: drm_sysfs`** or **`legacy_tvservice`** per port.

Force a single path in `project.yaml` when needed: `hdmi.backend: drm` or `legacy`.

### Legacy VideoCore (`legacy_tvservice`)

On older Pi OS there is often **no** DRM HDMI connector. EmbITE uses:

- `tvservice -s` — link state and active timing (e.g. `640x480 @ 60Hz`)
- `tvservice -d` — EDID dump (used by `HDMI_EDID`)
- `tvservice -m CEA` — mode list (`HDMI_MODES`)
- `vcgencmd display_power` — panel power

One logical port **PORT1** (`HDMI-legacy`) is reported. No manual backend switch is required when `backend: auto`.

## Workflow

1. `HDMI_LIST` — inventory (no RuntimeContext update)
2. `HDMI_DETECT` — store ports in RuntimeContext
3. `HDMI_SELECT <port> [port2...]` — choose active ports
4. Run validation APIs on selected ports only

Run `HDMI_DETECT` before `HDMI_SELECT`. Run `HDMI_SELECT` before any other HDMI action.

## DSL actions

| DSL action | Parameters | Purpose |
|------------|------------|---------|
| `HDMI_LIST` | — | List HDMI DRM connectors |
| `HDMI_DETECT` | — | Discover ports and assign PORT1, PORT2, … |
| `HDMI_SELECT` | port numbers | Select one or more detected ports |
| `HDMI_STATUS` | — | Link and enable state per selected port |
| `HDMI_EDID` | — | EDID identity (output ports) |
| `HDMI_MODES` | — | Mode list from sysfs / EDID preferred |
| `HDMI_CURRENT_MODE` | — | Active mode when connected |
| `HDMI_SET_MODE` | `WIDTHxHEIGHT` [refresh] | Set mode on output port (`modetest` on DUT) |
| `HDMI_AUDIO` | — | HDMI ALSA device presence |
| `HDMI_SIGNAL` | — | Input signal presence and mode |
| `HDMI_EDID_DUMP` | — | sysfs EDID + kmsprint capabilities / DRM props |
| `HDMI_TIMING` | — | Active mode pixel clock, refresh, horizontal/vertical totals |
| `HDMI_BANDWIDTH` | — | Estimated RGB24 Gbit/s and link clock from active timing |
| `HDMI_LINK_INFO` | — | DPMS, link-status, max bpc, TMDS encoder |
| `HDMI_AUDIO_DETAIL` | — | ALSA card mapped to selected HDMI port |

### Examples

```text
HDMI_LIST
HDMI_DETECT
HDMI_SELECT 1

HDMI_STATUS
HDMI_EDID
HDMI_MODES
HDMI_CURRENT_MODE
```

```text
HDMI_DETECT
HDMI_SELECT 1 2

HDMI_STATUS
HDMI_EDID
```

```text
HDMI_DETECT
HDMI_SELECT 1

HDMI_SET_MODE 1920x1080 60
HDMI_CURRENT_MODE
```

## Project configuration

```yaml
hdmi:
  backend: auto          # auto | drm | legacy
  expected_ports: 2      # optional; informational unless strict
  strict_port_count: true  # fail HDMI_DETECT when count != expected_ports
```

When `strict_port_count` is **false** (default), EmbITE accepts whatever the DUT exposes (one legacy port on Pi 2, two DRM ports on Pi 5) without env overrides.

Environment overrides:

- `EMBITE_HDMI_EXPECTED_PORTS=<n>` — set expected count; `skip` / `any` clears expected count and disables strict check.
- `EMBITE_HDMI_STRICT_PORTS=0|1` — force strict port count off or on.

Add the test file to the project test list:

```yaml
tests:
  - tests/HDMI.tst
```

## Example test file

`projects/<project>/tests/HDMI.tst` — basic detect/status.

`projects/<project>/tests/HDMI_display_board.tst` — display board connected: timing, bandwidth, link info, EDID dump.

Run:

```bash
python -m src.embite projects/raspberry_pi5 --suite display_board
```

Reference report example: `projects/raspberry_pi5/report/reference/HDMI_display_board_reference.md`

## DUT requirements

| Feature | Linux interface |
|---------|-----------------|
| Port discovery | `/sys/class/drm/card*-HDMI-*` |
| Link status | `.../status`, `.../enabled` |
| EDID | `.../edid` |
| Modes | `.../modes` |
| Set mode | `modetest` (libdrm-tests package) |
| Active mode detail | `kmsprint` (optional) |
| HDMI audio | `aplay -l` or `/proc/asound` |

`HDMI_SET_MODE` requires `modetest` on the DUT. Other actions use sysfs only.

## Multi-port coverage

Repeat `HDMI_SELECT` blocks in one `.tst` file (one block per port), or select multiple ports in one line:

```text
HDMI_DETECT
HDMI_SELECT 1 2 3

HDMI_STATUS
HDMI_EDID
```

For **HDMI input** ports (name contains `in`, `rx`, or `input`), use `HDMI_SIGNAL` instead of `HDMI_EDID` / `HDMI_MODES` / `HDMI_SET_MODE`.

## Run

From the repository root:

```bash
source .venv/bin/activate
python -m src.embite projects/<your_project>
```

Ensure `tests/HDMI.tst` is listed under `tests:` in that project's `project.yaml`.