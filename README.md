# rpclat-probe

Small probe for EVM JSON-RPC endpoints. It sends `eth_blockNumber` a few times
per endpoint and reports round-trip latency plus how far each node's head lags
the freshest head seen in the same run. Handy when nginx logs show a backend
that answers slowly or serves stale blocks.

## Usage

    python -m rpclat.cli endpoints.txt --samples 5

`endpoints.txt` holds one URL per line; `#` starts a comment and duplicates are
dropped:

    # local pair
    http://127.0.0.1:8545
    http://127.0.0.1:8546

Output is one row per sample with endpoint, status, latency, block height and
lag, followed by a summary line with median, p95 and max latency.

## Behaviour

- Samples run sequentially per endpoint, so keep `--samples` small on many hosts.
- Latency is wall clock around the whole HTTP exchange, including connection setup.
- Non-200 responses, malformed JSON and JSON-RPC errors are recorded as failures; the run continues.
- Freshness compares each reachable endpoint against the highest block in the run.
- `--db samples.sqlite` appends every sample and reports recent medians from history.
- `--json` emits the full report for scripts.
- Exit codes: `0` all endpoints answered, `1` at least one failure, `2` bad input.

## Caveats

- No keep-alive, retries, or auth headers yet; one connection per sample.
- Head lag only means something if the endpoints sit on the same chain and network.
- Timings taken from a laptop over VPN are noise; run it next to the node.

## Tests

    python -m unittest discover -s tests
