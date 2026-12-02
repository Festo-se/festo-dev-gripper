"""Focused tests for the configurator-owned gripper bootstrap boundary."""

import json
from collections.abc import Mapping
from dataclasses import replace
from importlib.resources import files
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest

from configurator import ComponentView, Configurator, Registry, SelectionError, STRICT, ValidationError
from gripper.bootstrap import (
    _apdd_module_specs,
    _bootstrap_gripper,
    _validate_detected_apdd_modules,
    gripper_registration,
    validate_gripper_view,
)
from gripper.config_adapter import ConfigValidationError, GripperConfigAdapter
from gripper.gripper import Gripper, GripperFactoryError


def _view(data: Mapping[str, Any], root: Mapping[str, Any] | None = None, name: str = "gripper") -> ComponentView:
    root = root or {"spec_version": "4.0", "components": {name: data, "controller": _controller()}}
    components = cast(Mapping[str, Mapping[str, Any]], root["components"])
    return ComponentView(name, data.get("component_class", "gripper"), data, root, f"components.{name}", components)


def _controller():
    return {
        "control_library": "cpx_io",
        "control_system": "cpx_system",
        "control_bus": "cpx_e",
        "control_module": {"cpx_e": "CpxE"},
        "modules": [{"e8do": "CpxE8Do"}],
    }


def _cpx_ap_module_selectors():
    return [
        {"cpx_ap_a_ep_m12": {"cpx_ap_a_ep_m12": {"module_index": 0}}},
        {
            "cpx_ap_a_4iol_m12_variant_2": {
                "cpx_ap_a_4iol_m12_variant_2": {
                    "module_index": 1,
                    "control_function": "write_channel",
                }
            }
        },
        {"cpx_ap_a_8do_m8_3p": {"cpx_ap_a_8do_m8_3p": {"module_index": 2}}},
    ]


def _factory_source(ip=None):
    controller = _controller()
    if ip is not None:
        controller["ip"] = ip
    return {
        "spec_version": "4.0",
        "components": {
            "controller": controller,
            "gripper": {
                "component_spec_version": "3.0",
                "control_signal_module": {"e8do": "CpxE8Do"},
                "control_signal_channels": {"grip": 1, "release": 0},
            },
        },
    }


def _component(**overrides):
    value = {
        "component_class": "gripper",
        "component_spec_version": "3.0",
        "control_signal_module": {"e8do": "CpxE8Do"},
        "control_modules": {"controller": _controller()},
        "control_signal_channels": {"grip": 1, "release": 0},
    }
    value.update(overrides)
    return value


def test_selected_view_rejects_missing_root_spec_version():
    component = _component()
    root = {"components": {"gripper": component, "controller": _controller()}}

    with pytest.raises(ConfigValidationError, match="Unsupported spec_version: None"):
        validate_gripper_view(_view(component, root))


def test_selected_spec_4_view_is_validated():
    view = _view(
        _component(component_spec_version="3.0"),
        {"spec_version": "4.0", "components": {"gripper": _component(component_spec_version="3.0")}},
    )
    validate_gripper_view(view)


def test_strict_gripper_validation_rejects_mount_axis_outside_referenced_gantry():
    component = _component(
        mount_gantry={"name": "gantry_1"},
        mount_axis={"name": "missing_axis"},
    )
    root = {
        "spec_version": "4.0",
        "components": {
            "gripper": component,
            "gantry_1": {"component_class": "gantry", "axes": {"Z": {}}},
        },
    }

    with pytest.raises(ConfigValidationError, match="not present on gantry"):
        validate_gripper_view(_view(component, root), mode=STRICT)


def test_gripper_registration_declares_supported_component_version():
    registration = gripper_registration()

    assert registration.schema_versions == frozenset({"3.0"})
    assert registration.schema_resource is not None
    schema_resource = files(registration.schema_resource.package).joinpath(
        *registration.schema_resource.path.split("/")
    )
    assert json.loads(schema_resource.read_text(encoding="utf-8"))["$id"] == registration.schema_resource.schema_id
    references = {resource.schema_id: resource for resource in registration.schema_resource.references}
    sensor_resource = references["urn:festo:gripper:sensor:3.0"]
    sensor_schema_path = files(sensor_resource.package).joinpath(*sensor_resource.path.split("/"))
    assert json.loads(sensor_schema_path.read_text(encoding="utf-8"))["$id"] == sensor_resource.schema_id


def test_public_example_config_loader_delegates_to_configurator_resource(monkeypatch):
    import gripper

    expected = {"components": {"gripper_1": {}}}
    monkeypatch.setattr(gripper, "load_consolidated_config", lambda: expected)

    assert gripper.load_example_config() is expected


def test_strict_dispatch_rejects_invalid_gripper_schema_before_builder():
    built = []
    registration = replace(
        gripper_registration(),
        builder=lambda view: built.append(view.name) or object(),
    )
    source = {
        "spec_version": "4.0",
        "components": {
            "gripper_1": {
                "component_type": "gripper",
                "component_class": "sensor",
                "component_spec_version": "3.0",
            }
        },
    }

    with pytest.raises(ValidationError) as error:
        Configurator.bootstrap(source, "gripper_1", Registry([registration]), validation_mode=STRICT)

    assert error.value.code == "SCHEMA_VALIDATION_FAILED"
    assert error.value.path == "components.gripper_1.component_class"
    assert built == []


def test_strict_dispatch_accepts_valid_sensor_schema_and_extension_fields():
    component = _component(
        sensor={
            "type": "switch",
            "control_signal_module": {"e16di": "CpxE16Di"},
            "control_signal_channels": {"grip": 0, "release": 1, "status": 2},
            "commissioning_note": "verified",
        }
    )
    built = []
    registration = replace(
        gripper_registration(),
        builder=lambda view: built.append(view.name) or object(),
        cleanup=None,
    )

    result = Configurator.bootstrap(
        {"spec_version": "4.0", "components": {"gripper_1": component}},
        "gripper_1",
        Registry([registration]),
        validation_mode=STRICT,
    )

    assert built == ["gripper_1"]
    result.close()


@pytest.mark.parametrize(
    "sensor",
    [
        {"control_signal_module": {"e16di": "CpxE16Di"}},
        {"control_signal_channels": {"grip": 0, "release": 1}},
        {
            "control_signal_module": {"e16di": "CpxE16Di"},
            "control_signal_channels": {"grip": 0},
        },
        {
            "control_signal_module": {},
            "control_signal_channels": {"grip": 0, "release": 1},
        },
        {
            "control_signal_module": {"e16di": 16},
            "control_signal_channels": {"grip": 0, "release": 1},
        },
        {
            "control_signal_module": {"e16di": "CpxE16Di"},
            "control_signal_channels": {"grip": 0, "release": "1"},
        },
    ],
)
def test_strict_dispatch_rejects_invalid_sensor_schema_before_builder(sensor):
    component = _component(sensor=sensor)
    built = []
    registration = replace(
        gripper_registration(),
        builder=lambda view: built.append(view.name) or object(),
        cleanup=None,
    )

    with pytest.raises(ValidationError) as error:
        Configurator.bootstrap(
            {"spec_version": "4.0", "components": {"gripper_1": component}},
            "gripper_1",
            Registry([registration]),
            validation_mode=STRICT,
        )

    assert error.value.code == "SCHEMA_VALIDATION_FAILED"
    assert error.value.path is not None and error.value.path.startswith("components.gripper_1.sensor")
    assert built == []


@pytest.mark.parametrize("invalid_shape", ["cpx_e_class", "cpx_ap_index"])
def test_strict_dispatch_rejects_invalid_nested_controller_schema_before_builder(invalid_shape):
    component = _component()
    controller = component["control_modules"]["controller"]
    if invalid_shape == "cpx_e_class":
        controller["control_module"] = {"cpx_e": 3}
    else:
        controller["control_bus"] = "cpx_ap"
        controller["control_module"] = {"cpx_ap": "CpxAp"}
        controller["modules"] = [{"module_example": {"module_example": {"module_index": "7"}}}]
    built = []
    registration = replace(
        gripper_registration(),
        builder=lambda view: built.append(view.name) or object(),
        cleanup=None,
    )

    with pytest.raises(ValidationError) as error:
        Configurator.bootstrap(
            {"spec_version": "4.0", "components": {"gripper_1": component}},
            "gripper_1",
            Registry([registration]),
            validation_mode=STRICT,
        )

    assert error.value.code == "SCHEMA_VALIDATION_FAILED"
    assert error.value.path is not None and "control_modules" in error.value.path
    assert built == []


def test_strict_dispatch_accepts_arbitrary_cpx_ap_controller_selectors_before_builder():
    component = _component()
    controller = component["control_modules"]["controller"]
    controller["control_bus"] = "cpx_ap"
    controller["control_module"] = {"cpx_ap": "CpxAp"}
    controller["modules"] = [
        {"commissioned_input": {"commissioned_input": {"module_index": 4}}},
        {"commissioned_output": {"commissioned_output": {"module_index": 19}}},
    ]
    built = []
    registration = replace(
        gripper_registration(),
        builder=lambda view: built.append(view.name) or object(),
        cleanup=None,
    )

    result = Configurator.bootstrap(
        {"spec_version": "4.0", "components": {"gripper_1": component}},
        "gripper_1",
        Registry([registration]),
        validation_mode=STRICT,
    )

    assert built == ["gripper_1"]
    result.close()


@pytest.mark.parametrize("root_version", ["3.0", "5.0"])
def test_selected_view_rejects_unsupported_root_version(root_version):
    component = _component()
    view = _view(component, {"spec_version": root_version, "components": {"gripper": component}})

    with pytest.raises(ConfigValidationError, match=f"Unsupported spec_version: {root_version}"):
        validate_gripper_view(view)


@pytest.mark.parametrize("component_spec_version", [None, "2.0"])
def test_selected_spec_4_view_rejects_missing_or_unsupported_component_version(component_spec_version):
    component = _component()
    if component_spec_version is not None:
        component["component_spec_version"] = component_spec_version
    else:
        component.pop("component_spec_version")
    view = _view(component, {"spec_version": "4.0", "components": {"gripper": component}})

    with pytest.raises(ConfigValidationError, match="Unsupported component_spec_version"):
        validate_gripper_view(view)


def test_mapping_controller_modules_are_validated_in_insertion_order():
    modules = {"eep": "CpxEEp", "e16di": "CpxE16Di", "e8do": "CpxE8Do"}
    data = _component()
    data["control_modules"]["controller"]["modules"] = modules

    validate_gripper_view(_view(data))


def test_cpx_ap_controller_accepts_nested_apdd_module_selectors():
    data = _component()
    controller = data["control_modules"]["controller"]
    controller["control_bus"] = "cpx_ap"
    controller["control_module"] = {"cpx_ap": "CpxAp"}
    controller["modules"] = _cpx_ap_module_selectors()

    validate_gripper_view(_view(data))


@pytest.mark.parametrize(
    "module_selectors",
    [
        [{"cpx_ap_a_ep_m12": {"cpx_ap_a_ep_m12": {"module_index": True}}}],
        [
            {"cpx_ap_a_ep_m12": {"cpx_ap_a_ep_m12": {"module_index": 0}}},
            {"cpx_ap_a_8do_m8_3p": {"cpx_ap_a_8do_m8_3p": {"module_index": 0}}},
        ],
    ],
)
def test_cpx_ap_controller_rejects_invalid_module_selectors(module_selectors):
    data = _component()
    controller = data["control_modules"]["controller"]
    controller["control_bus"] = "cpx_ap"
    controller["control_module"] = {"cpx_ap": "CpxAp"}
    controller["modules"] = module_selectors

    with pytest.raises(ConfigValidationError, match="module_index"):
        validate_gripper_view(_view(data))


def test_cpx_ap_a_profile_declares_the_example_apdd_topology():
    profile_path = Path(__file__).resolve().parents[1] / "src" / "gripper" / "data" / "gripper-config-cpx-ap-a.json"
    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    controller = profile["component_config"]["components"]["gripper_cpx_ap_a"]["control_modules"]["controller"]

    assert _apdd_module_specs(controller["modules"]) == [
        ("cpx_ap_a_ep_m12", 0),
        ("cpx_ap_a_4iol_m12_variant_2", 1),
        ("cpx_ap_a_8do_m8_3p", 2),
    ]


@pytest.mark.parametrize(
    "change",
    [
        {"control_signal_channels": {"grip": 1, "release": 1}},
        {"control_signal_module": {"e8do": "CpxE8Do", "other": "CpxE8Do"}},
        {"sensor": {"control_signal_module": {}, "control_signal_channels": {"grip": 0, "release": 1}}},
        {
            "sensor": {
                "control_signal_module": {"e16di": "CpxE16Di"},
                "control_signal_channels": {"grip": 0, "release": 0},
            }
        },
    ],
)
def test_selected_view_rejects_unsafe_mappings_and_channels(change):
    data = _component()
    data.update(change)
    with pytest.raises(ConfigValidationError):
        validate_gripper_view(_view(data))


def test_ambiguous_gripper_selection_raises_without_building():
    source = {
        "spec_version": "4.0",
        "component_config": {
            "components": {
                "first": _component(component_spec_version="3.0"),
                "second": _component(component_spec_version="3.0"),
            }
        },
    }
    with pytest.raises(SelectionError, match="select one explicitly"):
        _bootstrap_gripper(source)


def test_missing_or_unknown_gripper_selection_keeps_compatibility_errors():
    with pytest.raises(ConfigValidationError, match="No component with component_class='gripper' found"):
        _bootstrap_gripper({"components": {"pump": {"component_type": "pump"}}})

    with pytest.raises(ConfigValidationError, match="Unknown gripper component: missing"):
        _bootstrap_gripper({"components": {}}, component_name="missing")


@pytest.mark.parametrize(
    ("explicit", "environment", "configured", "expected"),
    [
        ("192.168.0.10", "192.168.0.11", "192.168.0.41", "192.168.0.10"),
        (None, "192.168.0.11", "192.168.0.41", "192.168.0.11"),
        (None, None, "192.168.0.41", "192.168.0.41"),
        (None, None, None, "192.168.0.2"),
    ],
)
def test_ip_precedence(monkeypatch, explicit, environment, configured, expected):
    class Output:
        name = "e8do"

        def write_channel(self, channel, value):
            pass

        def reset_channel(self, channel):
            pass

    class Controller:
        def __init__(self, **kwargs):
            self.ip_address = kwargs["ip_address"]
            self.modules = kwargs["modules"]
            self.shutdown_called = 0

        def shutdown(self):
            self.shutdown_called += 1

    def fake_import(path):
        if path.endswith(".cpx_e"):
            return SimpleNamespace(CpxE=Controller)
        return SimpleNamespace(CpxE8Do=Output)

    monkeypatch.setattr("configurator.kernel.import_module", fake_import)
    if environment is None:
        monkeypatch.delenv("GRIPPER_CPX_IP", raising=False)
    else:
        monkeypatch.setenv("GRIPPER_CPX_IP", environment)

    gripper = _bootstrap_gripper(_factory_source(configured), ip_address=explicit)

    assert gripper._owned_control is not None
    assert gripper._owned_control.ip_address == expected
    gripper.close()


def test_named_selection_is_forwarded_to_bootstrap(monkeypatch):
    source = {"components": {"first": _component(), "second": _component()}}
    selected = SimpleNamespace(instance=SimpleNamespace())
    captured = {}

    def fake_bootstrap(cls, *args, **kwargs):
        captured.update(kwargs)
        return selected

    monkeypatch.setattr(Configurator, "bootstrap", classmethod(fake_bootstrap))

    assert _bootstrap_gripper(source, component_name="first") is selected.instance
    assert captured["selector"] == {"type": "gripper", "require_single": True, "name": "first"}


def test_gripper_constructor_builds_selected_component_with_real_provider(monkeypatch):
    """Instantiate a named gripper through the public class constructor."""

    class CpxE8Do:
        name = "e8do"

        def write_channel(self, channel, value):
            pass

        def reset_channel(self, channel):
            pass

    class Controller:
        def __init__(self, **kwargs):
            self.modules = kwargs["modules"]

        def shutdown(self):
            pass

    def fake_import(path):
        if path.endswith(".cpx_e"):
            return SimpleNamespace(CpxE=Controller)
        return SimpleNamespace(CpxE8Do=CpxE8Do)

    class ProviderEntryPoint:
        name = "gripper"

        @staticmethod
        def load():
            return gripper_registration

    class ProviderEntryPoints:
        @staticmethod
        def select(*, group):
            assert group == "festo_dev_configurator.providers"
            return (ProviderEntryPoint(),)

    monkeypatch.setattr("configurator.kernel.import_module", fake_import)
    monkeypatch.setattr("configurator.kernel.entry_points", ProviderEntryPoints)
    source = {
        "spec_version": "4.0",
        "components": {
            "controller": _controller(),
            "first": _component(control_signal_channels={"grip": 1, "release": 0}),
            "second": _component(control_signal_channels={"grip": 3, "release": 2}),
        },
    }

    gripper = Gripper(config=source, component_name="second")

    assert gripper.grip_channel == 3
    assert gripper.release_channel == 2
    gripper.close()


def test_bootstrap_path_does_not_use_legacy_file_loading(monkeypatch, tmp_path):
    class Output:
        name = "e8do"

        def write_channel(self, channel, value):
            pass

        def reset_channel(self, channel):
            pass

    class Controller:
        def __init__(self, **kwargs):
            self.modules = kwargs["modules"]
            self.shutdown_called = 0

        def shutdown(self):
            self.shutdown_called += 1

    def fake_import(path):
        return SimpleNamespace(CpxE=Controller, CpxE8Do=Output)

    monkeypatch.setattr("configurator.kernel.import_module", fake_import)
    monkeypatch.setattr(GripperConfigAdapter, "_load_json_file", lambda _: pytest.fail("legacy loader used"))
    source = {
        "spec_version": "4.0",
        "components": {
            "controller": {
                "control_library": "cpx_io",
                "control_system": "cpx_system",
                "control_bus": "cpx_e",
                "control_module": {"cpx_e": "CpxE"},
                "modules": [{"e8do": "CpxE8Do"}],
                "ip": "192.168.0.2",
            },
            "gripper": {
                "component_spec_version": "3.0",
                "control_signal_channels": {"grip": 1, "release": 0},
                "control_signal_module": {"e8do": "CpxE8Do"},
            },
        },
    }
    path = Path(tmp_path) / "gripper.json"
    path.write_text(json.dumps(source))

    gripper = _bootstrap_gripper(path)
    assert gripper.grip_channel == 1
    gripper.close()


def test_cpx_ap_controller_uses_apdd_discovery_and_validates_topology(monkeypatch):
    imported = []
    selectors = _cpx_ap_module_selectors()
    module_specs = _apdd_module_specs(selectors)

    class ApModule:
        def __init__(self, product_id, position):
            self.name = product_id
            self.position = position
            self.apdd_information = SimpleNamespace(name=product_id)

        def write_channel(self, channel, value):
            pass

        def reset_channel(self, channel):
            pass

    detected_modules = [ApModule(product_id, position) for product_id, position in module_specs]

    class Controller:
        def __init__(self, **kwargs):
            self.constructor_kwargs = kwargs
            self.modules = detected_modules
            self.ip_address = kwargs["ip_address"]
            self.shutdown_called = 0

        def shutdown(self):
            self.shutdown_called += 1

    def fake_import(path):
        imported.append(path)
        if path == "cpx_io.cpx_system.cpx_ap.cpx_ap":
            return SimpleNamespace(CpxAp=Controller)
        pytest.fail(f"Unexpected import path: {path}")

    monkeypatch.setattr("configurator.kernel.import_module", fake_import)
    source = {
        "spec_version": "4.0",
        "component_config": {
            "components": {
                "gripper_cpx_ap_a": {
                    "component_spec_version": "3.0",
                    "component_class": "gripper",
                    "control_signal_module": {"cpx_ap_a_8do_m8_3p": "CpxAp8Do"},
                    "control_signal_channels": {"grip": 1, "release": 0},
                    "control_modules": {
                        "controller": {
                            "control_library": "cpx_io",
                            "control_system": "cpx_system",
                            "control_bus": "cpx_ap",
                            "control_module": {"cpx_ap": "CpxAp"},
                            "modules": selectors,
                            "ip": "192.168.0.41",
                        }
                    },
                }
            }
        },
    }

    gripper = _bootstrap_gripper(source)

    assert gripper._owned_control is not None
    control = gripper._owned_control
    assert imported == ["cpx_io.cpx_system.cpx_ap.cpx_ap"]
    assert control.ip_address == "192.168.0.41"
    assert control.constructor_kwargs == {"ip_address": "192.168.0.41"}
    assert gripper.control is detected_modules[2]
    gripper.close()
    assert gripper._owned_control is None
    assert control.shutdown_called == 1


def test_cpx_ap_bootstrap_rejects_detected_module_name_mismatch():
    module = SimpleNamespace(position=1, apdd_information=SimpleNamespace(name="unexpected_module"))
    control = SimpleNamespace(modules=[module])

    with pytest.raises(GripperFactoryError, match="expected 'cpx_ap_a_4iol_m12_variant_2'"):
        _validate_detected_apdd_modules(control, [("cpx_ap_a_4iol_m12_variant_2", 1)])


def test_new_part_resolves_dynamically_without_per_class_allow_list(monkeypatch):
    """A part absent from a curated class list resolves under the approved package root."""
    from configurator import NamespaceResolver

    class CpxAp:
        pass

    captured = {}

    def fake_import(path):
        captured["path"] = path
        return SimpleNamespace(CpxAp=CpxAp)

    monkeypatch.setattr("configurator.kernel.import_module", fake_import)
    resolver = NamespaceResolver({"cpx_io"})

    assert resolver.resolve(("cpx_io", "cpx_system", "cpx_ap", "cpx_ap"), "CpxAp") is CpxAp
    assert captured["path"] == "cpx_io.cpx_system.cpx_ap.cpx_ap"


def test_resolver_refuses_unapproved_root():
    """The only hard gate is the top-level package root."""
    from configurator import NamespaceResolver, ResolutionError

    resolver = NamespaceResolver({"cpx_io"})
    with pytest.raises(ResolutionError, match="not an approved package"):
        resolver.resolve(("os", "path"), "sep")
