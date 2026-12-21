"""Isolate every test from the user's real local ledger and agent memory."""

import pytest


@pytest.fixture(autouse=True)
def _isolated_runtime(tmp_path, monkeypatch):
    workspace = tmp_path / "agent_workspace"
    monkeypatch.setenv("REBOOK_WORKSPACE", str(workspace))
    db_path = tmp_path / "isolated.sqlite"
    monkeypatch.setenv("REBOOK_DB", str(db_path))
    from backend import main

    monkeypatch.setattr(main, "DB", db_path)
    yield
