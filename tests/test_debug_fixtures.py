"""
Debug test to see which fixtures are being used
"""

import pytest


@pytest.fixture
def test_db():
    print("test_auth_refresh.py test_db fixture running")
    yield "test_auth_refresh test_db"


@pytest.fixture
def client(test_db):
    print("test_auth_refresh.py client fixture running")
    yield "test_auth_refresh client"


def test_debug(client):
    print(f"Test got client: {client}")


# Also test the conftest fixture
def test_conftest_client(client):
    print(f"Conftest test got client: {client}")