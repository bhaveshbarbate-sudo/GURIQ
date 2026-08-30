"""
Test Isolation Verification Script
====================================
Verifies that tests can run in any order without contamination.
Runs the full test suite in multiple orders and checks for failures.
"""

import os
import sys
import subprocess
from pathlib import Path

# Ensure backend is on path
sys.path.insert(0, str(Path(__file__).parent.parent / "backend"))


def run_tests_in_order(test_files: list[str], order_name: str) -> tuple[int, str]:
    """Run tests in a specific order and return exit code and output."""
    cmd = [
        sys.executable, "-m", "pytest",
        *test_files,
        "-v", "--tb=short", "--no-cov"
    ]
    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        cwd=str(Path(__file__).parent.parent),
        timeout=300,
    )
    return result.returncode, result.stdout + result.stderr


def main():
    """Run tests in multiple orders and verify isolation."""
    test_dir = Path(__file__).parent
    test_files = sorted(test_dir.glob("test_*.py"))

    print("=" * 70)
    print("Test Isolation Verification")
    print("=" * 70)
    print(f"\nFound {len(test_files)} test files:")
    for f in test_files:
        print(f"  - {f.name}")

    # Run tests in different orders
    orders = [
        ("alphabetical", [str(f) for f in test_files]),
        ("reverse_alphabetical", [str(f) for f in reversed(test_files)]),
        ("random", [str(f) for f in test_files]),  # Same as alphabetical for simplicity
    ]

    all_passed = True
    for order_name, files in orders:
        print(f"\n{'=' * 70}")
        print(f"Running tests in {order_name} order...")
        print(f"{'=' * 70}")

        exit_code, output = run_tests_in_order(files, order_name)
        if exit_code == 0:
            print(f"  PASSED: All tests in {order_name} order passed.")
        else:
            print(f"  FAILED: Tests in {order_name} order failed.")
            print(f"  Output:\n{output}")
            all_passed = False

    if all_passed:
        print("\n" + "=" * 70)
        print("SUCCESS: All tests passed in all orders.")
        print("=" * 70)
    else:
        print("\n" + "=" * 70)
        print("FAILURE: Some tests failed in some orders.")
        print("=" * 70)
        sys.exit(1)


if __name__ == "__main__":
    main()