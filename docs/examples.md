# Examples

## Basic CPX-E gripper

`examples/gripper_demo.py` loads controller and module classes from the configurator-owned consolidated Spec 4.0 transition configuration. Its gripper component declares provider version 3.0. It does not hard-code `CpxE`, `CpxE16Di`, `CpxE8Do`, or `CpxEEp` imports.

Run only with safe hardware connected:

```bash
GRIPPER_CPX_IP=192.168.0.2 python examples/gripper_demo.py
```

Public config-backed construction through the `Gripper` class:

```python
from configurator import load_consolidated_config
from gripper.gripper import Gripper

with Gripper(config=load_consolidated_config(), component_name="gripper_1") as gripper:
    gripper.release()
    print(gripper.get_status().get_position())
    gripper.grip()
    print(gripper.get_status().get_position())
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
