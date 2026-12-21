# Code (`code_runner`)

Someone has a spreadsheet of orders and wants the total by month and a
chart of it. No agent does exactly that, and they do not write code.
They ask; they are shown the program that would do it and what it
needs; they allow it.

This agent writes a Python program for a goal and runs it when the
person allows it. It is for the work no other agent does: a calculation
over files, data reshaped or merged, a chart, a file converted, a web
API that has no agent of its own.

## Try

- **Work out something from a file**: "From the attached orders file, total the sales by month and tell me which month was best."
- **Make a chart**: "Draw a bar chart of the attached expenses by category and give me the picture."
- **Use a service that has no agent**: "Get the open issues of the repository octocat/Hello-World from the GitHub API and list their titles."

The last one needs `api.github.com` added to this agent's hosts in its
settings first (see [The network](#the-network)).

## What the person sees

Every program goes before them before it runs, whole, as a question
with two choices (Run it / Don't run it), with what it is for and what
it needs:

| Shown | What it is |
|---|---|
| Purpose | What the program does, in words |
| Installs | The packages it needs from the package index |
| Reaches | The hosts it connects to |
| Uses | The tokens it is handed, each with the host it is for |
| Reads | The files it was given |
| The code | The whole program |

A host that is not one of the agent's own is said to be reached only
if a member has added it in the agent's settings. A question holds
20,000 characters, so that it fits one line however its characters are
written; a longer one is sent back to be written shorter. No answer, or
a no, and the program does not run.

What runs is what they allowed. A program that fails is corrected and
goes before them again (a changed program is a new program, and it
says it is a correction), up to three programs in one call.

## The network

A program reaches only this agent's hosts, and no host is opened for
one call:

- **The package index** (`pypi.org`, `files.pythonhosted.org`), which
  `network_hosts` in `manifest.json` names, so that a package the agent
  doesn't carry can be installed.
- **The hosts a member adds** to this agent in its settings, such as
  `api.github.com` for a program that calls the GitHub API.

Any other host is refused by the network proxy, and so is every address
that is not public. HOSTS names hosts by name: an address or a wildcard
is sent back to the writer before anyone sees the program.

## What the program gets

What the person allowed, and nothing else:

- **Packages.** pandas, numpy, matplotlib, openpyxl, xlsxwriter,
  python-docx, python-pptx, pypdf, Pillow, requests, lxml, tabulate,
  python-dateutil and tzdata come with the agent (`requirements.txt`
  pins them and what they need), so most programs install nothing and
  reach nothing. A package beyond those, or another version of one, is
  shown in the question ("It installs … from the package index"). The
  agent installs it with `pip install --only-binary=:all:` (wheels only:
  nothing is built, so no package's code runs on the way in), at the
  version the program pinned, into a directory of the run's own.
- **Tokens.** Each is kept in the `tokens` secret, by the host it is
  for, and used again for that host. One not kept yet is asked of the
  members with a question that keeps it. The program reads it from its
  environment. A token is always for one of the hosts the program named,
  and its value is taken out of whatever the program printed before that
  is given back.
- **Files.** The files the call names, by their ids, are in the
  program's working directory. Each keeps its own name; one
  with none is named by its id, with the extension its bytes say.
  Every file the program makes there is handed over with the call, up
  to ten.

**How it runs.** The program is a process of its own, started in an
empty working directory made for that run, and removed with it:

- its environment is clean: `PATH`, `HOME` (a directory of the run's
  own), the network proxy's variables, the tokens the person granted
  it, and the few variables Python needs; nothing of the agent's own
  environment;
- limits set with `resource.setrlimit`: memory (640 MiB), a file it
  writes (256 MiB), open files, processes; past its memory it fails
  alone, not the agent with it. The manifest asks for a run of 1 GiB,
  one CPU and 256 processes (`memory_mib`, `cpu`, `pids`), so that the
  agent and a program fit together;
- the agent's own process is not dumpable, so a program can't read the
  agent's environment or memory through `/proc`;
- the runs' directories are in a directory that can't be listed.

It can't run as another user: the sandbox jails each process as one
user with no capabilities, so `os.setuid` is refused, and a nested user
namespace is refused by the jail's system-call policy. A program is
therefore the agent's own user, and the directory of another call of
the same run is hidden from it, not locked. Nothing of another session
is in the run at all.

It has five minutes, no terminal, and nobody to ask. (The tests
shorten the time with `DECENTAI_CODE_RUN_SECONDS`; a sandbox gives a
run no such variable.) The writer is told the limit: a goal that needs
longer is answered as one no program can do, and is never changed to
fit. A file it makes that is larger than this agent hands back (8 MiB
less 64 KiB) is listed in `not_returned` with its size, and the call
still succeeds.

Nothing it printed is left out. An output that fits in the call's
answer (24 KiB, written as JSON) is `output` whole. A longer one is
`output` from its beginning, with a note that says how much there is,
and is handed over whole as `output.txt`, in parts (`output-1.txt`, …)
where it is longer than a file this agent hands back. The session's
model reads on in it. A failure before the last program is handed
over the same way, as `earlier-failure.txt`.

## Function

| Function | Level | What it does |
|---|---|---|
| `program_run` | 2 | Writes a program for the goal, puts it before the person, runs it when they allow it, and returns what it printed and the files it made |

| Input | |
|---|---|
| `goal` | What the program should do, in full: it cannot ask anything |
| `files` | The ids of the files it reads; ten at most |
| `code` | A program to start from, for changing one that ran before |

The result also carries the program's `purpose` and `code`, the
`packages` and `hosts` it named, the packages `installed` for it, how
many programs were shown
(`programs_shown`), `earlier_failure` when a program before the last
one failed, `files` (each with its `id`, `name` and size in `bytes`),
and `not_returned`: files it made that were not handed over (past the
tenth, or too large).

| Outcome | |
|---|---|
| `done` | It ran: `output` is what it printed, `files` what it made (and `output.txt` where the output is long) |
| `declined` | The person did not allow the program, or did not give a token it needs |
| `unanswered` | Nobody answered |
| `failed` | No program could be written for the goal, or three in a row failed; `summary` says which |

## Tests

`tests/test_code_runner.py` runs the agent's program as the runtime
does: programs are really written to disk and really run, and packages
really installed by pip from a local directory of wheels. The session's
model is scripted, and the person is a scripted answer to the question
and to the question that keeps a token.
