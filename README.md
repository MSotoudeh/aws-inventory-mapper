# AWS Inventory Mapper

Small read-only scripts that dump a snapshot of the main resources of an AWS account to JSON files, so you can see what is there before you change anything.

## Status

**Active, early stage.** The collector works for nine resource types in one region; for what is missing, see [docs/HISTORY.md](docs/HISTORY.md).

## What it does

Asks for an AWS CLI profile, shows which account it belongs to, then runs read-only AWS CLI `describe`/`list` calls and writes one JSON file per resource type into `aws_inventory/`:

| File | AWS CLI call |
| --- | --- |
| `ec2_instances.json` | `ec2 describe-instances` |
| `vpcs.json` | `ec2 describe-vpcs` |
| `subnets.json` | `ec2 describe-subnets` |
| `security_groups.json` | `ec2 describe-security-groups` |
| `rds_instances.json` | `rds describe-db-instances` |
| `lambda_functions.json` | `lambda list-functions` (environment variable names only, no values) |
| `s3_buckets.json` | `s3api list-buckets` |
| `iam_users.json` | `iam list-users` |
| `load_balancers.json` | `elbv2 describe-load-balancers` |

Only the default region of the chosen profile is queried. Nothing is modified in the account. The output is account data: it is git-ignored, keep it out of public places.

### When a call fails

A file `NAME.json` only ever holds the result of a successful call. If a call fails (missing permission, network), the AWS CLI error is shown, the script lists the failed resources at the end and exits with code 1. The file of an earlier run is then kept as `NAME.previous.json`, so old data is neither lost nor mistaken for current data. A missing file means "unknown", not "no resources".

If the account cannot be identified at all (wrong profile, expired login, no region), the script stops before changing any file.

## How it works

Two equivalent scripts (Bash and PowerShell) share one flow: check that `aws` is installed, choose a profile, confirm the account with `sts get-caller-identity`, loop over a list of (label, CLI command, output file). `scripts/run-collect.bat` is a double-click wrapper for the PowerShell script on Windows. The files are the plain JSON of the AWS CLI (UTF-8), for use with `jq`, your own scripts or manual diagrams. They are not in the layout that [CloudMapper](https://github.com/duo-labs/cloudmapper) reads; it has its own `collect` command.

Not implemented yet: ECS, ECR, route tables, gateways, network ACLs, multi-region and multi-account collection.

## Quick start

Prerequisite: [AWS CLI](https://aws.amazon.com/cli/) v2 with read-only access to the account and a region.

Bash (Linux, macOS, WSL, Git Bash):

```bash
./scripts/collect-aws-inventory.sh
```

PowerShell (Windows):

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\collect-aws-inventory.ps1
```

Windows one-click: double-click `scripts\run-collect.bat`.

Results appear in `aws_inventory/` in the directory you ran the script from.

## Configuration

The scripts are interactive and read no configuration file. They honour the standard AWS CLI environment (`AWS_REGION` / `AWS_DEFAULT_REGION` select the region). There is no `.env` file.

The answer to the profile prompt decides which credentials are used:

- A profile name: that profile, even if access keys are set in the environment.
- Enter, with `AWS_PROFILE` set: that profile.
- Enter, without `AWS_PROFILE`: whatever the AWS CLI finds itself (keys in the environment, the `default` profile, an instance role).

## Project layout

```
scripts/   collect-aws-inventory.sh / .ps1 collectors, run-collect.bat wrapper
docs/      project history
tests/     end-to-end tests against a simulated AWS
```

## Testing

The tests run the real scripts and the real AWS CLI against [moto](https://github.com/getmoto/moto), a local AWS simulator. No AWS account is needed. They test every shell they find (Bash, PowerShell 7, Windows PowerShell 5.1):

```bash
python -m pip install -r tests/requirements.txt
python -m pytest tests -n 4
```

CI runs them on Linux, macOS and Windows. A simulator does not reproduce IAM restrictions or throttling of a real account.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Security reports: [SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE)
