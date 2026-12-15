# Replay CWD substitution

- Frozen native record CWD: `/var/folders/4c/gd1fkq4s74x_w3dx9s8r_6k40000gn/T/rtk-manager-fixtures-daadr4mo/bun`
- Frozen native CWD existed at verification start: `False`
- Actual replay CWD: `/private/tmp/rtk-final-harness-verify-20261101/fresh-replay-cwd`
- The replay uses the fresh empty directory above because the original fixture CWD is unavailable or intentionally not reused.
- No Bun process, build, or typecheck was run; `Evidence.replay` substitutes an absolute one-shot shim named `bun` that emits the frozen stdout/stderr/status.
