# Examples

Pairs of recorded runs from the
[benchmark of whole tasks](../benchmarks/README.md#whole-tasks-with-and-without-readdef): Claude Haiku 5.5 did one task
without readdef and with it. There is one pair for the research tasks, one for the code changes and one for each of
four ways of asking. A pair is picked by a rule, not by how it looks. A task has six runs a side, and the one drawn is
the middle one by cost. The task is, of its group's tasks whose run without readdef made the usual number of tool calls,
the one whose cost ratio is nearest the group's median. The group of a way of asking is the tasks whose run with readdef
asked in that way only (for a message: searched with it for a message the program prints). One pair shows how the calls
differ, not what is saved: for that, see the table of all 56 tasks.

No task was done by reading around a line only, so there is no example of that.

## A research question

<p align="center"><img src="assets/trace-research.svg" width="900" alt="One research question on django. Without readdef a Grep and a Read, then the answer; with it one readdef call for two names, one of which Django does not have."></p>

A question about what `get_or_create` of Django does with an `IntegrityError`. Without readdef: a search, then 40 lines.
With it: one call for two names. The model guessed the second: this version of Django has no
`_create_object_from_params`, and readdef says so and names the closest, `_extract_model_params`, which `get_or_create`
calls. The call returns more text than the two it replaces, and this pair costs more with readdef when a new agent's
start is priced as cached. Picked from 30 tasks.

## A code change

<p align="center"><img src="assets/trace-edit.svg" width="900" alt="One code change on cJSON. Without readdef a Grep and two Reads before the edit; with it two readdef calls."></p>

A change to `cJSON_GetArrayItem` of cJSON. Without readdef: a search for the name, then two ranges of lines. With it:
two calls by name. Picked from 26 tasks.

## One definition

<p align="center"><img src="assets/trace-one.svg" width="900" alt="One code change on bottle. Without readdef a Grep for def static_file, a Read of 120 lines, three Edits and a check; with it one readdef call by name, three Edits and the check."></p>

A change to `static_file` in bottle. Without readdef: a search for the line it starts on, then 120 lines from there.
With it: one call by name. Picked from 8 tasks.

## Several at once

<p align="center"><img src="assets/trace-several.svg" width="900" alt="One code change on cJSON. Without readdef a Grep for three names and two Reads before the edit; with it two readdef calls, for three names and for two."></p>

A change in cJSON that needs several functions. Without readdef: a search for their names, then two ranges of lines.
With it: two calls, for three names and then two. Picked from 6 tasks.

## By a message

<p align="center"><img src="assets/trace-message.svg" width="900" alt="One code change on commander. Without readdef two Greps and a Read of the whole file before the edit; with it a readdef search for Did you mean and a readdef read of lines 1 to 99."></p>

A change to the "Did you mean" suggestion of commander. Without readdef: a search for the text, a second for the code
that makes the suggestion, then the whole file. With it: a search that prints the function around each hit, then lines
1 to 99 of the file. Only 1 task searched with readdef for a message.

## Callers

<p align="center"><img src="assets/trace-callers.svg" width="900" alt="One research question on arrow. Without readdef a Grep for a name and a Grep for every def line of its file; with it one readdef call for the callers."></p>

A question about who calls a method of arrow. Without readdef: a search for the name, then one for every `def` line of
the file, to tell which function each hit is in. With it: `--callers`, which is experimental and finds calls by name
only. Picked from 2 tasks.
