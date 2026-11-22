import json

import config

from core.user_settings import (
    SETTINGS_FILE,
    SETTING_REGISTRY,
    get_value,
    load_and_apply,
    reset_to_defaults,
    set_value,
)


def test_persist_bool_setting(tmp_path, monkeypatch):
    monkeypatch.setattr("core.user_settings.SETTINGS_FILE", tmp_path / "ui.json")
    spec = next(s for s in SETTING_REGISTRY if s.key == "edit_preview")
    before = bool(get_value(spec))
    set_value(spec, not before)
    assert (tmp_path / "ui.json").is_file()
    data = json.loads((tmp_path / "ui.json").read_text(encoding="utf-8"))
    assert data["edit_preview"] is (not before)
    reset_to_defaults()
    monkeypatch.setattr("core.user_settings.SETTINGS_FILE", tmp_path / "ui.json")
    (tmp_path / "ui.json").write_text(
        json.dumps({"edit_preview": True}), encoding="utf-8"
    )
    if not before:
        config.EDIT_PREVIEW_ENABLED = False
    load_and_apply()
    assert config.EDIT_PREVIEW_ENABLED is True