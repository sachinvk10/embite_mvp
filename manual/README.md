# EmbITE MVP

EmbITE - Embedded Integrated Test Environment

Enterprise validation framework for embedded and semiconductor systems.

## Documentation index

| Guide | Description |
|-------|-------------|
| **[Architecture](architecture.md)** | **System design: shared engine, CLI vs pytest, diagrams** |
| **[CLI User Guide](CLI_User_Guide.md)** | **Complete Python CLI flow: setup, `project.yaml`, suites, reports** |
| **[EmbITE_Complete_Manual.docx](EmbITE_Complete_Manual.docx)** | **All manuals in one Word document (with table of contents)** |
| [EmbITE_Complete_Manual.doc](EmbITE_Complete_Manual.doc) | Same content, legacy `.doc` (RTF) for older Word |
| Regenerate Word manual | `./manual/build_word_manual.sh` |
| **[Android RK TFT Feasibility (Word)](EmbITE_Android_RK_TFT_Feasibility.docx)** | Feasibility study — download / share |
| [Android RK TFT Feasibility (.doc)](EmbITE_Android_RK_TFT_Feasibility.doc) | Legacy Word format |
| [Source markdown](EmbITE_Android_RK_TFT_Feasibility.md) | Edit and run `./manual/build_android_feasibility_doc.sh` |
| **[Presentation (PPT)](EmbITE_Android_RK_TFT_Feasibility.pptx)** | 6-slide deck for stakeholders |
| Regenerate PPT | `python manual/build_android_feasibility_ppt.py` |
| **[Requirements matrix (Excel)](EmbITE_Requirements_Matrix.xlsx)** | SoC IP + Phase 1 U-Boot + Phase 2 Linux + Phase 3 perf + EmbITE status |
| Regenerate matrix | `python manual/build_requirements_matrix.py` |
| **[Stage & shell architecture](EmbITE_Stage_and_Shell_Architecture.md)** | U-Boot vs Linux detection, flags, boot transitions, intelligent test selection |
| [Execution steps](Execution%20steps.md) | MVP walkthrough |
| [Test suites](Test_suites.md) | `--suite` selection |
| [HDMI DSL](HDMI_DSL.md) | Display validation |
| [USB peripherals](USB_peripherals.md) | Inventory and roles |
| [Networking](NET_networking.md) | Ethernet / ping DSL |
| [Power management](PM_power_management.md) | PM read-only DSL |
| [Email report](Email_report.md) | SMTP configuration |

## Architecture

- `board_action/` - Host to DUT connection and control
- `lib/` - Domain-specific validation APIs
- `tests/` - Test cases
- `configs/` - Test and DUT configuration
- `reports/` - Test execution reports
- `docs/` - Documentation

## Initial Target

Raspberry Pi 5

Host:
- Windows
- WSL2 Ubuntu

DUT:
- Raspberry Pi 5
- SSH connection

## Initial Milestone

Windows → WSL2 → SSH → Raspberry Pi 5 → Linux shell → command execution

Run EmbITE

From the project root:

python -m src.embite

This is the standard way we currently run EmbITE.

Important

Use:

python -m src.embite

Not:

python -m src.embite.py

The -m option expects a Python module name, so .py is omitted.
