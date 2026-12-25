"""The streams compare.cinch reads: what a server sends for one subscription.

    input.py FOLDER

`small`: 4,000 messages of 16 bytes, every fourth with a reply subject. `headers`: 2,000 of 128 bytes, each with
three headers. `large`: 1,000 of 4,096 bytes. The same at every run. Prints what was written.
"""
import random
import sys
from pathlib import Path

SEED = 1


def subject(r):
    return '.'.join(r.choice(('orders', 'eu', 'us', 'created', 'sensor', 'temp', 'v1', 'log')) for _ in range(r.randint(2, 5)))


def message(r, size, reply, headers):
    words = [subject(r), str(r.randint(1, 999))] + (['_INBOX.' + '%022x' % r.getrandbits(88)] if reply else [])
    block = b''
    if headers:
        block = (f'NATS/1.0\r\nNats-Msg-Id: {r.getrandbits(64):016x}\r\nContent-Encoding: gzip\r\n'
                 f'Trace-Parent: 00-{r.getrandbits(128):032x}-01\r\n\r\n').encode()
        words.append(str(len(block)))
    line = f"{'HMSG' if headers else 'MSG'} {' '.join(words)} {len(block) + size}\r\n"
    return line.encode() + block + r.randbytes(size) + b'\r\n'


def main(folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    r = random.Random(SEED)
    streams = {
        'small': b''.join(message(r, 16, i % 4 == 0, False) for i in range(4000)),
        'headers': b''.join(message(r, 128, False, True) for _ in range(2000)),
        'large': b''.join(message(r, 4096, False, False) for _ in range(1000)),
    }
    for name, data in streams.items():
        (folder / name).write_bytes(data)
    print(', '.join(f'{name} {len(data):,} bytes' for name, data in streams.items()))


if __name__ == '__main__':
    main(*sys.argv[1:])
