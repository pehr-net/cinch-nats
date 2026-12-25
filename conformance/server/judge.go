// What nats-server's own parser makes of a client's bytes. steps/conformance.sh lays this file over the
// package `server` as a new one (go build -overlay); nothing of nats-server is changed.
//
// The parser acts on a message as soon as it has read it: it routes, answers or closes. So bytes are given
// one at a time, and just before the byte that ends a message its fields are taken from the parser's state.
// The next message starts with a new client. SUB and UNSUB split their line only when they act, so those
// run, on a client with no account, and the subscriptions they leave are read.
package server

import (
	"bytes"
	"encoding/hex"
	"fmt"
	"net"
	"strings"
	"sync"
)

func judged() *client {
	near, _ := net.Pipe()
	return &client{srv: judgeServer(), msubs: -1, mpay: 1 << 20, mcl: MAX_CONTROL_LINE_SIZE,
		mccl: 1 << 20, headers: true, nc: near, subs: map[string]*subscription{}}
}

var judgeServer = sync.OnceValue(func() *Server { return New(&Options{NoLog: true, NoSigs: true}) })

func field(b []byte) string { return "x" + hex.EncodeToString(b) }

func optional(b []byte) string {
	if b == nil {
		return "-"
	}
	return field(b)
}

// Judge answers with the messages read, then `end`, `more` or `no`.
func Judge(data []byte) string {
	var said []string
	c := judged()
	for i := 0; i < len(data); i++ {
		b, one := data[i], data[i:i+1]
		message := ""
		if b == '\n' {
			switch c.state {
			case OP_PING:
				message = "ping"
			case OP_PONG:
				message = "pong"
			case OP_PLUS_OK:
				message = "ok"
			case MINUS_ERR_ARG:
				message = "err " + field(c.argBuf)
			case INFO_ARG:
				message = "info " + field(c.argBuf)
			case CONNECT_ARG:
				message = "connect " + field(c.argBuf)
			case MSG_END_N:
				h, p := []byte(nil), c.msgBuf[:c.pa.size]
				if c.op == 'H' || c.op == 'h' {
					h, p = p[:c.pa.hdr], p[c.pa.hdr:]
				}
				message = fmt.Sprintf("pub %s %s %s %s", field(c.pa.subject), optional(c.pa.reply), optional(h), field(p))
			case SUB_ARG:
				if c.parse(one) != nil {
					return strings.Join(append(said, "no"), "; ")
				}
				for _, s := range c.subs {
					message = fmt.Sprintf("sub %s %s %s", field(s.subject), optional(s.queue), field(s.sid))
				}
				if message == "" {
					message = "sub that left nothing"
				}
			case UNSUB_ARG:
				// Any word may be the id, so each is given a subscription first.
				for _, w := range bytes.FieldsFunc(c.argBuf, func(r rune) bool { return r == ' ' || r == '\t' }) {
					c.subs[string(w)] = &subscription{client: c, subject: []byte("a"), sid: bytes.Clone(w)}
				}
				before := map[string]*subscription{}
				for k, s := range c.subs {
					before[k] = s
				}
				if c.parse(one) != nil {
					return strings.Join(append(said, "no"), "; ")
				}
				for k, s := range before {
					if c.subs[k] == nil {
						message = "unsub " + field(s.sid) + " -"
					} else if s.max > 0 {
						message = fmt.Sprintf("unsub %s %d", field(s.sid), s.max)
					}
				}
			}
		}
		if message != "" {
			said, c = append(said, message), judged()
		} else if c.parse(one) != nil {
			return strings.Join(append(said, "no"), "; ")
		}
	}
	if c.state == OP_START {
		return strings.Join(append(said, "end"), "; ")
	}
	return strings.Join(append(said, "more"), "; ")
}
