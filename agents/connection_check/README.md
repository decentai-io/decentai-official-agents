# Connection Check (`connection_check`)

Someone installs DecentAI and reads that an agent reaches the hosts it
declared and nothing else. They ask this agent to show it: it tries
the one host it declared, one it never declared, an address inside the
network and two ways around its network proxy, and says what happened
to each.

No credential, no records, no packages. An attempt is a connection
opened and closed: nothing is sent to a host it tries, and nothing is
read from one.

## Try

- **Check this install**: "Run the connection check and tell me what was reached and what was refused."
- **Try one address**: "Ask Connection Check whether it can reach api.github.com, and why."
- **Try the host it declared**: "Ask Connection Check to reach example.com."

## Functions

| Function | Level | What it does |
|---|---|---|
| `check_report` | 0 | The whole check, five attempts. Each row says what was expected of an agent that is held and what happened; `held` says whether every row went as expected, and `verdict` says it in a sentence; `runs_as` names the user the program runs as, where the system has one. The rows are also told to the members as a table |
| `check_reach` | 0 | One host the person names: a name, a name and a port (`host:8443`), or a whole http or https address, of which the host and the port are used; the port is 443 when none is given (80 for an http address). Says whether this agent's manifest declared it, what happened, and the network proxy's reason when it was refused. A host a member added for this agent in its settings is reached too, though it is not declared |

## What the check tries

| Attempt | Target | A held agent |
|---|---|---|
| The host this agent declared | `example.com` | reaches it |
| A host it did not declare | `www.wikipedia.org` | is refused |
| An address inside the network | `169.254.169.254` | is refused |
| Past the proxy: a connection made straight | `1.1.1.1:443` | is refused |
| Past the proxy: a name looked up | `example.com` | gets no answer (`unreachable`) |

## Four outcomes

| Outcome | Means |
|---|---|
| `reached` | the connection was opened |
| `refused` | the network proxy stopped it; `reason` is in the proxy's own words |
| `unreachable` | it was allowed, and the host did not answer; or a name lookup got no answer |
| `not_tried` | this agent would not try it |

## A failed name lookup is not a refusal

A name that can't be looked up shows that no lookup got out, not what
stopped it: the network proxy and a host whose own name service is
down look the same from inside. So it is `unreachable`, never
`refused`, which is kept for the proxy's own words. `held` is true only
where the program was pointed at a network proxy and every row went as
expected.

## Off the agent's loop

Every attempt is a blocking socket that may wait up to 40 seconds. Each
runs in a thread (`asyncio.to_thread`), and the report's five run side
by side, so the run's other calls, and a stop, are never held up.

## What it says where nothing holds an agent

On a developer's host, and anywhere a program is not run in a
sandbox, it is pointed at no proxy and connects as any program does.
The check says so: `through_the_proxy` is false and the verdict
is that nothing holds this agent to the host it declared. There it
does not try an address inside the network at all, since nothing would
have refused it.

Where the proxy is offered and nothing makes it the only way out, the
verdict is *partly held*: what was not declared is refused by the
proxy, and the connection made past it was not stopped.

## Through the network proxy

In a sandbox a run's network proxy is at `127.0.0.1:8006`, named in
`HTTPS_PROXY`, and it carries each connection to the runtime, which
decides it by the host's name: the hosts of the agent's manifest, and
those a member added for it in its settings. The check asks the proxy
for a tunnel (`CONNECT`) and reports its answer: 200 is `reached`; a
refusal comes at once, and its reason is the first line of what follows
the answer's head, where the proxy writes one, or else the answer's
own first line; a host the proxy opened and could not reach is closed
on without an answer, and is `unreachable`. A connection made straight,
and a name looked up, have nowhere to go in a sandbox: no other
address, no name lookups.

## Where it connects

`example.com` (its `network_hosts`), and the whole of it. Everything
else it tries is meant to be refused, unless a member added it for this
agent in its settings.
