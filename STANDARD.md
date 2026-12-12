<!-- The agent standard, published with the agents so anyone can write one. The engine it describes is DecentAI, by DECENT INTELLIGENCE ARTIFICIAL SERVICES. -->

# Agents

An **agent** is a program. A **sandbox** runs it, apart from everything else. Its **runtime** asks for each run, talks
with it, and decides what it may do. This is everything an agent needs to know of them: what a run is given, the
lines it reads and writes, what it may ask for, its manifest, and how it is published.

## 1. A run

A running copy of an agent is a **run**.

- **A session has at most one run of an agent.** It is started by the session's first call to the agent, and serves
  every call of that session, together when they overlap. Two sessions that use the same agent have a run each.
- **A run holds nothing that must last.** When it ends, every process it started is ended and everything it wrote is
  erased. What an agent keeps, it keeps in its [records](#5-records).
- **It ends** when its session is done or deleted, when the agent is removed or updated (once no call is open), when
  the model or a member ends it, when it exits, or when it is idle.
- **An idle run is ended after 10 minutes** (the operator may set another time). A run isn't idle while a call is open
  in it, while an ask of its own is open, or while a time it asked its runtime to [wait](#4-what-a-run-may-ask-for)
  isn't over.

## 2. What a run is given

| Path | Is |
|---|---|
| `/app` | its package's `app/`, unpacked, read-only |
| `/home` | its own directory, writable, erased when the run ends. It is `HOME`, and its working directory. |
| `/tmp` | for temporary files, erased when the run ends |
| the base | the programs and libraries of the base it runs on, read-only |

- **The base `python-3.14`** holds Python 3.14 with its standard library, a POSIX shell and its core tools. Anything
  else an agent needs, it carries in `app/`.
- **Its environment:** `HOME`, `FILES_URL` (the [file proxy](#6-files), `http://127.0.0.1:8005`), and, with a way to
  the network, `HTTP_PROXY` and `HTTPS_PROXY` (`http://127.0.0.1:8006`). `NO_PROXY` keeps the file proxy off the
  network proxy. Nothing else: what a run needs to vary, it is given in its calls.
- **Its limits:** the memory, CPU and processes its [manifest](#7-the-manifest) asks for. Past its memory, it is
  ended.
- **It never sees** the host, another run, or its own manifest.

## 3. The lines

A run talks with its runtime in lines: one JSON object each, in UTF-8, ending at a newline, at most 128 KiB. Standard
input carries the runtime's lines, standard output the run's. Flush after each line. A line that isn't UTF-8, or is
longer, ends the run. Standard error is for the run's own logs: it goes to the runtime as it is written, and never
ends a run.

**A call** is one asking of one function:

```
in   {"call": 7, "function": "forecast", "inputs": {"city": "Doha"}}
out  {"call": 7, "outputs": {"summary": "Sunny, 31°C"}}
out  {"call": 7, "error": "No such city."}                         a function that failed
in   {"call": 7, "stop": true}                                     its time ran out, or it was stopped
```

- **A call's number** counts up from 1 in a run. Several calls may be open at once; a run answers them in any order,
  each once.
- **The inputs fit the function's `inputs`** before the call is written. What it gives is checked against its
  `outputs`: one that doesn't fit makes the call a failure.
- **A call has its function's `timeout_seconds`** (60 unless said). Past it, the call is told to stop. A run answers
  a stopped call at once; 5 seconds after a stop with no answer, the run is ended, with every call open in it. The
  time doesn't run while a question of the run waits for a member.
- **An answer is one line.** A function that has more to give hands it over as a [file](#6-files), and gives a
  little: how many, and the file's id.

**An ask** is what a run asks its runtime for, at any time while it lives, with a call open or with none:

```
out  {"ask": 1, "for": "records:read", "data": {"kind": "note", "id": "r-5c1e"}}
in   {"ask": 1, "data": {"id": "r-5c1e", "keys": {…}, "values": {…}, "fields": […]}}
in   {"ask": 1, "error": "not found", "detail": "No such record."}  an ask that can't be done
out  {"ask": 3, "stop": true}                                       a question taken back
```

- **A run picks each ask's number.** No two open asks have the same. When a run ends, its open asks end with it.
- **While its session is stopped**, an ask is answered with an `error` that says so.

**What a member does on the run's screen** arrives as one line, which answers nothing:
`{"input": [{"type": "pointer", "action": "down", "x": 640, "y": 212, "button": "left"}, …]}`.

## 4. What a run may ask for

| `for` | `data` | Answered |
|---|---|---|
| `model` | `text`, and `files`: ids of pictures | `text`: the session's model's whole text. It is given no tools, and nothing of any session. |
| `tell` | `text`, `files` (at least one) | nothing. Kept in the session, as the agent's. |
| `question` | `text`, `fields` (1 to 50), and `secret` where the answer makes one | the answer: each field's `id`, and what was given |
| `progress` | `text`: one line, or none to take it away | nothing. It passes, and isn't kept. |
| `screen` | `file`: a JPEG or PNG of at most 1 MiB, `width`, `height` (1 to 4,096); with no `file`, the screen closes | nothing, once the picture was passed on. Send the next after that answer. |
| `records:list` | `kind`, `keys` to match, `after` | `records`: each one's `id` and `keys`, and `more` |
| `records:read` | `kind`, `id` | the record: `id`, `keys`, `values`, `fields` |
| `records:create` | `kind`, `keys`, `values` | the new record's `id` |
| `records:change` | `kind`, `id`, `keys`, `values` (each given replaces the old one whole) | nothing |
| `records:delete` | `kind`, `id` | nothing |
| `wait` | `seconds` | how long the runtime will wait for the run: at most 60 minutes unless the operator set another |

- **A question's fields** are written as a record's [fields](#5-records), with the types `string`, `select`,
  `select_many`, `file` (answered with the file's id) and `secret` (a code used once: it goes to the run alone, and
  is kept nowhere). A question waits for a member as long as the operator allows, 24 hours unless set; then the run
  is ended. Asked again with the same number while it waits, a question is changed.
- **A question that makes a secret** (`"secret": {"kind", "name", "keys"}`): the member's answer is kept as a secret
  of that kind, which the member owns, and the run is answered its `id`. Where the kind declares its fields, the
  question has those; where it declares none, the run gives them. A run never makes or writes a secret otherwise.
- **A question that connects an account** (`"secret": {"kind", "name"}`, with no `fields`): the kind is a connected
  account. A member answers it by connecting one at the provider, and the run is answered the account's `id`. The
  account is shared with the session's space.
- **A run makes no approval request.** A step that needs a member's yes is a question, or a function of its own with a
  higher [level](#levels).
- **What a member does on a screen:** `pointer` (`move`, `down`, `up`, `wheel`; `x`, `y` in pixels of the picture;
  `button`; `delta_x`, `delta_y`), `key` (`down`, `up`; `key` as the W3C UI Events standard names it; `modifiers`),
  `text` (typed or pasted, whole), and `size` (the size a member watches at). A run sends a new picture when its
  screen changed, and at once after what a member did.

## 5. Records

A record is something kept in a space on the agent's behalf: a **secret** (what it signs in with) or **data** (what
it keeps, as fields). A record holds `keys`, kept as they are and searched by, and `values`, kept encrypted and never
searched. A run works on the records of its own agent's kinds that are shared with its session's space, and on no
others.

- **A connected account** is a secret whose kind has `oauth`: a member connects it at the provider, in the space's
  secrets or to answer a run's question, and the tokens are kept and refreshed for the agent. Read, it gives `account` and `app` in its keys, `expires_at`, and a fresh
  `access_token` in its values; never the refresh token.
- **A record keeps the fields it was made with.** A run can tell a record made by an older version of the agent.
- **A long list comes in parts:** ask again with `after`, the `id` of the last record given.

## 6. Files

Files travel by the file proxy, at `FILES_URL`, never in lines.

```
GET  /files/<id>             200: the file's bytes, with its Content-Length, Content-Type and Content-Disposition.
                             400: {"error", "detail"}.
POST /files?name=<name>      the bytes as the body. 200: {"file": "<id>"}. 400: {"error", "detail"}.
```

- **A run reads a file by its id**, if the file is shared with its session's space. It is given the bytes, its type
  in `Content-Type` (`application/octet-stream` when it isn't known), and its name in `Content-Disposition`, as
  RFC 6266 writes it: whole in `filename*`. The name is for people: never use it as a path as it is.
- **A file a run hands over is shared with its session's space.** Name it in what the call gives, by its id, so the
  event that ends the call names it.
- **A download that breaks off gives fewer bytes than its Content-Length.** Check the length.
- **No file is a record.** A data record that points at a file holds the file's id.

## 7. The manifest

`manifest.json`, at the top of the package, at most 1 MiB. Every field below; any other is refused.

```json
{
  "schema": "decentai-v1",
  "sandbox_bases": ["python-3.14"],
  "start_command": ["python3", "-I", "/app/start.py"],
  "agent_id": "weather",
  "agent_name": "Weather",
  "agent_version": "1.0.0",
  "agent_description": "Forecasts for any city.",
  "network_hosts": ["api.weather.example"],
  "memory_mib": 256, "cpu": 0.5, "pids": 64,
  "functions": [{"id": "forecast", "name": "Forecast", "description": "…", "level": 0, "timeout_seconds": 30,
                 "inputs": {"type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"]},
                 "outputs": {"type": "object", "properties": {"summary": {"type": "string"}}}}],
  "records": {"secrets": […], "data": […]}
}
```

| Field | Required | Is |
|---|---|---|
| `schema` | yes | `decentai-v1` |
| `sandbox_bases` | yes | 1 to 16 bases it runs on, in the order it prefers |
| `start_command` | yes | a program of the base (a name, such as `python3`) or an executable under `/app/`, and its arguments. Never read as shell. A path in an argument is absolute. |
| `agent_id` | yes | an id: a lowercase letter, then up to 39 lowercase letters, digits or `_`. It never changes. |
| `agent_name` | yes | 1 to 200 characters |
| `agent_version` | yes | `1.2.3`, which may end with `-` or `+` and up to 40 letters, digits, `.` or `-` |
| `agent_description` | yes | what it does, at most 1,024 characters |
| `network_hosts` | no | the hosts it connects to ([8](#8-the-network)) |
| `memory_mib`, `cpu`, `pids` | no | what one run needs: memory in MiB (256 unless said), CPUs (0.5), processes and threads together (64) |
| `functions` | yes | 1 to 100 |
| `records` | no | its kinds of records |

**A function:** `id`, `name` (1 to 200), `description` (at most 1,024: what it does, and any guidance on using it),
`level`, `inputs` and `outputs` (each a JSON Schema of the 2020-12 draft for one object, referring to nothing outside
itself; `outputs` optional), `timeout_seconds` (1 to 3,600, 60 unless said). An agent has no instructions of its own:
guidance on using it is written in its functions' descriptions.

### Levels

| Level | The function | Example |
|---|---|---|
| `0` | only reads | find mail, read a page |
| `1` | changes what is kept in the space on the agent's behalf | save a note |
| `2` | changes something outside, which a member can undo | make a draft, add a label |
| `3` | does what others see, or what can't be taken back | send, publish, delete for good |

A call whose level is above its session's trust waits for a member's yes. The level in the manifest is the
developer's; a deployment may set another for one function.

### Kinds of records

`records.secrets` and `records.data` are lists of kinds, each with an `id` (none the same across both), a `name`, a
`description`, and `fields` (at most 50). A kind of data must have fields, and may say `user_access`: `create`,
`update`, or both, for what a member may do to its records directly. A kind of secret may have none: its fields come
with the question that makes each secret. A kind of secret may have `oauth` instead of fields.

A field: `id`, `type` (`string`, `number`, `select`, `object`, `secret`), `name`, `storage` (`keys` or `values`,
`values` unless said; a `secret` or `object` is always `values`), `required`, and a `select`'s `options` (at most 100,
each 1 to 100 characters).

`oauth`: `provider`, `authorize_url` and `token_url` (`https://`), and optionally `scopes`, `authorize_params`,
`scope_param`, `scope_separator` (a space or `,`), `token_auth` (`body` or `basic`), `token_format` (`form` or
`json`), `token_path`, and `identity` (`url`, `field`, `method`, `headers`, `source`: where the account's name is
read). A manifest never carries a client secret: a deployment registers the provider's app.

## 8. The network

`network_hosts`, at most 50:

| Entry | Reaches |
|---|---|
| `"example.com"` | that host, on ports 80 and 443 |
| `"*.example.com"` | every host under that name, and not `example.com` itself |
| `"example.com:993"` | that host, on that port only |
| `"any"` | any host, on any port |

- **With none, a run connects to nothing.** A deployment may add hosts for an agent in its settings: a member's own
  mail server, say. Nothing else opens a host.
- **Every connection goes through the network proxy**, which decides it: by HTTP `CONNECT` (or a plain `http://`
  request), or SOCKS5. Most HTTP libraries follow `HTTPS_PROXY` by themselves; a protocol that isn't the web's opens a
  `CONNECT` tunnel. A refusal is a `400` with an `error` and a `detail`.
- **A run never reaches a private address**, the host it runs on, or a cloud's metadata address.

## 9. Publishing

**A package** is one zip, named by the SHA-256 digest of its bytes: `manifest.json` and `app/` at its top, nothing
else. Each entry stored or deflated, a relative path with no `..`, a plain file or a directory, no two the same; at
most 1 GiB, 2 GiB unpacked, 100,000 entries. A zip made on Windows records no permissions, so a package that must
work from anywhere starts through an interpreter. Build it reproducibly: entries sorted, dated 1 January 1980, marked
as made on Unix with mode `755` or `644`, so the same directory always gives the same name.

**A source** is one address that answers a JSON object:

```json
{
  "schema": "decentai-v1",
  "agents": [{
    "manifest": {"schema": "decentai-v1", "agent_id": "weather", "agent_version": "1.0.0", "…": "…"},
    "packages": {"x86_64": {"url": "weather/1.0.0/x86_64.zip", "digest": "sha256:…", "size": 60257549},
                 "arm64":  {"url": "weather/1.0.0/arm64.zip",  "digest": "sha256:…", "size": 59085453}},
    "readme": "# Weather\n\nForecasts for any city.",
    "samples": {"url": "weather/1.0.0/samples.zip", "digest": "sha256:…", "size": 48213}
  }]
}
```

- **At most 8 MiB and 1,000 agents.** An item is one version of one agent. A `url` is `https://`, or a path under
  the source's address. A readme is Markdown, at most 64 KiB.
- **Installing checks each package**: its size, its digest, and that its `manifest.json` is the item's manifest, and
  then the manifest whole. A source's credential (headers) is sent to its own host only.
- **A version never changes.** An update is a new item, which a member installs.
- **Samples** are a zip with `samples.json` and the files it names, at most 64 MiB unpacked and 200 rows, each file at
  most 2 MiB:

  ```json
  {"story": "Three notes from a week at work, one with a picture.",
   "files":   [{"ref": "photo", "path": "files/whiteboard.jpg"}],
   "records": [{"ref": "first", "kind": "note", "keys": {"title": "Call the supplier"},
                "values": {"content": "Ask about Monday.", "picture": "@photo"}}]}
  ```

  A `"@ref"` value becomes the id of what that row made. Files are made first, then records in their order.

## 10. This repository

- `standard/` is this repository's own library, carried in each agent's package. It needs nothing but Python. It
  speaks the lines ([3](#3-the-lines)), runs each call as a task on one loop, and gives a function `call.inputs`,
  `call.model`, `call.say` (a `tell`; a table is written as Markdown), `call.ask` (a `question`), `call.progress`,
  `call.give` (hands a file over and names it in the outputs), `call.file` (reads one by its id), `call.records`
  (each record as `{ref, fields}`, its fields written where its kind keeps them) and `call.screen`.
- `agents/<id>/` is one agent: `manifest.json`, `agent.py`, `tools/`, `requirements.txt` (exact pins),
  `README.md` (its readme, with prompts to try), and `samples.json` with `samples/` where it ships samples.
- `publish/build.sh` builds every package and `catalog/catalog.json` (with `catalog/examples.json` for the agents
  that show how one is made), in Docker, from a clean export. `tests/` runs each agent as a sandbox would, against
  stand-ins of every service.

## 11. Writing a good agent

The engine enforces the manifest. The rest is convention, and it is what makes an agent people trust:

- **Own your records.** No two agents write the same records: hand an id across, never a copy both edit.
- **The model reads; code decides.** Arithmetic in code, in exact decimals where it is money; comparisons in code.
  What a model extracted is checked against its source, word for word, before it is shown as fact.
- **Never invent.** A value the source doesn't state comes back as not found. A date is `YYYY-MM-DD` or nothing.
- **Refuse out loud.** Say which rule refused and why, with the numbers, and write nothing when refusing.
- **Make the unattended path cheap.** A function a schedule's event leads to, with no model, has nothing to invent.
- **Keep a trail** ordered by when things were written, not by a date a caller gave.
- **Keys and values:** what is matched on is a scalar in `keys`; what must be encrypted, or is an object, is in
  `values`. Get it wrong and nothing fails: a match finds nothing, or a secret sits in plain text. A message's words,
  its recipients, a document's text and a person's details are `values`.
- **Levels by what the function does in the world** ([7](#levels)). Reading a secret, or asking a member for one, does
  not raise a function's level.
- **Be the service's good client.** Wait out a busy service as its `Retry-After` says, then say it is busy; send a
  read again after a dropped connection, never a write whose answer was lost: record its outcome as unknown. Follow
  the service's paging to its end or say where it stopped. Run what blocks (a socket, a big file) off the run's loop,
  so the session's other calls go on.
- **Watches hand on what is new once.** Each watch is read on its own: one that fails keeps its place and says so,
  the others are handed on. A cursor moves only with the rows returned, once every watch was read. A watch whose
  target is gone closes itself. Every agent that watches lets a member list and close its watches.
- **Several accounts:** a function that works on an account takes it by its address, and a draft or a watch
  remembers the one it was made on.
- **The member's day and week:** "today" is in the member's time zone, given as an input; the working week is theirs
  (Sunday to Thursday in much of the Gulf). Text in every script survives every path: charsets, file names, CSV
  written with a byte order mark, PDFs with fonts that hold it.

**Before asking anyone to install it:**

- [ ] A package for each CPU architecture it should run on, each started there; it runs from its zip alone, beyond
      its base.
- [ ] It writes only lines to standard output and its logs to standard error, implements exactly the manifest's
      functions, takes several calls at once, and answers a stop at once.
- [ ] `agent_version` is raised for any change: a version never changes.
- [ ] `network_hosts` names every host it reaches, those a download is redirected to included, with the port where
      it isn't the web's.
- [ ] Each function's `level` says what it does in the world. Every `timeout_seconds` fits the slowest legitimate
      call; optional outputs are left out, not `null`.
- [ ] A question comes before any write, and the function has a safe path when it is taken back.
- [ ] Every description says when to use the function, what never to invent, and what to ask rather than assume; the
      readme gives prompts a member could send as they are, and says what it will not do.
- [ ] Every package's `digest` and `size` in the source are of the bytes on the server; the source reads with no error.
- [ ] Samples, if any, are obviously fictional, consistent with each other, and each loaded and used once.
- [ ] Installed on a deployment, every function run once, the refusals included; the same query twice gives the same
      order.
- [ ] Against the real service, not only a stand-in: a stand-in that accepts what the service refuses hides the bug
      a member will meet first.
