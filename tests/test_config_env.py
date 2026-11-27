from editai.core import env_check
from editai.core.config import AppStore, PerformanceMode, Settings, data_dir


def test_data_dir_respects_env(isolated_home):
    assert data_dir() == isolated_home and isolated_home.is_dir()


def test_settings_roundtrip_and_corruption(tmp_path):
    store = AppStore(tmp_path / "app.sqlite")
    assert store.load_settings() == Settings()
    s = Settings(autosave_interval_sec=30, performance_mode=PerformanceMode.CAPCUT_PRIORITY)
    store.save_settings(s)
    assert store.load_settings() == s
    store.conn.execute("UPDATE settings SET value='-5' WHERE key='autosave_interval_sec'")
    store.conn.execute("INSERT INTO settings VALUES('unknown_key', '1')")
    store.conn.commit()
    assert store.load_settings() == Settings()  # invalid -> safe defaults
    store.close()


def test_recent_projects(tmp_path):
    store = AppStore(tmp_path / "app.sqlite")
    proj = tmp_path / "p1"
    proj.mkdir()
    store.touch_recent(proj, "P1")
    rec = store.recent_projects()
    assert rec[0]["name"] == "P1" and rec[0]["exists"] is False
    (proj / "project.sqlite").write_bytes(b"")
    assert store.recent_projects()[0]["exists"] is True
    store.forget_recent(proj)
    assert store.recent_projects() == []
    store.close()


def test_parse_nvidia_smi():
    out = "NVIDIA GeForce RTX 4060 Ti, 8188, 1200, 560.94, 7\nbad line\n"
    gpus = env_check.parse_nvidia_smi(out)
    assert len(gpus) == 1
    g = gpus[0]
    assert g.name == "NVIDIA GeForce RTX 4060 Ti" and g.vram_total_mb == 8188
    assert g.vram_used_mb == 1200 and g.utilization_pct == 7


def test_collect_report_runs(monkeypatch):
    monkeypatch.setattr(env_check, "ollama_server_running", lambda *a, **k: False)
    r = env_check.collect()
    text = env_check.format_report(r)
    assert "Python" in text and r.ram_total_gb > 0
    if not r.gpus:
        assert any("GPU" in w for w in r.warnings)
