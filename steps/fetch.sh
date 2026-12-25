# The upstreams the port follows and is judged by, each at upstream.json's commit; and what building
# nats-server takes: Go, and the modules its go.sum names; and the crates compare.cinch is built with. Nothing fetched is run here (port.json, step
# "fetch", in the fetch sandbox): steps/conformance.sh builds without a network, where Go holds each
# module against go.sum.
set -eo pipefail
python3 -I -c '
import json
for k, u in json.load(open("upstream.json"))["upstreams"].items():
    print(k, u["repo"], u["commit"])' | while read -r name repo commit; do
  dir="$PORT_SRC/$name"
  if [ "$(git -C "$dir" rev-parse HEAD 2>/dev/null)" != "$commit" ]; then
    rm -rf "$dir"; git init -q "$dir"
    git -C "$dir" fetch -q --depth 1 "$repo" "$commit"
    git -C "$dir" -c advice.detachedHead=false checkout -q FETCH_HEAD
  fi
  git -C "$dir" log -1 --format="$name %H %cs"
  du -sh "$dir" | cut -f1
done
python3 -I conformance/fetch-go.py "$PORT_SRC"

cargo fetch --locked --quiet --manifest-path routes/crates/Cargo.toml 2>&1
