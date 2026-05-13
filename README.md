# SMT Manager

`smt_manager.py` is a Rich-based terminal UI for viewing and toggling Linux SMT state.

## Requirements

- Python 3
- `rich`
- Linux sysfs SMT controls at `/sys/devices/system/cpu/smt`

## Usage

Show the interactive UI:

```bash
python3 smt_manager.py
```

Print status once without prompting:

```bash
python3 smt_manager.py --status
```

Use a custom SMT sysfs directory:

```bash
python3 smt_manager.py --sysfs /sys/devices/system/cpu/smt
```

## Privilege Behavior

The script reads SMT status without `sudo`. It invokes `sudo` only after you choose the toggle option and confirm the change. Password entry is handled directly by `sudo` in the terminal.

Unsupported kernel states such as `forceoff` and `notsupported` are shown as non-toggleable.
