"""Exercise both EPW destinations using only temporary directories."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from open_weather_mcp import exports, tools


@pytest.fixture
def root(tmp_path, monkeypatch):
    folder = tmp_path / "exports"
    monkeypatch.setenv("OPEN_WEATHER_MCP_EXPORT_DIR", str(folder))
    return folder


@pytest.mark.parametrize("name", [
    "../outside.epw", "/tmp/weather.epw", r"C:\weather.epw", r"folder\file.epw",
    "folder/file.epw", "weather.txt", ".epw", "NUL.epw", "a:b.epw", "bad\nname.epw",
])
def test_single_filename_only(root, name):
    with pytest.raises(ValueError):
        exports.export_target({"output_path": name})
    assert not root.exists()


def test_export_disabled_preserves_inline(monkeypatch):
    monkeypatch.setenv("OPEN_WEATHER_MCP_EXPORT_DIR", "")
    with pytest.raises(ValueError, match="disabled"):
        exports.export_target({"output_path": "weather.epw"})
    assert exports.finish_export({}, "text", exports.export_target({}), overwrite=False) == {
        "epw_text": "text"}


def test_public_export_and_explicit_replacement(root, monkeypatch):
    hourly = {"time": [f"2023-01-01T{h:02d}:00" for h in range(1, 24)] + ["2023-01-02T00:00"]}
    hourly.update({k: [10] * 24 for k in tools.SIMULATION_HOURLY})
    hourly["surface_pressure"] = [1013] * 24
    monkeypatch.setattr(tools.client, "archive", lambda *a, **kw: {"timezone": "UTC", "hourly": hourly})
    args = {"latitude": 0, "longitude": 0, "start_date": "2023-01-01",
            "end_date": "2023-01-01", "output_path": "上海.epw"}
    result = tools.export_epw_weather(args)
    path = root / "上海.epw"
    assert result["output_path"] == str(path)
    assert "epw_text" not in result
    original = path.read_bytes()
    assert len(original) == result["bytes"]
    with pytest.raises(ValueError, match="already exists"):
        tools.export_epw_weather(args)
    assert path.read_bytes() == original
    hourly["temperature_2m"][0] = 18
    tools.export_epw_weather({**args, "overwrite": True})
    assert path.read_bytes() != original
    assert list(root.iterdir()) == [path]


def test_competing_writer_wins_without_truncation(root):
    target = exports.export_target({"output_path": "site.epw"})
    root.mkdir()
    target.write_bytes(b"other writer")
    with pytest.raises(FileExistsError):
        exports.finish_export({}, "new", target, overwrite=False)
    assert target.read_bytes() == b"other writer"
    assert list(root.iterdir()) == [target]


def test_failed_replace_preserves_file_and_cleans_up(root, monkeypatch):
    root.mkdir()
    target = root / "old.epw"
    target.write_bytes(b"old")

    def fail(*args):
        raise OSError("publish failed")

    monkeypatch.setattr(exports.os, "replace", fail)
    with pytest.raises(OSError, match="publish failed"):
        exports.finish_export({}, "new", target, overwrite=True)
    assert target.read_bytes() == b"old"
    assert list(root.iterdir()) == [target]


def test_symlink_rejected_even_with_overwrite(root):
    root.mkdir()
    outside = root.parent / "other.epw"
    outside.write_bytes(b"original")
    try:
        (root / "link.epw").symlink_to(outside)
    except OSError:
        pytest.skip("Symlink creation unavailable")
    with pytest.raises(ValueError, match="regular file"):
        exports.export_target({"output_path": "link.epw", "overwrite": True})
    assert outside.read_bytes() == b"original"


def test_default_directory_is_under_home(tmp_path, monkeypatch):
    monkeypatch.delenv("OPEN_WEATHER_MCP_EXPORT_DIR", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    assert exports.export_target({"output_path": "test.epw"}) == tmp_path / "weather" / "test.epw"


def test_redirected_root_rejected(root):
    outside = root.parent / "elsewhere"
    outside.mkdir()
    try:
        root.symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("Symlink creation unavailable")
    with pytest.raises(ValueError, match="non-symlink"):
        exports.export_target({"output_path": "weather.epw"})
    assert not list(outside.iterdir())
