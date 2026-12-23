"""The table in Shopping Query Prompt v1 Part D is the one rotation.py prints."""
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

import rotation  # noqa: E402


def test_document_has_the_current_table():
    with open(os.path.join(os.path.dirname(HERE), "governing", "shopping-query-prompt-v1.md"), encoding="utf-8") as fh:
        assert rotation.prompt_block() in fh.read()
