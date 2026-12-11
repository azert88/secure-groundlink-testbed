"""Tamper-evident decision log (trust/provlog.py)."""

import json

import pytest

from trust import provlog

KEY = b"k" * 32


def write(path, n=4, key=KEY):
    head = provlog.head(path)
    with open(path, "a", encoding="utf-8") as fh:
        for i in range(n):
            rec = provlog.chain(key, head, {"counter": i, "verdict": "ok"})
            head = rec["mac"]
            fh.write(json.dumps(rec) + "\n")
    return head


def test_untouched_log_verifies_also_after_a_restart(tmp_path):
    p = tmp_path / "log.jsonl"
    write(p)
    head = write(p)                                            # second process appending to the same file
    assert provlog.verify(p, KEY) == (8, None, head)


@pytest.mark.parametrize("edit", ["change", "delete", "swap", "insert", "garbage"])
def test_edit_is_located(tmp_path, edit):
    p = tmp_path / "log.jsonl"
    write(p)
    lines = p.read_text().splitlines()
    if edit == "change":
        lines[2] = lines[2].replace('"ok"', '"replay"')
    elif edit == "delete":
        del lines[2]
    elif edit == "swap":
        lines[2], lines[3] = lines[3], lines[2]
    elif edit == "insert":
        lines.insert(2, lines[1])
    else:
        lines[2] = "not json"
    p.write_text("\n".join(lines) + "\n")
    assert provlog.verify(p, KEY)[1] == 3                      # first bad line, counted from 1


def test_wrong_key_fails_on_the_first_line(tmp_path):
    p = tmp_path / "log.jsonl"
    write(p)
    assert provlog.verify(p, b"x" * 32)[1] == 1


def test_cut_tail_is_only_visible_through_the_head(tmp_path):
    p = tmp_path / "log.jsonl"
    head = write(p)
    p.write_text("\n".join(p.read_text().splitlines()[:-1]) + "\n")
    n, bad, new_head = provlog.verify(p, KEY)
    assert (n, bad) == (3, None) and new_head != head          # documented limit


def test_cli_exit_code(tmp_path, capsys):
    p, k = tmp_path / "log.jsonl", tmp_path / "key"
    write(p)
    k.write_bytes(KEY)
    assert provlog.main([str(p), "--key", str(k)]) == 0
    p.write_text(p.read_text().replace('"ok"', '"replay"', 1))
    assert provlog.main([str(p), "--key", str(k)]) == 1
    assert "line 1" in capsys.readouterr().out
