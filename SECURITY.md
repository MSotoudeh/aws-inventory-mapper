# Security

## Reporting a vulnerability

Please report security issues privately through GitHub: use "Report a vulnerability" under the repository's Security tab. Do not open a public issue with details.

## Secrets and data handling

- The scripts only call read-only AWS APIs and never write to your account.
- The output in `aws_inventory/` describes your infrastructure (account IDs, IPs, security group rules). It is git-ignored; do not publish it. The Bash collector makes it readable by your user only; on Windows it inherits the permissions of the folder.
- Values of Lambda environment variables are not saved, only their names. Other free-text fields (tags, descriptions) are saved as they are: check them for secrets before you share a file.
- Files made by versions before December 2026 can contain Lambda environment variable values in `lambda_functions.json`: delete them or treat them as secrets.
- Credentials stay in your AWS CLI configuration. Never put keys in this repository. Local secrets belong in git-ignored `secrets/` or `.env` files.
