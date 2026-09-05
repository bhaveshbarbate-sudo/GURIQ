import pytest
from app.core.exceptions import (
    AppException,
    NotFoundException,
    UnauthorizedException,
    ForbiddenException,
    ValidationException
)


def test_app_exception_creation():
    """Test basic AppException creation with default status code."""
    exc = AppException("Test message")
    assert exc.message == "Test message"
    assert exc.status_code == 400
    assert str(exc) == "Test message"


def test_app_exception_custom_status_code():
    """Test AppException creation with custom status code."""
    exc = AppException("Custom error", status_code=500)
    assert exc.message == "Custom error"
    assert exc.status_code == 500
    assert str(exc) == "Custom error"


def test_not_found_exception():
    """Test NotFoundException defaults to 404."""
    exc = NotFoundException()
    assert exc.message == "Resource not found"
    assert exc.status_code == 404

    # Test custom message
    exc_custom = NotFoundException("Custom not found")
    assert exc_custom.message == "Custom not found"
    assert exc_custom.status_code == 404


def test_unauthorized_exception():
    """Test UnauthorizedException defaults to 401."""
    exc = UnauthorizedException()
    assert exc.message == "Unauthorized"
    assert exc.status_code == 401

    # Test custom message
    exc_custom = UnauthorizedException("Access denied")
    assert exc_custom.message == "Access denied"
    assert exc_custom.status_code == 401


def test_forbidden_exception():
    """Test ForbiddenException defaults to 403."""
    exc = ForbiddenException()
    assert exc.message == "Forbidden"
    assert exc.status_code == 403

    # Test custom message
    exc_custom = ForbiddenException("Insufficient permissions")
    assert exc_custom.message == "Insufficient permissions"
    assert exc_custom.status_code == 403


def test_validation_exception():
    """Test ValidationException defaults to 422."""
    exc = ValidationException()
    assert exc.message == "Validation error"
    assert exc.status_code == 422

    # Test custom message
    exc_custom = ValidationException("Invalid input")
    assert exc_custom.message == "Invalid input"
    assert exc_custom.status_code == 422


def test_exception_inheritance():
    """Test that all custom exceptions inherit from AppException."""
    exceptions = [
        NotFoundException(),
        UnauthorizedException(),
        ForbiddenException(),
        ValidationException()
    ]

    for exc in exceptions:
        assert isinstance(exc, AppException)
        assert isinstance(exc, Exception)