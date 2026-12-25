#!/usr/bin/env python3
"""Write the long route inputs in conformance/routes, about a million bytes of the format's smallest items, and check their answers.

    python3 conformance/long-routes.py

- long-headers.bin: a header block of 262,144 fields, each four bytes. Its answer, 0, is checked
  with Python's email parser, which must find every field and no defect.
- long-line.bin: a SUB whose blanks and subject are half a million bytes each. Its answer is the
  position after its line end.
"""
import email.parser
import pathlib

HERE = pathlib.Path(__file__).resolve().parent / 'routes'
FIELDS = 262_144

block = b'a:\r\n' * FIELDS + b'\r\n'
read = email.parser.BytesParser().parsebytes(block)
assert len(read.keys()) == FIELDS and not read.defects and read.get_payload() == ''
(HERE / 'long-headers.bin').write_bytes(b'NATS/1.0\r\n' + block)

line = b'SUB' + b' ' * 500_000 + b'a' * 500_000 + b' 1\r\n'
assert line.index(b'\r\n') + 2 == len(line)
(HERE / 'long-line.bin').write_bytes(line)
print('long-headers.bin: 0; long-line.bin:', len(line))
