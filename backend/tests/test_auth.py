from app.core.security import hash_password, verify_password
from app.modules.auth.service import _validate_password_strength
import pytest

def test_password_hashing():
    # Test valid password hashing
    password = "SecurePass123!"
    hashed = hash_password(password)
    assert hashed.startswith("$2b$")  # Verify bcrypt prefix
    assert verify_password(password, hashed)

    # Test incorrect password verification
    assert not verify_password("WrongPass123!", hashed)

    # Test empty password rejection
    with pytest.raises(ValueError):
        hash_password("")

def test_password_strength_validation():
    # Test valid password acceptance
    _validate_password_strength("SecurePass123!")  # Should not raise

    # Test weak passwords rejection
    with pytest.raises(ValueError):
        _validate_password_strength("short")
    with pytest.raises(ValueError):
        _validate_password_strength("noppercase")
    with pytest.raises(ValueError):
        _validate_password_strength("nolowercase")
    with pytest.raises(ValueError):
        _validate_password_strength("nodigit")
    with pytest.raises(ValueError):
        _validate_password_strength("nospecial")

    # Test HIBP breach detection (mock needed for real testing)
    # This test assumes HIBP check is disabled for now
    # Using a password that meets complexity requirements
    _validate_password_strength("BreachedPass123!")  # Should not raise if HIBP is off

# Additional tests for legacy handling, token rotation, etc. would follow