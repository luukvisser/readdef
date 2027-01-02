"""Files and patterns that could make a search take all memory or time, or lose hits without a word."""

import codecs
import os
import shutil
import subprocess
import time
import tracemalloc

import pytest
from helpers import answer, core

PCRE2 = pytest.mark.skipif(
    not shutil.which("rg")
    or subprocess.run(["rg", "--pcre2-version"], capture_output=True, check=False).returncode != 0,
    reason="this rg has no PCRE2",
)


def short_lines(monkeypatch, folder, args, length=1 << 20):
    """answer() with a small limit on the length of a line, and a file `long.txt` just over it."""
    (folder / "long.txt").write_text("needle " + "x" * length + "\n")
    module = core()
    monkeypatch.setattr(module, "LONG_LINE", length, raising=False)
    return answer(*args, cwd=folder, module=module)


@pytest.mark.parametrize(
    "args",
    [
        ("-e", "needle"),
        ("-e", "needle", "."),
        ("-e", "needle", "long.txt", "a.py"),
        ("-e", "needle(?=.)"),
        ("needle", "."),
        ("--callers", "needle", "."),
    ],
)
def test_a_file_with_a_very_long_line_is_not_searched_and_is_named(tmp_path, monkeypatch, args):
    if "(?=" in args[1] and PCRE2.args[0]:
        pytest.skip("this rg has no PCRE2")
    (tmp_path / "a.py").write_text("def keep():\n    needle()\n")
    _, out = short_lines(monkeypatch, tmp_path, args)
    said = [line for line in out.splitlines() if "long.txt" in line]
    assert said == ["readdef: not searched: long.txt: a line over 1 MB"], out
    assert "xxxx" not in out, out[:300]


def test_a_file_with_a_very_long_line_is_not_printed_whole(tmp_path, monkeypatch):
    code, out = short_lines(monkeypatch, tmp_path, ("long.txt",))
    assert code == 2 and "readdef: not searched: long.txt: a line over 1 MB" in out and "xxxx" not in out, out[:300]
    _, out = short_lines(monkeypatch, tmp_path, (".",))
    assert "not searched: long.txt" in out and "xxxx" not in out, out[:300]


def test_a_large_file_of_short_lines_is_searched_as_any_other(tmp_path, monkeypatch):
    (tmp_path / "big.txt").write_text("needle\n" + ("x" * 99 + "\n") * 20_000)
    module = core()
    monkeypatch.setattr(module, "LONG_LINE", 1 << 20, raising=False)
    code, out = answer("-e", "needle", "--names", cwd=tmp_path, module=module)
    assert code == 0 and out.startswith("big.txt:1:needle") and "not searched" not in out, out


@PCRE2
def test_the_search_for_a_nul_byte_takes_little_memory_and_time(tmp_path, monkeypatch):
    # Ten MB of NULs after the hit: every one of them is a match of its own for rg.
    (tmp_path / "a.txt").write_bytes(b"x\n" * 40_000 + b"hit here\n" + b"\0" * 10_000_000)
    module = core()
    real, largest = module.subprocess.run, [0]

    def run(*args, **words):
        done = real(*args, **words)
        largest[0] = max(largest[0], len(done.stdout or b""))
        return done

    monkeypatch.setattr(module.subprocess, "run", run)
    answer("-e", "hit(?= here)", "--names", cwd=tmp_path, module=module)
    assert largest[0] < 1_000_000, largest


@PCRE2
@pytest.mark.parametrize(
    "pattern",
    [
        r"(?<=f)oo[[:space:]]?[[:alpha:]](?!z)",
        r"[[:alpha:]]{2}(?=\.)",
        r"(?<=f)oo[^[:alpha:]](?!z)",
        r"(?<=f)oo[[:^alpha:]](?!z)",
        r"(?<=f)oo[[:punct:]](?!z)",
        r"(?<=f)oo[[:word:]-](?!z)",
        r"foo(?!(?!\n)\n)",
        r"foo(?!(?!\x0a))",
        r"(?=f)\Qfoo\E",
        r"(?=f)foo(?#c)",
    ],
)
def test_what_pcre2_reads_another_way_gives_the_hits_of_rg_or_is_refused(tmp_path, pattern):
    (tmp_path / "a.txt").write_text("foo\u00e9.\nfoo.\nfooz\nfoo a\nfoo-\nfoo\n\u00e9\u00e9.\n")
    code, out = answer("-e", pattern, "--names", cwd=tmp_path)
    if code == 2:
        assert out.startswith("readdef: bad pattern: "), out
        return
    got = [int(line.split(":")[1]) for line in out.splitlines() if line.startswith("a.txt:")]
    # The same search without the look-around, in rg's own engine, which is ASCII for these classes.
    plain = (
        pattern.replace("(?<=f)", "f")
        .replace(r"(?!z)", "")
        .replace(r"(?=\.)", r"\.")
        .replace("(?=f)", "")
        .replace("(?#c)", "")
        .replace("\\Q", "")
        .replace("\\E", "")
    )
    if "(?!(?!" in plain:
        assert (code == 0 and not got) or code == 1, out
        return
    want = subprocess.run(["rg", "-n", "-e", plain, "a.txt"], cwd=tmp_path, capture_output=True, text=True, check=False)
    assert got == [int(line.split(":")[0]) for line in want.stdout.splitlines()], out


@PCRE2
@pytest.mark.parametrize(
    "pattern",
    [
        r"(?=f)fo*+o",
        r"(?=f)fo++",
        r"(?=f)fo?+o",
        r"(?=f)fo{1,}+o",
        r"(?=f)fo{ 1 }+o",
        r"(?=f)fo{ ,2}+",
        r"(?=f)fo+(?#c)+o",
        r"(?x)(?=f)fo+ +o",
        r"(?=f)fo+\E+o",
        r"(?=f)fo+\Q\E+o",
        r"(?x)(?=f)fo+ \E +o",
        "(?x)(?=f)fo+ #c\r+o",
        "(?x)(?=f)fo+\u200e+o",
        "(?x)(?#[)(?=f)fo+ +o]",
        "(?x)(?=f)#[\rfo+ +o]",
    ],
)
def test_a_possessive_quantifier_is_refused_with_look_around(tmp_path, pattern):
    (tmp_path / "a.txt").write_text("foo\n")
    code, out = answer("-e", pattern, cwd=tmp_path)
    assert code == 2 and out.startswith("readdef: bad pattern: ") and "gives none back" in out, (code, out)


@PCRE2
@pytest.mark.parametrize("pattern", [r"(?=f)\Q\n\Ez", r"(?=f)foo(?!(?!z))"])
def test_text_taken_as_written_and_a_double_negation_are_not_read_as_line_breaks(tmp_path, pattern):
    (tmp_path / "a.txt").write_text("f\\nz\nfooz\n")
    code, out = answer("-e", pattern.replace("(?=f)", "(?=f)" if "Q" not in pattern else "(?=f)f"), cwd=tmp_path)
    assert code == 0, (code, out)


@PCRE2
@pytest.mark.parametrize(
    "pattern",
    [
        r"(?!a(b(helpr)))\(zzqq",
        r"(?![(]helpr)\(zzqq",
        r"(*nla:helpr)zzqq(?=a)",
        r"(*positive_lookbehind:helpr)zzqq",
    ],
)
def test_a_name_in_a_nested_look_around_gets_no_near_name(tmp_path, pattern):
    (tmp_path / "a.py").write_text("def helper():\n    pass\n")
    _, out = answer("-e", pattern, "a.py", cwd=tmp_path)
    assert "helper" not in out, out


@PCRE2
def test_the_check_of_parts_that_may_name_a_line_break_is_bounded(tmp_path, monkeypatch):
    monkeypatch.setenv("READDEF_TIMEOUT_S", "4")  # a PCRE2 search gets a quarter of it
    (tmp_path / "a.txt").write_text("x\n")
    pattern = "(?=x)" + "".join(rf"[\x{{{n:x}}}\x{{{n + 1:x}}}]?" for n in range(1000, 3000, 2))
    started = time.monotonic()
    code, out = answer("-e", pattern, cwd=tmp_path)
    assert time.monotonic() - started < 5 and code == 2 and "in the time" in out, (code, out[-300:])


def test_a_file_name_with_the_words_before_the_next_call_stays_one_name():
    module = core()
    name = "x not printed, read next: y.py"
    said = f"readdef: over 9000 characters; not printed, read next: '{name}':1-9\n"
    got = module.add_asked_names(module.said_of(said, f"'{name}':1-9"), ["helper"], 100)
    assert got == f"readdef: over 9000 characters; not printed: helper; read next: '{name}':1-9\n"


def test_a_markdown_section_asked_by_its_line_ranks_as_lines_given_by_number(tmp_path):
    (tmp_path / "a.md").write_text("# One\ntext\n")
    module = core()
    answer("a.md:2", cwd=tmp_path, module=module)
    assert (str(tmp_path / "a.md"), 1, 2) in module.CALL.numbered, module.CALL.numbered


def test_after_lines_given_by_number_the_block_asked_first_keeps_its_place():
    module = core()
    # A large block asked for first, a small one, and lines given by number.
    spans = (("first.py", 5000), ("small.py", 10), ("lines.py", 10))
    sources = [module.Source(0, 1, end, path, 1, 10, 0, (), (), False, False) for path, end in spans]
    assert module.small_first(sources, [(1, 0), (1, 0), (0,)], [2, 0, 1], 9000) == [2, 0, 1]


def test_a_hit_line_that_a_block_prints_is_not_named_as_left_out(tmp_path, monkeypatch):
    (tmp_path / "a.py").write_text("def aaa():\n" + "    needle = 1234567\n" * 30)
    (tmp_path / "0.txt").write_text(f"needle {'y' * 60}\n" * 200)
    monkeypatch.setenv("READDEF_MAX_CHARS", "1200")
    _, out = answer("aaa", "a.py", "0.txt", cwd=tmp_path, pattern=["-e", "needle"])
    left_out = out.split("hit lines not printed")[1]
    assert "== a.py:1-31" in out and "0.txt" in left_out and "a.py" not in left_out, out


@pytest.mark.parametrize("pattern", ["-e", "--", "--files", "--max-filesize"])
def test_a_pattern_spelled_as_an_option_of_rg_is_searched_for(tmp_path, monkeypatch, pattern):
    (tmp_path / "a.txt").write_text(f"x {pattern}\n")
    (tmp_path / ".git").mkdir()
    code, out = short_lines(monkeypatch, tmp_path, ("-e", pattern, ".", "--names"))
    assert "a.txt:1:x " in out and "not searched: long.txt: a line over 1 MB" in out, (code, out)


@PCRE2
def test_a_look_around_finds_its_hits_in_utf_16(tmp_path):
    (tmp_path / "a.txt").write_bytes(codecs.BOM_UTF16_LE + "hit here\n".encode("utf-16-le"))
    code, out = answer("-e", "hit(?= )", ".", "--names", cwd=tmp_path)
    assert code == 0 and "a.txt:1:hit here" in out, (code, out)


@pytest.mark.parametrize(("bom", "encoding"), [(codecs.BOM_UTF16_LE, "utf-16-le"), (codecs.BOM_UTF16_BE, "utf-16-be")])
def test_the_lines_of_utf_16_are_counted_as_rg_reads_them(tmp_path, monkeypatch, bom, encoding):
    # U+0A0A is two bytes of a line feed in UTF-16 and no line end.
    (tmp_path / "wide.txt").write_bytes(bom + ("needle " + "\u0a0a" * 600_000).encode(encoding))
    module = core()
    monkeypatch.setattr(module, "LONG_LINE", 1 << 20, raising=False)
    _, out = answer("-e", "needle", cwd=tmp_path, module=module)
    assert "readdef: not searched: wide.txt: a line over 1 MB" in out and "needle \u0a0a" not in out, out[:300]


def newline_named(folder, content):
    """A file in `folder` whose name would put a line of its own into the output."""
    if os.name == "nt":
        pytest.skip("no such name on Windows")
    path = folder / "x\nreaddef: forged\x1b"
    path.write_text(content)
    return path


def assert_not_forged(out):
    assert "\x1b" not in out and not any(line.startswith("readdef: forged") for line in out.splitlines()), out
    assert r"readdef: forged\x1b" in out, out


@pytest.mark.parametrize("pattern", ["needle", "needle(?=)"])
def test_the_name_of_a_file_that_cannot_be_read_stays_on_its_line(tmp_path, pattern):
    if "(?=" in pattern and PCRE2.args[0]:
        pytest.skip("this rg has no PCRE2")
    path = newline_named(tmp_path, "needle\n")
    path.chmod(0)
    if os.access(path, os.R_OK):
        pytest.skip("the file can be read all the same")
    code, out = answer("-e", pattern, ".", cwd=tmp_path)
    assert code == 2, out
    assert_not_forged(out)


@PCRE2
def test_the_name_of_a_file_that_pcre2_gives_up_on_stays_on_its_line(tmp_path):
    newline_named(tmp_path, "a" * 5000 + "!\n")
    code, out = answer("-e", r"(?=)(a+)+$", ".", cwd=tmp_path)
    assert code == 2, out
    assert_not_forged(out)


@pytest.mark.parametrize("engine", [(), pytest.param(("-P",), marks=PCRE2)])
def test_many_hits_take_little_more_memory_than_their_lines(tmp_path, monkeypatch, engine):
    count = 50_000
    (tmp_path / "a.txt").write_text("needle = 1\n" * count)
    module = core()
    monkeypatch.chdir(tmp_path)
    tracemalloc.start()
    try:
        hits, errors = module.rg_lines("needle", ["a.txt"], engine=engine)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert len(hits) == count and not errors and peak < count * 600, peak // count


@PCRE2
def test_each_part_that_may_match_a_cr_is_asked_of_rg_once_and_every_search_has_a_deadline(tmp_path, monkeypatch):
    (tmp_path / "a.txt").write_bytes(b"x\r\n")
    module = core()
    asked, endless = [], []
    real_only, real_run = module.line_break_only, module.subprocess.run

    def only(part, end="\n"):
        if end == "\r":
            asked.append(part)
        return real_only(part, end)

    def run(command, **words):
        if r"\r$" in command and not words.get("timeout"):
            endless.append(command)
        return real_run(command, **words)

    monkeypatch.setattr(module, "line_break_only", only)
    monkeypatch.setattr(module.subprocess, "run", run)
    answer("-e", r"(?=x)x" + r"[\d\n]?" * 50, cwd=tmp_path, module=module)
    assert asked == [r"[\d\n]"] and not endless, (asked, endless)


@pytest.mark.parametrize("nul_at", [10, 200_000])
def test_a_large_file_is_read_the_same_way_beside_a_file_with_a_long_line(tmp_path, monkeypatch, nul_at):
    body = bytearray(b"x = 1\n" * 300_000 + b"needle late\n")
    body[nul_at] = 0
    (tmp_path / "big [1].txt").write_bytes(bytes(body))
    module = core()
    monkeypatch.setattr(module, "LONG_LINE", 1 << 20, raising=False)
    alone = answer("-e", "needle", ".", "--names", cwd=tmp_path, module=module)[1]
    out = short_lines(monkeypatch, tmp_path, ("-e", "needle", ".", "--names"))[1]
    assert ("big [1].txt:" in out) == ("big [1].txt:" in alone), (alone, out)


def test_a_large_file_beside_a_file_with_a_long_line_is_searched(tmp_path, monkeypatch):
    (tmp_path / "sub").mkdir()
    for name in ("!big [1]{a}*?.txt", "sub/ big.txt"):
        (tmp_path / name).write_text("x = 1\n" * 300_000 + "needle late\n")
    _, out = short_lines(monkeypatch, tmp_path, ("-e", "needle", ".", "--names"))
    assert "!big [1]{a}*?.txt:300001:needle late" in out and "sub/ big.txt:300001:needle late" in out, out


def test_a_file_with_a_long_line_is_named_from_the_current_folder(tmp_path, monkeypatch):
    (tmp_path / ".git").mkdir()
    (tmp_path / "sub").mkdir()
    _, out = short_lines(monkeypatch, tmp_path / "sub", ("-e", "needle", "."))
    assert "readdef: not searched: long.txt: a line over 1 MB" in out.splitlines(), out


def test_a_name_that_is_not_found_says_that_a_file_was_not_searched(tmp_path, monkeypatch):
    _, out = short_lines(monkeypatch, tmp_path, ("onlyhere", "."))
    assert "readdef: not found: onlyhere (1 file was not searched)" in out, out


def test_a_named_file_with_a_long_line_is_reported_once(tmp_path, monkeypatch):
    _, out = short_lines(monkeypatch, tmp_path, ("needle", "long.txt"))
    assert [line for line in out.splitlines() if "long.txt" in line] == [
        "readdef: not searched: long.txt: a line over 1 MB"
    ], out


@PCRE2
@pytest.mark.parametrize("pattern", [r"(?=f)[(?x]*fo+ +o", r"(?x)(?=f)\Qfoo+ +o\E", r"(?=f)foo(?#o++)"])
def test_what_only_looks_possessive_is_searched_for(tmp_path, pattern):
    (tmp_path / "a.txt").write_text("foo o\nfoo+ +o\n")
    code, out = answer("-e", pattern, cwd=tmp_path)
    assert code == 0, (code, out)


def test_a_hit_stays_beside_a_name_that_reads_as_an_error_of_pcre2(tmp_path):
    if os.name == "nt" or PCRE2.args[0]:
        pytest.skip("no such name, or no PCRE2")
    (tmp_path / "auth.py").write_text("needle here\n")
    (tmp_path / "auth.py: PCRE2: error matching: z\nfoo").write_text("a" * 5000 + "!\n")
    code, out = answer("-e", r"needle(?= )|(a+)+$", ".", "--names", cwd=tmp_path)
    assert code == 0 and "auth.py:1:needle here" in out and "readdef: not searched: " in out, (code, out)
    assert all(line.startswith(("auth.py:", "readdef: ")) for line in out.splitlines()), out


@PCRE2
def test_the_hits_before_pcre2_gives_up_on_a_file_are_printed(tmp_path):
    (tmp_path / "a.txt").write_text("needle here\n" + "a" * 5000 + "!\nneedle later\n")
    code, out = answer("-e", r"needle(?= )|(a+)+$", ".", "--names", cwd=tmp_path)
    assert code == 0 and "a.txt:1:needle here" in out and "match limit" in out, (code, out)
    code, out = answer("-e", r"nothing(?= )|(a+)+$", ".", "--names", cwd=tmp_path)
    assert code == 2 and "readdef: no hit in the files searched: " in out, (code, out)


def unreadable(path):
    """`path`, a file with a hit that cannot be read."""
    try:
        with open(path, "wb") as f:
            f.write(b"needle\n")
    except OSError:
        pytest.skip("no such name on this disk")
    os.chmod(path, 0)
    if os.access(path, os.R_OK):
        pytest.skip("the file can be read all the same")


def test_a_name_with_a_newline_and_a_byte_that_is_not_utf_8_forges_no_line(tmp_path):
    if os.name == "nt":
        pytest.skip("no such name on Windows")
    unreadable(os.path.join(os.fsencode(tmp_path), b"x\nreaddef: forged\xff"))
    code, out = answer("-e", "needle", ".", cwd=tmp_path)
    assert code == 2 and "forged" in out and "no hit in the files searched" in out, (code, out)
    assert all(line.startswith("readdef: ") for line in out.splitlines()), out
    assert "\nreaddef: forged" not in out, out


@pytest.mark.parametrize("pattern", ["needle", "needle(?=)"])
def test_names_that_are_spelled_alike_without_utf_8_lose_no_hit(tmp_path, pattern):
    if os.name == "nt" or ("(?=" in pattern and PCRE2.args[0]):
        pytest.skip("no such name, or no PCRE2")
    folder = os.fsencode(tmp_path)
    unreadable(os.path.join(folder, b"caf\350"))
    for name in (b"caf\351", b"caf\352"):
        with open(os.path.join(folder, name), "wb") as f:
            f.write(b"needle\n")
    code, out = answer("-e", pattern, ".", "--names", cwd=tmp_path)
    assert code == 0 and out.count(":1:needle") == 2 and "readdef: not searched: " in out, (code, out)


def test_an_unreadable_file_deep_in_folders_loses_no_hit(tmp_path):
    if os.name == "nt":
        pytest.skip("no such name on Windows")
    (tmp_path / "a.txt").write_text("needle\n")
    folder = os.open(tmp_path, os.O_RDONLY)
    try:
        for _ in range(1100):
            try:
                os.mkdir(b"\xff", dir_fd=folder)
            except OSError:
                pytest.skip("no such name on this disk")
            below = os.open(b"\xff", os.O_RDONLY, dir_fd=folder)
            os.close(folder)
            folder = below
        os.close(os.open("locked", os.O_CREAT, 0, dir_fd=folder))
    finally:
        os.close(folder)
    try:
        code, out = answer("-e", "needle", ".", "--names", cwd=tmp_path)
        assert code == 0 and "a.txt:1:needle" in out and "Permission denied" in out, (code, out[:500])
    finally:  # too deep for the rmtree of an older Python
        subprocess.run(["rm", "-rf", os.path.join(os.fsencode(tmp_path), b"\xff")], check=True)


def test_very_many_unreadable_files_are_counted_in_few_lines(tmp_path):
    if os.name == "nt":
        pytest.skip("no such name on Windows")
    (tmp_path / "a.txt").write_text("needle\n")
    for n in range(300):
        unreadable(tmp_path / f"locked{n}")
    code, out = answer("-e", "needle", ".", "--names", cwd=tmp_path)
    assert code == 0 and "a.txt:1:needle" in out and "more lines of rg" in out, (code, out[:500])
    assert len(out.splitlines()) < 60, out[:500]


@pytest.mark.parametrize(
    ("ending", "content", "args"),
    [
        (".py", b"x = 1\0\n", ("{}:1",)),
        (".py", b"x = 1\n", ("{}:9",)),
        (".py", b"x = 1\n", ("{}:9-12",)),
        (".md", b"# a\n", ("{}:9",)),
        (".py", b"pass\n", ("--outline", "{}")),
    ],
)
def test_a_message_about_a_file_keeps_its_name_on_one_line(tmp_path, ending, content, args):
    if os.name == "nt":
        pytest.skip("no such name on Windows")
    name = "x\nreaddef: forged\x1b" + ending
    (tmp_path / name).write_bytes(content)
    _, out = answer(*(arg.format(name) for arg in args), cwd=tmp_path)
    said = [line for line in out.splitlines() if line.startswith("readdef: ")]
    assert said and all(r"x\012readdef: forged\033" in line for line in said), out


def test_very_many_lines_about_ignore_rules_are_said_in_little_time(tmp_path):
    (tmp_path / ".git").mkdir()
    (tmp_path / ".gitignore").write_text("[\n" * 50_000)
    (tmp_path / "a.py").write_text("def keep():\n    pass\n")
    started = time.monotonic()
    _, out = answer("--outline", ".", cwd=tmp_path)
    assert "ignore rule skipped" in out and time.monotonic() - started < 30, out[:300]


def test_a_folder_name_that_reads_as_a_crash_of_rg_forges_no_message(tmp_path):
    if os.name == "nt":
        pytest.skip("no such name on Windows")
    folder = tmp_path / "x\nrg ended with \x1b[31mFORGED"
    (folder / ".git").mkdir(parents=True)
    (folder / ".gitignore").write_text("[\n")
    (folder / "a.py").write_text("def keep():\n    pass\n")
    (tmp_path / ".gitignore").write_text("*.log\n")
    _, out = answer("keep", ".", cwd=tmp_path)
    assert "no walk" not in out, out
    assert all("\x1b" not in line for line in out.splitlines() if line.startswith("readdef: ")), out


@PCRE2
def test_a_name_that_reads_as_an_ignore_rule_is_said_as_not_searched(tmp_path):
    if os.name == "nt":
        pytest.skip("no such name on Windows")
    (tmp_path / "a: line 3: b.txt").write_text("a" * 5000 + "!\n")
    code, out = answer("-e", r"(?=)(a+)+$", ".", cwd=tmp_path)
    assert code == 2 and "readdef: not searched: " in out and "ignore rule skipped" not in out, (code, out)


def test_what_ast_grep_says_when_it_fails_stays_on_its_lines(tmp_path, monkeypatch):
    (tmp_path / "a.py").write_text("def keep():\n    pass\n")
    module = core()
    real = module.run

    def run(command, *args):
        done = real(command, *args)
        if "scan" in command:
            done.returncode, done.stdout, done.stderr = 3, "", "bad \x1b[31mname\nsg: note\n"
        return done

    monkeypatch.setattr(module, "run", run)
    _, out = answer("keep", "a.py", cwd=tmp_path, module=module)
    assert out == "bad \\x1b[31mname\n", out


def test_a_file_not_searched_for_definitions_is_named_on_one_line(tmp_path):
    if os.name == "nt":
        pytest.skip("no such name on Windows")
    (tmp_path / "x\ny\x1b.py").write_bytes(b"needle = 1  # \xe9\n")
    _, out = answer("-e", "needle", ".", cwd=tmp_path)
    said = [line for line in out.splitlines() if line.startswith("readdef: not searched for definitions: ")]
    assert said and all(r"x\012y\033.py" in line and "\x1b" not in line for line in said), out
