# GDScript for readdef

A plug-in: readdef has no GDScript of its own. The grammar is third-party C that ast-grep loads and that runs with your
rights on every `.gd` file readdef reads, so read it, or trust it, before you build it.

Build [tree-sitter-gdscript](https://github.com/PrestonKnopp/tree-sitter-gdscript) at the commit these rules were
written for, beside `gdscript.toml` (Linux; release v6.1.0 reports wrong function ends):

    git clone https://github.com/PrestonKnopp/tree-sitter-gdscript
    cd tree-sitter-gdscript
    git checkout 872e2e96905892c954da4101c74b884d0155f4d8
    cc -shared -fPIC -O2 -I src -o gdscript.so src/parser.c src/scanner.c

Copy `gdscript.so` to the folder of `gdscript.toml` and set

    export READDEF_LANGUAGES=/absolute/path/to/gdscript.toml

Restart the MCP server, if you use it.

Not found: inherited methods, the statements outside definitions for `-e` and `FILE:LINE`, deciding lines around a
call, files without the suffix `.gd`, and the name of a class without `class_name`.

In an inner class, an `@export_group`, `@export_subgroup`, `@export_category`, `@warning_ignore_start` or
`@warning_ignore_restore` line is printed with the definition below it.

The rules follow pull request 3 by Karmak0ma.
