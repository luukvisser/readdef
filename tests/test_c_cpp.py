"""readdef: C and C++."""

import os
import signal
import subprocess
import sys

import pytest
from helpers import CHOSEN, DEFINES, READDEF, answer, block, readdef

WARNING = "readdef: the braces of this block do not match: it may be cut short or run too long\n"


# C and C++ that only the second search reads rightly, or that it must not make worse.
# case -> (file name, source, names, spans of the blocks)
HIDDEN = {
    "macro-after-the-parameters": ("a.cc", "void f() LOCKS_EXCLUDED(mu_) {\n  g();\n}\n", "f", [(1, 3)]),
    "the-same-in-a-header": ("a.h", "void f() LOCKS_EXCLUDED(mu_) {\n  g();\n}\n", "f", [(1, 3)]),
    "macro-before-a-name": (
        "a.h",
        "template <typename S,\n          FMT_ENABLE_IF(N<S>::value)>\nFMT_INLINE f(const S&) : s(S()) {\n  g();\n}\n",
        "f",
        [(1, 5)],
    ),
    "statement-macro-in-the-body": (
        "a.cc",
        "int f() {\n  FMT_TRY {\n    g();\n  }\n  FMT_CATCH(const E&) {}\n  return 0;\n}\n",
        "f",
        [(1, 7)],
    ),
    "a-brace-in-each-branch": (
        "a.c",
        "int f(int a) {\n#if X\n  if (a) {\n#else\n  if (!a) {\n#endif\n    g();\n  }\n  return 0;\n}\n"
        "int h(void) { return 0; }\n",
        "f",
        [(1, 10)],
    ),
    "a-brace-under-if-0": ("a.c", "int f(void) {\n#if 0\n  if (a) {\n#endif\n  return 0;\n}\n", "f", [(1, 6)]),
    "a-brace-in-a-define": ("a.c", "int f(void) {\n#define OPEN {\n  return 0;\n}\n", "f", [(1, 4)]),
    "a-brace-in-a-continued-define": (
        "a.cc",
        "#define OPEN(x) \\\n  if (x) {\nvoid f() LOCKS_EXCLUDED(mu_) {\n}\n",
        "f",
        [(3, 4)],
    ),
    "a-brace-in-a-continued-define-in-a-body": (
        "a.cc",
        "void f() LOCKS_EXCLUDED(mu_) {\n#define CLOSE \\\n  }\n  g();\n}\n",
        "f",
        [(1, 5)],
    ),
    "a-comment-that-goes-on-after-a-define": (
        "a.cc",
        "#define Y 1 /* a comment that\n   goes on: } ) { ( */\nvoid f() LOCKS_EXCLUDED(mu_) {\n}\n",
        "f",
        [(3, 4)],
    ),
    "braces-in-comments-and-literals": (
        "a.cc",
        'int f() {\n  // }\n  const char* s = "{";\n  return \'{\' + 1\'000 + R"(})"[0];\n}\n',
        "f",
        [(1, 5)],
    ),
    "macro-alone-on-the-line-before": ("a.h", "MY_INLINE\nvoid f() LOCKS_EXCLUDED(mu_) {\n}\n", "f", [(1, 3)]),
    "union-with-a-macro": ("a.h", "union EXPORT U {\n  int x;\n};\n", "U", [(1, 3)]),
    "enum-class-with-a-macro": ("a.h", "enum class EXPORT E {\n  kA,\n};\n", "E", [(1, 3)]),
    "pure-virtual-in-a-class-with-a-macro": (
        "a.h",
        "class LEVELDB_EXPORT Cache {\n public:\n  virtual void* Value(Handle* handle) = 0;\n};\n",
        "Value",
        [(3, 3)],
    ),
    "only-in-the-else-branch": (
        "a.c",
        "#ifdef A\nint f(void) { return 1; }\n#else\nint g(void) {\n  return 2;\n}\n#endif\n",
        "g",
        [(4, 6)],
    ),
    "a-header-in-each-branch": (
        "a.c",
        "#ifdef A\nint f(int a) {\n#else\nint f(long a) {\n#endif\n  return 0;\n}\n",
        "f",
        [(2, 7)],
    ),
    "the-same-name-twice": (
        "a.cc",
        "struct A {\n  void f() LOCKS_EXCLUDED(a) {\n  }\n};\nstruct B {\n  void f() LOCKS_EXCLUDED(b) {\n  }\n};\n",
        "f",
        [(2, 3), (6, 7)],
    ),
    "after-a-string-over-several-lines": (
        "a.cc",
        'const char* s = "a\\\nb\\\nc";\nvoid f() LOCKS_EXCLUDED(mu_) {\n}\n',
        "f",
        [(4, 5)],
    ),
    "deleted-member-template": ("a.h", "struct S {\n  template <class T>\n  void d(T) = delete;\n};\n", "d", [(2, 3)]),
    "typedef-named-as-its-struct": ("a.c", "typedef struct foo {\n  int x;\n} foo;\n", "foo", [(1, 3)]),
    "typedef-with-the-name-below": ("a.c", "typedef struct foo {\n  int x;\n}\nfoo;\n", "foo", [(1, 4)]),
    "macro-before-a-constructor-name": (
        "a.h",
        "class A {\n  constexpr FMT_INLINE A(const S<N>& s)\n      : d(1),\n        v(s.args) {}\n};\n",
        "A,A::A",
        [(1, 5), (2, 4)],
    ),
    "macros-and-a-comment-before": ("a.cc", "MY_EXPORT\n// why\nint f() {\n  return 0;\n}\n", "f", [(1, 5)]),
    "an-unreadable-part-stays-alone": (
        "a.cc",
        'TEST(a, b) {\n  EXPECT(EXPECT_THROW(throw 1, err), "");\n  EXPECT(\n'
        '      EXPECT_THROW(throw err("a"), err, "b"), "");\n}\nTEST(a, c) {\n  int n = 0;\n}\n',
        "TEST",
        [(1, 5), (6, 8)],
    ),
    "a-class-before-is-not-taken": (
        "a.h",
        "class EXPORT store {\n  }\n  void clear() {\n    a();\n  }\n",
        "clear",
        [(3, 5)],
    ),
    "a-class-before-a-function-is-not-its-start": (
        "a.cc",
        "template <typename T> struct s : view {\n  if (t.f()) {\n}\n}  // namespace detail\n"
        "inline void p(FILE* out) {\n}\n",
        "p",
        [(5, 6)],
    ),
    "a-stub-in-one-branch": (
        "a.c",
        "#ifndef BG\nint f(int a) NOT_REACHED\n#else\nint\nf(int a) {\n}\n#endif\ng(void) {\n",
        "f",
        [(4, 6)],
    ),
    "crlf": ("a.cc", "void f() LOCKS_EXCLUDED(mu_) {\r\n  g();\r\n}\r\n", "f", [(1, 3)]),
    "other-line-breaks": ("a.cc", "int x;\f\nvoid f() LOCKS_EXCLUDED(mu_) {\n  g();\x0b\x1c\n}\n", "f", [(2, 4)]),
    "byte-order-mark": ("a.cc", "\ufeffvoid f() LOCKS_EXCLUDED(mu_) {\n  g();\n}\n", "f", [(1, 3)]),
    "if-without-endif": ("a.cc", "#if X\nvoid f() LOCKS_EXCLUDED(mu_) {\n  g();\n}\n", "f", [(2, 4)]),
    "endif-without-if": ("a.cc", "#endif\n#else\nvoid f() LOCKS_EXCLUDED(mu_) {\n  g();\n}\n", "f", [(3, 5)]),
    "an-if-closed-in-the-first-column": (
        "a.c",
        "int f(int a) {\nif (a) {\n  g();\n}\nreturn 0;\n}\nint h(void) { return 0; }\n",
        "f",
        [(1, 6)],
    ),
    "a-class-that-the-second-search-cuts": (
        "a.h",
        "template <typename K>\nclass set\n{\n#ifdef X\n  auto\n  -> decltype(t.f(x), void(), true)\n"
        "  { return t.f(x); }\n  { return t.g(x); }\n};\n",
        "set",
        [(1, 9)],
    ),
    "an-else-after-the-body-closed": (
        "a.cc",
        "int f(void) {\n#ifdef A\n  return 1;\n}\n#else\n  return 2;\n}\n#endif\nint g() { return 1; }\n",
        "f",
        [(1, 7)],
    ),
    "an-else-with-the-rest-of-the-body": (
        "a.c",
        "int f(void) {\n#ifdef A\n  return 1;\n}\n#else\n  g();\n  return 2;\n}\n#endif\n",
        "f",
        [(1, 8)],
    ),
    "macros-and-attributes-before-a-constructor": (
        "a.h",
        "BEGIN_NAMESPACE\n  class A\n  {\n    __attribute__((x))\n    X_CONSTEXPR\n      __attribute__((x))\n"
        "      X_CONSTEXPR\n      A(const A<T>&) X_NOEXCEPT { }\n#endif\n",
        "A",
        [(4, 8)],
    ),
    "an-access-label-is-not-the-start": (
        "a.h",
        "class R\n    {\n  G_CONSTEXPR reverse_iterator&\n  operator++()\n  operator--()\n  {\n    private:\n"
        "  template<typename T>\n    p(T* a)\n    { return a; }\n",
        "p",
        [(8, 10)],
    ),
    "the-part-before-is-not-the-start": (
        "a.h",
        "template <typename T> struct s : view {\n}  // namespace detail\ninline void p(FILE* f) {\n}\n",
        "p",
        [(3, 4)],
    ),
    "a-raw-string-mark-at-the-end-of-a-name": (
        "a.cc",
        '#include <inttypes.h>\nvoid a(void) { printf("%"PRIuPTR"(", b); }\nvoid f() LOCKS_EXCLUDED(mu_) {\n'
        "  g();\n}\n#define M(x) do { \\\n /* c */ \\\n f(x); } while (0)\n",
        "f,M",
        [(3, 5), (6, 8)],
    ),
    "c-has-no-raw-strings": (
        "a.c",
        '#define R "x"\nchar *s = R"(";\n#define M(x) do { \\\n /* c */ \\\n f(x); } while (0)\n',
        "M",
        [(3, 5)],
    ),
    "a-digit-separator-beside-a-brace": ("a.cc", "int f() {\n  g(1'000, '{');\n}\n", "f", [(1, 3)]),
    "a-define-with-crlf": (
        "a.c",
        "#define M(x) do { \\\r\n  /* c */ \\\r\n  f(x); } while (0)\r\nint y;\r\n",
        "M",
        [(1, 3)],
    ),
    "a-type-that-has-a-constructor-in-each-branch": (
        "a.h",
        "union EXPORT K {\n public:\n#ifdef A\n  K(int a) {}\n#else\n  K(long a) {}\n#endif\n  int z;\n};\n",
        "K,K::K",
        [(1, 9), (4, 4), (6, 6)],
    ),
    "a-brace-of-the-definition-before-on-the-first-line": (
        "a.c",
        "int g() {\n} void f(long a) {\n  h(a);\n}\n",
        "f",
        [(2, 4)],
    ),
    "a-define-that-the-file-ends-in": ("a.c", "#define M \\\n", "M", [(1, 1)]),
    "two-macros-behind-the-parameters": (
        "a.cc",
        "void f() LOCKS_REQUIRED(mu_) NO_ANALYSIS {\n  g();\n}\n",
        "f",
        [(1, 3)],
    ),
    "a-macro-before-a-return-type": ("a.cc", "auto f(int x) LOCKS_EXCLUDED(m) -> int {\n}\n", "f", [(1, 2)]),
    "a-macro-before-an-initialiser": ("a.cc", "A::A(int x) LOCKS_EXCLUDED(m) : x_(x) {\n}\n", "A", [(1, 2)]),
    "a-macro-behind-const": ("a.cc", "void A::f() const LOCKS_EXCLUDED(m) {\n}\n", "f", [(1, 2)]),
    "a-macro-behind-an-access-label": (
        "a.cc",
        "class A {\n public:\n  ABSL_X(a) ::ns::T f() {}\n};\n",
        "f",
        [(3, 3)],
    ),
    "a-macro-before-a-qualified-return-type": (
        "a.h",
        "ABSL_X(a) ::std::string\nf(int x) {\n  return {};\n}\n",
        "f",
        [(1, 4)],
    ),
    "a-macro-before-a-semicolon": (
        "a.c",
        "class A {\n  void g() LOCKS_REQUIRED(mu_);\n  void h() LOCKS_REQUIRED(mu_);\n  void f() {\n  }\n};\n",
        "f",
        [(4, 5)],
    ),
    "a-class-end-before-unreadable-code": (
        "a.h",
        "class UniversalPrinter {\n  static void Print(const T& value, ::std::ostream* os) {\n  }\n"
        "  GTEST_DISABLE_MSC_WARNINGS_POP_()\n};\nclass UniversalPrinter<Any> {\n    }\ntemplate <typename T>\n"
        "  return ss.str();\n}  // namespace testing\n",
        "UniversalPrinter",
        [(1, 5), (6, 7)],
    ),
    "a-definition-that-only-the-first-search-sees": (
        "a.cc",
        "void f() LOCKS_EXCLUDED(m) {\n}\n#ifdef A\n#else\nint f(int x) { return x; }\n#endif\n",
        "f",
        [(1, 2), (5, 5)],
    ),
    "braces-that-match-only-with-every-branch": (
        "a.c",
        "int f(int a) {\n  if (a) {\n#ifdef A\n    g();\n#else\n    h();\n  }\n#endif\n}\n",
        "f",
        [(1, 9)],
    ),
}


@pytest.mark.parametrize("case", HIDDEN)
def test_c_and_cpp_that_the_grammar_cannot_read_is_printed_whole_and_once(tmp_path, case):
    file, source, names, spans = HIDDEN[case]
    (tmp_path / file).write_bytes(source.encode())
    done = readdef(names, file, cwd=tmp_path)
    expected = "".join(block(file, source.replace("\r\n", "\n"), *span) for span in spans)
    assert (done.returncode, done.stdout, done.stderr) == (0, expected, "")


def test_a_macro_call_with_a_body_in_a_c_file_is_no_definition(tmp_path):
    (tmp_path / "a.c").write_text("TEST_BEGIN(test_a) {\n  g();\n}\n")
    assert answer("TEST_BEGIN", "a.c", cwd=tmp_path) == (1, "readdef: not found: TEST_BEGIN; the word is at a.c:1\n")


def test_a_method_after_a_broken_class_is_not_printed_as_the_class_it_names(tmp_path):
    source = "class Limiter {\nvoid Env::Run(\n    void (*f)(void* a),\n    void* a) {\n  g();\n}\n"
    (tmp_path / "a.cc").write_text(source)
    assert answer("Env", "a.cc", cwd=tmp_path) == (
        1,
        "readdef: not found: Env; the word is at a.cc:2; may be hidden by a syntax error in a.cc near line 1\n",
    )


@pytest.mark.parametrize(
    ("file", "source", "name"),
    [
        ("a.h", "class dll D2 : public Base {\n public:\n  int x;\n};\n", "D2"),
        ("a.h", "struct dll S {\n  int x;\n};\n", "S"),
        ("a.c", "struct dll S {\n  int x;\n};\n", "S"),
        ("a.cc", "template <> int spec<int>(int a) {\n  return a;\n}\n", "spec"),
        ("a.cc", "template <> int K<int>::mem<int>() {\n  return 1;\n}\n", "mem"),
        ("a.cc", "int f [[gnu::pure]] (int a) {\n  return a;\n}\n", "f"),
        ("a.c", "typedef int t [[a]];\n", "t"),
        ("a.c", "int **pp(int a) {\n  return 0;\n}\n", "pp"),
    ],
    ids=["class-base", "struct", "c-struct", "specialization", "member-template", "attributed", "c23", "**"],
)
def test_a_rarer_c_or_cpp_form_is_found(tmp_path, file, source, name):
    # Lowercase macros and forms that only the first search, or both, can read.
    (tmp_path / file).write_text(source)
    done = readdef(name, file, cwd=tmp_path)
    assert (done.returncode, done.stdout, done.stderr) == (0, block(file, source, 1, source.count("\n")), "")


def test_a_scope_is_no_name_of_what_is_defined_in_it(tmp_path):
    (tmp_path / "a.cc").write_text("int ns::Foo<int>::bar() {\n  return 0;\n}\n")
    code, said = answer("ns,Foo,bar", "a.cc", cwd=tmp_path)
    missing = "".join("readdef: not found: %s; the word is at a.cc:1\n" % name for name in ("ns", "Foo"))
    assert (code, said) == (0, missing + block("a.cc", (tmp_path / "a.cc").read_text(), 1, 3))


@pytest.mark.parametrize("file", ["a.c", "a.h"])
def test_a_define_with_a_comment_in_it_ends_where_the_preprocessor_ends_it(tmp_path, file):
    (tmp_path / file).write_text(DEFINES)
    done = readdef("A,B,C,D", file, cwd=tmp_path)
    expected = "".join(block(file, DEFINES, *span) for span in ((1, 5), (6, 9), (10, 11), (12, 12)))
    assert (done.returncode, done.stdout, done.stderr) == (0, expected, "")


def test_a_listed_define_with_a_comment_has_its_whole_span(tmp_path):
    (tmp_path / "many").mkdir()
    files = ["many/a%03d.h" % n for n in range(101)]  # 505 lines, of which the first 250 are printed
    for file in files:
        (tmp_path / file).write_text(DEFINES)
    done = readdef("A", "many", cwd=tmp_path)
    message = (
        "readdef: A: 51 of 101 definitions, 255 lines, source not printed (first 50 listed); name a file to see it\n"
    )
    assert done.stdout.startswith(message)
    assert done.stdout.endswith("".join("== %s:1-5\n" % file for file in files[50:100]))


@pytest.mark.parametrize("case", CHOSEN)
def test_the_end_of_a_block_where_the_two_searches_differ(tmp_path, case):
    file, source, name, spans, warned = CHOSEN[case]
    (tmp_path / file).write_text(source)
    done = readdef(name, file, cwd=tmp_path)
    blocks = [block(file, source, *span) for span in spans]
    if warned:
        blocks[0] = blocks[0].replace("\n", "\n" + WARNING, 1)
    assert (done.returncode, done.stdout, done.stderr) == (0, "".join(blocks), "")


def test_a_comment_above_keeps_the_warning_about_the_end_of_a_block(tmp_path):
    file, source, name, [(_, last)], _ = CHOSEN["an end that the searches disagree on"]
    (tmp_path / file).write_text("// about\n" + source)
    head, lines = block(file, "// about\n" + source, 1, last + 1).split("\n", 1)
    assert answer(name, file, cwd=tmp_path) == (0, head + "\n" + WARNING + lines)


@pytest.mark.parametrize("above", ["", "// about\n"])
def test_a_block_whose_braces_do_not_match_says_so_beside_it(tmp_path, above):
    # `if FMT_CONSTEXPR20 (x) {` is read as neither grammar reads it: the class swallows the method.
    source = above + (
        "class store {\n public:\n  template <typename T> void push_back(const T& arg) {\n"
        "    if FMT_CONSTEXPR20 (need_copy<T>::value) {\n      emplace(arg);\n    } else {\n      emplace(arg);\n"
        "    }\n  }\n\n  void clear() {\n    data_.clear();\n  }\n};\n"
    )
    (tmp_path / "a.h").write_text(source)
    done = readdef("clear", "a.h", cwd=tmp_path)
    head, lines = block("a.h", source, 1, source.count("\n") - 1).split("\n", 1)
    assert (done.returncode, done.stdout, done.stderr) == (0, head + "\n" + WARNING + lines, "")


def limited(*args, cwd):
    """readdef with 2 GB of address space for it and for each ast-grep it starts, all of them killed after 60 s."""
    resource = pytest.importorskip("resource")  # Unix only

    proc = subprocess.Popen(
        [sys.executable, "-I", str(READDEF), *args],
        cwd=cwd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=True,
    )
    try:
        resource.prlimit(proc.pid, resource.RLIMIT_AS, (2 * 10**9, 2 * 10**9))  # its ast-grep inherits this
        return proc.communicate(timeout=60)
    finally:
        if proc.poll() is None:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.communicate()


# ast-grep takes over 2 GB for 1 MB of `A(`, so the files are 100 KB: far enough to tell a time that is not linear.
@pytest.mark.skipif(sys.platform != "linux", reason="needs Linux's memory limit for a running process")
@pytest.mark.parametrize(
    "noise",
    ["A(", "(", '"', "'", "/*", "//\\\n", 'R"(', "#if X\n", "#if X\n#else\n", '"\\', "A (\n", "x\\\n", "}\n"],
)
def test_a_big_odd_c_file_is_searched_in_linear_time(tmp_path, noise):
    source = "int plain(void) { return 0; }\n" + noise * (100_000 // len(noise))
    (tmp_path / "a.c").write_text(source)
    out, err = limited("plain", "a.c", cwd=tmp_path)
    assert "1:int plain(void) { return 0; }\n" in out, err


def test_a_defaulted_member_of_a_class_with_a_macro_is_found(tmp_path):
    # An operator has no plain name to ask for, so a pattern is the only way to it. The macro in the class
    # declaration breaks the grammar's read of the class, and only the rule for `= default` still finds the member.
    source = "class EXPORT S {\n public:\n  S& operator=(const S&) = default;\n  int x;\n};\n"
    (tmp_path / "a.h").write_text(source)
    assert answer("operator*", "a.h", cwd=tmp_path) == (0, block("a.h", source, 3, 3))


def test_a_pattern_finds_an_operator_whose_captured_name_holds_its_signature(tmp_path):
    # The pattern's regex matches the whole function declarator, so the captured name holds the parameters and
    # their `::`; the lookup must read the request as the name it is, not split it at the separators.
    source = (
        "#include <string>\n"
        "struct S {\n"
        "  bool operator()(const std::string& a, const std::string& b) const {\n"
        "    return a < b;\n"
        "  }\n"
        "};\n"
    )
    (tmp_path / "a.cc").write_text(source)
    assert answer("operator*", "a.cc", cwd=tmp_path) == (0, block("a.cc", source, 3, 5))


def test_a_pattern_query_over_broken_code_does_not_fail_on_an_invalid_regex(tmp_path):
    # The captured names hold parentheses; the not-found hints match words of the code across punctuation, and
    # a word with an unbalanced bracket made an invalid regex in rules(), which failed the whole query.
    source = (
        "  void operator()(typename basic_format_arg<context>::handle h) {\n"
        "  void operator()(typename basic_format_arg<buffered_context<Char>>::handle) {\n"
        "  }\n"
    )
    (tmp_path / "a.cc").write_text(source)
    done = readdef("operator*", "a.cc", cwd=tmp_path)
    assert done.returncode in (0, 1), done.stdout
    assert "Cannot parse rule" not in done.stdout + done.stderr


def test_a_pattern_finds_a_conversion_operator_whole(tmp_path):
    # A conversion operator has an operator_cast declarator, which holds no name node: the whole declarator is
    # its name, so a pattern over names finds it and a plain name does not.
    source = (
        "struct S {\n"
        "  inline explicit operator bool() const noexcept {\n"
        "    return true;\n"
        "  }\n"
        "  template <typename T> constexpr explicit operator T() const noexcept { return T(); }\n"
        "  operator const char*() const {\n"
        '    return "x";\n'
        "  }\n"
        "};\n"
    )
    (tmp_path / "a.cc").write_text(source)
    assert answer("operator*", "a.cc", cwd=tmp_path) == (
        0,
        block("a.cc", source, 2, 4) + block("a.cc", source, 5, 5) + block("a.cc", source, 6, 8),
    )
