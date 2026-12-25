// Answers a client's questions of conformance/questions.py with nats-server's parser: main FILE.
package main

import (
	"bufio"
	"bytes"
	"fmt"
	"os"

	"github.com/nats-io/nats-server/v2/server"
)

func main() {
	all, err := os.ReadFile(os.Args[1])
	if err != nil {
		panic(err)
	}
	out := bufio.NewWriter(os.Stdout)
	defer out.Flush()
	for len(all) > 0 {
		at := bytes.IndexByte(all, '\n')
		var side string
		var size int
		if _, err := fmt.Sscanf(string(all[:at]), "%s %d", &side, &size); err != nil {
			panic(err)
		}
		if side == "c" {
			fmt.Fprintln(out, server.Judge(all[at+1:at+1+size]))
		} else {
			fmt.Fprintln(out)
		}
		all = all[at+1+size:]
	}
}
