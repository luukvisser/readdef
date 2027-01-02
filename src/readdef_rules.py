"""The ast-grep rules, built from tables per language; it runs nothing."""

import json
import re
from collections import namedtuple

from readdef_text import name_rx, same_build

# Node kinds whose `name` field is the definition's name, per ast-grep language.
BY_NAME_FIELD = {
    "python": ("function_definition", "class_definition"),
    "bash": ("function_definition",),
    "go": ("function_declaration", "method_declaration", "method_elem", "type_spec", "type_alias"),
    "rust": (
        "function_item",
        "function_signature_item",
        "struct_item",
        "enum_item",
        "union_item",
        "trait_item",
        "type_item",
        "macro_definition",
        "mod_item",
    ),
    "java": (
        "class_declaration",
        "interface_declaration",
        "enum_declaration",
        "record_declaration",
        "annotation_type_declaration",
        "method_declaration",
        "constructor_declaration",
    ),
}
JS_KINDS = ("function_declaration", "generator_function_declaration", "method_definition", "class_declaration")
TS_ONLY = (
    "abstract_class_declaration",
    "enum_declaration",
    "interface_declaration",
    "type_alias_declaration",
    "function_signature",
    "method_signature",
    "abstract_method_signature",
    "internal_module",  # namespace
)
# C++ also has these kinds with a body, and these with a `name` field.
C_TYPES = ("struct_specifier", "union_specifier", "enum_specifier")
CPP_TYPES = (*C_TYPES, "class_specifier")
CPP_BY_NAME = ("alias_declaration", "concept_definition")
# Calls whose result is the function or component they are given.
WRAPPERS = r"^(React\.)?(memo|forwardRef|useCallback)$"
# Kotlin's grammar has no name field: the name is a direct child node.
KOTLIN_KINDS = ("function_declaration", "class_declaration", "object_declaration", "companion_object", "type_alias")


# The languages whose grammar inserts a missing bracket as a zero-width token that the pattern rule in rules()
# finds, measured on broken samples and on valid real code: no valid file gave a hit in these. TypeScript, Kotlin,
# C and C++ are not in it: the rule fired on valid code there (webpack's WebpackOptions.ts, ha-android's
# HASearchField.kt, redis's .c files, fmt's .cc files).
MISSING_OK = frozenset("python javascript tsx go rust java bash".split())  # noqa: SIM905


# The root node kind and the statement kinds that can be its direct children, per ast-grep language, for finding
# the top-level statement a line belongs to. A -e hit or a FILE:LINE outside any definition prints that statement
# whole, as a definition is printed; a language not here keeps the old behaviour (the hit line, or "is in no
# definition"). The kinds are those the grammars give as direct children of the root, each checked against the
# ast-grep version in dependencies; a kind a grammar adds later is missed, and the old behaviour applies to a hit
# in it. ERROR is left out on purpose: in a file with a syntax error the old behaviour applies, not a guess at
# what the broken code means. Markdown is not here: a hit in it prints the section around it, as before.
#
# A container kind is not a statement: it holds other statements, and the statement a hit belongs to is the direct
# member inside it, also when nested (a namespace in a namespace, a declaration in an include guard). A hit on the
# container's own opening or closing line is in no member, so it keeps the old behaviour. CONTAINERS lists them per
# language; they are left out of the statement kinds above and become extra parents in statement_rules().
CONTAINERS = {
    "c": ("preproc_if", "preproc_ifdef", "preproc_else", "preproc_elif", "linkage_specification"),
    "cpp": (
        "preproc_if",
        "preproc_ifdef",
        "preproc_else",
        "preproc_elif",
        "linkage_specification",
        "namespace_definition",
        "template_declaration",
    ),
    "rust": ("mod_item", "foreign_mod_item"),
    "typescript": ("internal_module", "module", "ambient_declaration"),
    "tsx": ("internal_module", "module", "ambient_declaration"),
}
# Some grammars put an intermediate node between a container and its members: C++ and Rust wrap the members of
# a namespace or module in a declaration_list, TypeScript wraps them in a statement_block. The members are direct
# children of the intermediate node, not of the container, so statement_rules() looks through it. A language not
# here has the members as direct children of the container.
INTERMEDIATE = {
    "cpp": "declaration_list",
    "rust": "declaration_list",
    "typescript": "statement_block",
    "tsx": "statement_block",
}
TOP_LEVEL = {
    "python": (
        "module",
        (
            "import_statement",
            "import_from_statement",
            "future_import_statement",
            "expression_statement",
            "function_definition",
            "decorated_definition",
            "class_definition",
            "if_statement",
            "for_statement",
            "while_statement",
            "try_statement",
            "with_statement",
            "match_statement",
            "type_alias_statement",
            "pass_statement",
            "break_statement",
            "continue_statement",
            "return_statement",
            "global_statement",
            "nonlocal_statement",
            "delete_statement",
            "assert_statement",
            "exec_statement",
            "print_statement",
            "comment",
            "raise_statement",
        ),
    ),
    "javascript": (
        "program",
        (
            "import_statement",
            "export_statement",
            "variable_declaration",
            "lexical_declaration",
            "function_declaration",
            "generator_function_declaration",
            "class_declaration",
            "expression_statement",
            "if_statement",
            "for_statement",
            "for_in_statement",
            "while_statement",
            "do_statement",
            "try_statement",
            "switch_statement",
            "comment",
            "debugger_statement",
            "empty_statement",
            "statement_block",
            "labeled_statement",
            "break_statement",
            "continue_statement",
            "return_statement",
            "throw_statement",
            "using_declaration",
            "with_statement",
            "hash_bang_line",
            "html_comment",
        ),
    ),
    "typescript": (
        "program",
        (
            "import_statement",
            "export_statement",
            "variable_declaration",
            "lexical_declaration",
            "function_declaration",
            "generator_function_declaration",
            "class_declaration",
            "abstract_class_declaration",
            "interface_declaration",
            "type_alias_declaration",
            "enum_declaration",
            "if_statement",
            "for_statement",
            "for_in_statement",
            "while_statement",
            "do_statement",
            "try_statement",
            "switch_statement",
            "comment",
            "with_statement",
            "debugger_statement",
            "empty_statement",
            "labeled_statement",
            "break_statement",
            "continue_statement",
            "return_statement",
            "throw_statement",
            "function_signature",
            "import_alias",
            "hash_bang_line",
            "html_comment",
        ),
    ),
    "tsx": (
        "program",
        (
            "import_statement",
            "export_statement",
            "variable_declaration",
            "lexical_declaration",
            "function_declaration",
            "generator_function_declaration",
            "class_declaration",
            "abstract_class_declaration",
            "interface_declaration",
            "type_alias_declaration",
            "enum_declaration",
            "if_statement",
            "for_statement",
            "for_in_statement",
            "while_statement",
            "do_statement",
            "try_statement",
            "switch_statement",
            "comment",
            "with_statement",
            "debugger_statement",
            "empty_statement",
            "labeled_statement",
            "break_statement",
            "continue_statement",
            "return_statement",
            "throw_statement",
            "function_signature",
            "import_alias",
            "hash_bang_line",
            "html_comment",
        ),
    ),
    "go": (
        "source_file",
        (
            "package_clause",
            "import_declaration",
            "const_declaration",
            "var_declaration",
            "type_declaration",
            "function_declaration",
            "method_declaration",
            "comment",
        ),
    ),
    "rust": (
        "source_file",
        (
            "use_declaration",
            "extern_crate_declaration",
            "const_item",
            "static_item",
            "function_item",
            "function_signature_item",
            "struct_item",
            "enum_item",
            "union_item",
            "trait_item",
            "impl_item",
            "type_item",
            "macro_definition",
            "macro_invocation",
            "attribute_item",
            "expression_statement",
            "inner_attribute_item",
            "line_comment",
            "block_comment",
            "shebang",
        ),
    ),
    "java": (
        "program",
        (
            "package_declaration",
            "import_declaration",
            "class_declaration",
            "interface_declaration",
            "enum_declaration",
            "record_declaration",
            "annotation_type_declaration",
            "method_declaration",
            "constructor_declaration",
            "field_declaration",
            "block",
            "static_initializer",
            "local_variable_declaration",
            "module_declaration",
            "line_comment",
            "block_comment",
        ),
    ),
    "kotlin": (
        "source_file",
        (
            "package_header",
            "import_list",
            "function_declaration",
            "class_declaration",
            "object_declaration",
            "companion_object",
            "type_alias",
            "property_declaration",
            "secondary_constructor",
            "primary_constructor",
            "call_expression",
            "assignment",
            "infix_expression",
            "postfix_expression",
            "navigation_expression",
            "if_expression",
            "when_expression",
            "try_expression",
            "for_statement",
            "while_statement",
            "do_while_statement",
            "file_annotation",
            "shebang_line",
            "line_comment",
            "multiline_comment",
        ),
    ),
    "c": (
        "translation_unit",
        (
            "preproc_include",
            "preproc_def",
            "preproc_function_def",
            "preproc_call",
            "declaration",
            "function_definition",
            "struct_specifier",
            "union_specifier",
            "enum_specifier",
            "type_definition",
            "comment",
            "expression_statement",
        ),
    ),
    "cpp": (
        "translation_unit",
        (
            "preproc_include",
            "preproc_def",
            "preproc_function_def",
            "preproc_call",
            "declaration",
            "function_definition",
            "struct_specifier",
            "union_specifier",
            "enum_specifier",
            "class_specifier",
            "type_definition",
            "alias_declaration",
            "concept_definition",
            "using_declaration",
            "friend_declaration",
            "comment",
            "expression_statement",
            "static_assert_declaration",
            "template_instantiation",
            "namespace_alias_definition",
        ),
    ),
    "bash": (
        "program",
        (
            "function_definition",
            "variable_assignment",
            "command",
            "if_statement",
            "for_statement",
            "while_statement",
            "case_statement",
            "pipeline",
            "list",
            "subshell",
            "redirected_statement",
            "comment",
            "command_substitution",
            "process_substitution",
            "heredoc_redirect",
            "file_redirect",
            "negated_command",
            "c_style_for_statement",
            "compound_statement",
            "declaration_command",
            "test_command",
            "unset_command",
        ),
    ),
}
# Kinds that are a statement only in one shape, as the rule that says which.
_CONTAINING = ", ".join(f"{{kind: {k}}}" for k in CONTAINERS["typescript"])
_TS_SHAPED = (
    "{kind: expression_statement, not: {has: {kind: internal_module}}}",  # `namespace N {}` is read as one
    f"{{kind: statement_block, not: {{inside: {{any: [{_CONTAINING}]}}}}}}",  # a block, not the body of a container
)
SHAPED = {
    "rust": ("{kind: mod_item, not: {has: {field: body, regex: .}}}",),  # `mod x;`, not a container
    "typescript": _TS_SHAPED,
    "tsx": _TS_SHAPED,
}


def only_where(relation: str) -> str:
    """A rule's `inside:` as a test alone. ast-grep reports the text of every node that a relation matched, so a
    plain `inside:` of the root or of a large container puts that whole text into each match: the output then grows
    with the number of matches times the size of the file. What stands under `not:` is not reported.
    """
    return f"not: {{not: {{{relation}}}}}"


# The names a definition can have, by language, for a search of every one of them; ast-grep's regex syntax. Quotes are
# doubled for the YAML they land in.
WORD = r"[\p{L}_$][\p{L}\p{M}\p{N}_$]*"
JS_NAME = WORD + r"""|#""" + WORD + r"""|"(?:\\.|[^"\\])*"|''(?:\\.|[^''\\])*''|\[.+\]|[0-9][0-9A-Za-z_.]*"""
EVERY_NAME = {
    "kotlin": WORD + "|`[^`]+`",
    "javascript": JS_NAME,
    "typescript": JS_NAME,
    "tsx": JS_NAME,
    "bash": r"""[^\s()<>;&|$"''`=]+""",
    "cpp": WORD + r"|operator(?:\s*(?:new|delete)(?:\s*\[\])?|\(\)|\[\]|[^\w\s(][^\s(]*)",
}


def rules(
    names: list[str],
    *,
    variables: bool = True,
    languages: set[str] | None = None,
) -> str:
    """The rules that find `names`, [""] for every name: of `languages`, or of all; without `variables`, none for
    constants and variables. The -error rules are not emitted here: they cost every node of every file searched, so
    error_spans() runs them alone, over the few files that need them."""
    # Each name is checked against NAME or PATTERN before it lands in the YAML; name_rx() escapes it.
    wanted = "" if names == [""] else "|".join(name_rx(name) for name in names).replace("'", "''")

    def name_regex(lang: str) -> str:
        return f"^(?:r#)?({wanted or EVERY_NAME.get(lang, WORD)})$"

    named = "{field: name, matches: nm}"

    docs: list[str] = []

    def doc(lang: str, alts: list[str], *utils: str, ident: str = "") -> None:
        if (languages is None or lang in languages) and (variables or not ident.endswith("-var")):
            # `nm` is a wanted name. $N, the node that holds it, says which name and which definition a match is for.
            nm = f"nm: {{regex: '{name_regex(lang)}', pattern: {CAPTURE.get(lang, '$N')}}}"
            head = f"id: {ident or lang}, language: {lang}, utils: {{{', '.join((nm, *utils))}}}"
            docs.append(f"{{{head}, rule: {{any: [{', '.join(alts)}]}}}}")

    def any_of(alts: list[str]) -> str:
        return f"{{any: [{', '.join(alts)}]}}"

    def of(kinds: tuple[str, ...]) -> str:
        return any_of([f"{{kind: {k}}}" for k in kinds])[1:-1]

    def by_name(kinds: tuple[str, ...]) -> list[str]:
        return [f"{{kind: {k}, has: {named}}}" for k in kinds]

    # A decorator or attribute that is a sibling before its definition, with only more of them and comments between.
    def before(kind: str, kinds: tuple[str, ...], comments: tuple[str, ...]) -> str:
        between = ", ".join(f"{{kind: {k}}}" for k in (kind, *comments))
        stop = f"stopBy: {{not: {{any: [{between}]}}}}"
        return f"{{kind: {kind}, precedes: {{any: [{', '.join(by_name(kinds))}], {stop}}}}}"

    alts = {lang: by_name(kinds) for lang, kinds in BY_NAME_FIELD.items()}
    # `type X = ...` and `type X[T] = ...`
    generic = "{kind: generic_type, has: {kind: identifier, matches: nm}}"
    alts["python"].append(
        f"{{kind: type_alias_statement, has: {{field: left, any: [{{matches: nm}}, {{has: {generic}}}]}}}}"
    )
    # These start before the definition they hold, at its decorators.
    alts["python"].append(f"{{kind: decorated_definition, has: {{field: definition, has: {named}}}}}")
    declared = f"{{has: {{field: declaration, has: {named}}}}}"
    exported = f"{{kind: export_statement, all: [{{has: {{kind: decorator}}}}, {declared}]}}"
    rust_comments = ("line_comment", "block_comment")
    alts["rust"].append(before("attribute_item", BY_NAME_FIELD["rust"], rust_comments))
    # A block declared through a macro, `rgtest!(name, |dir| { ... });`: outside every function, a name as the first
    # argument and a block at the end of the last one.
    first = "{kind: identifier, nthChild: 1, matches: nm, precedes: {regex: '^,$'}}"
    block = "{kind: token_tree, regex: '^[{]', precedes: {regex: '^[)]$'}}"
    body = f"{{kind: token_tree, regex: '^[(]', all: [{{has: {first}}}, {{has: {block}}}]}}"
    call = f"{{kind: macro_invocation, has: {body}}}"
    module = "{kind: declaration_list, inside: {kind: mod_item}}"
    outside = only_where(f"inside: {{any: [{{kind: source_file}}, {module}]}}")
    declared = [f"{{kind: expression_statement, has: {call}, {outside}}}", f"{{all: [{call}, {outside}]}}"]
    attribute = ", ".join(f"{{kind: {k}}}" for k in ("attribute_item", *rust_comments))
    stop = f"stopBy: {{not: {{any: [{attribute}]}}}}"
    alts["rust"] += [*declared, f"{{kind: attribute_item, precedes: {{any: [{', '.join(declared)}], {stop}}}}}"]
    # A constant or static in a block is a local one.
    rust_values = ("const_item", "static_item")
    local = "{not: {inside: {kind: block, stopBy: end}}}"
    rust_variables = [f"{{all: [{alt}, {local}]}}" for alt in by_name(rust_values)]
    rust_variables.append(f"{{all: [{before('attribute_item', rust_values, rust_comments)}, {local}]}}")
    # One match can report one name. So a rule for a statement that can name several matches at each name, and $S is
    # the statement, whose lines are printed.
    for k in ("field_declaration", "constant_declaration") if variables else ():
        alts["java"].append(f"{{kind: variable_declarator, has: {named}, inside: {{kind: {k}, pattern: $S}}}}")
    # A constant without a value of its own takes it from its group: the brackets of the group are matched as
    # siblings of the constant, which gives notes_for() their lines.
    top = only_where("inside: {kind: source_file}")
    go_name = "kind: identifier, matches: nm"
    # A closure that `:=` or `var` gives a name: the whole statement. A match reports one name, so each place among
    # several targets has a rule of its own.
    # shortcut: the first three targets, add places when a statement that names more closures is met.
    closures: list[list[str]] = []  # for each place
    for place in (1, 2, 3):
        value = f"{{field: value, has: {{nthChild: {place}, kind: func_literal}}}}"
        right = f"{{field: right, has: {{nthChild: {place}, kind: func_literal}}}}"
        left = f"{{field: left, has: {{nthChild: {place}, {go_name}}}}}"
        closures.append(
            [
                f"{{kind: short_var_declaration, all: [{{has: {left}}}, {{has: {right}}}]}}",
                f"{{kind: var_spec, all: [{{has: {{field: name, nthChild: {place}, {go_name}}}}}, {{has: {value}}}]}}",
            ]
        )
    spec = "kind: const_spec, pattern: $S"
    declared_at_top = only_where(f"inside: {{kind: const_declaration, {top}}}")
    brackets = 'follows: {pattern: "(", stopBy: end}, precedes: {pattern: ")", stopBy: end}'
    bare = "not: {has: {field: value, regex: .}}"
    if variables:
        alts["go"].append(f"{{{go_name}, inside: {{{spec}, {brackets}, all: [{{{bare}}}, {{{declared_at_top}}}]}}}}")
        alts["go"].append(f"{{{go_name}, inside: {{{spec}, {declared_at_top}}}}}")
        var_list = f"{{kind: var_spec_list, {only_where(f'inside: {{kind: var_declaration, {top}}}')}}}"
        in_var = only_where(f"inside: {{any: [{{kind: var_declaration, {top}}}, {var_list}]}}")
        alts["go"].append(f"{{{go_name}, inside: {{kind: var_spec, pattern: $S, {in_var}}}}}")
    for lang, a in alts.items():
        doc(lang, a)
    for place, named_there in enumerate(closures, 1):
        doc("go", named_there, ident=f"go-closure-{place}")
    # A match is about a constant or variable when its id ends in -var or it has $S; see is_variable().
    doc("rust", rust_variables, ident="rust-var")
    # Python and bash variables have their own ids: of several assignments in a file only the first is printed.
    # The left side of an assignment, alone or in a list of targets.
    target = (
        "target: {any: [{inside: {kind: assignment, field: left, pattern: $S}}, "
        "{inside: {any: [{kind: pattern_list}, {kind: tuple_pattern}, {kind: list_pattern}], matches: target}}]}"
    )
    assigned = (
        "{kind: identifier, all: [{matches: nm}, {matches: target}, "
        "{not: {inside: {kind: function_definition, stopBy: end}}}]}"
    )
    doc("python", [assigned], target, ident="python-var")
    # Not in a function or subshell, and not set for one command only.
    inner = of(("function_definition", "command", "subshell", "command_substitution", "process_substitution"))
    own = f"{{not: {{inside: {{any: [{inner}], stopBy: end}}}}}}"
    assigned = f"{{kind: variable_assignment, all: [{{has: {named}}}, {own}]}}"
    doc("bash", [assigned], ident="bash-var")

    # What makes `const NAME = value` or a class field a function.
    fn = "{any: [{kind: arrow_function}, {kind: function_expression}]}"
    wrapped = "{any: [{matches: fn}, {kind: parenthesized_expression, has: {matches: fn}}]}"
    call = (
        f"{{kind: call_expression, all: [{{has: {{field: function, regex: '{WRAPPERS}'}}}}, "
        "{has: {field: arguments, has: {matches: fn, stopBy: end}}}]}"
    )
    cast = (
        "{any: [{kind: as_expression}, {kind: satisfies_expression}], "
        f"has: {{any: [{{matches: wrapped}}, {call}]}}}}"
    )
    for lang, field, name_field in (
        ("javascript", "field_definition", "property"),
        ("typescript", "public_field_definition", "name"),
        ("tsx", "public_field_definition", "name"),
    ):
        ts = lang != "javascript"
        values = ["{matches: wrapped}", call] + ([cast] if ts else [])
        utils = [f"fn: {fn}", f"wrapped: {wrapped}", f"value: {{any: [{', '.join(values)}]}}"]
        alts_js = [*by_name(JS_KINDS + (TS_ONLY if ts else ())), exported]
        # A variable of the file or of a namespace. What `require()` or `import()` gives is an import.
        scopes = ["{kind: program}", "{kind: export_statement, inside: {matches: scope}}"]
        if ts:
            body = of(("internal_module", "module", "ambient_declaration"))
            scopes.append("{kind: ambient_declaration, inside: {matches: scope}}")
            scopes.append(f"{{kind: statement_block, inside: {{any: [{body}]}}}}")
        utils.append(f"scope: {{any: [{', '.join(scopes)}]}}")
        imported = "{has: {field: value, regex: '^(await\\s+)?(require|import)\\s*[(]'}}"
        declaration = of(("lexical_declaration", "variable_declaration"))
        in_scope = only_where(f"inside: {{any: [{declaration}], inside: {{matches: scope}}}}")
        # `const [a, b] =` has no name of its own.
        unnamed = "{has: {field: name, kind: array_pattern}}"
        variable = (
            f"{{kind: variable_declarator, has: {named}, "
            f"all: [{{not: {imported}}}, {{not: {unnamed}}}, {{{in_scope}}}]}}"
        )
        doc(lang, [variable], *utils, ident=f"{lang}-var")
        # A function or class set to a member, also through a chain `a.x = a.y = ...`. $F is the statement, whose
        # lines are printed: the expression statement around the chain, else the assignment.
        made = "{matches: value}, {kind: generator_function}, {kind: class}"
        utils.append(f"made: {{any: [{made}, {{kind: assignment_expression, has: {{field: right, matches: made}}}}]}}")
        around_chain = "{kind: expression_statement, pattern: $F, stopBy: {not: {kind: assignment_expression}}}"
        utils.append(f"statement: {{any: [{{inside: {around_chain}}}, {{pattern: $F}}]}}")
        assigned = "kind: assignment_expression, field: left, has: {field: right, matches: made}, matches: statement"
        member = f"{{kind: member_expression, field: property, inside: {{{assigned}}}}}"
        alts_js.append(f"{{kind: property_identifier, all: [{{matches: nm}}, {{inside: {member}}}]}}")
        # A function or class expression with a name of its own, wherever it stands, such as an argument. One that is
        # set to a member is printed with that statement, so that both names give one block.
        own = f"any: [{of(('function_expression', 'generator_function', 'class'))}], has: {named}"
        to_member = "has: {field: left, kind: member_expression}, matches: statement"
        alts_js.append(f"{{{own}, inside: {{kind: assignment_expression, field: right, {to_member}}}}}")
        alts_js.append(f"{{{own}}}")
        # Only TypeScript's grammars put a method's decorators beside it, not inside.
        alts_js.append(before("decorator", ("method_definition",), ("comment",)))
        for kind, key in (("variable_declarator", "name"), (field, name_field)):
            alts_js.append(
                f"{{kind: {kind}, all: [{{has: {{field: {key}, matches: nm}}}}, "
                "{has: {field: value, matches: value}}]}"
            )
        doc(lang, alts_js, *utils)
    # C and C++ have the name at the end of a chain of declarators. Only that chain is followed, so a parameter or a
    # call in the body with the name does not count.
    for lang in ("c", "cpp"):
        cpp = lang == "cpp"
        leaf = ["{matches: nm}"]
        if cpp:  # also `~Foo`, and the last part of `ns::Foo<T>::bar`
            leaf.append("{kind: destructor_name, has: {matches: nm}}")
            qualified = of(("qualified_identifier", "template_function", "template_type"))
            leaf.append(f"{{{qualified}, has: {{field: name, matches: chain}}}}")
        unfielded = ("parenthesized_declarator", "attributed_declarator", *(("reference_declarator",) * cpp))
        fielded = of(("function_declarator", "array_declarator", "pointer_declarator"))
        chain = [
            "{matches: name}",
            f"{{{fielded}, has: {{field: declarator, matches: chain}}}}",
            f"{{{of(unfielded)}, has: {{matches: chain}}}}",
        ]
        called = "any: [{kind: function_declarator}, {has: {kind: function_declarator, stopBy: end}}]"
        # `class EXPORT Name {` is read as a function called Name; with a base class, the name is in an ERROR node
        # and the "function" is called like the base.
        error = "{kind: ERROR, nthChild: 2}"
        macro = [
            "{has: {kind: ERROR, nthChild: 2, has: {kind: identifier, nthChild: 1, matches: nm}}}",
            f"{{not: {{has: {error}}}, has: {{field: declarator, matches: name}}}}",
        ]
        specifier = of(("class_specifier", "struct_specifier") if cpp else ("struct_specifier",))
        body = "{has: {field: body, regex: .}}"
        # `typedef struct X {...} X;` is one definition, the typedef.
        repeated = "{inside: {kind: type_definition, has: {field: declarator, pattern: $N}}}"
        defs = [
            f"{{kind: function_definition, has: {{field: declarator, matches: chain, {called}}}}}",
            f"{{kind: function_definition, all: [{{has: {{field: type, {specifier}}}}}, {any_of(macro)}]}}",
            f"{{{of(CPP_TYPES if cpp else C_TYPES)}, all: [{{has: {{field: name, matches: name}}}}, {body}, "
            f"{{not: {repeated}}}]}}",
            "{kind: type_definition, has: {field: declarator, matches: chain}}",
            f"{{{of(('preproc_def', 'preproc_function_def'))}, has: {named}}}",
        ]
        utils = [f"name: {any_of(leaf)}", f"chain: {any_of(chain)}"]
        top = ["{matches: def}"]
        if cpp:
            defs += by_name(CPP_BY_NAME)
            # A pure virtual method, as an abstract method of the other languages.
            pure = [
                "{kind: function_declarator, has: {field: declarator, matches: nm}}",
                "{kind: pointer_declarator, has: {field: declarator, matches: pure}}",
                "{kind: reference_declarator, has: {matches: pure}}",
            ]
            utils.append(f"pure: {any_of(pure)}")
            defs.append(
                "{kind: field_declaration, all: [{has: {field: default_value, regex: '^0$'}}, "
                "{has: {field: declarator, matches: pure}}]}"
            )
            # A deleted member template is read as a declaration.
            defs.append(
                "{kind: declaration, has: {kind: init_declarator, all: ["
                "{has: {field: value, kind: delete_expression}}, {has: {field: declarator, matches: pure}}]}}"
            )
            # A defaulted member is read as a declaration too; its value is an identifier `default`.
            defs.append(
                "{kind: declaration, has: {kind: init_declarator, all: ["
                "{has: {field: value, kind: identifier, regex: '^default$'}}, "
                "{has: {field: declarator, matches: pure}}]}}"
            )
            # A conversion operator (`operator bool() {`) has an operator_cast declarator, which holds no name
            # node: the whole declarator is its name, so a pattern over names finds it and a plain name does not.
            defs.append(
                "{kind: function_definition, has: {field: declarator, all: [{kind: operator_cast}, {matches: nm}]}}"
            )
            # These start before the definition they hold, at `template` or `friend`.
            outer = of(("template_declaration", "friend_declaration"))
            utils.append(f"outer: {{{outer}, has: {{any: [{{matches: def}}, {{matches: outer}}]}}}}")
            top.append("{matches: outer}")
        utils.append(f"def: {any_of(defs)}")
        # A variable of the file or of a namespace. A function declarator counts only as a pointer to a function.
        pointers = of(("array_declarator", "pointer_declarator", "init_declarator"))
        variable = [
            "{kind: identifier, matches: nm}",
            f"{{{pointers}, has: {{field: declarator, matches: variable}}}}",
            "{kind: function_declarator, has: {field: declarator, kind: parenthesized_declarator, "
            "has: {kind: pointer_declarator, matches: variable}}}",
        ]
        if cpp:
            variable.append("{kind: reference_declarator, has: {matches: variable}}")
            variable.append("{kind: qualified_identifier, has: {field: name, matches: variable}}")
        utils.append(f"variable: {any_of(variable)}")
        # What the grammar cannot read can put a whole namespace into an ERROR node; see file_level().
        scopes = (
            "translation_unit",
            "declaration_list",
            "preproc_if",
            "preproc_ifdef",
            "preproc_else",
            "preproc_elif",
            "ERROR",
        )
        scope = of((*scopes, *(("template_declaration",) * cpp)))
        within = of(("compound_statement", "field_declaration_list"))
        # `extern` without a value only declares.
        declares = (
            "{all: [{has: {kind: storage_class_specifier, regex: '^extern$'}}, {not: {has: {kind: init_declarator}}}]}"
        )
        declaration = (
            f"kind: declaration, all: [{{{only_where(f'inside: {{any: [{scope}]}}')}}}, "
            f"{{not: {{any: [{declares}, {{inside: {{any: [{within}], stopBy: end}}}}]}}}}]"
        )
        # The name, the parent, then the walk up the tree. Each look upward costs the depth of the node, so only a
        # wanted name pays for one. Asked of every node first, a file of unclosed brackets takes many times as long.
        first = "{matches: variable}, {inside: {kind: declaration}}"
        if cpp and variables:  # from the `template` line on
            template = "{inside: {inside: {kind: template_declaration, pattern: $S}}}"
            top.append(f"{{all: [{first}, {{inside: {{{declaration}}}}}, {template}]}}")
        if variables:
            top.append(f"{{all: [{first}, {{inside: {{pattern: $S, {declaration}}}}}]}}")
        doc(lang, top, *utils)
    kt_name = "{any: [{kind: simple_identifier}, {kind: type_identifier}], matches: nm}"
    kotlin = [f"{{kind: {k}, has: {kt_name}}}" for k in KOTLIN_KINDS if k != "class_declaration"]
    # A property of the file, of an object or of a companion object, with the getter and setter on the lines below it.
    holders = "{any: [{kind: object_declaration}, {kind: companion_object}]}"
    scope = f"{{any: [{{kind: source_file}}, {{kind: class_body, inside: {holders}}}]}}"
    kt_property = (
        f"{{kind: property_declaration, has: {{kind: variable_declaration, has: {kt_name}}}, "
        f"{only_where(f'inside: {scope}')}}}"
    )
    accessors = of(("getter", "setter"))
    between = of(("getter", "setter", "line_comment", "multiline_comment"))
    after = f"{{any: [{accessors}], follows: {{all: [{kt_property}], stopBy: {{not: {{any: [{between}]}}}}}}}}"
    # A class whose primary constructor a comment or an annotation puts on the lines below its name is cut by the
    # grammar at the name, and then has neither constructor nor body; its own rule id lets spans() extend it over
    # them.
    whole = f"{{has: {{{of(('primary_constructor', 'class_body', 'enum_class_body'))}}}}}"
    kotlin.append(f"{{kind: class_declaration, has: {kt_name}, all: [{whole}]}}")
    cut = f"{{kind: class_declaration, has: {kt_name}, not: {whole}}}"
    doc("kotlin", kotlin)
    doc("kotlin", [cut], ident="kotlin-class")
    doc("kotlin", [kt_property, after], ident="kotlin-var")
    # The plug-ins' languages: their rule fragments are data, serialized by fragment().
    for lang, plugin in PLUGINS.items():
        found = by_name(plugin.by_name) + [fragment(f) for f in plugin.definitions]
        if found and plugin.definitions_preceded_by:
            found.append(preceded(found, plugin.definitions_preceded_by))
        if found:
            doc(lang, found)
        values = [fragment(f) for f in plugin.variables]
        if values and plugin.variables_preceded_by:
            values.append(preceded(values, plugin.variables_preceded_by))
        if values:
            doc(lang, values, ident=f"{lang}-var")
    return "\n---\n".join(docs)


def statement_rules(languages: set[str]) -> str:
    """The rules that find every top-level statement of `languages`: each direct child of the root node, by the kinds
    of TOP_LEVEL and the rules of SHAPED, and each direct member of a container kind of CONTAINERS, also when
    nested. The match is the statement itself, whose lines are printed whole. `inside` with `stopBy: neighbor`
    stops at the parent, so only direct children match. A container kind itself never matches, but for what SHAPED
    allows: a hit on its own opening or closing line is in no member and keeps the old behaviour. Where a grammar
    puts an intermediate node between a container and its members (INTERMEDIATE), the members are looked up through
    it. In TypeScript and TSX an `export_statement` that wraps a container is skipped too: its members inside the
    container are the statements."""
    docs = []
    for lang in sorted(languages):
        if lang not in TOP_LEVEL:
            continue
        root, kinds = TOP_LEVEL[lang]
        containers = CONTAINERS.get(lang, ())
        alts = ", ".join([*(f"{{kind: {k}}}" for k in kinds), *SHAPED.get(lang, ())])
        # Top-level statements: direct children of the root. In TypeScript and TSX an export_statement that wraps
        # a container is left out: the members inside the container are the statements, not the export around it.
        top = f"{{any: [{alts}], {only_where(f'inside: {{kind: {root}, stopBy: neighbor}}')}}}"
        if lang in ("typescript", "tsx") and "export_statement" in kinds:
            wrapped = ", ".join(f"{{kind: {k}}}" for k in containers)
            top = f"{{all: [{top}, {{not: {{kind: export_statement, has: {{any: [{wrapped}]}}}}}}]}}"
        docs.append(f"{{id: {lang}-statement, language: {lang}, rule: {top}}}")
        # Members of a container: direct children of a container kind, at any nesting depth. Where the grammar
        # puts an intermediate node between the container and its members, the members are children of that node.
        if containers:
            parents = ", ".join(f"{{kind: {k}}}" for k in containers)
            if lang in INTERMEDIATE:
                middle = INTERMEDIATE[lang]
                via = f"{{all: [{{kind: {middle}}}, {{inside: {{any: [{parents}], stopBy: neighbor}}}}]}}"
                parents = f"{parents}, {via}"
            docs.append(
                f"{{id: {lang}-statement-in, language: {lang}, "
                f"rule: {{any: [{alts}], {only_where(f'inside: {{any: [{parents}], stopBy: neighbor}}')}}}}}"
            )
    return "\n---\n".join(docs)


def error_rules(languages: set[str]) -> str:
    """The -error rules for `languages` alone: a node the grammar could not read (kind: ERROR), and, in the languages
    of MISSING_OK, a bracket it inserted as a zero-width token. That second form relies on ast-grep's pattern error
    recovery matching a MISSING token as an empty `}`, `)` or `]`; the tests of the warning fail when an upgrade
    changes that. The matches are split off in matches_of(), which is why the id ends in -error. Valid C and C++
    hold ERROR nodes often, from macros and the like, so their rule is emitted only where one is wanted."""
    missing = "{all: [{any: [{pattern: '}'}, {pattern: ')'}, {pattern: ']'}]}, {regex: '^$'}]}"
    docs = []
    for lang in sorted(languages):
        alts = ["{kind: ERROR}", *([missing] if lang in MISSING_OK else [])]
        docs.append(f"{{id: {lang}-error, language: {lang}, rule: {{any: [{', '.join(alts)}]}}}}")
    return "\n---\n".join(docs)


def root_rules(names: list[str]) -> str:
    """Rules for the root of each C and C++ file that holds one of `names` as a word: the files that the second search
    reads where ast-grep walks a folder. Their names come from the JSON output, which a file name cannot forge, unlike
    a status line.
    """
    # The root can be an ERROR node. Only ASCII ends a word here, so that no file is left out in which the second
    # search finds the name.
    words = "|".join(name_rx(name) for name in names).replace("'", "''")
    root = "[{kind: translation_unit}, {kind: ERROR, not: {inside: {regex: .}}}]"
    edge = "[^0-9A-Za-z_$]"
    word = f"(^|{edge})({words})($|{edge})"
    rule = f"rule: {{any: {root}, regex: '{word}'}}}}"
    return "".join(f"\n---\n{{id: {lang}-file, language: {lang}, {rule}" for lang in ("c", "cpp"))


def call_rules(names: list[str], languages: set[str] | None = None) -> str:
    """The rules that find each call whose callee's last name is one of `names`: for every language a rule for the
    call or `new` expression whose function, constructor or type ends in a name, in the style of rules(). `languages`
    limits the rules, as there. The match is the call expression, and $N is the callee's name node.
    """
    # Each name is checked against NAME before it lands in the YAML, and is escaped.
    rx = "^(?:r#)?(?:" + "|".join(re.escape(name) for name in names).replace("'", "''") + ")$"
    nm = f"nm: {{regex: '{rx}', pattern: $N}}"
    # A Java constructor's type is one node, also when qualified (`new Outer.Thing()`): its text ends in the name.
    last = f"last: {{regex: '(^|[.]){rx[1:]}', pattern: $N}}"
    docs: list[str] = []

    def doc(lang: str, alts: list[str], *utils: str) -> None:
        if languages is None or lang in languages:
            head = f"id: {lang}-call, language: {lang}, utils: {{{', '.join((nm, *utils))}}}"
            docs.append(f"{{{head}, rule: {{any: [{', '.join(alts)}]}}}}")

    plain = "{kind: identifier, matches: nm}"
    # A name at the end of a chain, by the kind of the chain and the field that holds the name.
    attribute = "{kind: attribute, has: {field: attribute, matches: nm}}"  # python: a.b.c
    member = "{kind: member_expression, has: {field: property, matches: nm}}"  # javascript and typescript
    selector = "{kind: selector_expression, has: {field: field, matches: nm}}"  # go: a.B
    field = "{kind: field_expression, has: {field: field, matches: nm}}"  # rust, C and C++: a.b, p->b
    scoped = "{kind: scoped_identifier, has: {field: name, matches: nm}}"  # rust: a::b
    # C++ nests a qualified or templated callee's last name (a::b::c, a::b<T>, a.b<T>): these utils recurse
    # through the name nodes down to the bare name, which $N captures, at any depth of ::.
    qualified = (
        "qualified: {kind: qualified_identifier, has: {field: name, any: [{matches: nm}, "
        "{matches: qualified}, {matches: template}]}}"
    )
    template = "template: {kind: template_function, has: {field: name, any: [{matches: nm}, {matches: qualified}]}}"
    method = "method: {kind: template_method, has: {field: name, matches: nm}}"  # C++: a.b<T>
    destructor = "{kind: destructor_name, has: {kind: identifier, matches: nm}}"  # C++: p->~B
    doc("python", [f"{{kind: call, has: {{field: function, any: [{plain}, {attribute}]}}}}"])
    # A JavaScript or TypeScript callee is looked for through what can stand around its name: parentheses, `!` and
    # `as`, and the operators that the TypeScript grammar puts there, which reads `await f<T>(x)`, `!f<T>(x)` and
    # `a + f<T>(x)` as calls of `await f`, `!f` and `a + f`.
    around = [
        "{kind: await_expression, has: {matches: callee}}",
        "{kind: unary_expression, has: {field: argument, matches: callee}}",
        "{kind: update_expression, has: {field: argument, matches: callee}}",
        "{kind: binary_expression, has: {field: right, matches: callee}}",
        "{kind: parenthesized_expression, has: {matches: callee}}",
    ]
    typed = ["non_null_expression", "as_expression", "satisfies_expression"]
    # TSX has no `<T>x`.
    for lang, kinds in (("javascript", []), ("typescript", [*typed, "type_assertion"]), ("tsx", typed)):
        through = around + [f"{{kind: {kind}, has: {{matches: callee}}}}" for kind in kinds]
        doc(
            lang,
            [
                "{kind: call_expression, has: {field: function, matches: callee}}",
                "{kind: new_expression, has: {field: constructor, matches: callee}}",
            ],
            f"callee: {{any: [{', '.join((plain, member, *through))}]}}",
        )
    doc("go", [f"{{kind: call_expression, has: {{field: function, any: [{plain}, {selector}]}}}}"])
    # Rust wraps a turbofished callee in a generic_function (b::<T>, a::b::<T>, a.b::<T>).
    generic = f"generic: {{kind: generic_function, has: {{field: function, any: [{plain}, {field}, {scoped}]}}}}"
    doc(
        "rust",
        [
            "{kind: call_expression, has: {field: function, any: ["
            + ", ".join((plain, field, scoped, "{matches: generic}"))
            + "]}}"
        ],
        generic,
    )
    doc(
        "java",
        [
            "{kind: method_invocation, has: {field: name, matches: nm}}",
            "{kind: object_creation_expression, has: {field: type, matches: created}}",
        ],
        last,
        "created: {any: [{matches: last}, {kind: generic_type, has: {matches: last}}]}",  # new Thing<>()
    )
    doc("c", [f"{{kind: call_expression, has: {{field: function, any: [{plain}, {field}]}}}}"])
    # In C++ the field of a call can also be a destructor name, whose text starts with ~, or a template method.
    field_cpp = (
        "{kind: field_expression, has: {field: field, any: [{matches: nm}, {matches: method}, " + destructor + "]}}"
    )
    # The type after `new`, which can be qualified and templated at any depth: new a::Thing<int>.
    made = (
        "made: {any: [{kind: type_identifier, matches: nm}, "
        "{kind: qualified_identifier, has: {field: name, matches: made}}, "
        "{kind: template_type, has: {field: name, matches: made}}, "
        # new struct Thing(), new class Thing()
        "{kind: struct_specifier, has: {field: name, matches: made}}, "
        "{kind: class_specifier, has: {field: name, matches: made}}]}"
    )
    doc(
        "cpp",
        [
            "{kind: call_expression, has: {field: function, any: ["
            + ", ".join((plain, field_cpp, "{matches: qualified}", "{matches: template}"))
            + "]}}",
            "{kind: new_expression, has: {field: type, matches: made}}",
        ],
        qualified,
        template,
        method,
        made,
    )
    # Kotlin reads `a.b()` as one call_expression around a navigation_expression; the name is in its last
    # navigation_suffix, and a plain call has the name as a direct child. Without a call_suffix it is no call.
    kt_name = "{kind: simple_identifier, matches: nm}"
    kt_plain = "{all: [{has: " + kt_name + "}, {not: {has: {kind: navigation_expression}}}]}"
    kt_member = "{has: {kind: navigation_expression, has: {kind: navigation_suffix, has: " + kt_name + "}}}"
    kt_rule = "{kind: call_expression, all: [{has: {kind: call_suffix}}, {any: [" + kt_plain + ", " + kt_member + "]}]}"
    doc("kotlin", [kt_rule])
    # In bash a call is a command, and its name is the callee.
    doc("bash", ["{kind: command, has: {field: name, matches: nm}}"])
    for lang, plugin in PLUGINS.items():
        if plugin.calls:
            doc(lang, [fragment(f) for f in plugin.calls])
    return "\n---\n".join(docs)


def rule_language(doc: str) -> str:
    """The language of one document of the rules."""
    m = re.search(r"language: (\w+)", doc)
    return m[1] if m else ""


# The kinds of a comment in the grammars that do not call it `comment`.
COMMENT_KINDS: dict[str, tuple[str, ...]] = {
    "rust": ("line_comment", "block_comment"),
    "java": ("line_comment", "block_comment"),
    "kotlin": ("line_comment", "multiline_comment"),
}
# A string with an f, t or b prefix runs code or holds bytes: no docstring, and nothing that --code leaves out.
NOT_PLAIN = "{kind: string, regex: '^[rR]?[fFtTbB]'}"
# A plain Python string that is the first statement of a module, class or function, and all of that statement: in
# `"doc", launch()` the statement runs code.
DOCSTRING = (
    f"{{kind: expression_statement, has: {{any: [{{kind: string, not: {NOT_PLAIN}}}, "
    f"{{kind: concatenated_string, not: {{has: {NOT_PLAIN}}}}}]}}, all: [{{not: {{has: {{not: {{any: ["
    "{kind: string}, {kind: concatenated_string}, {kind: comment}]}}}}], inside: {any: ["
    "{kind: module}, {kind: block, inside: {any: [{kind: function_definition}, {kind: class_definition}]}}]}, "
    "not: {follows: {not: {kind: comment}, stopBy: end}}}"
)


def comment_rules(languages: set[str]) -> str:
    """The rules for the comments of `languages`, and for the docstrings of Python."""
    docs = []
    for lang in sorted(languages):
        alts = [f"{{kind: {kind}}}" for kind in COMMENT_KINDS.get(lang, ("comment",))]
        alts += [DOCSTRING] if lang == "python" else []
        docs.append(f"{{id: {lang}-comment, language: {lang}, rule: {{any: [{', '.join(alts)}]}}}}")
    return "\n---\n".join(docs)


# Plug-ins: languages that a file describes. READDEF_LANGUAGES, and nothing else, says where: the absolute path of a
# TOML file or of a folder of them. Nothing of the searched repository is looked at, as a plug-in can name a grammar
# library, which is native code. A file is data, see docs/languages.md. One that cannot be used is left out and said
# in PLUGIN_ERRORS; without the variable this costs one environment lookup.

Plugin = namedtuple(
    "Plugin",
    "suffixes library symbol expando_char by_name definitions definitions_preceded_by variables "
    "variables_preceded_by calls",
)
PLUGINS: dict[str, Plugin] = {}
# The line of each plug-in that is not used, with the suffixes its file names: None when they cannot be read.
PLUGIN_ERRORS: list[tuple[str, frozenset[str] | None]] = []
# Per plug-in language: the pattern that captures the name node; the words its header starts with and what ends it;
# by suffix, the words before the name of a definition that names what the whole file is.
CAPTURE: dict[str, str] = {}


FILE_PATTERN: dict[str, re.Pattern[str]] = {}


def fragment(value: object) -> str:
    """A rule fragment of a plug-in as flow YAML. A string is written as a JSON string, which YAML reads as it is, so
    that no text of the file can end its own rule; load_plugin() has checked the keys and the shapes.
    """
    if isinstance(value, dict):
        return "{" + ", ".join(f"{k}: {fragment(v)}" for k, v in value.items()) + "}"
    if isinstance(value, list):
        return "[" + ", ".join(fragment(v) for v in value) + "]"
    return json.dumps(value)


def preceded(alts: list[str], spec: tuple[str, tuple[str, ...], str | None]) -> str:
    """What matches a node of `spec`'s kind before one of `alts`, with only its `between` kinds in between: a
    definition that starts at an annotation on a line of its own. A node whose text `spec`'s last part, a regex,
    matches is not that start.
    """
    kind, between, skip = spec
    stop = ", ".join(f"{{kind: {k}}}" for k in between)
    unless = f", not: {fragment({'regex': skip})}" if skip else ""
    return f"{{kind: {kind}{unless}, precedes: {{any: [{', '.join(alts)}], stopBy: {{not: {{any: [{stop}]}}}}}}}}"


same_build("4d157cd6681ee167")
