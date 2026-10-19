"""Checks for 0x00. Run: python checker.py 0x00"""
import importlib
import sys

from course_kit import ROOT


def test_task_0_environment():
    assert sys.version_info >= (3, 12), f"Python {sys.version.split()[0]}: this course needs 3.12+"
    for f in ("llm_kit.py", "platform_kit.py", "course_kit.py", "keel/types.py"):
        assert (ROOT / f).exists(), f"missing {f}"
    import llm_kit
    assert set(llm_kit.standard_providers()) == {"anthropic", "openai", "ollama"}
    importlib.import_module("keel.types")
    for pkg, why in (("cryptography", "0x07 (encrypting keys)"), ("yaml", "0x08 (deploy files)")):
        try:
            importlib.import_module(pkg)
        except ImportError:
            raise AssertionError(f"`{pkg}` is not installed (needed in {why}). Run:  "
                                 "python -m pip install -r requirements.txt") from None
