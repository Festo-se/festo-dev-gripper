# Festo Dev Gripper

[![CI tests](https://github.com/Festo-se/festo-dev-gripper/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Festo-se/festo-dev-gripper/actions/workflows/ci.yml)
[![Coverage](https://codecov.io/gh/Festo-se/festo-dev-gripper/branch/main/graph/badge.svg)](https://app.codecov.io/gh/Festo-se/festo-dev-gripper)
[![Release](https://img.shields.io/github/v/release/Festo-se/festo-dev-gripper?display_name=tag)](https://github.com/Festo-se/festo-dev-gripper/releases)
[![License](https://img.shields.io/github/license/Festo-se/festo-dev-gripper)](LICENSE)

Python controls for digital-I/O Festo parallel grippers. The library drives
grip and release outputs through `festo-cpx-io`, reads optional open/closed
switches, and accepts legacy Python configuration dictionaries and
Configurator-managed documents with root Spec 4.0 and Gripper component Spec
3.0.

> **Badge hooks:** The CI badge expects `.github/workflows/ci.yml`; the coverage
> badge expects a Codecov upload for this repository. They become live when
> those integrations are configured.

## Features

- Open or close a parallel gripper with mapped digital-output channels.
- Read optional digital-input sensors for open, closed, moving, and
	contradictory states.
- Load and validate legacy configuration dictionaries.
- Load Configurator-managed configuration and construct the selected Gripper
  through its public provider-backed API.
- Represent CPX-E and CPX-AP-A controller metadata; CPX-AP APDD inventory
  validation does not imply automatic output/sensor role resolution.
- Model standalone or gantry-mounted grippers.

## Requirements

- Python 3.10 or later
- A compatible `festo-cpx-io` control object
- `uv` recommended for installation and development

## Install

Install released package:

```bash
uv add festo-dev-gripper
```

Install repository checkout for development:

```bash
uv sync
```

## Quick start

Load the Configurator-owned consolidated example through Gripper's public
package API, select its CPX-E gripper, then call `grip()` or `release()`. The
loader parses the document; the Gripper provider validates the selected
component during construction. Verify commissioning-specific controller
settings before operating hardware. In the demo, sensor status is checked after
each action; a contradictory reading aborts the remaining cycle. This
post-action feedback is not a pre-action or safety-rated interlock and cannot
prevent the first action.

```python
from gripper import Gripper, load_example_config

with Gripper(config=load_example_config(), component_name="gripper_1") as gripper:
    gripper.grip()
    status = gripper.get_status()
    print(status.get_gripping_state())  # "gripping" when closed sensor is active
    gripper.release()
```

Run the one-cycle hardware demo only after commissioning the controller and
verifying its address and output/sensor channel assignments. Direct invocation
connects to the controller and writes live outputs:

```bash
uv run python examples/gripper_demo.py
```

`Gripper(config=..., component_name=...)` is the provider-managed path: it
validates the selected managed component and constructs its configured
controller. Legacy dictionary translation is a separate compatibility step;
it does not itself construct hardware. Dependency-injected construction uses
an existing `control` object plus a component config, and the caller retains
ownership of that control object.

`create_festo_cpx_io_control()` is application-specific. Its control object
must support `write_channel()` and `reset_channel()`. For sensor feedback, it
must expose configured input modules through `control.modules`.

## Status feedback

When a `sensor` block is configured, `get_status()` returns these states:

| Sensor inputs | Gripping state | Movement state | Position | Code |
| --- | --- | --- | --- | --- |
| Grip active | `gripping` | `stopped` | `closed` | `0` |
| Release active | `released` | `stopped` | `open` | `0` |
| Neither active | `unknown` | `moving` | `None` | `1` |
| Both active | `fault` | `unknown` | `contradictory` | `2` |

Sensor readings report the observed state; they do not prevent output commands
or certify that motion is safe. Without a sensor configuration, status code is
`0` with unknown state fields.

## Configuration

The following abbreviated component excerpt is illustrative and is not a
complete managed document or a runnable provider configuration. Use
`load_example_config()` or a complete supported profile for construction. The
consolidated transition document uses root Spec 4.0 and declares the Gripper's
provider-owned `component_spec_version: "3.0"`. Output channels `grip` and
`release` must be distinct integers; the shown channel values are not defaults.

```json
{
  "spec_version": "4.0",
  "component_config": {
    "components": {
      "gripper_1": {
        "component_spec_version": "3.0",
        "component_class": "gripper",
        "control_signal_channels": {
          "grip": 1,
          "release": 0
        },
        "sensor": {
          "control_signal_module": {"e16di": "CpxE16Di"},
          "control_signal_channels": {"grip": 0, "release": 1}
        }
      }
    }
  }
}
```

Reference configurations:

- Configurator's packaged consolidated configuration: transition config for linked system components.
- `src/gripper/data/gripper-config.json`: component-owned CPX-E reference profiles.
- `src/gripper/data/gripper-config-cpx-ap-a.json`: component-owned CPX-AP-A reference profile.

CPX-AP support currently validates configured APDD inventory entries by
product ID and module index. Output and sensor role selection still uses the
existing name/class mapping; this is not generic commissioning-driven role
resolution and does not add support for the `gripper_2` pressure/valve shape.
For config-backed construction, controller address precedence is explicit
`ip_address` argument, `GRIPPER_CPX_IP`, configured controller IP, then the
library default.

## Development

Run tests:

```bash
uv run pytest
```

Run tests with coverage:

```bash
uv run pytest --cov=gripper --cov-report=term-missing
```

Hardware-dependent tests should be explicitly marked `hardware`; skip them in
local CI-style runs with:

```bash
uv run pytest -m "not hardware"
```

## Safety

Validate channel mappings and test hardware behavior in a safe state before
operating a connected gripper. Incorrect I/O mapping can cause unexpected
motion.

## License

Distributed under the [MIT License](LICENSE).
