#!/bin/bash

# AWS Inventory Collector Script
# This script collects AWS resource information and saves it as JSON files.
# Exit code: 0 if every call succeeded, 1 otherwise.

set -u
umask 077 # the output describes the account: readable by the current user only

OUTPUT_DIR="aws_inventory"

echo "------------------------------------------"
echo "   AWS Inventory Collector (Bash)         "
echo "------------------------------------------"

# Check AWS CLI
if ! command -v aws &> /dev/null; then
    echo "Error: AWS CLI is not installed." >&2
    exit 1
fi

# Select AWS profile. An empty answer keeps AWS_PROFILE if it is set, otherwise
# the AWS CLI looks up credentials itself (environment, default profile, role).
read -r -p "Enter AWS Profile Name [${AWS_PROFILE:-AWS CLI default}]: " PROFILE
PROFILE=${PROFILE:-${AWS_PROFILE:-}}
unset AWS_PROFILE

AWS=(aws)
if [[ -n "$PROFILE" ]]; then
    # --profile, not AWS_PROFILE: access keys in the environment override the latter.
    AWS+=(--profile "$PROFILE")
fi
echo "Using AWS Profile: ${PROFILE:-AWS CLI default}"

# Show which account is about to be read, and stop before touching any file if
# the credentials do not work or no region is set.
if ! IDENTITY=$("${AWS[@]}" sts get-caller-identity --query '[Account, Arn]' --output text); then
    echo "Error: could not identify the AWS account. No files were changed." >&2
    exit 1
fi
read -r ACCOUNT ARN <<< "$IDENTITY"
echo "AWS Account: $ACCOUNT ($ARN)"

mkdir -p "$OUTPUT_DIR" && chmod 700 "$OUTPUT_DIR" || exit 1
TMP_FILE="$OUTPUT_DIR/.collect.tmp"
trap 'rm -f "$TMP_FILE"' EXIT

SUCCEEDED=0
FAILED=()

# collect LABEL FILENAME AWS_ARGS...
# FILENAME.json only ever holds the result of a successful call. If the call
# fails, the file of an earlier run is renamed to FILENAME.previous.json, so it
# is neither lost nor mistaken for current data.
collect() {
    local label=$1 target="$OUTPUT_DIR/$2.json" previous="$OUTPUT_DIR/$2.previous.json"
    shift 2
    echo "Collecting $label data..."
    if "${AWS[@]}" "$@" --output json > "$TMP_FILE" && mv -f "$TMP_FILE" "$target"; then
        rm -f "$previous"
        SUCCEEDED=$((SUCCEEDED + 1))
    else
        if [[ -e "$target" ]]; then
            mv -f "$target" "$previous"
        fi
        FAILED+=("$label")
    fi
}

# list-functions returns environment variables in plain text, and they often
# hold secrets: keep the other fields and only the names of the variables.
LAMBDA_QUERY='{Functions: Functions[].{FunctionName: FunctionName, FunctionArn: FunctionArn, Description: Description, Runtime: Runtime, Handler: Handler, Role: Role, PackageType: PackageType, Architectures: Architectures, CodeSize: CodeSize, CodeSha256: CodeSha256, Version: Version, LastModified: LastModified, RevisionId: RevisionId, MemorySize: MemorySize, Timeout: Timeout, EphemeralStorage: EphemeralStorage, VpcConfig: VpcConfig, Layers: Layers, FileSystemConfigs: FileSystemConfigs, DeadLetterConfig: DeadLetterConfig, KMSKeyArn: KMSKeyArn, TracingConfig: TracingConfig, LoggingConfig: LoggingConfig, SnapStart: SnapStart, ImageConfigResponse: ImageConfigResponse, EnvironmentVariableNames: Environment.Variables && keys(Environment.Variables)}}'

# Collection Process
collect "EC2 Instances" ec2_instances ec2 describe-instances
collect "VPCs" vpcs ec2 describe-vpcs
collect "Subnets" subnets ec2 describe-subnets
collect "Security Groups" security_groups ec2 describe-security-groups
collect "RDS Instances" rds_instances rds describe-db-instances
collect "Lambda Functions" lambda_functions lambda list-functions --query "$LAMBDA_QUERY"
collect "S3 Buckets" s3_buckets s3api list-buckets
collect "IAM Users" iam_users iam list-users
collect "ELB (v2)" load_balancers elbv2 describe-load-balancers

echo "------------------------------------------"
if [[ ${#FAILED[@]} -eq 0 ]]; then
    echo "Collection complete. Files saved in $OUTPUT_DIR/"
    echo "------------------------------------------"
    exit 0
fi
echo "Collection INCOMPLETE: $SUCCEEDED succeeded, ${#FAILED[@]} failed." >&2
printf '  failed: %s\n' "${FAILED[@]}" >&2
echo "See the errors above. Missing files mean 'unknown', not 'no resources'." >&2
exit 1
