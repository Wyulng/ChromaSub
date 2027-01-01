from chromasub.adapters.textractor import encode_cli_command, hook_score, parse_textractor_line


def test_utf16le_command_encoding():
    raw = encode_cli_command("attach -P1234")
    assert raw.decode("utf-16le").startswith("attach -P1234")
    assert raw.endswith("\r\n".encode("utf-16le"))
    # UTF-16LE 'a' is 61 00
    assert raw[:2] == b"a\x00"


def test_parse_textractor_line():
    line = "[2:2F3C:455E0E:0:0:GetTextExtentPoint32W:HBN4@0] 【 惠凪 】 「做饭吗…」"
    parsed = parse_textractor_line(line)
    assert parsed is not None
    assert parsed["hook"] == "GetTextExtentPoint32W"
    assert "惠凪" in parsed["text"]
    assert parsed["console"] is False


def test_console_lines_are_marked():
    line = "[0:0:FFFFFFFFFFFFFFFF:FFFFFFFFFFFFFFFF:FFFFFFFFFFFFFFFF:Console:HB0@0] Textractor: inserting hook"
    parsed = parse_textractor_line(line)
    assert parsed["console"] is True


def test_preferred_hook_score():
    assert hook_score("GetTextExtentPoint32W") > hook_score("TextOutW")
    assert hook_score("Console") == 0
