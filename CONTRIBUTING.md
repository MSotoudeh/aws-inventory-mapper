# Contributing

## Setup

You need the AWS CLI and either Bash or PowerShell 5.1+. To try changes safely, use a profile with read-only permissions (for example the AWS-managed `ReadOnlyAccess` or `SecurityAudit` policy).

## Checks before a pull request

```bash
shellcheck scripts/*.sh
python -m pip install -r tests/requirements.txt
python -m pytest tests -n 4
```

The tests need the AWS CLI v2 but no AWS account; see the [README](README.md#testing).

Keep the Bash and PowerShell collectors in sync: a new resource type goes into both, with the same output file name, and into `FILES` in `tests/test_collectors.py`. The Bash script must keep working with Bash 3.2 (macOS), the PowerShell script with Windows PowerShell 5.1. If a call can return secrets, filter them out with `--query`, as for Lambda. Scripts must stay read-only (`describe`, `list`, `get` calls only).

## Branches and commits

Branch from the default branch using `feat/...`, `fix/...`, `docs/...` or `chore/...`. Use [Conventional Commits](https://www.conventionalcommits.org/), for example `feat(collector): add ecs list-clusters`. Never commit collected output; `aws_inventory/` and `*.json` are git-ignored.
