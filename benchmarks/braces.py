"""The C and C++ function definitions of a file, found with a brace matcher: the reference the tools are scored by.

It does not use ast-grep: comments, strings and preprocessor lines are blanked (only the first branch of an `#if`
is kept), and a `{` whose statement looks like `name(...) qualifiers` opens a function body. Nested bodies, such as
lambdas and control statements, are not counted.
"""

import re

CONTROL = {"if", "for", "while", "switch", "catch", "do", "else", "return", "sizeof", "defined", "alignas"}
TOKEN = re.compile(
    r"//(?:\\\n|[^\n])*|/\*.*?\*/|R\"([^()\\ \n]*)\(.*?\)\1\"|\"(?:\\.|[^\"\\\n])*\""
    r"|(?<![0-9A-Za-z_])'(?:\\.|[^'\\\n])*'",
    re.S,
)


def blank(text):
    """Blank comments, literals and preprocessor lines, keeping every line break."""
    # A backslash that ends a line stays, also in a comment: a #define goes on there.
    text = (
        TOKEN.sub(
            lambda m: re.sub(r"(?!\\\r?\n)[^\n]", " ", m[0]) if m[0][0] != '"' else '""' + "\n" * m[0].count("\n"), text
        )
        if text
        else text
    )
    out, stack, cont = [], [], False
    for line in text.split("\n"):
        stripped = line.lstrip()
        if cont or stripped.startswith("#"):
            if not cont:
                word = stripped[1:].split("(")[0].split()
                word = word[0] if word else ""
                if word in ("if", "ifdef", "ifndef"):
                    # `#if 0` keeps its #else branch.
                    stack.append(re.match(r"#\s*if\s+0\b", stripped) is None)
                elif word in ("else", "elif") and stack:
                    stack[-1] = stack[-1] is False and word == "else"
                elif word == "endif" and stack:
                    stack.pop()
            cont = line.endswith("\\")
            out.append("")
            continue
        out.append(line if all(stack) else "")
    return "\n".join(out)


def ends_the_header(rest):
    """Whether only qualifiers and ALL_CAPS macros follow the parentheses that `rest` starts with."""
    depth = 0
    for i, ch in enumerate(rest):
        depth += (ch == "(") - (ch == ")")
        if depth == 0:
            after = re.sub(
                r"\b[A-Z_][A-Z0-9_]*\s*(\([^()]*\))?|\b(const|noexcept|override|final|try)\b", " ", rest[i + 1 :]
            )
            return not after.strip() or after.lstrip().startswith(":")
    return False


def function_name(head):
    """The name of the function whose body follows `head`, or None."""
    head = re.sub(
        r"\b(__attribute__|__declspec|noexcept|decltype|alignas)\s*\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\)", " ", head
    )
    head = re.sub(r"\[\[.*?\]\]", " ", head, flags=re.S)
    while True:  # `template <...>`, innermost angle brackets first
        smaller = re.sub(r"<[^<>]*>", " ", head) if re.search(r"\btemplate\b", head) else head
        if smaller == head:
            break
        head = smaller
    head = re.sub(r"->\s*[A-Z][A-Z0-9_]+\(.*", " ", head, flags=re.S)
    if re.search(r"(?<![=!<>])=(?!=)", head.split("(")[0]) and "operator" not in head:
        return None  # an initializer
    op = re.search(r"\boperator\b\s*(\(\)|[^\s(]+(?:\s+[\w:<>*&]+)*)\s*\(", head)
    if op:
        return "operator"
    depth = 0
    for i, ch in enumerate(head):
        if ch == "(":
            if depth == 0:
                before = re.search(r"(~?)\s*([A-Za-z_]\w*)\s*(<[^()]*>)?\s*$", head[:i])
                if before:
                    name = before[2]
                    if name in CONTROL:
                        return None
                    # An ALL_CAPS word with parentheses is a macro call, such as FMT_VISIBILITY("x"), and no name,
                    # unless only qualifiers and macros follow them, as behind TEST(a, b).
                    if not name.isupper() or ends_the_header(head[i:]):
                        return name
            depth += 1
        elif ch == ")":
            depth -= 1
    return None


def functions(text):
    """(name, first line of the statement, line of the name, line of the closing brace) of each definition."""
    code = blank(text)
    found, stack, start, parens = [], [], 0, 0

    def line_of(i):
        return code.count("\n", 0, i) + 1

    for m in re.finditer(r"[{};()]|(?<!:):(?!:)", code):
        ch, i = m[0], m.start()
        if ch == "(":
            parens += 1
        elif ch == ")":
            parens -= 1
        elif parens > 0:
            continue
        elif ch == ":":
            if re.search(r"(public|private|protected|case [\w:]+|default)\s*$", code[start:i]):
                start = i + 1
        elif ch == ";":
            start = i + 1
        elif ch == "{":
            head = code[start:i]
            inside = any(kind == "fn" for kind, *_ in stack)
            # `: member_{0}` in a constructor's initializer list is not the body.
            if re.search(r"\)[^{}]*(?<!:):(?!:)[^{}]*[\w>]\s*$", head, re.S) and not head.rstrip().endswith(
                (")", "const", "override", "final")
            ):
                stack.append(("init", start))
                continue
            name = None if inside else function_name(head)
            if name:
                first = start + len(head) - len(head.lstrip())
                at = head.find(name) if name != "operator" else head.find("operator")
                stack.append(("fn", start, name, line_of(first), line_of(start + max(at, 0))))
            else:
                stack.append(("other", start))
            start = i + 1
        elif ch == "}" and stack:
            top = stack.pop()
            if top[0] == "init":
                start = top[1]
                continue
            if top[0] == "fn":
                found.append((top[2], top[3], top[4], line_of(i)))
            start = i + 1
    return found
