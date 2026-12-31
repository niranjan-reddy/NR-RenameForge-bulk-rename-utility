"""Checks for generated application icons and offline packaging inputs."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]


def test_generated_icons_are_256px(tmp_path: Path) -> None:
    pytest.importorskip("PIL")
    module_spec = importlib.util.spec_from_file_location(
        "renameforge_icon_generator", ROOT / "build/make_icon.py"
    )
    assert module_spec is not None
    assert module_spec.loader is not None
    icon_module = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(icon_module)

    windows_icon, linux_icon = icon_module.make_icons(tmp_path)
    from PIL import Image

    with Image.open(windows_icon) as icon:
        assert icon.size == (256, 256)
    with Image.open(linux_icon) as icon:
        assert icon.size == (256, 256)


def test_platform_specs_bundle_shared_runtime_assets() -> None:
    specs = (
        ROOT / "build/windows/RenameForge.spec",
        ROOT / "build/linux/RenameForge-linux.spec",
    )
    for spec_path in specs:
        content = spec_path.read_text(encoding="utf-8")
        assert '"EULA.md"' in content
        assert '"LICENSE"' in content
        assert '"styles.qss"' in content
        assert "console=False" in content

    windows_spec = specs[0].read_text(encoding="utf-8")
    assert "renameforge.ico" in windows_spec


def test_installer_and_linux_package_include_eula_and_optional_launcher() -> None:
    windows_installer = (ROOT / "build/windows/installer.iss").read_text(
        encoding="utf-8"
    )
    assert "LicenseFile=..\\..\\EULA.md" in windows_installer
    assert "OutputBaseFilename=RenameForge-Setup-v1.0.0" in windows_installer
    assert windows_installer.count("Tasks: explorercontext") == 4

    linux_builder = (ROOT / "build/linux/build_linux.sh").read_text(
        encoding="utf-8"
    )
    assert "/usr/share/doc/renameforge" in linux_builder
    assert "renameforge.desktop" in linux_builder
    assert "dpkg-deb" in linux_builder
    assert "RenameForge-${VERSION}-linux.tar.gz" in linux_builder