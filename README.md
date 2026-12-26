# cinch-nats

The messages of the NATS client protocol in Cinch: read from the bytes received so far, and written.
There is no networking. It ports that part of the Rust client `async-nats` 0.53.0 (nats-io/nats.rs at
808c14902, Apache-2.0) and adds reading what a client sends, which that crate does not do. It is one
of the Cinch Ports.

**An independent port, owned by Pehr Anderson, in deference to the upstream authors.** It is not
affiliated with or endorsed by the NATS authors, Synadia, the Cloud Native Computing Foundation or
the Cinch project. Where this library misreads a message, the bug is ours.

## Status

**Many short messages in one large buffer are slow through `next_message`, from Rust and Python** (found 2026-12-26).
Each call copies the whole buffer it is given, so the cost is far more than the messages' size. By calculation, not
measured: reading 1 MiB of `+OK` lines, each call given all that is left, copies some 110 GB. Until this is repaired, pass
a short window of the buffer first, and more only when the answer is 0, which says that the message needs it. From
Cinch, `read` copies nothing.

As of 2026-12-25 the reader, the header reader and the writer compile with the pinned Cinch, and their 25 tests by
hand pass. Compared with nats-server's and nats.c's parsers on 60,016 pieces of a stream, it differs only in the
ways listed below (Conformance); both come from the NATS project, so they count as one judge. **Header blocks have two**:
nats.c's reader of headers and Python's email parser, on 30,000 blocks, with no difference that is not listed. **Its claims are proved** (Claims), for the compiler
and options proofs/result.json names. **Called from Rust and from Python**, installed as a crate and as a wheel, it
gives the same right answers on 27 of 27 cases, two of them of a million bytes, and leaks nothing (conformance/routes/result.json), on x86-64 Linux
only. Neither package is published.

## Scope

| Part | What | State |
| --- | --- | --- |
| `INFO`, `MSG`, `HMSG`, `+OK`, `-ERR` | What a server sends: read and written | Tested by hand |
| `CONNECT`, `PUB`, `HPUB`, `SUB`, `UNSUB` | What a client sends: read and written | Tested by hand |
| `PING`, `PONG` | Sent by both | Tested by hand |
| Header blocks | The version line with its status, and each name and value; a block made from names and values | Tested by hand, and against nats.c and Python's email parser |
| The JSON in `INFO` and `CONNECT` | Its bytes, unread | Later, perhaps by the standard library's JSON |
| Whether a subject is a good one, and which a wildcard matches | Nothing: a subject is any word without a blank | Later |
| Networking, TLS, authentication, reconnecting, JetStream | Nothing | Left out |
| The protocols between servers (routes, gateways, leaf nodes), MQTT, WebSocket framing | Nothing | Left out |

`nats/read` and `nats/write` are what a program imports, with `nats/message` for the messages, `nats/header`
for header blocks and `nats/copy` to keep a field after its buffer is gone.

**From Rust and Python** (`cinch-nats.cinch`): `next_message`, how many bytes the message at the start of the data
takes, and `check_headers`, whether a header block is well formed ([docs/package-readme.md](docs/package-readme.md)).
A user of async-nats or nats-py will miss the rest: a message's subject, reply subject, payload and headers are not
handed over, nothing can be written, and there is no client behind them. From Cinch all but the client is there.

## Reading

A caller appends what arrives to a buffer and calls `read` with its limits. The answer is a message and
the position after it, `More` while the message is not whole, or `Refused` with the reason. The reader
keeps nothing between calls, so a message may be cut at any byte.

- **Nothing is copied.** A message's fields are ranges of the caller's buffer, good until it changes.
- **A stated length takes no memory.** `MSG a 1 900000000` gives `More` or `PayloadTooLarge` and nothing is
  set aside for it. `More` says how many bytes are missing: let the buffer grow as they arrive.
- **The caller sets three limits**: a control line, the longer line of `INFO` and `CONNECT`, and a payload
  with its headers. `usual` has nats-server's defaults for the first and last, 4096 bytes and 1 MiB.
- **An unfinished message is read again from its start** at each call. With a payload that arrives in many
  pieces, wait for the bytes `More` asks for before asking again.

After a refusal the stream cannot be trusted: nothing says where the next message starts.

## Where it differs from others

Implementations read bad input differently. Two that disagree on where a message ends can be made to
read different messages from the same bytes, so where they differ this library refuses.

| Input | Here | async-nats 0.53.0 | nats-server 2.15.4 |
| --- | --- | --- | --- |
| A line ending in a newline alone | Refused | Read on to the next full line end, and what is between is dropped or misread | Accepted |
| `PINGS`, `+OKAY`, `PING 1` | Refused | Read as `PING`, `+OK`, `PING` | Read as `PING`, `+OK`, `PING` |
| `ping` | Read | Refused | Read |
| A payload not followed by a line end | Refused | The two bytes are dropped unseen | Refused |
| A size of ten digits or more, or `+5` | Refused | Read | Refused |
| `UNSUB 1 1000000000` | Refused | (not read) | Read as a count that is not positive, which unsubscribes at once |
| `INFO{}` without a space | Refused | Refused | Accepted |
| A subscription id that is not a number, `MSG a b 1` | Read | Refused | (not read) |
| A header value over two lines | Refused | The lines are joined | (not read) |
| A header block without the empty line at its end | Refused | Read | (not read) |

nats.c, too, reads the bare newline, the bytes after `PING`, the payload without its line end and sizes of ten digits.
It hands a message over at the carriage return after its payload, where this library waits for the newline. It
keeps an id as a number, so one that is not a number below 2^63 is refused or changed there, and kept here.

In a header block nats.c reads much that this library refuses: a line ended by a newline alone or holding a lone
carriage return, a value over two lines, no empty line at the end or two, a version run together with what
follows (`NATS/1.0503`), any three bytes as a status, and a name that is empty or even runs over a line end.
Of a value both read, it drops what follows a zero byte, and a vertical tab or form feed at an end; this library
keeps them. It takes a tab before a status for the status's first byte. Python's email parser, which reads the
lines after the version, also takes the first four.

async-nats's column is from reading its source, not from running it.

The writer refuses a field that would change the message: a subject with a space or a line end in it, for
one. async-nats's writer relies on its callers for that.

## Claims

Stated in port.json and proved, with the answers in proofs/result.json: every byte read is in bounds, no trap is
reached and every loop ends, on any input and any limits, **as long as memory and stack do not run out**; and no
function has an effect or calls C. The false programs under `proofs/false` were each refused.

**That a stated length takes no memory is not proved.** Cinch's types do not say what a function allocates.
It can be read from the source: `nats/read` and `nats/header` import nothing that makes a buffer. That an
answer is right is tested, not proved.

## Conformance

**No difference that is not listed**, on 2026-12-25: 28,393 of 29,735 pieces give the same answer as nats-server and
26,354 of 30,281 the same as nats.c, and every other one is of a kind in the table above, a refusal on one side while the
other waits for more bytes, or nats.c's early hand-over (`conformance/verdict.txt` counts each kind). Of the messages
written back, nats-server reads all 18,002 the same, and nats.c all but 390 of 17,546, whose ids it cannot hold. The
first run had found a fault here, since fixed: a zero byte before an operation's name was ignored.

The protocol has no official test suite that we know of. `run.py conformance` gives this
library and two parsers about 60,000 pieces of a stream: messages one after another, the same with one edit,
and the same cut short.

- **nats-server 2.15.4** (Go) judges what a client sends. Its parser refuses a server's messages.
- **nats.c 3.15.0** (C) judges what a server sends. Its parser refuses a client's.

**These count as one judge, not two.** Each covers one direction. Both come from the NATS project, and the C
parser has the Go parser's states under the same names. A mistake the project makes everywhere would not
show. Neither shares source with async-nats, which this port follows.

**Header blocks** pass both parsers unread, so they are asked about by themselves: 30,000 generated blocks, a
third whole, a third with one edit and a third cut short. nats.c's own reader of headers judges the status, the
description and each name's values, but keeps no order between names. Python's email parser judges the order, the
names and the values, never the first line; it is no part of the NATS project and **counts as a second judge**.
nats.c gives the same answer for 20,996 of the 30,000, and the email parser for 13,781 of the 16,860 whose first line
is good; every other one is of a kind listed above. The 10,226 blocks read to their end are written again by
`nats/write`: the email parser reads all of them the same, and nats.c all but 3,866, each with a value it cuts.

Every message, field and refusal must agree, except where the table above says this library refuses more; each
of those is recognised from the bytes. Each message read is then written by `nats/write` and given to the same
parsers, where nothing may differ but the ids nats.c cannot hold. `UNSUB 1 0` and `UNSUB 1` count as one answer,
since nats-server does the same for both. Both parsers are built unchanged, and what stands in for the rest of the
server and the client is in `conformance/server` and `conformance/client`.

**Not covered:** async-nats itself.

Building nats-server takes Go 1.27.5 (BSD-3-Clause) and the eleven modules its go.sum names. `run.py fetch` puts
them beside the upstreams' sources and installs nothing; Go checks the modules against go.sum.

## How much of async-nats is here

<!-- coverage:begin -->
Counted by feature, so roughly, against the Rust crate async-nats 0.53.0, and nats-py 2.17.0 where it has more: 51 public features, of which 31 are planned here.

| | of all features | of the planned ones |
|---|---|---|
| Code | 35% (18 of 51) | 58% (18 of 31) |
| Tests | 29% (15 of 51) | 48% (15 of 31) |
| Proved in bounds | 35% (18 of 51) | 58% (18 of 31) |
| Proved never to trap | 35% (18 of 51) | 58% (18 of 31) |
| Proved to end | 35% (18 of 51) | 58% (18 of 31) |
| Proved right | 0% (0 of 51) | 0% (0 of 31) |

Code: we have it, for a program in Cinch; what Rust and Python can call is said elsewhere on this page. Tests: its answers were compared with the reference or an official test set. The three proofs of safety are counted apart: in bounds (every read and write by index stays inside its buffer), never to trap (running out of memory or stack is not counted as one), and always to end. All three hold of 35% (18 of 51), which is the one figure the results page gives. Proved right: that it gives the right answer is proved. A proof is of the port's own code: what that calls in the standard library is outside it, unless the claim says otherwise. A function with no read by index, or nothing that can trap, is ticked only where a claim covers it, and a type or a constant has nothing to prove and is not. Computed from the committed list and results, never typed in.

**Not written yet:** `Read: an error as its kind, such as an authorization failure`, `Read: the fields of INFO`, `Read: whether a server's version is recent enough`, `Write: the JSON of CONNECT from its fields`, `Headers: a value, the last value or all values of a name`, `Headers: a value added or replaced`, `Headers: the names NATS gives a meaning`, `Headers: equality`, `Status: its class, such as a client error`, `Status: the numbers NATS uses, by name`, `Subject: checked`, `Subject: equality and ordering`, `Message, headers, status and subject: Serialize and Deserialize`.

**Left out on purpose:**

- `Client: connecting, and its options`, `Client: server addresses`, `Client: TLS`, `Client: signing in by token, password, NKey, JWT or credentials file`, `Client: reconnecting, and the pool of servers`, `Client: WebSocket`, `Client: publishing`, `Client: subscribing, by queue group too`, `Client: requests and their replies`, `Client: flushing and draining`, `Client: events, state and statistics`, `JetStream: publishing`, `JetStream: streams`, `JetStream: consumers`, `JetStream: acknowledging a message`, `JetStream: key-value buckets`, `JetStream: object stores`, `Services: endpoints, groups and their statistics`, `nats-py: a round trip timed`: it needs a client on a network; this port is the messages alone
- `nats-py: unique ids (NUID)`: it names inboxes, for a client
<!-- coverage:end -->

## Speed

cinch-nats takes 1.5 to 2.9 times as long as async-nats's reader, which is written in Rust, and nats-py, which is
written in Python, 3.4 to 4.9 times as long as cinch-nats. `run.py compare` times the three on what a server sends,
in one process and on one clock (compare.cinch): messages of 16 bytes, messages of 128 bytes with three headers, all
read, and messages of 4,096 bytes. There is no network and no `PING`, `INFO` or error among them.

**These times are of the library before its reader was changed, and it has not been timed since.** The reader now keeps
the words of a line as positions instead of making a list of them. By callgrind's count it runs 41% fewer instructions
for the small messages, 32% fewer for those with headers and 42% fewer for the large ones; that is a count, not a time.

The calls timed from now on are longer: each reads its stream several times over, so that the fastest reader takes at
least a millisecond. In the calls below that took as little as 0.2, `large` came out between 1.3 and 1.6 from one
launch to the next. The cases have new names, and their times are not to be compared with these.

**async-nats's column is its internal reader without its network code, not a function its users can call.** Its own source
files for reading are built unchanged from the pinned commit; none is committed here.

The three do different work for the same answer:

| | cinch-nats | async-nats's reader | nats-py |
| --- | --- | --- | --- |
| Gets the stream | In one buffer, read in place | Copied into its buffer of 65,535 bytes, as from a socket | In pieces of 32,768 bytes, as its client reads a socket |
| Payload | A range of the buffer | Shared with its buffer, not copied | Copied |
| Subject, header names and values | Ranges of the buffer | Copied into values of their own | Copied; headers decoded to text |
| The line end after a payload | Checked | Skipped unseen | Skipped unseen |
| Text checked as UTF-8 | No | The message's line and its headers | No; bad bytes in a header's value are replaced |
| The subscription id | Any word | Checked to be a number | Checked to be a number |
| Limits on the length of the line and the payload | Checked | None | None |
| A line break that is not a carriage return and a newline | Refused | Not refused | Not refused |
| The empty line that ends a header block | Checked | Not checked | Not checked |
| A header's name | Checked byte by byte | Checked, and well-known names kept as a number | Checked to be ASCII without blanks; a bad one is skipped |
| A subject | Any word | Any word | Any word |

So the checks are not equal, in either direction, and cannot be made so without changing a library: async-nats checks
UTF-8 and the subscription id, which cinch-nats leaves to its caller, and cinch-nats checks limits and line ends that
async-nats does not. bench/checks.json lists them for each case, with the place in each source where they were read.

nats-py's parser hands each message to its client, as in use; looking up the subscription and queueing the message, which
the client does next, is left out for all three.

<!-- portbench:begin -->
<!-- DO NOT CHANGE - Autogenerated by portbench render.py. Edit the records in bench/results/ (by a bench run) instead. -->

2026-12-25 on chatg: chatg, 12 cores (Intel(R) Core(TM) Ultra X7 358H, microcode 0x11a), a KVM guest on girdwood, kernel 7.0.0-56-generic, load 0.3, 2.7, 9.4 at the start; Cinch Stage 3 at upstream `dd48b4847` (2026-12-24), unpatched; `--opt 2`, LTO thin. Milliseconds, the median of 10 launches' medians, each over 20 rounds after a warm-up; the chart shows every round and each median's 95% interval. Every implementation gave the same answer. The full report, with every run so far: [bench/report/](bench/report/README.md).

![cinch-nats against async-nats-reader: from 1.5x slower (large) to 2.9x slower (small) (time per call, lower is faster): read the messages a NATS server sends · nats/compare/2026-12-25T1508-chatg](bench/report/2026-12-25T1508-chatg.svg)

Each round is a faint dot and each median a large one with its 95% interval; the axis is logarithmic.

**read the messages a NATS server sends, `nats/compare/2026-12-25T1508-chatg`: time per call in milliseconds, and Cinch's time over each other's.** Cinch is faster than async-nats-reader in 0 of 3 cases and slower in 3; faster than nats-py in 3 of 3 cases. A time is the median of 10 launches' medians, each over 20 rounds; a ratio is each launch's median of its rounds paired, then the median over launches, and below 1 Cinch is faster.

| case: what it times | cinch-nats, ms per call | async-nats-reader, ms per call | Cinch / async-nats-reader, time ratio, below 1 = Cinch faster | nats-py, ms per call | Cinch / nats-py, time ratio, below 1 = Cinch faster |
|---|---|---|---|---|---|
| read 4,000 messages of 16 bytes (small) | 1.27 | 0.447 | 2.87 | 4.30 | 0.297 |
| read 2,000 messages of 128 bytes with three headers each (headers) | 1.77 | 0.765 | 2.32 | 8.02 | 0.222 |
| read 1,000 messages of 4,096 bytes (large) | 0.316 | 0.209 | 1.50 | 1.54 | 0.204 |

Every difference is significant at p < 0.05 (Wilcoxon's signed-rank test on the paired ratios, and the 95% interval lies beyond 1 by more than 5%, the spread between separate runs).

Not like for like: async-nats-reader checks the subscription id is a number and UTF-8 of the control line, which Cinch does not, and Cinch checks lone line breaks in the control line, the control line's length limit, the payload's size limit and the line end after the payload, which async-nats-reader does not (in small, large); nats-py checks the subscription id is a number, which Cinch does not, and Cinch checks lone line breaks in the control line, the control line's length limit, the payload's size limit and the line end after the payload, which nats-py does not (in small, large); async-nats-reader checks the subscription id is a number, UTF-8 of the control line and UTF-8 of the headers, which Cinch does not, and Cinch checks lone line breaks in the control line, the control line's length limit, the payload's size limit, the line end after the payload, the header block ends in an empty line and lone line breaks in the headers, which async-nats-reader does not (in headers); nats-py checks the subscription id is a number, which Cinch does not, and Cinch checks lone line breaks in the control line, the control line's length limit, the payload's size limit, the line end after the payload, headers no longer than the message, the header block's version line, header names have no control characters, the header block ends in an empty line and lone line breaks in the headers, which nats-py does not (in headers).

What each checks of its input:

- every other case, cinch-nats: the control line's end, the operation's name, the number of arguments, the payload size is a number, the whole message is there, lone line breaks in the control line, the control line's length limit, the payload's size limit, the line end after the payload (read in the source, nats/read.cinch and nats/part.cinch at d5592d2)
- every other case, async-nats-reader: the control line's end, the operation's name, the number of arguments, the payload size is a number, the whole message is there, the subscription id is a number, UTF-8 of the control line (read in the source, async-nats 0.53.0, src/connection.rs, try_read_op)
- every other case, nats-py: the control line's end, the operation's name, the number of arguments, the payload size is a number, the whole message is there, the subscription id is a number (read in the source, nats-py 2.17.0, nats/protocol/parser.py, Parser.parse)
- `headers`, cinch-nats: the control line's end, the operation's name, the number of arguments, the payload size is a number, the whole message is there, lone line breaks in the control line, the control line's length limit, the payload's size limit, the line end after the payload, the header size is a number, a colon in each header line, header names are ASCII without blanks, headers no longer than the message, the header block's version line, header names have no control characters, the header block ends in an empty line, lone line breaks in the headers (read in the source, nats/read.cinch and nats/part.cinch at d5592d2, nats/header.cinch)
- `headers`, async-nats-reader: the control line's end, the operation's name, the number of arguments, the payload size is a number, the whole message is there, the subscription id is a number, UTF-8 of the control line, the header size is a number, a colon in each header line, header names are ASCII without blanks, headers no longer than the message, the header block's version line, header names have no control characters, UTF-8 of the headers (read in the source, async-nats 0.53.0, src/connection.rs, try_read_op, and src/header.rs)
- `headers`, nats-py: the control line's end, the operation's name, the number of arguments, the payload size is a number, the whole message is there, the subscription id is a number, the header size is a number, a colon in each header line, header names are ASCII without blanks (read in the source, nats-py 2.17.0, nats/protocol/parser.py, Parser.parse, and nats/aio/client.py, _process_headers and _parse_header_lines, which skip a bad header line and do not refuse it)
<!-- portbench:end -->

## Working here

Cinch, and anything third-party, runs only on a machine set aside for it, through cinch-ports'
driver and a runner ([cinch-ports](https://github.com/pehr-net/cinch-ports), "Runners"):

```bash
python3 ../cinch-ports/run.py --list
```

`stage3` runs the tests, `prove` checks the claims, and `exports` calls the library from Rust and Python as an
installed crate and wheel would.

## Layout

| Path | What it is |
| --- | --- |
| `nats/` | The library |
| `main.cinch`, `tests/` | The tests: the published examples whole and cut at every byte, each refusal, and what is written read back |
| `cinch-nats.cinch`, `conformance/routes/`, `package.toml`, `docs/package-readme.md` | The library as a Python wheel and a Rust crate, the calls that test both, and their page |
| `proofs/` | The checks behind port.json's claims, and false versions of each, which must be refused |
| `port.json`, `steps/`, `upstream.json`, `upstream-ledger.json` | What ships and runs, and what the port follows |
| `testee.cinch`, `conformance/` | The comparison: the questions, the judge, and the two parsers' harnesses |
| `compare.cinch`, `bench/`, `competitors/`, `routes/` | The speed comparison: the timed program, its input and records, and async-nats's and nats-py's sides |
| `scratch/` | This checkout's leavings, never committed |

## Licence

Apache-2.0 ([LICENSE](LICENSE)). [NOTICE](NOTICE) says what is whose.
