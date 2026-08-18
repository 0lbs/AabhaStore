# Command execution & development server policy

## Development servers
- Never start, stop, restart, or background frontend or backend development servers.
- Assume persistent services are managed by the user in a dedicated terminal.

## Forbidden commands (cause Cline to hang)
- Do not use `nohup`, `&`, `disown`, `sleep`, `tail -f`, `watch`, or other daemon-management commands.
- Do not run interactive commands that wait for stdin (prompts, password input, pagers like `less`/`more`).
- Do not run long-running or non-terminating commands (dev servers, watch modes, `npm run dev`, `python manage.py runserver`).

## Required command hygiene
- Run only finite commands that start, produce output, and exit.
- Add `--no-pager` / `-y` / `--yes` flags to suppress interactive prompts and pagers.
- Redirect stderr to stdout with `2>&1` so error output is not lost.
- Force unbuffered output where needed (`python -u` or `PYTHONUNBUFFERED=1`) so output streams back instead of buffering.
- Prefer non-interactive flags over stdin input; pass values as arguments, not via prompts.
- When chaining multiple commands, separate them properly with `&&` (or `;` when a failure should not stop the chain) and ensure the whole chain is a single valid bash command.

## Validation commands
- For frontend validation, run the finite command `cd frontend && npm run build`.
- For backend validation, run only finite checks or tests (e.g. `python manage.py check`, `python manage.py test`) and report the exact command and result.
- If a command produces no output or appears to hang, treat the result as unverified: do not assume success. Run a follow-up finite check (e.g. `test -f`, `ls`, `grep`) to verify, or ask the user to paste the output.