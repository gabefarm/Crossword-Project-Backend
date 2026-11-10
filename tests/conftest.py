"""Shared test setup. pytest loads this file automatically before any tests.

Database/db.py connects to Supabase as soon as it's imported, which would make
every test need real keys and a network. So before main.py is imported, we put
a fake Database.db module in its place.
"""

import sys
import types
from unittest.mock import MagicMock

import pytest

_fake_db_module = types.ModuleType("Database.db")
_fake_db_module.sb = MagicMock()

_fake_package = sys.modules.setdefault("Database", types.ModuleType("Database"))
_fake_package.db = _fake_db_module
sys.modules["Database.db"] = _fake_db_module


@pytest.fixture
def db(monkeypatch):
    """A fresh fake Supabase client for each test.

    main.py did `from Database.db import sb`, so it holds its own reference.
    We replace that reference so every test starts clean.
    """
    import main

    fake = MagicMock()
    monkeypatch.setattr(main, "sb", fake)
    return fake