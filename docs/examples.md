# Examples

## Basic CPX-E gripper

`examples/gripper_demo.py` loads controller and module classes from the configurator-owned consolidated Spec 4.0 transition configuration. Its gripper component declares provider version 3.0. It does not hard-code `CpxE`, `CpxE16Di`, `CpxE8Do`, or `CpxEEp` imports.

Construction connects to the configured controller and the demo writes output
channels. The address and channel assignments in the reference configuration
are illustrative, not commissioned values. Controller IP precedence is explicit
`ip_address` argument, `GRIPPER_CPX_IP`, configured controller IP, then the
library default. In PowerShell, replace the placeholder with the commissioned
address before running:

```powershell
$env:GRIPPER_CPX_IP = "<commissioned-controller-ip>"
uv run python examples/gripper_demo.py
```

The demo checks sensor feedback after each action and aborts the remaining
cycle if the reading is contradictory. This post-action check is not a
pre-action or safety-rated interlock and cannot prevent the first action.

Public config-backed construction through the `Gripper` class:

```python
from gripper import Gripper, load_example_config

with Gripper(config=load_example_config(), component_name="gripper_1") as gripper:
    gripper.release()
    print(gripper.get_status().get_position())  # feedback after release; not a safety interlock
    gripper.grip()
    print(gripper.get_status().get_position())  # feedback after grip; not a safety interlock
```

`Gripper.from_config` and `load_config` are deprecated compatibility delegates.
They emit `DeprecationWarning` and are planned for removal no earlier than
`festo-dev-gripper` 0.7.0, after two published releases containing the warning.
Use the public `Gripper(config=..., component_name=...)` constructor for
config-backed instantiation. The provider registry/bootstrap path is internal.
Use `GripperConfigAdapter` only when legacy data translation is specifically
required.

Configuration selects output and sensor modules:

```json
"control_signal_module": {"e8do": "CpxE8Do"},
"control_signal_channels": {"grip": 1, "release": 0},
"sensor": {
  "control_signal_module": {"e16di": "CpxE16Di"},
  "control_signal_channels": {"grip": 0, "release": 1}
}
```

`CpxE8Do` drives outputs. `CpxE16Di` reads closed/gripping input on channel `0` and open/released input on channel `1`.

For CPX-AP, configured APDD inventory entries are checked against detected
product IDs and module indexes. Output and sensor role selection still uses
the existing name/class mapping; arbitrary commissioning-driven role selectors
are not implemented. The `gripper_2` pressure/valve shape remains unsupported.
