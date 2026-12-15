"""Metadata auditing must survive dropped connections without new inference."""
import http.client
import importlib.util
import io
import json
from pathlib import Path
import sys

import pytest


@pytest.mark.parametrize("completed_only", [False, True])
def test_generation_audit_retries_disconnect_and_reuses_saved_metadata(tmp_path, monkeypatch, completed_only):
    source = Path(__file__).resolve().parents[1] / "scripts/audit_openrouter_generations.py"
    spec = importlib.util.spec_from_file_location("generation_audit_test", source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "load_env", lambda _: None)
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-only-key")
    monkeypatch.setattr(module.time, "sleep", lambda _: None)
    for index in [1, 2]:
        directory = tmp_path / "episodes" / f"run-{index}"
        directory.mkdir(parents=True)
        (directory / "transcript.jsonl").write_text(json.dumps({"provider_response": {"id": f"gen-{index}"}}) + "\n")
        if index == 1:
            (directory / "result.json").write_text("{}")
    argv = [str(source), str(tmp_path), "--workers", "1"]
    if completed_only:
        argv.append("--completed-only")
    monkeypatch.setattr(sys, "argv", argv)
    attempts = []

    def fetch(request, **kwargs):
        attempts.append(request.full_url)
        if len(attempts) == 1:
            raise http.client.RemoteDisconnected("dropped connection")
        return io.BytesIO(json.dumps({"data": {"provider_name": "Anthropic",
            "model": "anthropic/claude-4.5-haiku-20251001", "total_cost": .01}}).encode())

    monkeypatch.setattr(module.urllib.request, "urlopen", fetch)
    module.main()
    expected = 1 if completed_only else 2
    saved = json.loads((tmp_path / "provider-audit.json").read_text())
    assert saved["summary"]["records"] == saved["summary"]["responses"] == expected
    assert saved["summary"]["missing"] == 0
    assert saved["summary"]["openrouter_cost_usd"] == expected * .01
    assert len(attempts) == expected + 1
    assert "test-only-key" not in (tmp_path / "provider-audit.json").read_text()
    monkeypatch.setattr(module.urllib.request, "urlopen", lambda *a, **k: pytest.fail("cached metadata fetched again"))
    module.main()
    assert json.loads((tmp_path / "provider-audit.json").read_text()) == saved
