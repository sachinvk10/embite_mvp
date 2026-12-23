EmbITE

EmbITE — Embedded Integrated Test Environment

EmbITE is a reusable validation automation framework for embedded platforms.

It allows validation engineers to define WHAT to test using simple .tst DSL actions, while the framework handles HOW to execute the validation on the DUT.

Current MVP

Project-based configuration

SSH-based DUT connection

Reusable BoardActions

DSL-based .tst execution

Parser, Executor and Action Registry

Project-specific logging and reporting

Raspberry Pi 5 validation

RK3588 project structure

Current DSL Actions

System

GET_HOSTNAME
GET_IP_ADDRESS
GET_OS
GET_KERNEL
GET_ARCHITECTURE
GET_MEMORY

USB / Storage

USB_LIST
USB_DETECT
USB_SELECT
STORAGE_INSPECT
PARTITION_CREATE
FILESYSTEM_CREATE
(and related storage APIs)

HDMI

HDMI_LIST
HDMI_DETECT
HDMI_SELECT
HDMI_STATUS
HDMI_EDID
HDMI_MODES
HDMI_CURRENT_MODE
HDMI_SET_MODE
HDMI_AUDIO
HDMI_SIGNAL

See manual/HDMI_DSL.md for HDMI usage and example .tst files.

Repository Structure

embite_mvp/
├── board_actions/
├── lib/
├── manual/
├── projects/
│   ├── raspberry_pi5/
│   └── rk3588/
├── src/
└── utility/

Each project contains:

project/
├── config/
│   └── project.yaml
├── tests/
│   └── *.tst
└── report/
    └── runs/

The report directory is created automatically during execution.

Run

Activate the virtual environment:

source .venv/bin/activate

Run Raspberry Pi 5 (default tests from project.yaml):

python -m src.embite projects/raspberry_pi5

Run only HDMI or mix suites:

python -m src.embite projects/raspberry_pi5 --suite hdmi
python -m src.embite projects/raspberry_pi5 --suite os,hdmi
python -m src.embite projects/raspberry_pi5 --suite all

Run RK3588:

python -m src.embite projects/rk3588

See **manual/architecture.md** for system design (shared engine, CLI, pytest, diagrams).

See **manual/CLI_User_Guide.md** for the full Python CLI guide (config through HTML reports).

See manual/Test_suites.md for selective USB / HDMI / OS runs.

Execution Flow

project.yaml
    ↓
.tst File
    ↓
Parser
    ↓
Executor
    ↓
Action Registry
    ↓
Board / Validation API
    ↓
BoardActions
    ↓
DUT

Logging

Each execution creates one project-specific timestamped log:

projects/raspberry_pi5/report/runs/
└── raspberry_pi5_<timestamp>.log

Logs are available both on the console and in the run log file.

Next

USB validation

Serial connectivity

PCIe validation

Storage validation

Networking validation

Performance and boot validation
