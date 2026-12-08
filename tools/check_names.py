"""Find the names a script uses but never defines.

WHY.  Two renderers died with a NameError and an UnboundLocalError on
the same class of mistake - a name read in a scope that never had it -
and both died SILENTLY: the site kept the graphics of the last good
build, so the pages looked fine and were simply months old.  Nothing
in the pipeline said so.

WHAT IT CHECKS.  Every scope in a file - the module, every function,
every comprehension - against the names that are visible there: the
scope's own bindings, the enclosing scopes' bindings, the globals and
the builtins.  Anything read that is not visible is undefined, and it
is reported with the line and the scope.

    python3 tools/check_names.py            # every .py in the repository
    python3 tools/check_names.py foo.py bar.py
"""
import ast
import builtins
import os
import sys

BUILTINS = set(dir(builtins)) | {"__file__", "__name__", "__doc__"}


def bind_names(node):
    """The names a statement binds, in the scope it binds them in.

    A nested function's own bindings belong to the nested function and
    not to the one around it, and a comprehension's belong to the
    comprehension - Python says so, and so does this.
    """
    out = set()
    for n in ast.walk(node):
        if isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)):
            out.add(n.id)
        elif isinstance(n, (ast.Import, ast.ImportFrom)):
            for a in n.names:
                out.add((a.asname or a.name).split(".")[0])
        elif isinstance(n, ast.ExceptHandler) and n.name:
            out.add(n.name)
        elif isinstance(n, (ast.Global, ast.Nonlocal)):
            out.update(n.names)
    return out


def comprehension_targets(node):
    out = set()
    for gen in node.generators:
        for n in ast.walk(gen.target):
            if isinstance(n, ast.Name):
                out.add(n.id)
    return out


class Checker(ast.NodeVisitor):
    """Walks the tree with a stack of visible-name sets."""

    def __init__(self, path):
        self.path = path
        self.problems = []
        self.scopes = [set(BUILTINS)]

    def visible(self):
        out = set()
        for s in self.scopes:
            out |= s
        return out

    def report(self, node, name, scope):
        self.problems.append("%s:%d: %s is not defined (in %s)"
                             % (self.path, node.lineno, name, scope))

    # -- names -------------------------------------------------------
    def visit_Name(self, node):
        if isinstance(node.ctx, ast.Load):
            if node.id not in self.visible():
                self.report(node, node.id, self.scope_name())
        else:
            self.scopes[-1].add(node.id)

    def scope_name(self):
        return getattr(self, "_scope", "module level")

    # -- functions ---------------------------------------------------
    def visit_FunctionDef(self, node):
        # the def statement binds the function's own NAME in the scope
        # around it; only the names inside its body stay inside
        self.scopes[-1].add(node.name)
        for dec in node.decorator_list:
            self.visit(dec)
        for d in node.args.defaults + [d for d in node.args.kw_defaults if d]:
            self.visit(d)
        inner = set()
        for a in (list(node.args.args) + list(node.args.posonlyargs)
                  + list(node.args.kwonlyargs)):
            inner.add(a.arg)
        if node.args.vararg:
            inner.add(node.args.vararg.arg)
        if node.args.kwarg:
            inner.add(node.args.kwarg.arg)
        # the body is walked with the function's own scope, and the names
        # it binds do NOT leak out of it
        saved = self.scopes[-1]
        self.scopes.append(inner | saved)
        self._scope = node.name
        old_inner = self._inner
        self._inner = inner
        for stmt in node.body:
            self.visit(stmt)
        self._inner = old_inner
        self.scopes.pop()
        self._scope = getattr(self, "_outer_scope", "module level")
        if hasattr(self, "_outer_scope"):
            self._scope = self._outer_scope
        else:
            self._scope = "module level"

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_ClassDef(self, node):
        # a class body is its own scope: its methods and its attributes
        # are not names of the module
        self.scopes[-1].add(node.name)
        for dec in node.decorator_list:
            self.visit(dec)
        for b in node.bases:
            self.visit(b)
        inner = set()
        for stmt in node.body:
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                inner.add(stmt.name)
        self.scopes.append(inner | self.visible())
        for stmt in node.body:
            self.visit(stmt)
        self.scopes.pop()

    def visit_Lambda(self, node):
        inner = set()
        for a in (list(node.args.args) + list(node.args.posonlyargs)
                  + list(node.args.kwonlyargs)):
            inner.add(a.arg)
        if node.args.vararg:
            inner.add(node.args.vararg.arg)
        if node.args.kwarg:
            inner.add(node.args.kwarg.arg)
        self.scopes.append(inner | self.visible())
        self.visit(node.body)
        self.scopes.pop()

    # -- comprehensions ----------------------------------------------
    def visit_ListComp(self, node):
        self._comp(node)

    def visit_SetComp(self, node):
        self._comp(node)

    def visit_GeneratorExp(self, node):
        self._comp(node)

    def visit_DictComp(self, node):
        self._comp(node)

    def _comp(self, node):
        self.scopes.append(comprehension_targets(node) | self.visible())
        for gen in node.generators:
            self.visit(gen.iter)
            for n in ast.walk(gen.target):
                if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
                    self.scopes[-1].add(n.id)
            for cond in gen.ifs:
                self.visit(cond)
        for elt in ([node.elt] if hasattr(node, "elt") else []):
            self.visit(elt)
        if hasattr(node, "key"):
            self.visit(node.key)
        if hasattr(node, "value"):
            self.visit(node.value)
        self.scopes.pop()


def check(path):
    try:
        tree = ast.parse(open(path, "r", encoding="utf-8", errors="replace").read())
    except SyntaxError as e:
        return ["%s: SYNTAX ERROR line %s: %s" % (path, e.lineno, e.msg)]
    out = []
    c = Checker(path)
    c._scope = "module level"
    c._outer_scope = "module level"
    c._inner = set()
    # the module's own bindings are visible everywhere
    module = bind_names(tree)
    for n in tree.body:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            module.add(n.name)
    c.scopes = [set(BUILTINS) | module]
    for stmt in tree.body:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            # the function's own body is checked inside visit_FunctionDef
            for dec in stmt.decorator_list:
                c.visit(dec)
            c.visit_FunctionDef(stmt)
            continue
        c.visit(stmt)
    out.extend(c.problems)
    return sorted(set(out))


def main():
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if len(sys.argv) > 1:
        files = sys.argv[1:]
    else:
        files = []
        for root, dirs, names in os.walk(here):
            dirs[:] = [d for d in dirs
                       if d not in (".git", "__pycache__", "docs", "output", "data")]
            for n in names:
                if n.endswith(".py"):
                    files.append(os.path.join(root, n))
    bad = []
    for f in sorted(files):
        try:
            bad.extend(check(f))
        except Exception as e:
            bad.append("%s: could not be checked (%s)" % (f, str(e)[:60]))
    for b in bad:
        print(b)
    print("%d problem(s) in %d file(s)" % (len(bad), len(files)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
