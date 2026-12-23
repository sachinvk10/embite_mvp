% EmbITE MVP Complete Manual
% EmbITE Validation Framework
% 2026-12-07

\newpage

# EmbITE MVP — Complete Manual

This document combines all EmbITE MVP manuals: Python CLI usage, configuration, test suites, domain DSL references, email reporting, and the step-by-step MVP walkthrough.

---



\newpage

# Part: CLI User Guide

End-to-end guide for running EmbITE from the command line: environment setup, project configuration, test selection, execution, and report generation.

---

## Table of contents

1. [What EmbITE does](#1-what-embite-does)
2. [Prerequisites](#2-prerequisites)
3. [Python environment setup](#3-python-environment-setup)
4. [Repository layout](#4-repository-layout)
5. [Create or use a project](#5-create-or-use-a-project)
6. [Configure `project.yaml`](#6-configure-projectyaml)
7. [Write `.tst` test files](#7-write-tst-test-files)
8. [Environment variables](#8-environment-variables)
9. [Run EmbITE (CLI)](#9-run-embite-cli)
10. [Test suites and `--suite`](#10-test-suites-and---suite)
11. [Execution results (PASS / FAIL / BLOCKED)](#11-execution-results-pass--fail--blocked)
12. [Logs and HTML reports](#12-logs-and-html-reports)
13. [Email reports (optional)](#13-email-reports-optional)
14. [WSL2 and Windows report access](#14-wsl2-and-windows-report-access)
15. [Example workflows](#15-example-workflows)
16. [Domain-specific manuals](#16-domain-specific-manuals)
17. [Troubleshooting](#17-troubleshooting)

---

## 1. What EmbITE does

EmbITE (Embedded Integrated Test Environment) is a validation framework for embedded Linux DUTs (devices under test). You describe **what** to validate in simple DSL lines inside `.tst` files; EmbITE handles **how** to run checks over SSH.

Typical flow:

```text
project.yaml  →  select .tst files  →  parse DSL  →  execute on DUT  →  log + HTML report
```

The only supported entry point is the Python module:

```bash
python -m src.embite <project_path> [--suite NAMES]
```

Do **not** use `python -m src.embite.py` (the `-m` flag expects a module name without `.py`).

---

## 2. Prerequisites

| Requirement | Notes |
|-------------|--------|
| **Host** | Linux, WSL2 Ubuntu, macOS, or Windows with Python 3 |
| **DUT** | Linux with SSH enabled (MVP targets: Raspberry Pi 5, RK3588-style boards) |
| **Network** | Host can reach DUT IP on SSH port (default 22) |
| **Credentials** | DUT username in YAML; password via prompt or `EMBITE_DUT_PASSWORD` |

Run EmbITE from the **repository root** (the directory that contains `src/` and `projects/`).

---

## 3. Python environment setup

From the repository root:

```bash
cd ~/workdir/embite_mvp

# Create a virtual environment (once)
python3 -m venv .venv

# Activate (every new shell)
source .venv/bin/activate    # Linux / WSL / macOS
# .venv\Scripts\activate   # Windows CMD/PowerShell

# Install dependencies
pip install -r manual/requirements.txt
```

Dependencies:

| Package | Purpose |
|---------|---------|
| `paramiko` | SSH to the DUT |
| `pyyaml` | Load `project.yaml` |
| `pyserial` | Optional host serial adapter check (`EMBITE_HOST_SERIAL_PORT`) |
| `pytest` | Development / tests |

Verify:

```bash
which python
# e.g. .../embite_mvp/.venv/bin/python
```

---

## 4. Repository layout

```text
embite_mvp/
├── src/
│   └── embite.py              # CLI entry (orchestration)
├── board_actions/             # SSH connection, shell detection
├── lib/                       # USB, storage, HDMI, PM, network, serial
├── utility/                   # parser, executor, logging, HTML/email
├── manual/                    # Documentation (this guide)
└── projects/
    ├── raspberry_pi5/         # Sample Pi 5 project
    │   ├── config/
    │   │   └── project.yaml
    │   ├── tests/
    │   │   └── *.tst
    │   └── report/            # Created at run time (mostly gitignored)
    └── rk3588/
        └── ...
```

Each **project** is self-contained:

| Path | Role |
|------|------|
| `config/project.yaml` | DUT connection, tests, suites, reporting, policies |
| `tests/*.tst` | DSL actions (one action per line) |
| `report/runs/` | Timestamped `.log` and `.html` per run (gitignored) |
| `report/embite_latest.html` | Copy of latest HTML (gitignored; easy to open) |
| `report/export/` | Suite-named and archived HTML copies |

EmbITE creates `report/` directories automatically when reporting is enabled. You do not need to create `report/runs/` by hand.

---

## 5. Create or use a project

### Use an existing project

```bash
python -m src.embite projects/raspberry_pi5
python -m src.embite projects/rk3588
```

### Create a new project

```bash
mkdir -p projects/my_board/config projects/my_board/tests
```

Add `projects/my_board/config/project.yaml` and at least one file under `projects/my_board/tests/`, then run:

```bash
python -m src.embite projects/my_board
```

Only `.tst` files listed under `tests:` (default run) or under a named `suites:` entry (`--suite`) are executed. Files sitting in `tests/` but not listed in YAML are **not** run.

---

## 6. Configure `project.yaml`

Path: `projects/<name>/config/project.yaml`

### 6.1 Minimal example

```yaml
project:
  name: my_board
  description: EmbITE validation for my board

dut:
  name: my_dut
  platform: my_platform

  connection:
    type: ssh
    host: 192.168.1.100
    port: 22
    username: pi
    password_prompt: true

tests:
  - tests/system.tst

reporting:
  enabled: true
  directory: report/runs
  console: true

storage:
  safety:
    allow_overwrite: false
```

### 6.2 `project`

| Key | Description |
|-----|-------------|
| `name` | Used in logs, report titles, and filenames |
| `description` | Free text (informational) |

### 6.3 `dut` and `connection`

| Key | Description |
|-----|-------------|
| `dut.name` | Logical DUT label |
| `dut.platform` | Platform id (informational) |
| `connection.type` | `ssh` (MVP) |
| `connection.host` | DUT IP or hostname |
| `connection.port` | SSH port (default 22) |
| `connection.username` | SSH user |
| `connection.password_prompt` | If `true`, password is read at runtime (not stored in YAML) |

**Security:** Never put the DUT password or SMTP password in `project.yaml`. Use environment variables or an interactive prompt.

### 6.4 `tests` (default run list)

Ordered list of paths **relative to the project directory**:

```yaml
tests:
  - tests/system.tst
  - tests/USB.tst
```

Used when you run EmbITE **without** `--suite`.

### 6.5 `suites` (named groups for `--suite`)

```yaml
suites:
  os:
    - tests/system.tst
  usb:
    - tests/USB.tst
  validation:
    - tests/system.tst
    - tests/USB_inventory.tst
    - tests/HDMI_connected.tst
  all:
    - tests/system.tst
    - tests/USB.tst
    - tests/HDMI.tst
```

See [Test suites and `--suite`](#10-test-suites-and---suite).

### 6.6 `reporting`

| Key | Default | Description |
|-----|---------|-------------|
| `enabled` | — | `true` to write run logs under `directory` |
| `directory` | `report/runs` | Relative to project root |
| `console` | `true` | Mirror log lines on stdout |

### 6.7 `email` (optional)

See [Email reports](#13-email-reports-optional) and `manual/Email_report.md`.

### 6.8 `storage` / safety policy

Destructive USB storage DSL (`PARTITION_CREATE`, `FILESYSTEM_CREATE`, etc.) respects:

```yaml
storage:
  safety:
    allow_overwrite: false   # safe default
```

| `allow_overwrite` | Behavior |
|-------------------|----------|
| `false` | Existing partitions/data on selected USB devices → **BLOCKED**; dependent steps stop |
| `true` | May repartition/format only devices tied to prior `USB_SELECT` ports |

Dynamic values (`/dev/sda`, mount points, partition sizes) are **not** in YAML; they come from DSL (`USB_DETECT`, `USB_SELECT`, `PARTITION_CREATE gpt 1 2G`, …).

### 6.9 `hdmi` (optional)

```yaml
hdmi:
  backend: auto          # DRM sysfs first, then VideoCore tvservice on Pi
  expected_ports: 2      # informational on Pi 5
  strict_port_count: false
```

Overrides: `EMBITE_HDMI_EXPECTED_PORTS`, `EMBITE_HDMI_STRICT_PORTS` (see [Environment variables](#8-environment-variables)).

Details: `manual/HDMI_DSL.md`.

### 6.10 `network` (optional)

```yaml
network:
  expected_ethernet: eth0
  ping_hosts: []         # empty = use default gateway for NET_PING
  ping_count: 2
  ping_timeout_sec: 3
```

Details: `manual/NET_networking.md`.

### 6.11 `pm` (optional)

Power-management read-only checks. Empty `{}` is valid.

Details: `manual/PM_power_management.md`.

### 6.12 `serial` (optional)

DUT UART discovery runs over SSH. Optional host COM port:

```yaml
serial:
  host_port: COM3   # or set EMBITE_HOST_SERIAL_PORT
```

On WSL, Windows `COM3` is often invisible; use Windows Python or set the variable only when the port exists on the runner.

---

## 7. Write `.tst` test files

- One **DSL action** per line (comments start with `#`).
- Actions can take arguments on the same line (e.g. `USB_SELECT 1 2`, `HDMI_SELECT 1`).
- Blank lines are ignored.
- Any supported action can appear in any `.tst` file; the filename is only organizational.

### 7.1 System (always available via ActionRegistry)

| Action | Purpose |
|--------|---------|
| `GET_HOSTNAME` | DUT hostname |
| `GET_IP_ADDRESS` | IP addresses |
| `GET_OS` | OS identification |
| `GET_KERNEL` | Kernel version |
| `GET_ARCHITECTURE` | CPU architecture |
| `GET_MEMORY` | Memory summary |

Example `tests/system.tst`:

```text
GET_HOSTNAME
GET_IP_ADDRESS
GET_OS
GET_KERNEL
GET_ARCHITECTURE
GET_MEMORY
```

### 7.2 USB and storage

| Action | Purpose |
|--------|---------|
| `USB_LIST` | List external USB devices |
| `USB_PERIPHERALS` | Inventory grouped by role |
| `USB_DETECT` | Topology / hardware ports → RuntimeContext |
| `USB_SELECT` | Select ports for storage workflow |
| `STORAGE_INSPECT` | Inspect selected storage |
| `STORAGE_CHECK_MOUNT` | Mount state |
| `STORAGE_UNMOUNT` | Unmount selected partitions |
| `STORAGE_MOUNT` | Mount under EmbITE paths |
| `PARTITION_LIST` | Partitions on selected USB storage |
| `PARTITION_CREATE` | e.g. `PARTITION_CREATE gpt 1 2G` |
| `FILESYSTEM_DETECT` | Detect FS on partitions |
| `FILESYSTEM_CREATE` | e.g. `FILESYSTEM_CREATE ext4` |

USB inventory: `manual/USB_peripherals.md`.

### 7.3 HDMI

| Action | Purpose |
|--------|---------|
| `HDMI_LIST` / `HDMI_DETECT` / `HDMI_SELECT` | Port discovery and selection |
| `HDMI_STATUS` / `HDMI_EDID` / `HDMI_MODES` | Connection and display metadata |
| `HDMI_CURRENT_MODE` / `HDMI_SET_MODE` | Mode read/set |
| `HDMI_AUDIO` / `HDMI_SIGNAL` | Audio and link summary |
| `HDMI_EDID_DUMP` / `HDMI_TIMING` / `HDMI_BANDWIDTH` | Extended validation |
| `HDMI_LINK_INFO` / `HDMI_AUDIO_DETAIL` | Link and audio detail |

Full reference: `manual/HDMI_DSL.md`.

### 7.4 Power management (PM)

`PM_LIST`, `PM_DETECT`, `PM_CPU_INFO`, `PM_CPU_IDLE`, `PM_THERMAL`, `PM_THROTTLE`, `PM_POWER_SUPPLY`, `PM_SUSPEND_INFO`.

### 7.5 Network

`NET_CAPABILITIES`, `NET_LIST`, `NET_DETECT`, `NET_SELECT`, `NET_STATUS`, `NET_ADDRESSES`, `NET_ETHTOOL`, `NET_STATS`, `NET_ROUTES`, `NET_GATEWAY`, `NET_DNS`, `NET_PING`.

### 7.6 Serial (read-only)

`SERIAL_CAPABILITIES`, `SERIAL_LIST`, `SERIAL_DETECT`, `SERIAL_SELECT`, `SERIAL_STATUS`.

Example:

```text
SERIAL_CAPABILITIES
SERIAL_LIST
SERIAL_DETECT
SERIAL_SELECT 1
SERIAL_STATUS
```

---

## 8. Environment variables

| Variable | When to set | Effect |
|----------|-------------|--------|
| `EMBITE_DUT_PASSWORD` | Non-interactive / CI | DUT SSH password (instead of prompt) |
| `EMBITE_DUT_HOST` | Bench with changing IP | Overrides `dut.connection.host` |
| `EMBITE_DUT_USERNAME` | Different SSH user | Overrides `dut.connection.username` |
| `EMBITE_HDMI_EXPECTED_PORTS` | Pi 2 vs Pi 5 benches | Integer port count, or `skip`/`any`/`off` to disable strict expectations |
| `EMBITE_HDMI_STRICT_PORTS` | Policy | `0`/`1` or `true`/`false` for `strict_port_count` |
| `EMBITE_HOST_SERIAL_PORT` | USB-UART on Windows host | e.g. `COM3` for optional host adapter check |
| `EMBITE_SMTP_PASSWORD` | Email enabled | SMTP login password |
| `EMBITE_OPEN_HTML_REPORT` | Default opens browser | Set `0` to disable auto-open |
| `EMBITE_REPORT_HTTP` | Default serves HTTP | Set `0` to disable local server |
| `EMBITE_REPORT_HTTP_PORT` | HTTP server | Default `8765` |
| `EMBITE_WINDOWS_USER` | WSL | Windows profile name under `C:\Users\...` for report copy |

Example non-interactive run:

```bash
export EMBITE_DUT_PASSWORD='your-dut-password'
export EMBITE_DUT_HOST=192.168.29.234

python -m src.embite projects/raspberry_pi5 --suite validation
```

---

## 9. Run EmbITE (CLI)

### Syntax

```bash
python -m src.embite <project_path> [--suite NAMES]
```

| Argument | Description |
|----------|-------------|
| `project_path` | Directory containing `config/project.yaml` (e.g. `projects/raspberry_pi5`) |
| `--suite`, `-s` | Comma-separated suite names from `suites:` in YAML |

### Help

```bash
python -m src.embite --help
```

Invalid suite names print available suites from `project.yaml`.

### What happens at startup

1. Load `config/project.yaml`
2. Resolve test file list (`tests` or `--suite`)
3. Start `RunLogger` (if `reporting.enabled`)
4. Prompt for DUT password (unless `EMBITE_DUT_PASSWORD` is set)
5. SSH connect, detect OS/shell
6. Print DUT board profile (for reports)
7. For each `.tst` file: parse lines → execute registered DSL handlers
8. Disconnect, finalize overall status
9. Write HTML report, optional email, optional browser/HTTP open

---

## 10. Test suites and `--suite`

| Mode | Command | Files used |
|------|---------|------------|
| Default | `python -m src.embite projects/raspberry_pi5` | `tests:` only |
| One suite | `--suite hdmi` | `suites.hdmi` |
| Multiple | `--suite os,hdmi` | Merged order; duplicates run once |
| Full project set | `--suite all` | Whatever you defined under `suites.all` |

**Important:** `--suite` **replaces** the default `tests:` list for that run; it does not append.

Raspberry Pi 5 ships a read-only bench suite:

```bash
python -m src.embite projects/raspberry_pi5 --suite validation
```

Includes: system, USB inventory, HDMI connected checks, PM read-only, network read-only, serial read-only.

More examples: `manual/Test_suites.md`.

---

## 11. Execution results (PASS / FAIL / BLOCKED)

| Status | Meaning |
|--------|---------|
| **PASS** | All executed DSL actions succeeded |
| **FAIL** | At least one action failed (assertion, SSH error, missing tool on DUT, etc.) |
| **BLOCKED** | Safety rule stopped destructive storage work (e.g. data present with `allow_overwrite: false`) |

The run log ends with `Overall status:` and `Final status:`.

Per-action lines show **PASS**, **FAIL**, or **BLOCKED** with result text.

---

## 12. Logs and HTML reports

### 12.1 Text run log

When `reporting.enabled: true`:

```text
projects/<project>/report/runs/<project_name>_<timestamp>.log
```

The log includes test selection, each action, DUT profile, and paths. Console output mirrors the log when `reporting.console: true`.

### 12.2 Per-run HTML

Written next to the log:

```text
projects/<project>/report/runs/<same_basename>.html
```

Content includes:

- Overall PASS/FAIL/BLOCKED banner and action counts
- DUT host and board profile
- Grouped sections (USB inventory, HDMI, network, PM where applicable)
- Per–test-file tables of every DSL action and result
- Path to the text log

### 12.3 Download-friendly copies

After each run, the same HTML is copied to:

| Location | Purpose |
|----------|---------|
| `report/embite_latest.html` | Latest run for any suite (primary “open me” file) |
| `report/export/<suite>_latest.html` | Latest for that suite name |
| `report/export/<suite>_<host>_latest.html` | Per-suite, per-DUT IP |
| `report/export/embite_report_<timestamp>.html` | Archived snapshot |

See also `projects/raspberry_pi5/report/export/README.txt`.

Console prints resolved paths, for example:

```text
HTML per-run file (gitignored): .../report/runs/raspberry_pi5_....html
HTML report (Windows — double-click): C:\Users\...\EmbITE_latest_report.html
HTML report (WSL path): .../report/embite_latest.html
HTML in browser (paste if needed): http://localhost:8765/index.html
```

Generated HTML under `report/runs/`, `embite_latest.html`, `index.html`, and `export/*.html` are gitignored; do not commit them.

### 12.4 Disable auto-open / HTTP

```bash
export EMBITE_OPEN_HTML_REPORT=0
export EMBITE_REPORT_HTTP=0
python -m src.embite projects/raspberry_pi5
```

Manual open (Linux/WSL):

```bash
xdg-open projects/raspberry_pi5/report/embite_latest.html
```

---

## 13. Email reports (optional)

Enable in `project.yaml`:

```yaml
email:
  enabled: true
  smtp_host: smtp.gmail.com
  smtp_port: 587
  use_tls: true
  from: your-sender@gmail.com
  to:
    - team@example.com
  subject: "EmbITE run {project} - {status}"
  attach_html: true
  attach_log: false
```

Before running:

```bash
export EMBITE_SMTP_PASSWORD='app-password-or-smtp-secret'
```

Full field reference: `manual/Email_report.md`.

---

## 14. WSL2 and Windows report access

When EmbITE runs under WSL:

1. HTML is copied to `C:\Users\<user>\EmbITE_latest_report.html` and often the Desktop.
2. `EmbITE_open_report.bat` is written in the same profile folder.
3. Default browser open uses `powershell.exe Start-Process` (not fragile UNC `cmd start`).
4. Optional `python -m http.server` serves `report/index.html` (copy of latest) on port **8765** by default.

Set Windows username if auto-detection picks the wrong profile:

```bash
export EMBITE_WINDOWS_USER=sachi
```

---

## 15. Example workflows

### 15.1 Quick OS smoke test

```bash
cd ~/workdir/embite_mvp
source .venv/bin/activate

python -m src.embite projects/raspberry_pi5 --suite os
```

### 15.2 Full read-only validation (Pi 5)

```bash
EMBITE_DUT_PASSWORD=welcome \
  python -m src.embite projects/raspberry_pi5 --suite validation
```

Optional host serial adapter on Windows:

```bash
EMBITE_DUT_PASSWORD=welcome EMBITE_HOST_SERIAL_PORT=COM3 \
  python -m src.embite projects/raspberry_pi5 --suite validation
```

### 15.3 HDMI only

```bash
python -m src.embite projects/raspberry_pi5 --suite hdmi_connected
```

### 15.4 USB storage (destructive — test media only)

1. Set `storage.safety.allow_overwrite: true` in YAML **only** for disposable drives.
2. Use a `.tst` with `USB_DETECT`, `USB_SELECT`, partition/filesystem actions.
3. Run default `tests` or a custom suite.

### 15.5 New board from template

1. Copy `projects/raspberry_pi5` to `projects/my_board` (or create minimal tree).
2. Edit `config/project.yaml`: `host`, `username`, `tests` / `suites`.
3. Adjust or add `.tst` files.
4. `python -m src.embite projects/my_board`

---

## 16. Domain-specific manuals

| Topic | File |
|-------|------|
| Test suites CLI | `manual/Test_suites.md` |
| HDMI DSL | `manual/HDMI_DSL.md` |
| USB peripherals | `manual/USB_peripherals.md` |
| Networking | `manual/NET_networking.md` |
| Power management | `manual/PM_power_management.md` |
| Email | `manual/Email_report.md` |
| Step-by-step MVP walkthrough | `manual/Execution steps.md` |

---

## 17. Troubleshooting

| Symptom | Things to check |
|---------|-----------------|
| `No tests configured` | Add `tests:` or run with `--suite <name>` |
| `Unknown suite` | Run lists suites on stderr; fix spelling in `--suite` |
| SSH connection fails | Ping DUT, verify `host`/`port`/`username`, firewall, `EMBITE_DUT_PASSWORD` |
| Password prompt in CI | Set `EMBITE_DUT_PASSWORD` |
| HDMI actions fail on DUT | `backend: auto`; install `libdrm-tests` / `modetest` on DUT if using DRM set-mode |
| Storage **BLOCKED** | Expected with `allow_overwrite: false` and existing data; use test stick or policy change |
| COM port / serial host check skipped on WSL | Normal — set `EMBITE_HOST_SERIAL_PORT` only on Windows-native Python |
| Browser does not open | Open `report/embite_latest.html` manually or use printed `http://localhost:8765/index.html` |
| HTML “missing” in IDE | Use `report/embite_latest.html`, not gitignored `report/runs/` paths |

---

## Quick reference card

```bash
# Setup
cd ~/workdir/embite_mvp && source .venv/bin/activate
pip install -r manual/requirements.txt

# Run default tests from project.yaml
python -m src.embite projects/raspberry_pi5

# Run named suite(s)
python -m src.embite projects/raspberry_pi5 -s validation
python -m src.embite projects/raspberry_pi5 -s os,hdmi

# Non-interactive
EMBITE_DUT_PASSWORD=*** python -m src.embite projects/raspberry_pi5 -s validation

# Open latest report
xdg-open projects/raspberry_pi5/report/embite_latest.html
```

---



\newpage

# Part: Test Suites

Each project can run **only the tests you choose**: OS only, USB only, HDMI only, or any combination.

## Two ways to select tests

### 1. Default list (`tests:`)

When you run EmbITE **without** `--suite`, only the files under `tests:` execute.

```yaml
tests:
  - tests/USB.tst
```

```bash
python -m src.embite projects/raspberry_pi5
```

Runs USB only (current default for sample projects).

### 2. Named suites (`suites:` + `--suite`)

Define groups in `project.yaml`:

```yaml
suites:
  os:
    - tests/system.tst
  usb:
    - tests/USB.tst
  hdmi:
    - tests/HDMI.tst
  all:
    - tests/system.tst
    - tests/USB.tst
    - tests/HDMI.tst
```

Run one suite:

```bash
python -m src.embite projects/raspberry_pi5 --suite hdmi
python -m src.embite projects/raspberry_pi5 -s usb
```

Mix suites (order is preserved; duplicate files run once):

```bash
python -m src.embite projects/raspberry_pi5 --suite os,hdmi
```

Run everything defined under `all`:

```bash
python -m src.embite projects/raspberry_pi5 --suite all
```

`--suite` **replaces** the default `tests:` list for that run. It does not append to it.

## Add a custom suite

Any name is allowed. Point it at one or more `.tst` files:

```yaml
suites:
  smoke:
    - tests/system.tst
    - tests/HDMI.tst
  storage_only:
    - tests/USB.tst
```

```bash
python -m src.embite projects/my_board --suite smoke
```

## Project-specific suites

Suites live **per project**. RK3588 and Raspberry Pi 5 can define different `all` or extra names (for example `pcie` when `tests/PCIE.tst` exists).

## Logging

The run log lists the selection mode and each file:

```text
Test selection: suite(s): os, hdmi
  - tests/system.tst
  - tests/HDMI.tst
```

---



\newpage

# Part: HDMI DSL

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

---



\newpage

# Part: USB Peripherals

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

---



\newpage

# Part: Networking

Read-only network inspection over SSH. EmbITE does not run `ip link set`, `ifconfig`, or change routes.

## DSL reference

| Action | Purpose |
|--------|---------|
| `NET_CAPABILITIES` | `ip`, `ethtool`, `ping`, etc. on DUT |
| `NET_LIST` | All interfaces (ethernet first), link + driver + ethtool snapshot |
| `NET_DETECT` | Store interfaces in runtime context; optional `expected_ethernet` check |
| `NET_SELECT <port>` | Choose PORT from `NET_LIST` for detailed tests |
| `NET_STATUS` | Operstate, carrier, MTU, MAC, speed/duplex |
| `NET_ADDRESSES` | `ip -4/-6 addr` for selected interface(s) |
| `NET_ETHTOOL` | `ethtool` link details (ethernet only) |
| `NET_STATS` | sysfs RX/TX and error counters |
| `NET_ROUTES` | Main routing table (IPv4 + IPv6) |
| `NET_GATEWAY` | Default routes |
| `NET_DNS` | `resolv.conf` / `resolvectl` snippet |
| `NET_PING` | Ping `network.ping_hosts` or default IPv4 gateway |

## Port numbering

After `NET_DETECT`, interfaces are numbered **ethernet interfaces first** (by name), then wireless/USB NICs. On Pi 5, built-in **`eth0` is usually PORT1**.

## Suites (raspberry_pi5)

| Suite | File |
|-------|------|
| `net` | `NET.tst` |
| `net_inventory` | `NET_inventory.tst` |
| `net_ethernet` | `NET_ethernet.tst` |
| `net_read_only` | `NET_read_only.tst` |

```bash
python -m src.embite projects/raspberry_pi5 --suite net
python -m src.embite projects/raspberry_pi5 --suite validation   # includes net_read_only
```

## `project.yaml`

```yaml
network:
  expected_ethernet: eth0
  ping_hosts:
    - 192.168.29.1
  ping_count: 2
  ping_timeout_sec: 3
```

If `ping_hosts` is omitted, `NET_PING` uses the default IPv4 gateway from `ip route`.

---



\newpage

# Part: Power Management

EmbITE PM tests inspect Linux power interfaces over SSH. They are **read-only**: they do not change CPU governors, trigger suspend, or alter policy.

## What PM validation covers

| Area | DSL | Source on DUT |
|------|-----|----------------|
| Capability inventory | `PM_LIST`, `PM_DETECT` | sysfs presence, `vcgencmd`, CPU count |
| CPU DVFS | `PM_CPU_INFO` | `/sys/devices/system/cpu/cpu*/cpufreq/` |
| CPU idle | `PM_CPU_IDLE` | `/sys/devices/system/cpu/cpu*/cpuidle/` |
| Thermal | `PM_THERMAL` | `/sys/class/thermal/thermal_zone*` |
| Throttling | `PM_THROTTLE` | `vcgencmd get_throttled` (Pi), cooling devices |
| Power supplies | `PM_POWER_SUPPLY` | `/sys/class/power_supply/` (often empty on SBCs) |
| Suspend info | `PM_SUSPEND_INFO` | `/sys/power/state`, `mem_sleep` (no suspend executed) |

## Raspberry Pi 5 notes

- **`vcgencmd get_throttled`** reports under-voltage and frequency cap history (bits documented by Raspberry Pi).
- Many Pi images expose **cpufreq** and **thermal_zone0**; **power_supply** may be absent on mains-powered setups.
- Suspend (`mem`) may be listed in sysfs but is **not** exercised by EmbITE (SSH would drop).

## Test suites (raspberry_pi5)

| Suite | File(s) | Purpose |
|-------|---------|---------|
| `pm` | `PM.tst` | Full PM read-only pass |
| `pm_inventory` | `PM_inventory.tst` | Interfaces + suspend + power_supply |
| `pm_cpu` | `PM_cpu.tst` | Governors, frequencies, idle states |
| `pm_thermal` | `PM_thermal.tst` | Temperatures + throttle flags |

```bash
export EMBITE_DUT_PASSWORD='...'
python -m src.embite projects/raspberry_pi5 --suite pm
python -m src.embite projects/raspberry_pi5 --suite pm_cpu,pm_thermal
python -m src.embite projects/raspberry_pi5 --suite pm_read_only
python -m src.embite projects/raspberry_pi5 --suite validation
```

`validation` runs OS + USB inventory + HDMI + `PM_read_only` (no P/C idle states).

## Optional `project.yaml`

```yaml
pm:
  # Reserved for future expectations (max temp, governor allow-list).
  {}
```

## Out of scope (MVP)

- Writing governors or energy-performance preference
- Forcing suspend/resume or watchdog wake
- PCIe/USB link power management
- Battery charge cycling

These can be added later with explicit `pm` policy flags and manual approval steps.

---



\newpage

# Part: Email Reports

EmbITE can email an organized summary after every validation run.

## Configuration

Add an `email:` section to your project `config/project.yaml` (or nest the same keys under `reporting.email:`).

| Key | Description |
|-----|-------------|
| `enabled` | `true` to send mail after each run |
| `smtp_host` | SMTP server hostname |
| `smtp_port` | SMTP port (587 for STARTTLS, 465 for SSL) |
| `use_tls` | Use STARTTLS (typical for port 587) |
| `use_ssl` | Use SMTP SSL (typical for port 465) |
| `username` | SMTP login; defaults to `from` if omitted |
| `from` | Sender address |
| `to` | List of primary recipients (or comma-separated string) |
| `cc` | Optional list of CC recipients |
| `subject` | Template with `{project}` and `{status}` placeholders |
| `attach_html` | Attach the standalone HTML report file (default `true`) |
| `attach_log` | Also attach the plain-text run log (default `false`) |

**From, to, and cc are never hard-coded in EmbITE** — only in your project YAML.

## SMTP password

Do not put the SMTP password in `project.yaml`.

Set it in the environment before running EmbITE:

```bash
export EMBITE_SMTP_PASSWORD='your-smtp-or-app-password'
```

For Gmail, use an [App Password](https://support.google.com/accounts/answer/185833) with 2FA enabled.

## Example (Raspberry Pi 5 project)

```yaml
email:
  enabled: true
  smtp_host: smtp.gmail.com
  smtp_port: 587
  use_tls: true
  from: your-sender@gmail.com
  to:
    - team@example.com
  cc:
    - manager@example.com
  subject: "EmbITE run {project} - {status}"
  attach_log: true
```

## Email contents

The message includes:

- Overall PASS / FAIL / BLOCKED status
- Test selection (`tests` list or `--suite` name)
- DUT host and board profile block
- Per-test-file table of each DSL action and result
- **Attachment:** styled HTML report (`report/runs/<run>.html`) — open in any browser
- Optional second attachment: plain-text run log when `attach_log: true`

Console output confirms delivery or prints an error if sending fails (the run log is still written).

---



\newpage

# Part: Execution Steps (MVP Walkthrough)

EmbITE MVP — User Guide

1. Purpose

EmbITE (Embedded Intelligent Test Environment) is an embedded validation framework that allows a validation engineer to describe test intent using simple DSL actions inside .tst files.

The current MVP supports project-based execution. Each project contains:

A project.yaml file with project and DUT connection details.

One or more .tst files containing EmbITE DSL actions.

A list of which .tst files should execute for that project.

The framework then:

Loads the project configuration.

Connects to the DUT.

Detects the DUT environment.

Reads the selected .tst files.

Parses the DSL actions.

Executes the actions on the DUT.

Displays PASS/FAIL results.

2. Current Repository Structure

Example:

embite_mvp/
│
├── src/
│   └── embite.py
│
├── board_action/
│   ├── connection.py
│   ├── ssh_connection.py
│   ├── shell_detector.py
│   └── command_executor.py
│
├── config/
│   └── config_manager.py
│
├── executor/
│   ├── test_parser.py
│   ├── test_executor.py
│   └── action_registry.py
│
├── lib/
│   └── system_info.py
│
├── projects/
│   ├── raspberry_pi5/
│   │   ├── config/
│   │   │   └── project.yaml
│   │   └── tests/
│   │       ├── system.tst
│   │       └── USB.tst
│   │
│   └── rk3588/
│       ├── config/
│       │   └── project.yaml
│       └── tests/
│           ├── system.tst
│           └── USB.tst
│
├── requirements.txt
└── README.md

The folder structure above reflects the current MVP implementation. The framework will later be reorganized into the finalized EmbITE architecture.

3. Activate the Python Virtual Environment

Open WSL Ubuntu and go to the EmbITE repository:

cd ~/workdir/embite_mvp

Activate the virtual environment:

source .venv/bin/activate

Your terminal prompt should look similar to:

(.venv) sachin@WINDOWS-59HRHCF:~/workdir/embite_mvp$

Verify Python:

which python

Example:

/home/sachin/workdir/embite_mvp/.venv/bin/python

If dependencies are not installed yet:

pip install -r requirements.txt

4. Create a New Project

Each validation target should have its own project directory under:

projects/

Example:

mkdir -p projects/project_a/config
mkdir -p projects/project_a/tests

The resulting structure is:

projects/
└── project_a/
    ├── config/
    │   └── project.yaml
    └── tests/

5. Configure project.yaml

Create:

nano projects/project_a/config/project.yaml

Example for an SSH-connected DUT:

project:
  name: project_a
  description: EmbITE validation project

dut:
  name: raspberry_pi_5
  platform: raspberry_pi_5

  connection:
    type: ssh
    host: 192.168.29.234
    port: 22
    username: pi
    password_prompt: true

tests:
  - tests/system.tst

Configuration Fields

Project

project:
  name: project_a
  description: EmbITE validation project

name — Project name.

description — Short description of the validation project.

DUT

dut:
  name: raspberry_pi_5
  platform: raspberry_pi_5

name — Logical DUT name.

platform — DUT platform or board type.

Connection

connection:
  type: ssh
  host: 192.168.29.234
  port: 22
  username: pi
  password_prompt: true

Current MVP execution supports SSH.

type — Connection mechanism.

host — DUT IP address.

port — SSH port.

username — DUT login username.

password_prompt — If true, EmbITE asks for the password at runtime.

The password is not stored in project.yaml.

Tests

tests:
  - tests/system.tst

Only the .tst files listed here are executed.

For example, if the project contains:

tests/
├── system.tst
├── USB.tst
├── PCIE.tst
└── SATA.tst

but project.yaml contains:

tests:
  - tests/system.tst
  - tests/USB.tst

then only:

system.tst
USB.tst

will execute.

6. Create a .tst File

Create a test file under the project's tests/ directory.

Example:

nano projects/project_a/tests/system.tst

Add the required EmbITE DSL actions:

GET_HOSTNAME
GET_IP_ADDRESS
GET_OS
GET_KERNEL
GET_ARCHITECTURE
GET_MEMORY

Save the file.

Verify:

cat projects/project_a/tests/system.tst

Expected:

GET_HOSTNAME
GET_IP_ADDRESS
GET_OS
GET_KERNEL
GET_ARCHITECTURE
GET_MEMORY

7. Current Supported System DSL Actions

The current MVP supports the following reusable DSL APIs:

DSL Action

Purpose

GET_HOSTNAME

Get DUT hostname

GET_IP_ADDRESS

Get DUT IP address

GET_OS

Get operating system information

GET_KERNEL

Get Linux kernel version

GET_ARCHITECTURE

Get DUT architecture

GET_MEMORY

Get DUT memory information

These DSL actions are reusable in any .tst file.

For example, a future USB.tst may contain both board-level and USB DSL actions:

GET_HOSTNAME
GET_KERNEL

USB_DETECT
USB_GET_INFO
USB_GET_SPEED

GET_MEMORY

The .tst filename does not restrict which DSL APIs can be used inside it.

7.1 Selective test runs (USB only, HDMI only, mix)

See manual/Test_suites.md for named ``suites`` and ``--suite`` on the command line.

7.2 HDMI validation DSL

Generic HDMI port validation (any Linux DUT with DRM sysfs) is documented in:

    manual/HDMI_DSL.md

Example test file:

    projects/<project>/tests/HDMI.tst

Add it to project.yaml when you want HDMI checks to run:

    tests:
      - tests/HDMI.tst

HDMI DSL actions: HDMI_LIST, HDMI_DETECT, HDMI_SELECT, HDMI_STATUS, HDMI_EDID,
HDMI_MODES, HDMI_CURRENT_MODE, HDMI_SET_MODE, HDMI_AUDIO, HDMI_SIGNAL.

8. Run the Raspberry Pi 5 Project

From the EmbITE repository root:

cd ~/workdir/embite_mvp

Activate the virtual environment:

source .venv/bin/activate

Run:

python -m src.embite projects/raspberry_pi5

EmbITE automatically reads:

projects/raspberry_pi5/config/project.yaml

and executes only the .tst files listed in that configuration.

9. Example Execution Flow

The current project execution flow is:

python -m src.embite projects/raspberry_pi5
                    │
                    ▼
         projects/raspberry_pi5
                    │
                    ▼
            config/project.yaml
                    │
          ┌─────────┴─────────┐
          │                   │
          ▼                   ▼
     DUT details          Test list
          │                   │
          ▼                   ▼
    SSH connection        system.tst
                              │
                              ▼
                         Test Parser
                              │
                              ▼
                        Test Executor
                              │
                              ▼
                       Action Registry
                              │
                              ▼
                         SystemInfo
                              │
                              ▼
                      Command Executor
                              │
                              ▼
                       SSH Connection
                              │
                              ▼
                             DUT

10. Example Output

Example Raspberry Pi 5 execution:

==================================================
           EmbITE MVP
==================================================
Project path: projects/raspberry_pi5
Loading project configuration:
projects/raspberry_pi5/config/project.yaml

Project: raspberry_pi5
DUT: raspberry_pi_5
Connection type: ssh
Enter password:

Connecting to DUT...
SSH connection established.

DUT OS: Linux
DUT Shell: bash
DUT Shell Path: /bin/bash

Configured test files:
  - tests/system.tst

==================================================
Executing Test File: tests/system.tst
==================================================

Actions:
['GET_HOSTNAME',
 'GET_IP_ADDRESS',
 'GET_OS',
 'GET_KERNEL',
 'GET_ARCHITECTURE',
 'GET_MEMORY']

Test Results
--------------------------------------------------
Action : GET_HOSTNAME
Status : PASS
Result : raspberrypi
--------------------------------------------------
Action : GET_IP_ADDRESS
Status : PASS
Result : 192.168.29.234 ...
--------------------------------------------------
Action : GET_OS
Status : PASS
Result : Debian GNU/Linux 12 (bookworm)
--------------------------------------------------
Action : GET_KERNEL
Status : PASS
Result : 6.12.96+rpt-rpi-2712
--------------------------------------------------
Action : GET_ARCHITECTURE
Status : PASS
Result : aarch64
--------------------------------------------------
Action : GET_MEMORY
Status : PASS
Result : ...
--------------------------------------------------

SSH connection closed.
EmbITE project 'raspberry_pi5' completed.

11. Run the RK3588 Project

Configure:

projects/rk3588/config/project.yaml

with the actual RK3588 DUT connection details.

Example:

project:
  name: rk3588
  description: EmbITE validation project for RK3588

dut:
  name: rk3588
  platform: rk3588

  connection:
    type: ssh
    host: <RK3588_IP_ADDRESS>
    port: 22
    username: <RK3588_USERNAME>
    password_prompt: true

tests:
  - tests/system.tst

Replace:

<RK3588_IP_ADDRESS>
<RK3588_USERNAME>

with the actual values.

Then run:

python -m src.embite projects/rk3588

The same EmbITE DSL framework is reused for the RK3588 project.

12. Execute Multiple .tst Files

Suppose Project A contains:

projects/project_a/tests/
├── system.tst
├── USB.tst
├── PCIE.tst
└── SATA.tst

Configure:

tests:
  - tests/system.tst
  - tests/USB.tst
  - tests/PCIE.tst

EmbITE executes them in the configured order:

system.tst
    ↓
USB.tst
    ↓
PCIE.tst

SATA.tst will not run because it is not listed.

13. Add a New Test File

Create:

nano projects/project_a/tests/new_test.tst

Add supported DSL actions:

GET_HOSTNAME
GET_KERNEL
GET_MEMORY

Then add the file to:

projects/project_a/config/project.yaml

Example:

tests:
  - tests/system.tst
  - tests/new_test.tst

Run:

python -m src.embite projects/project_a

EmbITE will execute both files sequentially.

14. Important Rules

Run from the Repository Root

Run EmbITE from:

~/workdir/embite_mvp

Example:

python -m src.embite projects/raspberry_pi5

Activate the Virtual Environment

Before running:

source .venv/bin/activate

Do Not Store Passwords in YAML

Use:

password_prompt: true

EmbITE will request the DUT password at runtime.

Only Listed Tests Execute

A .tst file existing under tests/ does not mean it will automatically run.

It must be listed under:

tests:

in project.yaml.

DSL Actions Are Reusable

DSL APIs can be mixed across .tst files.

A future USB.tst may use:

GET_HOSTNAME
GET_KERNEL
USB_DETECT
GET_MEMORY

The .tst file represents a validation scenario, not a DSL namespace.

15. Current MVP Scope

Currently verified:

Project configuration       ✅
Project-driven execution    ✅
SSH connection              ✅
Linux detection             ✅
Shell detection             ✅
Generic command execution   ✅
.tst parser                 ✅
Action registry             ✅
Test executor               ✅

GET_HOSTNAME                ✅
GET_IP_ADDRESS              ✅
GET_OS                      ✅
GET_KERNEL                  ✅
GET_ARCHITECTURE            ✅
GET_MEMORY                  ✅

Planned next:

Central timestamped logging
BoardActions consolidation
Serial connection
USB validation DSL APIs
Project run reporting

16. Quick Start

For the existing Raspberry Pi 5 project:

cd ~/workdir/embite_mvp

source .venv/bin/activate

cat projects/raspberry_pi5/config/project.yaml

cat projects/raspberry_pi5/tests/system.tst

python -m src.embite projects/raspberry_pi5

For RK3588:

cd ~/workdir/embite_mvp

source .venv/bin/activate

cat projects/rk3588/config/project.yaml

python -m src.embite projects/rk3588

17. EmbITE Project Model

The current model can be summarized as:

Project
   │
   ├── project.yaml
   │      ├── Project information
   │      ├── DUT information
   │      ├── Connection information
   │      └── Selected .tst files
   │
   └── tests/
          ├── system.tst
          ├── USB.tst
          ├── PCIE.tst
          └── ...
                 │
                 ▼
              EmbITE
                 │
                 ▼
          DSL Execution
                 │
                 ▼
                DUT

The project configuration decides which tests run.

The .tst files decide which DSL actions execute.

EmbITE decides how those DSL actions are implemented on the DUT.

---

