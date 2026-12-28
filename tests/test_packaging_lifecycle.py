"""Packaging: icons, resource paths and the check that every installed copy can run on itself."""

from __future__ import annotations

import sys

import pytest
from PIL import Image

from app.resources import get_base_dir, get_resource_path


def test_icon_assets_exist_and_are_valid():
    with Image.open(get_resource_path("assets/icon.png")) as img:
        assert img.size == (512, 512)
        assert img.format == "PNG"
    with Image.open(get_resource_path("assets/icon.ico")) as img:
        assert img.format == "ICO"
        assert {(16, 16), (32, 32), (48, 48), (256, 256)} <= img.info["sizes"]


def test_resource_path_resolution_dev_vs_frozen(monkeypatch, tmp_path):
    monkeypatch.delattr(sys, "frozen", raising=False)
    monkeypatch.delattr(sys, "_MEIPASS", raising=False)
    assert (get_base_dir() / "app").exists()

    fake_meipass = tmp_path.resolve()
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(fake_meipass), raising=False)
    assert get_resource_path("assets/icon.ico") == fake_meipass / "assets" / "icon.ico"


def test_smoke_test_leaves_the_users_data_alone(tmp_path, monkeypatch):
    from app.config import settings
    from sortsense import run_smoke_test

    rules = tmp_path / "rules.json"
    rules.write_text('[{"canary": true}]', encoding="utf-8")
    monkeypatch.setattr(settings, "rules_file", rules)

    assert run_smoke_test(window=False) == 0
    assert rules.read_text(encoding="utf-8") == '[{"canary": true}]'
    assert settings.rules_file == rules
