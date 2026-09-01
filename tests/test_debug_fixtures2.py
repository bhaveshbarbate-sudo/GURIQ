"""
Debug test to see which fixtures are being used
"""

import pytest


# Test with the exact same fixture names as test_auth_refresh.py
@pytest.fixture
def test_db():
    print("test_auth_refresh.py test_db fixture running - yields sessionmaker")
    class FakeSessionLocal:
        pass
    yield FakeSessionLocal


@pytest.fixture
def client(test_db, monkeypatch):
    print("test_auth_refresh.py client fixture running")
    print(f"  Got test_db: {test_db}")
    yield "test_auth_refresh client"


def test_with_own_fixtures(client):
    print(f"Test with own fixtures got client: {client}")


# Test without any fixtures to see which ones are picked up
def test_with_conftest(client):
    print(f"Test without explicit fixtures got client: {client}")