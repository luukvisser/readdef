# Examples

Pairs of recorded runs from the
[benchmark of whole tasks](../benchmarks/README.md#whole-tasks-with-and-without-readdef): Claude Haiku 5.5 did one task
without readdef and with it. There is one pair for the research tasks, one for the code changes, one for each of three
ways of asking, and [one with a large saving](#a-rare-large-saving) that is not typical. A task has six runs a side, and
the one drawn is the middle one by cost. The first five tasks are picked by a rule, not by how they look: of its group's
tasks whose run without readdef made the usual number of tool calls, the one whose cost ratio is nearest the group's
median. The group of a way of asking is the tasks whose run with readdef asked in that way only (for a message: searched
with it for a message the program prints). The last task is picked by hand. One pair shows how the calls differ, not
what is saved: for that, see the table of all 56 tasks.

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

## A rare large saving

<p align="center"><img src="assets/trace-large.svg" width="900" alt="One code change on pytest, picked by hand and not typical. Without readdef two Greps, a Read of 130 lines, an Edit and six shell commands that try the change; with it one readdef call by name, an Edit and two shell commands."></p>

A change to the conditions of `skipif` in pytest. This pair is not picked by the rule of the others: it was chosen by
hand as a long run with one of the largest savings. Over the six runs a side the task cost 0.54× as much with readdef,
second of the 56 tasks by saving; over all tasks it is 0.91×. Both sides were right in all six runs.

What readdef changes directly is the reading before the edit: without it two searches and 130 lines of a file, with it
one call by name. Most of the calls saved come after the edit, where the runs tried the change: the sandbox of the runs
had no `pluggy`, which pytest imports, so no test ran. The run without readdef ran six more commands, partly to install
the missing packages, where the run with it ran two. readdef does not run code, and this pair does not show that it
causes that difference.
