"""
Test Task 5 — main.py
"""

import subprocess
from pathlib import Path


def test_pipeline_runs():
    """Test that main.py runs without errors"""
    result = subprocess.run(
        ["python", "main.py"],
        capture_output=True,
        text=True,
        cwd=Path(__file__).parent.parent,
        timeout=120,
    )
    # Should complete successfully (return code 0)
    assert result.returncode == 0, f"stderr: {result.stderr}"


def test_output_file_created():
    """Test that schedule.xlsx is created in output directory"""
    output_file = Path(__file__).parent.parent / "output" / "schedule.xlsx"
    
    # Run main.py
    result = subprocess.run(
        ["python", "main.py"],
        capture_output=True,
        text=True,
        cwd=Path(__file__).parent.parent,
        timeout=120,
    )
    
    assert result.returncode == 0
    assert output_file.exists()


def test_comparison_printed():
    """Test that comparison output is printed"""
    result = subprocess.run(
        ["python", "main.py"],
        capture_output=True,
        text=True,
        cwd=Path(__file__).parent.parent,
        timeout=120,
    )
    assert result.returncode == 0
    # Should mention FIFO in output
    output = result.stdout + result.stderr
    assert "FIFO" in output or "fifo" in output.lower()
