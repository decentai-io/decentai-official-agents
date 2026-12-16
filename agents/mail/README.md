# Mail (`mail`)

Someone wants the assistant to read their mail and has never heard of
a developer console. They type their address and an app password, and
ask for the latest message from a supplier.

Any mail account, over the protocols mail has always spoken: read over
IMAP, sent over SMTP, both encrypted, from where this agent runs to
the account's own mail server. Nothing is registered with a provider
and nobody reviews anything.

It does what the Gmail and Outlook agents do, and the assistant uses
the three alike.

## Try

- **Read a conversation**: "Find the latest email from Northlight about the chairs and read me the whole conversation."
- **Draft, do not send**: "Draft a reply to Dana at Harbourline saying we can furnish twenty desks by November, and show it to me before sending."
- **Reply to everyone with a file**: "Reply to all on the Q-2041 thread with the attached floor plan, and show me the draft first."
- **Forward it**: "Forward Northlight's quotation to omar@sidra.example with a note asking him to check the prices."
- **Remind me only if needed**: "Watch the Q-2041 conversation and remind me on Thursday morning if Northlight has not replied."
- **Watch the inbox**: "Watch my inbox for mail from harbourline.example and, whenever something arrives, read it and draft a reply for me to see."

## Connecting an account

| Field | What goes in it |
|---|---|
| Email address | the account's address |
| Provider | `gmail`, `yahoo`, `icloud`, `fastmail`, or `other` |
| App password | a password made in the provider's security settings for one program to use — not the account's own, which most providers refuse here |
| IMAP server, SMTP server | for `other` only: the provider's mail servers, each with its port, as `imap.example.com:993` and `smtp.example.com:465` (or `:587`) |

| Provider | Where an app password is made |
|---|---|
| Gmail | 2-Step Verification on, then `https://myaccount.google.com/apppasswords` |
| Yahoo | Account security, Generate app password |
| iCloud | `https://account.apple.com`, Sign-In and Security, App-Specific Passwords |
| Fastmail | Settings, Privacy & Security, App passwords |

For another provider, choose `other` and give its servers with their
ports: Zoho, AOL, GMX, Yandex and mail.com make app passwords in their
own security settings too. Microsoft's accounts mostly take no password
over IMAP: the Outlook agent, which signs in at Microsoft, is the way
in; Microsoft's servers are declared for an organization that still
allows it.

More than one account can be connected. `account_list` names them, and
every function that reads or writes mail takes an optional `account`
(the address, or a part of it). Left out, the only one answers; none
yet, and the person is asked to connect one; several is refused, with
their names. A draft, a watch and an inbox watch keep the account they
were made on.

## Functions

| Function | Level | What it does |
|---|---|---|
| `account_status` | 0 | Signs in and opens the inbox; when that fails, says why and where an app password is made |
| `account_list` | 0 | The connected accounts, by address |
| `folders_list` | 0 | Every folder by name, in any alphabet, with what it is (inbox, sent, drafts, trash, junk, all, archive) where the server says, and counts if asked |
| `search_find` | 0 | Messages in one folder, newest first: by sender, recipient, subject, words anywhere, dates, unread |
| `search_thread` | 0 | One conversation whole, from the inbox and from what was sent, with its attachments listed |
| `search_save_attachment` | 0 | One attachment, handed over as a file (at most 8 MB less 64 KB) |
| `draft_reply`, `draft_compose`, `draft_forward` | 1 | A draft (a reply, a reply to all, a new message, a forward with the message's attachments), with files attached by their ids; kept as a record and shown to the person. Nothing is sent |
| `draft_send` | 3 | Sends a draft, on the person's go-ahead. `sent` only when the mail server took it; `unknown` when its bytes went and no answer came, and never tried again; a refusal sends nothing and leaves the draft ready |
| `draft_discard` | 1 | Marks a draft discarded |
| `watch_await_reply`, `watch_check` | 1 | Remembers a conversation and says whether somebody else has written since. `watch_check` is put on a schedule |
| `watch_inbox`, `watch_new_mail` | 1 | Remembers how far the inbox was read and hands on what arrived since, once, from every sender or only some (`only_from`, `skip_from`). `watch_new_mail` is put on a schedule |
| `watches_list`, `watches_close` | 0, 1 | Every watch of either kind, and stopping one for good |

Drafts (their words and recipients encrypted, their attached files named by their ids), reply watches and inbox
watches are records.

## How it keeps its word

- **Off the agent's loop.** Every socket, IMAP and SMTP call runs in a thread, so a slow mail server never stalls the
  session's other calls.
- **Sent once.** A draft is claimed before its first byte goes, in the process and in its record (`sending`). Its
  Message-ID is chosen when it is drafted. A refusal at any step before the message's bytes (the sign-in, the
  sender, a recipient, DATA itself) or after them sends nothing, and the draft stays ready; only bytes that went with
  no answer are `unknown`.
- **Written to pass any server:** 7-bit (base64 or quoted-printable bodies, RFC 2047 headers), the server's SIZE
  held to, an attachment's name in another alphabet written per RFC 2231.
- **Read as written:** RFC 2047 headers and raw 8-bit ones (UTF-8, else Windows-1256 or -1252); folder names in
  IMAP's modified UTF-7, both ways; a snippet from the first text part, asked of the server by its structure, and for
  HTML only its words.
- **Watches never lose mail.** Each is read on its own (`standard.watch`): one that fails is listed in `problems` and
  keeps its place; a conversation that is gone closes its watch; a reply watch whose last message disappeared goes by
  that message's time; an inbox the server renumbered (a new UIDVALIDITY) is read by arrival time, and the run says
  so in `notices`.

## What differs from Gmail's own agent

- **No query language.** `search_find` takes a sender, a subject, words and dates as separate inputs.
- **One folder a search.** The account's archive of everything where it has one (Gmail's All Mail), else the inbox;
  `folder: sent` for what was sent, or any folder by the name `folders_list` shows.
- **A conversation is rebuilt.** A mail server keeps messages, not conversations: a conversation is the messages that
  name one another in `References` or `In-Reply-To`, followed both ways. Ids are the messages' own `Message-ID`s.
- **A draft is a record of this agent's,** not a message in the account's Drafts folder: what is sent is what the
  person was shown.
- **A copy of what was sent** is put in the Sent folder where the server kept none itself.
- **No link to a message:** a mail server has no web page for one.

## Where it connects

The mail servers of the common providers, each on the port mail is
read on (993) and the ports it is sent on (465, 587): Gmail, Yahoo,
iCloud (587 only), Fastmail, Zoho, AOL, GMX, Yandex (465 only), mail.com
and Microsoft (587 only). They are the manifest's `network_hosts`.
Every connection is opened with the standard's `Tunnel`, through the
network proxy, which opens those hosts on those ports and nothing
else. The proxy passes the bytes and reads none of them: the
connection is encrypted between this agent and the mail server.

**Another server is reached once a member adds it in the agent's
settings,** with its port, as `imap.example.com:993` and
`smtp.example.com:465`: a host added there is opened on the web's
ports (80, 443) only, unless its port is written with it. The account
names the same servers with the same ports, and the agent connects on
the port written there. A server the account names without one is
tried on mail's own ports (993; 465, then 587); when the network proxy
refuses it, the refusal names the host and port a member adds.

## What it never does

It deletes no mail, moves none and marks none as read: folders are
opened to be read. The one thing it writes to a mailbox is the copy of
what it sent.
