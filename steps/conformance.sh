# Ask this library, built by Stage 3, nats-server's parser and nats.c's the same questions, and judge the
# answers (conformance/judge.py); the verdict is printed and brought back (port.json, step "conformance").
# Both upstreams are built from the sources steps/fetch.sh left, without a network. Argument: the
# optimisation level (2).
set -eo pipefail
at="$PORT_CACHE/conformance"; mkdir -p "$at"
c="$PORT_SRC/nats.c/src"
cc -O1 -D_GNU_SOURCE -I"$c" -I"$c/include" -ffunction-sections -fdata-sections -Wl,--gc-sections \
  -o "$at/client" conformance/client/main.c "$c/parser.c" "$c/msg.c" "$c/hash.c" "$c/buf.c" "$c/util.c"

server="$PORT_SRC/nats-server"
python3 -I -c '
import json, sys
top, here = sys.argv[1:]
print(json.dumps({"Replace": {top + "/server/zz_judge.go": here + "/conformance/server/judge.go",
                              top + "/zz_judge/main.go": here + "/conformance/server/main.go"}}))' \
  "$server" "$PWD" > "$at/overlay.json"
export GOROOT="$PORT_SRC/go" GOPATH="$at/gopath" GOCACHE="$at/gocache" GOTOOLCHAIN=local GOFLAGS="-mod=readonly -modcacherw" \
  GOPROXY="file://$PORT_SRC/go-modules" CGO_ENABLED=0 GOTELEMETRY=off GOWORK=off HOME="$at"
# go.sum names every module, so Go refuses one that is missing there or differs. `mod verify` says so aloud.
(cd "$server" && "$GOROOT/bin/go" mod download && "$GOROOT/bin/go" mod verify)
(cd "$server" && "$GOROOT/bin/go" build -p "$(nproc)" -overlay "$at/overlay.json" -o "$at/server" ./zz_judge)

CINCH_SHARED_CACHE="$CINCH_STAGE3_CACHE" "$CINCH_PROJECT" --stage "$CINCH_STAGE3" --root . \
  --out "$PORT_CACHE/programs" --opt "${1:-2}" testee.cinch 2>&1 | tail -3

PYTHONDONTWRITEBYTECODE=1 python3 conformance/judge.py "$PORT_CACHE/programs/testee" "$at/server" "$at/client" "$at/work" "$PORT_OUT/result.json" \
  | tee "$PORT_OUT/verdict.txt"
