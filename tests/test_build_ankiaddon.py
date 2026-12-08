from pathlib import Path

from scripts.build_ankiaddon import FILES

_TOOLS_DIR = Path(__file__).resolve().parent.parent / "tools"


def test_every_tools_module_is_included_in_build():
    actual_tools_files = {
        f"tools/{p.name}"
        for p in _TOOLS_DIR.glob("*.py")
        if p.name != "__init__.py"
    }

    missing = actual_tools_files - set(FILES)

    assert not missing, f"tools/*.py files missing from build_ankiaddon.py FILES: {missing}"
