"""Week 1: symbol table add / update / search / retrieve, scoping and shadowing."""
import pytest

from zara.symbol_table import DuplicateSymbolError, Symbol, SymbolKind, SymbolTable


def var(name, ty="int"):
    return Symbol(name, SymbolKind.VARIABLE, ty)


def test_insert_and_retrieve():
    st = SymbolTable()
    st.insert("x", var("x"))
    sym = st.lookup("x")
    assert sym is not None and sym.type == "int" and sym.scope_depth == 0


def test_missing_symbol_returns_none():
    assert SymbolTable().lookup("nope") is None


def test_duplicate_in_same_scope_rejected():
    st = SymbolTable()
    st.insert("x", var("x"))
    with pytest.raises(DuplicateSymbolError):
        st.insert("x", var("x", "float"))


def test_shadowing_in_inner_scope():
    st = SymbolTable()
    st.insert("x", var("x", "int"))
    st.enter_scope()
    st.insert("x", var("x", "float"))
    inner = st.lookup("x")
    assert inner is not None and inner.type == "float" and inner.scope_depth == 1
    st.exit_scope()
    outer = st.lookup("x")
    assert outer is not None and outer.type == "int"


def test_outer_symbol_visible_inside():
    st = SymbolTable()
    st.insert("g", var("g"))
    st.enter_scope()
    assert st.lookup("g") is not None
    assert st.lookup_current_scope("g") is None


def test_exit_scope_removes_symbols():
    st = SymbolTable()
    st.enter_scope()
    st.insert("tmp", var("tmp"))
    st.exit_scope()
    assert st.lookup("tmp") is None


def test_update_changes_nearest_symbol():
    st = SymbolTable()
    st.insert("x", var("x", "int"))
    st.enter_scope()
    st.insert("x", var("x", "string"))
    st.update("x", type="float")
    inner = st.lookup("x")
    assert inner is not None and inner.type == "float"
    st.exit_scope()
    outer = st.lookup("x")
    assert outer is not None and outer.type == "int"


def test_update_unknown_symbol_and_attribute():
    st = SymbolTable()
    with pytest.raises(KeyError):
        st.update("ghost", type="int")
    st.insert("x", var("x"))
    with pytest.raises(AttributeError):
        st.update("x", colour="red")


def test_cannot_exit_global_scope():
    with pytest.raises(RuntimeError):
        SymbolTable().exit_scope()


def test_all_five_data_types_and_subprograms_stored():
    st = SymbolTable()
    for name, ty in [("i", "int"), ("f", "float"), ("s", "string"), ("a", "Array<int>"), ("k", "Stack<int>")]:
        st.insert(name, var(name, ty))
    st.insert("area", Symbol("area", SymbolKind.FUNCTION, "int", params=["int", "int"]))
    assert [st.lookup(n).type for n in "ifsak"] == ["int", "float", "string", "Array<int>", "Stack<int>"]
    fn = st.lookup("area")
    assert fn is not None and fn.kind is SymbolKind.FUNCTION and fn.params == ["int", "int"]


def test_log_records_insertions_in_order():
    st = SymbolTable()
    st.insert("a", var("a"))
    st.enter_scope("f")
    st.insert("b", var("b"))
    assert [(e.depth, e.scope, e.symbol.name) for e in st.log] == [(0, "global", "a"), (1, "f", "b")]
    assert "global" in st.format_log()
