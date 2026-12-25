"""Hold this library's reading and writing against the two parsers of the NATS project: nats-server's for
what a client sends, nats.c's for what a server sends (README, "Conformance").

    judge.py OURS SERVER CLIENT WORK RESULT

OURS, SERVER and CLIENT are the programs steps/conformance.sh builds. Exit 1 on any difference that is not
one of those the README lists; each of those is recognised by the bytes in question, never by our answer alone.
Then every message read is written by nats/write, and what was written is asked again: there nothing may differ but the ids
that nats.c cannot hold. The counts go to RESULT, the listed differences in a section of their own and in no total.
"""
import datetime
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
         "nats-server's parser for what a client sends and nats.c's for what a server sends")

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


def main(ours, server, client, work, result):
    work = Path(work)
    work.mkdir(parents=True, exist_ok=True)
    programs, sections = (ours, server, client), {}
    wrong, written = run('read', list(questions.questions(SEED, COUNT)), programs, work, sections)
    again, _ = run('written', written, programs, work, sections, strict=True)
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
