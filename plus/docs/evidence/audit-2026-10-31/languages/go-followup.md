# Go environment follow-up, 2026-10-31

The earlier `testing is not in std` result is reproducible with the default
Go cache and avoidable with a temporary `GOCACHE`. Go is 1.26.6 darwin/arm64;
`GOROOT=/opt/homebrew/Cellar/go/1.26.6/libexec`, whose `src/testing/testing.go`
exists. The default cache is `~/Library/Caches/go-build`.

A scoped `go list -e -json testing` reports `Incomplete: true` and the same
missing-standard-package error under the default environment. Changing only
`GOCACHE=/tmp/rtk-sol-go/cache` resolves the package correctly. Changing only
`GOTOOLCHAIN=local GOWORK=off` does not. This isolates the effective cache path
as the local workaround; it does not establish why the default cache yields
the wrong result (cache contents versus accessibility remains unproven).
Note that `go list -e` exits 0 even when its JSON contains this error.

Copied only the existing module and two Go source files into
`/tmp/rtk-sol-go/fixture`; the original audit evidence is unchanged. Ran native
and explicit RTK versions of the two synthetic diagnostic checks with isolated
cache, local toolchain, workspace disabled, and network disabled:

```sh
cd /tmp/rtk-sol-go/fixture
env GOCACHE=/tmp/rtk-sol-go/cache GOTOOLCHAIN=local GOWORK=off GOPROXY=off GOSUMDB=off go test -vet=off -count=1 -v .
env GOCACHE=/tmp/rtk-sol-go/cache GOTOOLCHAIN=local GOWORK=off GOPROXY=off GOSUMDB=off go vet .
```

`-vet=off` deliberately allows the assertion fixture to run despite the
independent format mistake being checked by the second command. These are
intentional failures, so both native commands exit 1.

- Test: native and `rtk go test ...` both retain `TestFailure` and
  `main_test.go:3: assertion marker from go test`; both exit 1.
- Vet: native and `rtk go vet .` both retain
  `main.go:3:27: fmt.Printf format %d has arg "string" of wrong type string`;
  both exit 1. RTK moves the diagnostic from stderr to stdout.

Captured exact outputs in `go-followup-results.json` beside this report (copied from `/tmp/rtk-sol-go/results.json`). These narrow cases now
exercise the intended diagnostics instead of setup failure. They do not prove
general filter safety; native/bypass remains the prescribed diagnostic route.
No installation, network access, global cache deletion, or global configuration
change was needed. Use the temporary cache per command; the underlying default
cache behavior remains unresolved.
