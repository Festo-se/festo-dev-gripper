# SPDX-FileCopyrightText: 2026 Festo SE & Co. KG
# SPDX-License-Identifier: MIT

__copyright__ = "Copyright (c) 2026 Festo SE & Co. KG"

from configurator import load_consolidated_config

__all__ = ["Gripper", "GripperFactoryError", "GripperSensor", "GripperStatus", "load_example_config"]

from gripper.gripper import Gripper, GripperFactoryError, GripperSensor, GripperStatus


def load_example_config():
    """Load the packaged consolidated example configuration.

    Returns:
        The parsed Configurator-owned consolidated configuration mapping.
    """
    return load_consolidated_config()
