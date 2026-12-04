"""
conftest.py - shared test setup.

WHY: exports and "Save to PC" copy files into Videos/ShortsForge. A test must never write into the
real folder of whoever runs it (it also made later tests find those files as "your videos").
HOW: before any test starts, SHORTSFORGE_SAVE_DIR points to a fresh temporary folder.
HOW TO IMPROVE: delete the folder when the whole test run ends.
"""
import os
import tempfile

os.environ.setdefault("SHORTSFORGE_SAVE_DIR", tempfile.mkdtemp(prefix="sf_save_"))
