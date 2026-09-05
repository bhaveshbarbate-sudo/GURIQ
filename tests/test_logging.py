"""
Tests for logging module.
"""

import os
import logging
from unittest.mock import patch


def test_setup_logging_creates_log_directory():
    """Test that setup_logging creates the logs directory if it doesn't exist."""
    with patch('os.path.exists', return_value=False) as mock_exists:
        with patch('os.makedirs') as mock_makedirs:
            from app.core.logging import setup_logging
            setup_logging()
            mock_exists.assert_called_once_with('logs')
            mock_makedirs.assert_called_once_with('logs')


def test_setup_logging_does_not_create_existing_directory():
    """Test that setup_logging doesn't recreate existing logs directory."""
    with patch('os.path.exists', return_value=True) as mock_exists:
        with patch('os.makedirs') as mock_makedirs:
            from app.core.logging import setup_logging
            setup_logging()
            mock_exists.assert_called_once_with('logs')
            mock_makedirs.assert_not_called()


def test_setup_logging_returns_logger():
    """Test that setup_logging returns a logger instance."""
    with patch('os.path.exists', return_value=True):
        from app.core.logging import setup_logging
        logger = setup_logging()
        assert isinstance(logger, logging.Logger)


def test_setup_logging_sets_correct_level_and_format():
    """Test that setup_logging sets correct logging level and format."""
    with patch('os.path.exists', return_value=True):
        with patch('logging.basicConfig') as mock_basic_config:
            from app.core.logging import setup_logging
            setup_logging()
            mock_basic_config.assert_called_once()
            kwargs = mock_basic_config.call_args[1]
            assert kwargs['level'] == logging.INFO
            assert '%(asctime)s' in kwargs['format']
            assert '%(name)s' in kwargs['format']
            assert '%(levelname)s' in kwargs['format']
            assert '%(message)s' in kwargs['format']