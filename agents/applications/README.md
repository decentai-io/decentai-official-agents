# Applications (`applications`)

Ask for a travel authorization and the assistant asks you one thing at
a time: who is travelling, where, when, why, what it costs, then a copy
of the passport. Each answer is checked as you give it — a return date
before the departure is refused, a passport that expires too soon is
refused with the reason — and everything you have answered so far is
kept, so you can come back tomorrow and pick up where you left off.
Submitting is your own final step. It records the application here
and gives it a reference; as an example agent, it sends it nowhere.

The pattern behind a guided intake: the **form owns the sequence**, the
**agent checks every step**, the **record is the truth**, and the model
only phrases questions and reads documents — it never decides what to
ask or whether an answer is acceptable.

## Try

- **Start an application**: "I need to submit a travel authorization for a client visit to Riyadh next month."
- **Continue where I left off**: "Continue my travel authorization — what is still missing?"
- **Request equipment**: "Request a laptop for the new hire starting in October."

## Functions

| Function | Level | What it does |
|---|---|---|
| `forms_list` | 0 | The forms this agent carries, with their steps |
| `applications_list` | 0 | The person's applications, with status and progress |
| `applications_start` | 1 | Starts an application on a form; returns the first step |
| `applications_next` | 0 | The next step to ask — field, label, kind, choices, required — and how many remain |
| `applications_answer` | 1 | Records one answer, checked against the form; refused answers come back with their problems. A changed answer runs again every rule that reads it, and reopens a later answer or document it breaks (`reopened`) |
| `applications_attach` | 1, model | Attaches a document, by its file id, to a document step: type, size and pages checked; what the form asks to read is read by the model and held to the form's rules — only a value found on the page, or confirmed by the person when asked; once accepted, the file's id is kept with the application |
| `applications_step` | 1, model | Asks the person the next step itself — a question with choices, or one that takes a file — then records the answer exactly as `answer` or `attach` would. A question the person declines comes back as `declined`, nothing recorded |
| `applications_review` | 0 | The whole application, what is missing, and whether it is ready |
| `applications_submit` | 1 | Closes a ready application and gives it a reference. It is recorded here and sent nowhere, so it is a change inside the space: level 1. An agent that hands the application to another system would be level 3 there |
| `applications_withdraw` | 1 | Closes a draft without submitting |

Records: `application` (form, title, status, progress, reference,
submitted at), `answer` (one per answered step: the step, the question,
the value as checked, whether it was skipped) and `attachment` (one per
attached document: the step, the file's id, its name, type, size and
pages, and what was read from it). No file is a record: a document is the file
the person attached, known by its id, and the attachment record keeps
that id once the document is accepted. It is never handed over again.

What the person gave is theirs: an answer's value, a document's name and
what was read from it (a passport number) are kept in `values`,
encrypted. The rest — the application's ref, form, title, status,
progress and reference, each step and its question, and a file's id,
type, size and pages — is in `keys`, where it can be matched.

## Forms

A form is a YAML file in `forms/` with an `id`, a `title`, an optional
`description`, and its `steps`. The steps are asked in order. Each step
has a `field`, a `label` (the question), a `kind`, an optional `help`,
and the checks its answer must pass. A step is required unless it says
`required: false`; an empty answer skips an optional step.

| kind | checks |
|---|---|
| `text` | `min_length`, `max_length`, `pattern` with a `pattern_hint` for the refusal |
| `number` | `min`, `max`; stored to the cent |
| `date` | written as YYYY-MM-DD or refused; `not_before: today`; `after: <earlier date step>` |
| `choice` | one of `choices` (2 to 8); an optional choice step offers Skip |
| `email` | an address |
| `file` | `accept` (types), `max_mb` (8 unless said), `max_pages`; `read` names what the model reads from it; `checks` hold what was read to rules |

The one document check today is `date_after`: a date the model read
(`read_field`) must be at least `months` after an earlier date step
(`after_field`); its `message` is the refusal. A form that fails
these rules is refused by name and fault when the agent is used, not
silently asked in a broken shape.

Two forms are carried as examples: a travel authorization with a
passport copy, and an equipment request. Add your own beside them.

## What is checked, and by whom

- **Answers** are checked in code. A date not written as a date is not
  a date; a number outside its bounds is refused; a choice must be one
  offered. Nothing is guessed.
- **Documents** are checked in code for type, size, pages and
  emptiness. A file read by its id comes as bytes alone: its type is
  what its bytes say it is. Where the form says what to read, the
  session's model reads it: a PDF by its text, a photo by its pixels
  (`call.model(pictures=…)`).
  A PDF with no text layer (a scan) is refused with what to attach
  instead: the model is shown pictures only, and a photo here is a PNG
  or a JPEG.
  Each value read is marked **verified** when the document's text
  carries it (a date as the page writes it: 01/05/2031, 1 May 2031,
  2031-05-01; numeric dates day first), **assumed** when it does not
  (or the document is a photo), **missing** when the model found
  nothing. A rule decides only on a verified value: an assumed one is
  put to the person ("is 2031-05-01 what the document says?"), and a
  yes marks it **confirmed**; anything else refuses the document. A
  value that could not be read as a date fails the rule that needs it
  rather than passing by absence.
- **Rules between answers** run again whenever an answer changes: move
  the return date and the passport's six-month rule is checked again;
  a document or answer it breaks is open again, with the reason, until
  it is answered again.
- **Submission** is the person's, refused while anything required is
  missing or an answer no longer holds.

## The reference pattern

`applications_step` is the whole intake in one function: it asks the
person the next question in the right shape (choices to pick from; a
file for a document), records the answer, and
reports what came of it. One question per call, so a call is short and
a restart between questions loses nothing — the record already holds
every accepted answer. The assistant calls it until it says done, then
`review`, then `submit` on the person's word.

## Limits

- The forms are files in this agent; changing one is a new version.
- A photo is read by the model, not verified against text: everything
  read from a photo is assumed, and a date a rule needs is confirmed by
  the person.
- "Today" (for `not_before: today`) is UTC.
- Submission closes the record and gives it a reference; handing it to
  an external system is a further agent's job.
