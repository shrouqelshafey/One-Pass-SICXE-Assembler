import conftest  # noqa: F401  (adds the project root to sys.path)

from assembler.parser import parse_line, parse_source, split_prefix


def test_label_operation_operand_comment():
    line = parse_line(1, "FIRST   STL     RETADR      save return address")
    assert (line.label, line.prefix, line.op, line.operand) == ("FIRST", "", "STL", "RETADR")
    assert line.comment == "save return address"


def test_no_label_when_line_starts_with_blank():
    line = parse_line(3, "        LDA     #5")
    assert line.label is None and line.op == "LDA" and line.operand == "#5"
    assert line.line_no == 3


def test_tabs_are_separators():
    line = parse_line(1, "LOOP\tTD\tINPUT")
    assert (line.label, line.op, line.operand) == ("LOOP", "TD", "INPUT")


def test_full_line_comment_and_blank():
    assert parse_line(1, ". this is a comment").is_comment
    assert parse_line(2, "      . indented comment").is_comment
    assert parse_line(3, "   ").is_blank
    assert not parse_line(3, "   ").is_statement


def test_quoted_constant_may_contain_blanks():
    line = parse_line(1, "MSG     BYTE    C'HELLO WORLD'   greeting")
    assert line.operand == "C'HELLO WORLD'" and line.comment == "greeting"


def test_blank_after_comma_is_joined():
    assert parse_line(1, "        STCH    BUFFER, X").operand == "BUFFER,X"
    assert parse_line(1, "        ADDR    A ,X").operand == "A,X"


def test_prefixes():
    assert split_prefix("+JSUB") == ("+", "JSUB")
    assert split_prefix("&LDA") == ("&", "LDA")
    assert split_prefix("&+LDA") == ("&+", "LDA")
    line = parse_line(1, "        &LDA    RESULT")
    assert line.prefix == "&" and line.op == "LDA" and line.op_text == "&LDA"


def test_operation_in_column_one_is_not_a_label():
    line = parse_line(1, "RSUB")
    assert line.label is None and line.op == "RSUB"
    line = parse_line(1, "LDA BUFFER")
    assert line.label is None and line.op == "LDA" and line.operand == "BUFFER"


def test_label_named_like_an_instruction_is_kept():
    line = parse_line(1, "FIX     LDA     X")
    assert line.label == "FIX" and line.op == "LDA"


def test_no_operand_operations_put_trailing_text_in_comment():
    assert parse_line(1, "        RSUB    return to caller").operand is None
    assert parse_line(1, "        LTORG   pool here").operand is None
    assert parse_line(1, "        FIX     convert").operand is None


def test_end_with_and_without_operand():
    assert parse_line(1, "        END     FIRST").operand == "FIRST"
    assert parse_line(1, "        END").operand is None


def test_operand_comment_starting_with_dot():
    line = parse_line(1, "        LDA     ALPHA   . load")
    assert line.operand == "ALPHA" and line.comment == ". load"


def test_parse_source_numbers_lines_from_one():
    lines = parse_source("P START 0\n. c\n\n  END\n")
    assert [l.line_no for l in lines] == [1, 2, 3, 4]
