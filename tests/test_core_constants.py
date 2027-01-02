"""The integration uses no Home Assistant constant that is on its way out.

Home Assistant logs a warning that names this integration when one is imported, so
every user of a newer core would see it. A fresh interpreter is needed: here the
modules are imported already. On a core without the deprecation this passes as is.
"""

from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent
IMPORT_ALL = """
import importlib, pkgutil
import custom_components.ikea_bilresa as package
for module in pkgutil.walk_packages(package.__path__, package.__name__ + "."):
    importlib.import_module(module.name)
"""


def test_importing_every_module_uses_no_deprecated_constant() -> None:
    result = subprocess.run(
        [sys.executable, "-c", IMPORT_ALL],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, result.stderr[-2000:]
    assert "deprecated constant" not in result.stderr
