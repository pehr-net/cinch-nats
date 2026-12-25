"""The questions this library and its judges are asked, the same for the same seed. Each is a letter, `c`
for bytes a client sends and `s` for a server's, then a space, a length, a newline and that many bytes: a few
messages one after another, or those with an edit, or cut short. `h` is for a header block by itself, `blocks`.
"""
import random

WORDS = [b'foo', b'FOO.BAR', b'a', b'_INBOX.x9', b'9', b'1', b'42', b'0', b'$SYS.*', b'>', b'a.b.c', b'\xc3\xa9', b'\x00', b'Q-1', b'007']
IDS = [b'1', b'9', b'42', b'0', b'999', b'007', b'9223372036854775806']
JSON = [b'{}', b'{"port":4222}', b'{"a": "b c"}', b'{ "v":\t1 }', b'x', b'{"e":"\xe2\x82\xac"}']
ERRORS = [b"'Unknown Protocol Operation'", b"'Stale Connection'", b'x', b"''", b'a  b']
HEADERS = [b'NATS/1.0\r\nBar: Baz\r\n\r\n', b'NATS/1.0\r\n\r\n', b'NATS/1.0 503\r\n\r\n', b'NATS/1.0 100 Idle Heartbeat\r\nA:b\r\nA: c\r\n\r\n',
           b'', b'junk', b'NATS/1.0\r\nx']
PAYLOADS = [b'', b'x', b'hello', b'\r\n', b'\n', b'PING\r\n', b'a\r\nb', b'\x00\xff', b'MSG a 1 0\r\n\r\n', b'z' * 300]
EDITS = [b'\r', b'\n', b'\r\n', b' ', b'\t', b'0', b'9', b'-', b'+', b'x', b'\x00', b'{', b'S', b'\xff', b'0000000000']


def blank(r):
    return b' ' if r.random() < 0.9 else r.choice([b'  ', b'\t', b' \t '])


def cased(r, name):
    return name if r.random() < 0.9 else bytes(r.choice([c, ord(chr(c).lower())]) for c in name)


def line(r, name, *words):
    return cased(r, name) + b''.join(blank(r) + w for w in words) + (b'' if r.random() < 0.95 else blank(r)) + b'\r\n'


def number(r, n):
    return str(n).encode().rjust(r.choice([1, 1, 1, 1, 1, 3, 9]), b'0')


def data(r, plain, headed, words):
    words = [*words, *([r.choice(WORDS)] if r.random() < 0.4 else [])]
    payload = r.choice(PAYLOADS)
    if r.random() < 0.4:
        h = r.choice(HEADERS)
        return line(r, headed, *words, number(r, len(h)), number(r, len(h) + len(payload))) + h + payload + b'\r\n'
    return line(r, plain, *words, number(r, len(payload))) + payload + b'\r\n'


def message(r, side):
    kind = r.random()
    if kind < 0.12:
        return line(r, r.choice([b'PING', b'PONG']))
    if kind < 0.16:
        return line(r, b'+OK')
    if kind < 0.22:
        return line(r, b'-ERR', r.choice(ERRORS))
    if kind < 0.3:
        return line(r, b'INFO' if side == 's' or r.random() < 0.3 else b'CONNECT', r.choice(JSON))
    if side == 's':
        return data(r, b'MSG', b'HMSG', [r.choice(WORDS), r.choice(IDS)])
    if kind < 0.5:
        return line(r, b'SUB', *(r.choice(WORDS) for _ in range(r.choice([2, 2, 3]))))
    if kind < 0.62:
        return line(r, b'UNSUB', r.choice(WORDS), *([number(r, r.choice([1, 5, 999999999]))] if r.random() < 0.5 else []))
    return data(r, b'PUB', b'HPUB', [r.choice(WORDS)])


def edited(r, s):
    at, new = r.randint(0, len(s)), r.choice(EDITS)
    return r.choice([s[:at] + new + s[at:], s[:at] + s[at + 1:], s[:at] + new + s[at + 1:]])


def limits():
    """A line and a payload at the limits the judges and this library are given, and past them."""
    for n in (4080, 4096, 4097, 5000):
        yield 'c', b'SUB ' + b'a' * n + b' 1\r\n'
        yield 's', b'MSG ' + b'a' * (n - 20) + b' 1 0\r\n\r\n'
    for n in (1048576, 1048577, 999999999):
        yield 'c', b'PUB a %d\r\nabc' % n
        yield 's', b'MSG a 1 %d\r\nabc' % n
    yield 'c', b'PUB a 1048576\r\n' + b'z' * 1048576 + b'\r\nPING\r\n'
    yield 's', b'MSG a 1 1048576\r\n' + b'z' * 1048576 + b'\r\nPING\r\n'


def questions(seed, count):
    yield from limits()
    r = random.Random(seed)
    for _ in range(count):
        side = r.choice('cs')
        s = b''.join(message(r, side) for _ in range(r.choice([1, 1, 2, 3])))
        yield side, s
        yield side, edited(r, s)
        yield side, s[:r.randint(0, len(s))]


VERSIONS = [b'NATS/1.0'] * 12 + [b'NATS/1.1', b'nats/1.0', b'NATS/1.0\t']
STATUSES = [b' 503', b' 100 Idle Heartbeat', b' 404 No Messages', b'  408  Request Timeout ', b' 409\tx', b' 999 a', b' ', b' 99', b' 099', b' 1000', b' OK', b' 503x', b'503']
NAMES = [b'a', b'A', b'Bar', b'X-Y_z.1', b'Nats-Msg-Id', b"!#$%&'*+-./;<=>?@[]^`{|}~", b'9', b'n' * 90]
VALUES = [b'', b'x', b'b c', b'x:y', b'a  b\t c', b'\xc3\xa9', b'\xff\x85', b'\x00', b'q\x00r', b'\x0bv\x0c', b'\x1c', b'NATS/1.0', b'v' * 300]


def block(r):
    s = r.choice(VERSIONS) + (r.choice(STATUSES) if r.random() < 0.4 else b'') + b'\r\n'
    for _ in range(r.choice([0, 1, 1, 2, 3, 5])):
        s += r.choice(NAMES) + b':' + r.choice([b' ', b' ', b' ', b'', b'\t', b'  ']) + r.choice(VALUES) + r.choice([b'', b'', b'', b' ', b'\t ']) + b'\r\n'
    return s + b'\r\n'


def blocks(seed, count):
    r = random.Random(seed)
    for _ in range(count):
        s = block(r)
        yield 'h', s
        yield 'h', edited(r, s)
        yield 'h', s[:r.randint(1, len(s) - 1)]


def pack(asked):
    return b''.join(b'%s %d\n%s' % (side.encode(), len(s), s) for side, s in asked)
