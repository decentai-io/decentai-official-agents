# Note — the example agent

A meeting ends and three decisions were made. Say so, and they are saved
in the "meetings" notebook; next month, ask what was decided about the
office move and the note comes back. That is the whole domain — chosen to
be small enough that the *engine's rules* are the only thing to notice.

This agent exists to use **what an agent's manifest can declare**
([`STANDARD.md`](../../STANDARD.md#7-the-manifest), section 7): every
level, a kind of secret, two kinds of data, and a JSON Schema on every
input and output. It leaves out only what it has no use for: hosts, the
resource limits and a connected account (`oauth`). Read `manifest.json`
top to bottom to learn what an agent may declare; read `tools/` to see
how little code each part needs.

## Try

- **Save a decision**: "Save a note in the "meetings" notebook: we agreed to move to the new office in November and Dana leads the furniture order."
- **Find what you wrote**: "Find my notes about the Northlight chairs in the "suppliers" notebook and summarize them in three lines."
- **Take a notebook with you**: "Export the "meetings" notebook as a file I can download."

## What each function is here to show

| Function | Level | What it shows |
|---|---|---|
| `notes_save` | 1 | A write to the space: a `note` record made or changed, inside the notebook named. Uses `titlecase`, a dependency pinned in `requirements.txt` and carried inside the program. **`call.ask`**: when a note with the same title is already there, it asks the members whether to update it or keep both — before any write, and keeping both when nobody can answer. |
| `notes_get` | 0 | A read by ref, inside the notebook named: a note of another notebook is not found. Optional output fields travel only when present, because what a function gives is checked against its `outputs`. |
| `notes_find` | 0 | Safe on a schedule: no model, no question. Searches titles and contents, every word of the query in any case. Uses `humanize`. **`call.say`**: tells the members its matches as a table. Reads the member's one `settings` record and lists in the order it says. |
| `notes_summarize` | 1 | **The model**: `call.model` reaches the session's model through the runtime; no key ever enters the agent's process. |
| `archive_export` | 2 | Files out: the export is handed over through the file proxy (`call.give`) and shared with the space; the output names it by its id. A CSV starts with a byte order mark, so Excel reads Arabic as UTF-8. |
| `archive_import` | 2 | Files in: a file given by its id (one a member attached, or one a call handed over, such as an export), read with `call.file` and checked whole before any note is written. A CSV may carry a byte order mark (Excel's "CSV UTF-8"). A note already in the notebook with the same title and content is skipped, so importing a file twice adds nothing. Reports what came in, in its own name, with the imported rows as a table. |
| `sync_status` | 2 | Secrets: lists and reads the connection — `keys` readable, `values` encrypted. Level 2 because it reads a secret. With none kept it says so. |
| `sync_push` | 3 | Outside the space and not to be taken back: above the session's trust, it waits for a member's yes. With no connection kept, the members are asked a question that makes the secret, with the fields its kind declares. |

Also on show: two pinned pip dependencies carried inside the program,
the hosts it connects to (`network_hosts`, which for Note is none, so it
connects to nothing), a JSON Schema on every input and output, sample
records and a sample file a member can load in one step, and guidance
for the model written in the functions' descriptions — an agent has no
instructions of its own.

[`tests/test_note.py`](../../tests/test_note.py) runs every one of these
functions in its program, over the lines a run and its runtime write.

## Every function stays inside its notebook

Each function that touches notes takes `notebook`, and a ref whose note
is in another notebook is answered as not found. Had `notes_get` taken a
ref alone, anyone with a ref could read a note of any notebook.

## Why the agent is `note` and its functions are `notes_*`

The code groups functions in classes of `ToolBase`, and a function's id
is its class's `id` and its method's name: `notes_save` is
`NotesTool.save`, whose `id` is `notes`. Had that `id` been `note` too,
the agent would read `note` and `note_save` side by side — names people
misremember. Names that stutter are worth one minute of thought at the
start.

## The one thing to get right before anything else

`content` is a **string**, stored in **`keys`**. Both halves of that are
deliberate:

- `keys` are plaintext, searchable and **scalar**. The body is kept
  where a search can reach it, and so it cannot be an object.
- `values` are encrypted and may hold objects, but are never searched.
  A notebook of private notes could keep the body there and give up
  searching it.

Meanwhile the sync connection keeps its `api_token` in `values` and its
`base_url` in `keys` — exactly right, because a token is something you
must never show again and a host name is how a person tells two
connections apart.

## Order

Records are listed in the order they were written, and no time of a
change is kept: a `settings` order of `created` or `updated` both list
the newest written first.

## The remote is simulated

`sync_*` use a real secret but never make a network request: the digest
`sync_push` returns is computed from the notes. That keeps the example
safe and deterministic while still going through the whole secret path —
installing it asks a deployment to trust nothing outside itself.

## Copy it

1. Copy this directory; give the copy a lowercase, stable id, the same
   as the directory's name and the manifest's `agent_id`.
2. Rename `NoteAgent`: the program finds the one agent class in
   `agents/<id>/agent.py`.
3. Keep only the kinds of records your agent genuinely needs, and the
   lowest level for every function.
4. Write the guidance for the model in each function's description:
   when to use it, what never to invent, what to ask.
5. Copy `tests/test_note.py` to `tests/test_<id>.py`, make it about your
   agent, and run it.
6. Build it (`publish/build.sh`), install it, use every function once,
   and run the standard's checklist before publishing.
