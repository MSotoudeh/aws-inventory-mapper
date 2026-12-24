# History

## Why this exists

Large or legacy AWS accounts are often undocumented: nobody knows which VPCs, Lambda functions, databases or load balancers exist, which makes changes risky. This project started (February 2026) as a one-step way to dump an account's main resources to JSON, with the idea of feeding the result to CloudMapper for a network diagram.

## Phases

1. **2026-02-18, initial commit.** The repository was created in a single commit containing a Bash collector, a PowerShell collector, a Windows `.bat` wrapper, the README and the MIT license. This is the only commit before the cleanup; there are no other branches or tags.
2. **2026-11-19, public-ready cleanup.** Scripts moved into `scripts/` with kebab-case names, README rewritten to describe what the scripts really do, contributing and security documents added.
3. **2026-12-24, reliability.** Failed calls are reported instead of leaving empty files, the chosen profile always wins over keys in the environment, Lambda environment variable values are no longer saved, output is always UTF-8 JSON. The two prompts that did nothing (Lambda configuration, CloudMapper) were removed from the Bash script. Tests against a simulated AWS and CI added.

## Original README versus code

The original README described a broader tool than the code: it listed ECS, ECR, route tables, gateways, network ACLs and an optional per-function Lambda configuration fetch and CloudMapper run. The scripts only implement the nine collection calls listed in the README; the Lambda and CloudMapper prompts in the Bash script were stubs. The README now documents the real scope and lists the rest as unfinished.

## Unmerged lines of work

None. There were no other branches.

## Known unfinished

- ECS, ECR, route tables, gateways, network ACLs, network interfaces.
- Multi-region and multi-account collection.

## Dropped

- CloudMapper integration: its network diagram is no longer maintained, and it reads its own directory layout, not these files.
