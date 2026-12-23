# EmbITE test suites (selective runs)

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