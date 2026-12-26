# cinch-nats

Finds where a message of the NATS client protocol ends in the bytes received so far, by a library
written in Cinch. Linux, 64-bit. No networking.

**Many short messages in one large buffer are slow through `next_message`, from Rust and Python** (found 2026-12-26).
Each call copies the whole buffer it is given, so the cost is far more than the messages' size. By calculation, not
measured: reading 1 MiB of `+OK` lines, each call given all that is left, copies some 110 GB. Until this is repaired, pass
a short window of the buffer first, and more only when the answer is 0, which says that the message needs it.

```python
import cinch_nats

cinch_nats.next_message(b"MSG FOO.BAR 9 11\r\nHello World\r\n", 4096, 1 << 20, 1 << 20)   # 31
cinch_nats.next_message(b"MSG FOO.BAR 9 11\r\nHello", 4096, 1 << 20, 1 << 20)            # 0: read more
```

| Function | Gives |
| --- | --- |
| `next_message(data, line, json_line, payload)` | how many bytes the first message takes; 0 while it is not whole; a refusal's code, negated |
| `check_headers(block)` | 0 when a header block reads to its end, else a refusal's code |

`line`, `json_line` and `payload` are the most, in bytes, that a control line, the line of an `INFO` or
`CONNECT`, and a payload may take. The Rust crate has the same functions and gives the same answers.
The codes are listed at the top of `cinch-nats.cinch`.

An independent port of part of the Rust crate `async-nats`, not affiliated with or endorsed by its
authors, Synadia or the Cloud Native Computing Foundation. Apache-2.0.
