"""Load pure modules without executing HA's integration entry point.

Windows unit tests do not emulate Home Assistant itself. The Linux HA suite in
tests/ha uses the actual Home Assistant pytest plugin instead.
"""

import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

if "--ha" not in sys.argv:
    package = types.ModuleType("custom_components.go2rtc_monitor")
    package.__path__ = [str(ROOT / "custom_components" / "go2rtc_monitor")]
    sys.modules[package.__name__] = package


def pytest_addoption(parser):
    parser.addoption("--ha", action="store_true", help="Run actual Home Assistant tests on Linux")


def pytest_ignore_collect(collection_path, config):
    return collection_path.name == "ha" and not config.getoption("--ha")
