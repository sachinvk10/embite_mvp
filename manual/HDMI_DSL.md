# EmbITE HDMI DSL

EmbITE discovers HDMI connectors on any Linux DUT through DRM sysfs (`/sys/class/drm`). Board-specific connector names are mapped to EmbITE **PORT** numbers at runtime.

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

Optional port count check in `project.yaml`:

```yaml
hdmi:
  expected_ports: 2
```

If `expected_ports` is set, `HDMI_DETECT` fails when the discovered count does not match.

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