"""Hold this library's reading and writing against the two parsers of the NATS project: nats-server's for
what a client sends, nats.c's for what a server sends (README, "Conformance").

    judge.py OURS SERVER CLIENT WORK RESULT

OURS, SERVER and CLIENT are the programs steps/conformance.sh builds. Exit 1 on any difference that is not
one of those the README lists; each of those is recognised by the bytes in question, never by our answer alone.
Then every message read is written by nats/write, and what was written is asked again: there nothing may differ but the ids
that nats.c cannot hold. Header blocks by themselves go to nats.c's reader of headers and to Python's email parser, which
shares nothing with either. The counts go to RESULT, the listed differences in a section of their own and in no total.
"""
import datetime
import email.parser
import json
import os
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import questions  # noqa: E402

SEED, COUNT = 20261225, 20000
SUITE = ("generated client and server messages, whole, split, joined and damaged, read and written again, held against "
         "nats-server's parser for what a client sends and nats.c's for what a server sends; and header blocks, "
         "against nats.c's reader of headers and Python's email parser")

# Where this library refuses and a judge reads on: our reason, and what the bytes from there must look like.
# `both` is for either judge.
STRICTER = {
    'both': [
        ('a newline without a carriage return', 'BareNewline', rb'[^\r\n]*\n'),
        ('a carriage return without a newline', 'StrayReturn', rb'[^\r\n]*\r([^\n]|$)'),
        ('more behind PING, PONG or +OK', None, rb'(?i:ping|pong|\+ok)[^\r\n]+\r\n'),
        ('nothing behind INFO, CONNECT or -ERR', None, rb'(?i:info|connect|-err)[ \t]*\r\n'),
        ('a line past the limit, whose words alone are not', 'LineTooLong', rb'[^\r\n]{4097,4104}\r\n'),
    ],
    'c': [
        ('INFO or CONNECT without a space', 'UnknownOperation', rb'(?i:info|connect)[^ \t\r\n]'),
        ('UNSUB with a count that is no number of up to nine digits', 'BadNumber', rb'(?i:unsub)[ \t][^\r\n]*\r\n'),
    ],
    's': [
        ('a size of ten digits or more', 'BadNumber', rb'(?i:h?msg)[ \t][^\r\n]*\d{10}'),
        ('a payload not followed by a line end', 'MissingPayloadEnd', rb'(?i:h?msg)[ \t]'),
        ('a payload past the limit', 'PayloadTooLarge', rb'(?i:h?msg)[ \t]'),
        ('a line past the limit', 'LineTooLong', rb'[^\r\n]{4097,}\r\n'),
    ],
}


def ask(program, path):
    out = subprocess.run([program, path], stdout=subprocess.PIPE, check=True).stdout.decode()
    return out.split('\n')[:-1]


def parts(answer):
    *read, last = answer.split('; ')
    return read, last


UNHELD = 'no 63-bit number'


ID = 'an id that is no number below 2^63: refused or changed by the judge, kept here'


def as_number(m):
    """nats.c keeps a subscription id as a number; ours keeps its bytes."""
    if m.startswith('msg '):
        w = m.split(' ')
        sid = bytes.fromhex(w[2][1:])
        w[2] = str(int(sid)) if re.fullmatch(rb'\d+', sid) and int(sid) < 2**63 else UNHELD
        return ' '.join(w)
    return m


def compare(side, data, ours, theirs):
    """None when the answers agree, else the listed difference, else the word DIFFERS."""
    (a, end), (b, their_end) = parts(ours), parts(theirs)
    if side == 's':
        a = [as_number(m) for m in a]
    else:   # To unsubscribe after no more messages is to unsubscribe at once, and nats-server keeps no difference.
        a = [re.sub(r'^(unsub \S+) 0$', r'\1 -', m) for m in a]
    why, _, at = end.partition(' @')
    if a == b and why.split(' ')[0] == their_end:
        return None
    if a == b and end == 'more' and their_end == 'no':
        return 'refused by the judge while this library waits for the rest'
    if why.startswith('no ') and a == b[:len(a)]:
        if a == b and their_end == 'more':
            return 'refused here while the judge waits for the rest'
        for what, reason, look in STRICTER['both'] + STRICTER[side]:
            if (reason is None or why == 'no ' + reason) and re.match(look, data[int(at):]):
                return 'read by the judge, refused here: ' + what
    if side == 's':
        first = next((i for i, m in enumerate(a) if b[i:i + 1] != [m]), None)
        if first is not None and f' {UNHELD} ' in a[first]:
            return ID
        if end == their_end == 'more' and b[:-1] == a and data.endswith(b'\r') and b[-1].startswith('msg '):
            return 'handed over by the judge at the carriage return, before the newline this library waits for'
    return 'DIFFERS'


def run(title, asked, programs, work, sections, strict=False):
    path = work / 'questions.bin'
    path.write_bytes(questions.pack(asked))
    ours, server, client = (ask(p, path) for p in programs)
    if not len(asked) == len(ours) == len(server) == len(client):
        sys.exit(f'{title}: {len(asked)} questions; answers: {len(ours)}, {len(server)}, {len(client)}')
    seen, agreed, listed, read, shown, wrong = Counter(), Counter(), Counter(), Counter(), Counter(), 0
    written = []
    for (side, data), line, c, s in zip(asked, ours, server, client):
        answer, _, again = line.partition('\t')
        theirs = c if side == 'c' else s
        found = compare(side, data, answer, theirs)
        seen[side] += 1
        read.update(m.split(' ')[0] for m in parts(answer)[0])
        written.append((side, bytes.fromhex(again)))
        if found is None:
            agreed[side] += 1
        elif found == 'DIFFERS' or strict and found != ID:
            wrong += 1
            shown[side] += 1
            if shown[side] <= 15:
                print('DIFFERS', side, data[:200], '\n  ours  ', answer[:300], '\n  theirs', theirs[:300])
        else:
            listed[side, found] += 1
    for side, who in ('c', 'nats-server'), ('s', 'nats.c'):
        print(f'{title}, {who}: {agreed[side]} of {seen[side]} answers the same')
        apart = sum(n for (of, _), n in listed.items() if of == side)
        sections[f'{title}, {who}'] = {'passed': agreed[side], 'total': seen[side] - apart}
        if apart:
            sections[f'{title}, {who}: differs as the README lists, not in the total'] = {'passed': apart, 'total': apart}
        for (of, what), n in sorted(listed.items()):
            if of == side:
                print(f'    {n} {what}')
    print(f'{title}, messages read:', dict(sorted(read.items())))
    return wrong, [(side, b) for side, b in written if b]


# Header blocks: where this library refuses and a judge reads on. nats.c, then Python's email parser, as above.
FOLDED = ('a value that goes on over another line', 'BadHeaderName', rb'[ \t\x0b\x0c]')
LINE_ENDS = [
    ('a newline without a carriage return', 'BareNewline', rb'[^\r\n]*\n'),
    ('a carriage return without a newline', 'StrayReturn', rb'[^\r\n]*\r[^\n]'),
    ('no empty line at the end', 'HeadersUnended', rb'[^\r\n]*\r?\Z'),
]
LOOSER = {
    'nats.c': [
        *LINE_ENDS, FOLDED,
        ('a version run together with what follows', 'BadHeaderVersion', rb'NATS/1\.0[^ \t\r\n]'),
        ('a status that is no number from 100 to 999', 'BadStatus', rb'NATS/1\.0[ \t]+(?![1-9]\d\d[ \t\r])'),
        ('a name that is empty or holds a byte no name may, a line end included', 'BadHeaderName', rb'(?![!-9;-~]+:)'),
        ('two empty lines at the end', 'HeadersEndEarly', rb'\r\n\r\n\Z'),
    ],
    'email': [*LINE_ENDS, FOLDED],
}
CUT = 'a value that nats.c cuts at a zero byte, or that has a vertical tab or a form feed at an end, which it drops'
TABBED = 'a tab before the status: nats.c skips spaces only, and takes the tab for the start of the status'
SPACES = b' \t\n\v\f\r'


def fields_of(answer):
    """Our answer to a block: its status, its fields in order, and how it ends."""
    read, end = parts(answer)
    status = None
    if read and read[0].startswith('status '):
        _, code, words = read.pop(0).split(' ')
        status = code.encode(), bytes.fromhex(words[1:])
    return status, [tuple(bytes.fromhex(w[1:]) for w in f.split(' ')[1:]) for f in read], end


def grouped(status, fields, held):
    """The table nats.c makes of a block: each name's values. `held` is what it keeps of a value and of a description."""
    value, words = held
    table = {}
    for name, v in fields:
        table.setdefault(name, []).append(value(v))
    if status:
        table[b'Status'] = [status[0]]
        if words(status[1]):
            table[b'Description'] = [words(status[1])]
    return table


def looser(who, data, end):
    why, _, at = end.partition(' @')
    for what, reason, look in LOOSER[who]:
        if why == 'no ' + reason and re.match(look, data[int(at):], re.DOTALL):
            return 'read by the judge, refused here: ' + what
    return 'DIFFERS'


def by_client(data, ours, theirs):
    status, fields, end = fields_of(ours)
    read, their_end = parts(theirs)
    if end != 'end':
        return 'DIFFERS' if not end.startswith('no ') else None if their_end == 'no' else looser('nats.c', data, end)
    table = {bytes.fromhex(k[1:]): [bytes.fromhex(v[1:]) for v in vs] for k, *vs in (x.split(' ') for x in read)}
    if their_end != 'end':
        return 'DIFFERS'
    if table == grouped(status, fields, (bytes, bytes)):
        return None
    as_held = (lambda v: v.strip(SPACES).partition(b'\0')[0], lambda d: d.partition(b'\0')[0].strip(SPACES))
    if table == grouped(status, fields, as_held):
        return CUT
    if re.match(rb'NATS/1\.0 *\t', data):
        others = {k: v for k, v in table.items() if k not in (b'Status', b'Description')}
        return TABBED if others == grouped(None, fields, as_held) else 'DIFFERS'
    return 'DIFFERS'


def by_email(data, ours):
    """None or a difference, as `compare`; 'not asked' of a block refused for its first line, which is not email's."""
    _, fields, end = fields_of(ours)
    top, line_end, rest = data.partition(b'\r\n')
    if not line_end or end.endswith(' @0'):
        return 'not asked'
    m = email.parser.BytesHeaderParser().parsebytes(rest)
    def back(s): return s.encode('ascii', 'surrogateescape')
    read = [(back(k), back(str(v)).rstrip(b' \t')) for k, v in m.raw_items()]
    refused = bool(m.defects or m.get_payload())
    if end == 'end':
        return None if not refused and read == fields else 'DIFFERS'
    return 'DIFFERS' if not end.startswith('no ') else None if refused else looser('email', data, end)


def headers(title, asked, programs, work, sections, strict=False):
    path = work / 'blocks.bin'
    path.write_bytes(questions.pack(asked))
    ours, client = (ask(p, path) for p in programs)
    if not len(asked) == len(ours) == len(client):
        sys.exit(f'{title}: {len(asked)} questions; answers: {len(ours)}, {len(client)}')
    agreed, listed, shown, whole, written = Counter(), Counter(), Counter(), 0, []
    for (_, data), line, theirs in zip(asked, ours, client):
        answer, _, again = line.partition('\t')
        if answer.endswith('end'):
            whole += 1
            written.append(('h', bytes.fromhex(again)))
        for who, found in ('nats.c', by_client(data, answer, theirs)), ("Python's email parser", by_email(data, answer)):
            if found is None:
                agreed[who] += 1
            elif found == 'DIFFERS' or strict and found != CUT:
                shown[who] += 1
                if shown[who] <= 15:
                    print('DIFFERS', who, data[:300], '\n  ours  ', answer[:400], '\n  theirs', theirs[:400] if who == 'nats.c' else '')
            elif found != 'not asked':
                listed[who, found] += 1
    for who in 'nats.c', "Python's email parser":
        print(f'{title}, {who}: {agreed[who]} of {agreed[who] + shown[who] + sum(n for (w, _), n in listed.items() if w == who)} answers the same')
        apart = sum(n for (w, _), n in listed.items() if w == who)
        sections[f'{title}, {who}'] = {'passed': agreed[who], 'total': agreed[who] + shown[who]}
        if apart:
            sections[f'{title}, {who}: differs as the README lists, not in the total'] = {'passed': apart, 'total': apart}
        for (w, what), n in sorted(listed.items()):
            if w == who:
                print(f'    {n} {what}')
    print(f'{title}, read to the end: {whole} of {len(asked)}')
    return sum(shown.values()), written


def main(ours, server, client, work, result):
    work = Path(work)
    work.mkdir(parents=True, exist_ok=True)
    programs, sections = (ours, server, client), {}
    wrong, written = run('read', list(questions.questions(SEED, COUNT)), programs, work, sections)
    again, _ = run('written', written, programs, work, sections, strict=True)
    wrong_blocks, blocks = headers('header blocks read', list(questions.blocks(SEED, COUNT // 2)), (ours, client), work, sections)
    again_blocks, _ = headers('header blocks written', blocks, (ours, client), work, sections, strict=True)
    wrong, again = wrong + wrong_blocks, again + again_blocks
    print(f'{wrong + again} differences not listed')
    judged = [s for name, s in sections.items() if 'not in the total' not in name]
    commit = os.environ.get('PORT_COMMIT')
    Path(result).write_text(json.dumps({
        'suite': SUITE, 'passed': sum(s['passed'] for s in judged), 'total': sum(s['total'] for s in judged),
        'date': datetime.datetime.now(datetime.UTC).date().isoformat(), **({'port_commit': commit} if commit else {}),
        'sections': sections}, indent=1) + '\n')
    return 1 if wrong or again else 0


if __name__ == '__main__':
    sys.exit(main(*sys.argv[1:]))
