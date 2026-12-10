"""Week 2: token recognition and lexical error detection."""
from zara.diagnostics import ErrorReporter
from zara.lexer import tokenize
from zara.tokens import TokenType as T


def lex(src):
    r = ErrorReporter()
    return tokenize(src, r), r


def kinds(src):
    toks, _ = lex(src)
    return [(t.type, t.lexeme) for t in toks[:-1]]


def test_keywords_types_identifiers():
    assert kinds("class if while foo int Array Stack x1 _y") == [
        (T.KEYWORD, "class"), (T.KEYWORD, "if"), (T.KEYWORD, "while"), (T.ID, "foo"),
        (T.TYPE, "int"), (T.TYPE, "Array"), (T.TYPE, "Stack"), (T.ID, "x1"), (T.ID, "_y"),
    ]


def test_keyword_prefix_is_identifier():
    assert kinds("integer iffy") == [(T.ID, "integer"), (T.ID, "iffy")]


def test_operators_longest_match():
    assert kinds("a == b = c") == [
        (T.ID, "a"), (T.OPERATOR, "=="), (T.ID, "b"), (T.OPERATOR, "="), (T.ID, "c")]
    assert [l for _, l in kinds("= * / - + > ==")] == ["=", "*", "/", "-", "+", ">", "=="]


def test_delimiters():
    assert [l for _, l in kinds("( ) { } [ ] ; , . <")] == list("(){}[];,.<")


def test_literals():
    toks, r = lex('42 3.14 "hi\\n"')
    assert not r.has_errors
    assert [t.type for t in toks[:-1]] == [T.INT, T.FLOAT, T.STRING]
    assert toks[0].value == 42 and toks[1].value == 3.14 and toks[2].value == "hi\n"


def test_comments_skipped_and_positions_tracked():
    toks, r = lex("// note\nint /* a\nb */ x;")
    assert not r.has_errors
    assert [t.lexeme for t in toks[:-1]] == ["int", "x", ";"]
    assert (toks[0].span.line, toks[0].span.col) == (2, 1)
    assert (toks[1].span.line, toks[1].span.col) == (3, 6)


def test_eof_token_present():
    toks, _ = lex("")
    assert len(toks) == 1 and toks[0].type is T.EOF


def test_member_access_is_not_a_float():
    assert [l for _, l in kinds("a.b")] == ["a", ".", "b"]


def test_generic_type_tokens():
    assert [l for _, l in kinds("Array<int>")] == ["Array", "<", "int", ">"]


# ---- lexical errors -------------------------------------------------------

def codes(src):
    return lex(src)[1].codes()


def test_lex001_illegal_character():
    toks, r = lex("int x = 3 @ 4;")
    assert r.codes() == ["LEX001"]
    assert r.diagnostics[0].span.col == 11
    assert [t.lexeme for t in toks[:-1]] == ["int", "x", "=", "3", "4", ";"]  # scanning continues


def test_lex002_unterminated_string():
    assert codes('string s = "abc;\nint y;') == ["LEX002"]


def test_lex003_malformed_number():
    assert codes("float f = 3.;") == ["LEX003"]


def test_lex004_unterminated_block_comment():
    assert codes("int x; /* never closed") == ["LEX004"]


def test_lex005_invalid_escape():
    assert codes(r'string s = "a\qb";') == ["LEX005"]


def test_multiple_lexical_errors_all_reported():
    assert codes('int a # = 1.; string s = "x') == ["LEX001", "LEX003", "LEX002"]
