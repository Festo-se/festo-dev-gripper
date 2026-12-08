# SPDX-FileCopyrightText: 2026 Festo SE & Co. KG
# SPDX-License-Identifier: MIT

"""One bounded CPX-E gripper demo cycle.

Construction connects to the configured controller and the demo writes output
channels. The packaged controller address and channel assignments are
illustrative, not commissioned values. IP precedence is explicit
``ip_address`` argument, ``GRIPPER_CPX_IP``, configured controller IP, then
the library default. In PowerShell, replace the placeholder with the
commissioned address before running. Direct invocation connects to the
controller and writes output channels::

    $env:GRIPPER_CPX_IP = "<commissioned-controller-ip>"
    uv run python examples/gripper_demo.py

The demo performs one release-grip-release cycle. Sensor status is read after
each action; a contradictory reading aborts the remaining cycle. This
post-action feedback is not a pre-action or safety-rated interlock and cannot
prevent the first action. Output channel assignments must be verified for the
target gripper.
"""
# Sensor inputs use ``grip=0`` and ``release=1`` on ``CpxE16Di``.

import os
import logging

from gripper import Gripper, load_example_config


def main() -> None:
    """Run one bounded release-grip-release cycle on configured hardware."""
    log_level = os.getenv("LOG_LEVEL", "DEBUG").upper()
    logging.basicConfig(level=log_level)
    logging.info("This will now print!")
    logging.debug("This will only print if LOG_LEVEL=DEBUG")

    config = load_example_config()

    def report(label: str, gripper: Gripper) -> None:
        status = gripper.get_status()
        if status.code == 2:
            raise RuntimeError(f"Contradictory sensor status after {label}")
        print(f"{label}: {status.get_position()}")

    with Gripper(config=config, component_name="gripper_1") as gripper:
        gripper.release()
        report("released", gripper)
        gripper.grip()
        report("gripped", gripper)
        gripper.release()
        report("released", gripper)


if __name__ == "__main__":
    main()
