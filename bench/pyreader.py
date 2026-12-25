"""nats-py's side of compare.cinch: its Parser, given the stream in the pieces its client reads from a
socket, and its client's own reading of a header block. The client is never connected; what it would do with
a message, look up the subscription and queue it, is left out.
"""
from pathlib import Path

from nats.aio.client import DEFAULT_BUFFER_SIZE, Client
from nats.protocol.parser import Parser


class Reader(Client):
    def __init__(self):
        super().__init__()
        self.total = 0

    async def _process_msg(self, sid, subject, reply, data, headers):
        fields = await self._process_headers(headers)
        self.total += 1 + len(subject) + len(data)
        if fields:
            self.total += sum(len(k) + len(v) for k, v in fields.items())


async def read(data):
    client = Reader()
    parser = Parser(client)
    for i in range(0, len(data), DEFAULT_BUFFER_SIZE):
        await parser.parse(data[i:i + DEFAULT_BUFFER_SIZE])
    return client.total


def stream(path):
    return Path(path).read_bytes()


def messages(data):
    """Runs `read` to its end: nothing in it waits, so it needs no event loop."""
    running = read(data)
    try:
        running.send(None)
    except StopIteration as done:
        return done.value
    raise RuntimeError('the reader waited for something')
