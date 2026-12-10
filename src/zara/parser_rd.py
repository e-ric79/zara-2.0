"""Top-down syntax analysis (Week 3): a recursive descent parser.

One method per grammar rule. Expression precedence levels are loops
(the EBNF repetition form), so no left recursion appears. Errors are
recovered in panic mode: after a syntax error the parser skips to a
statement boundary and carries on, so several errors can be reported.
"""
from __future__ import annotations

from zara.ast_nodes import (
    AssignExpr, BinaryExpr, Block, CallExpr, ClassDecl, DoWhileStmt, Expr, ExprStmt, FieldDecl,
    ForStmt, FunctionDecl, Identifier, IfStmt, IndexExpr, Literal, MemberAccessExpr, NewArrayExpr,
    NewObjectExpr, NewStackExpr, Node, Param, Program, ReturnStmt, ThisExpr, TypeRef, UnaryExpr,
    VarDecl, WhileStmt,
)
from zara.diagnostics import ErrorReporter, Phase, Span
from zara.tokens import Token, TokenType as T

_START_KEYWORDS = {"class", "func", "if", "while", "do", "for", "return"}


class ParseError(Exception):
    """Raised internally to unwind to the nearest recovery point."""


class Parser:
    def __init__(self, tokens: list[Token], reporter: ErrorReporter) -> None:
        self.toks = tokens
        self.pos = 0
        self.rep = reporter

    # ---- token helpers ----------------------------------------------------
    def peek(self, k: int = 0) -> Token:
        return self.toks[min(self.pos + k, len(self.toks) - 1)]

    def at(self, lexeme: str, k: int = 0) -> bool:
        t = self.peek(k)
        return t.lexeme == lexeme and t.type in (T.KEYWORD, T.TYPE, T.OPERATOR, T.DELIMITER)

    def at_type(self, tt: T, k: int = 0) -> bool:
        return self.peek(k).type is tt

    def advance(self) -> Token:
        tok = self.peek()
        if tok.type is not T.EOF:
            self.pos += 1
        return tok

    def accept(self, lexeme: str) -> Token | None:
        return self.advance() if self.at(lexeme) else None

    def error(self, code: str, message: str, tok: Token | None = None, hint: str | None = None) -> ParseError:
        tok = tok or self.peek()
        span = tok.span if tok.type is not T.EOF else Span(tok.span.line, tok.span.col, 1)
        self.rep.report(Phase.SYNTAX, code, message, span, hint=hint)
        return ParseError()

    def describe(self, tok: Token) -> str:
        return "end of file" if tok.type is T.EOF else f"'{tok.lexeme}'"

    def expect(self, lexeme: str, context: str = "") -> Token:
        if self.at(lexeme):
            return self.advance()
        code = "SYN003" if lexeme in (")", "]", "}") else "SYN002"
        where = f" {context}" if context else ""
        message = f"expected '{lexeme}'{where}, found {self.describe(self.peek())}"
        if lexeme in (")", "]", ";", "}") and self.pos > 0:
            # Phrase-level recovery: report just after the previous token, pretend the
            # missing closer was there, and carry on.
            prev = self.toks[self.pos - 1]
            at = Token(T.DELIMITER, lexeme, Span(prev.span.line, prev.span.col + prev.span.length, 1))
            self.error(code, message, at)
            return at
        raise self.error(code, message)

    def expect_id(self, context: str) -> Token:
        if self.at_type(T.ID):
            return self.advance()
        raise self.error("SYN001", f"expected a name {context}, found {self.describe(self.peek())}")

    # ---- recovery ---------------------------------------------------------
    def synchronize(self, start: int, in_block: bool) -> None:
        """Panic mode: skip to the next statement boundary."""
        if self.pos == start and not (in_block and self.at("}")) and not self.at_type(T.EOF):
            self.advance()  # always make progress
        while not self.at_type(T.EOF):
            if self.pos > 0 and self.toks[self.pos - 1].lexeme == ";" and self.pos > start:
                return
            if self.at("}"):
                if in_block:
                    return
                self.advance()
                continue
            t = self.peek()
            if (t.type is T.KEYWORD and t.lexeme in _START_KEYWORDS) or t.type is T.TYPE:
                return
            self.advance()

    # ---- program and declarations -----------------------------------------
    def parse_program(self) -> Program:
        items: list[Node] = []
        first = self.peek().span
        while not self.at_type(T.EOF):
            start = self.pos
            try:
                items.append(self.parse_item())
            except ParseError:
                self.synchronize(start, in_block=False)
        return Program(items, span=first)

    def parse_item(self) -> Node:
        if self.at("class"):
            return self.parse_class()
        if self.at("func"):
            return self.parse_func()
        return self.parse_statement()

    def starts_declaration(self) -> bool:
        t = self.peek()
        return t.type is T.TYPE or (t.type is T.ID and self.at_type(T.ID, 1))

    def parse_class(self) -> ClassDecl:
        self.expect("class")
        name = self.expect_id("after 'class'")
        base = None
        if self.accept("extends"):
            base = self.expect_id("after 'extends'").lexeme
        self.expect("{", "to open the class body")
        fields: list[FieldDecl] = []
        methods: list[FunctionDecl] = []
        while not self.at("}") and not self.at_type(T.EOF):
            start = self.pos
            try:
                if self.at("func"):
                    methods.append(self.parse_func())
                elif self.starts_declaration():
                    ty = self.parse_type()
                    fname = self.expect_id("for the field")
                    self.expect(";", "after a field declaration")
                    fields.append(FieldDecl(ty, fname.lexeme, span=fname.span))
                else:
                    raise self.error("SYN004", f"expected a field or method in the class body, found "
                                     f"{self.describe(self.peek())}",
                                     hint="methods start with 'func'; fields look like 'int x;'")
            except ParseError:
                self.synchronize(start, in_block=True)
        self.expect("}", "to close the class body")
        return ClassDecl(name.lexeme, base, fields, methods, span=name.span)

    def parse_func(self) -> FunctionDecl:
        self.expect("func")
        ret = self.parse_ret_type()
        name = self.expect_id("for the function")
        self.expect("(", "after the function name")
        params: list[Param] = []
        if not self.at(")"):
            while True:
                ty = self.parse_type()
                pname = self.expect_id("for the parameter")
                params.append(Param(ty, pname.lexeme, span=pname.span))
                if not self.accept(","):
                    break
        self.expect(")", "after the parameters")
        body = self.parse_block()
        return FunctionDecl(ret, name.lexeme, params, body, span=name.span)

    def parse_ret_type(self) -> TypeRef:
        if self.at("void"):
            tok = self.advance()
            return TypeRef("void", span=tok.span)
        return self.parse_type()

    def parse_type(self) -> TypeRef:
        t = self.peek()
        if t.type is T.TYPE and t.lexeme in ("int", "float", "string"):
            self.advance()
            return TypeRef(t.lexeme, span=t.span)
        if t.type is T.TYPE:  # Array or Stack
            self.advance()
            self.expect("<", f"after '{t.lexeme}'")
            elem = self.parse_elem_type()
            self.expect(">", "to close the element type")
            return TypeRef(t.lexeme, elem, span=t.span)
        if t.type is T.ID:
            self.advance()
            return TypeRef(t.lexeme, span=t.span)
        raise self.error("SYN004", f"expected a type, found {self.describe(t)}")

    def parse_elem_type(self) -> str:
        t = self.peek()
        if t.type is T.TYPE and t.lexeme in ("int", "float", "string"):
            return self.advance().lexeme
        if t.type is T.ID:
            return self.advance().lexeme
        if t.type is T.TYPE:
            raise self.error("SYN004", "nested Array/Stack element types are not supported")
        raise self.error("SYN004", f"expected an element type, found {self.describe(t)}")

    # ---- statements -------------------------------------------------------
    def parse_block(self) -> Block:
        open_tok = self.expect("{", "to open a block")
        stmts: list[Node] = []
        while not self.at("}") and not self.at_type(T.EOF):
            start = self.pos
            try:
                stmts.append(self.parse_statement())
            except ParseError:
                self.synchronize(start, in_block=True)
        self.expect("}", "to close the block")
        return Block(stmts, span=open_tok.span)

    def parse_statement(self) -> Node:
        t = self.peek()
        if self.at("{"):
            return self.parse_block()
        if t.type is T.KEYWORD:
            if t.lexeme == "if":
                return self.parse_if()
            if t.lexeme == "while":
                return self.parse_while()
            if t.lexeme == "do":
                return self.parse_do_while()
            if t.lexeme == "for":
                return self.parse_for()
            if t.lexeme == "return":
                return self.parse_return()
            if t.lexeme in ("class", "func"):
                raise self.error("SYN001", f"'{t.lexeme}' declarations are only allowed at the top level"
                                 + (" or inside a class" if t.lexeme == "func" else ""))
            if t.lexeme == "else":
                raise self.error("SYN001", "'else' without a matching 'if'")
        if self.starts_declaration():
            return self.parse_var_decl()
        expr = self.parse_expr()
        self.expect(";", "after the expression")
        return ExprStmt(expr, span=expr.span)

    def parse_var_decl(self, need_semi: bool = True) -> VarDecl:
        ty = self.parse_type()
        name = self.expect_id("for the variable")
        init = None
        if self.accept("="):
            init = self.parse_expr()
        if need_semi:
            self.expect(";", "after the declaration")
        return VarDecl(ty, name.lexeme, init, span=name.span)

    def parse_if(self) -> IfStmt:
        tok = self.advance()
        self.expect("(", "after 'if'")
        cond = self.parse_expr()
        self.expect(")", "after the condition")
        then = self.parse_statement()
        els = None
        if self.accept("else"):  # greedy: binds to the nearest 'if'
            els = self.parse_statement()
        return IfStmt(cond, then, els, span=tok.span)

    def parse_while(self) -> WhileStmt:
        tok = self.advance()
        self.expect("(", "after 'while'")
        cond = self.parse_expr()
        self.expect(")", "after the condition")
        return WhileStmt(cond, self.parse_statement(), span=tok.span)

    def parse_do_while(self) -> DoWhileStmt:
        tok = self.advance()
        body = self.parse_statement()
        if not self.at("while"):
            raise self.error("SYN005", "'do' body must be followed by 'while'",
                             hint="write: do { ... } while (condition);")
        self.advance()
        self.expect("(", "after 'while'")
        cond = self.parse_expr()
        self.expect(")", "after the condition")
        self.expect(";", "after do-while")
        return DoWhileStmt(body, cond, span=tok.span)

    def parse_for(self) -> ForStmt:
        tok = self.advance()
        self.expect("(", "after 'for'")
        init: Node | None = None
        if not self.at(";"):
            init = self.parse_var_decl(need_semi=False) if self.starts_declaration() else self.parse_expr()
        self.expect(";", "after the for initializer")
        cond = None if self.at(";") else self.parse_expr()
        self.expect(";", "after the for condition")
        update = None if self.at(")") else self.parse_expr()
        self.expect(")", "to close the for header")
        return ForStmt(init, cond, update, self.parse_statement(), span=tok.span)

    def parse_return(self) -> ReturnStmt:
        tok = self.advance()
        value = None if self.at(";") else self.parse_expr()
        self.expect(";", "after return")
        return ReturnStmt(value, span=tok.span)

    # ---- expressions (lowest to highest precedence) ------------------------
    def parse_expr(self) -> Expr:
        return self.parse_assignment()

    def parse_assignment(self) -> Expr:
        left = self.parse_equality()
        if self.at("="):
            op = self.advance()
            right = self.parse_assignment()  # right-associative
            if not isinstance(left, (Identifier, IndexExpr, MemberAccessExpr)):
                self.rep.report(Phase.SYNTAX, "SYN006", "left side of '=' is not a variable, element or field",
                                left.span or op.span)
            return AssignExpr(left, right, span=op.span)
        return left

    def parse_equality(self) -> Expr:
        left = self.parse_relational()
        while self.at("=="):
            op = self.advance()
            left = BinaryExpr("==", left, self.parse_relational(), span=op.span)
        return left

    def parse_relational(self) -> Expr:
        left = self.parse_additive()
        while self.at(">"):
            op = self.advance()
            left = BinaryExpr(">", left, self.parse_additive(), span=op.span)
        return left

    def parse_additive(self) -> Expr:
        left = self.parse_term()
        while self.at("-") or self.at("+"):
            op = self.advance()
            left = BinaryExpr(op.lexeme, left, self.parse_term(), span=op.span)
        return left

    def parse_term(self) -> Expr:
        left = self.parse_unary()
        while self.at("*") or self.at("/"):
            op = self.advance()
            left = BinaryExpr(op.lexeme, left, self.parse_unary(), span=op.span)
        return left

    def parse_unary(self) -> Expr:
        if self.at("-"):
            op = self.advance()
            return UnaryExpr("-", self.parse_unary(), span=op.span)
        return self.parse_postfix()

    def parse_postfix(self) -> Expr:
        expr = self.parse_primary()
        while True:
            if self.at("["):
                br = self.advance()
                idx = self.parse_expr()
                self.expect("]", "after the index")
                expr = IndexExpr(expr, idx, span=br.span)
            elif self.at("."):
                self.advance()
                name = self.expect_id("after '.'")
                expr = MemberAccessExpr(expr, name.lexeme, span=name.span)
            elif self.at("("):
                self.advance()
                args: list[Expr] = []
                if not self.at(")"):
                    args.append(self.parse_expr())
                    while self.accept(","):
                        args.append(self.parse_expr())
                self.expect(")", "after the arguments")
                expr = CallExpr(expr, args, span=expr.span)
            else:
                return expr

    def parse_primary(self) -> Expr:
        t = self.peek()
        if t.type is T.INT:
            self.advance()
            return Literal(t.value, "int", span=t.span)
        if t.type is T.FLOAT:
            self.advance()
            return Literal(t.value, "float", span=t.span)
        if t.type is T.STRING:
            self.advance()
            return Literal(t.value, "string", span=t.span)
        if t.type is T.ID:
            self.advance()
            return Identifier(t.lexeme, span=t.span)
        if self.at("this"):
            self.advance()
            return ThisExpr(span=t.span)
        if self.at("("):
            self.advance()
            inner = self.parse_expr()
            self.expect(")", "to close the parenthesis")
            return inner
        if self.at("new"):
            return self.parse_new()
        raise self.error("SYN001", f"unexpected {self.describe(t)}, expected an expression")

    def parse_new(self) -> Expr:
        new_tok = self.advance()
        t = self.peek()
        if t.type is T.ID:
            self.advance()
            self.expect("(", "after the class name")
            self.expect(")", "constructors take no arguments")
            return NewObjectExpr(t.lexeme, span=t.span)
        if self.at("Array"):
            self.advance()
            self.expect("<", "after 'Array'")
            elem = self.parse_elem_type()
            self.expect(">", "to close the element type")
            self.expect("(", "before the array size")
            size = self.parse_expr()
            self.expect(")", "after the array size")
            return NewArrayExpr(elem, size, span=new_tok.span)
        if self.at("Stack"):
            self.advance()
            self.expect("<", "after 'Stack'")
            elem = self.parse_elem_type()
            self.expect(">", "to close the element type")
            self.expect("(", "after the Stack type")
            self.expect(")", "Stack() takes no arguments")
            return NewStackExpr(elem, span=new_tok.span)
        raise self.error("SYN004", f"expected a class name, Array or Stack after 'new', found {self.describe(t)}")


def parse_rd(tokens: list[Token], reporter: ErrorReporter) -> Program:
    return Parser(tokens, reporter).parse_program()
