# AWS Inventory Collector Script (PowerShell)
# This script collects AWS resource information and saves it as JSON files.
# Exit code: 0 if every call succeeded, 1 otherwise.

$OutputDir = "aws_inventory"

Write-Host "------------------------------------------" -ForegroundColor Cyan
Write-Host "   AWS Inventory Collector (PowerShell)   " -ForegroundColor Cyan
Write-Host "------------------------------------------" -ForegroundColor Cyan

# Check AWS CLI
if (!(Get-Command aws -ErrorAction SilentlyContinue)) {
    Write-Host "Error: AWS CLI is not installed." -ForegroundColor Red
    exit 1
}

# Select AWS profile. An empty answer keeps AWS_PROFILE if it is set, otherwise
# the AWS CLI looks up credentials itself (environment, default profile, role).
$DefaultLabel = "AWS CLI default"
if ($env:AWS_PROFILE) { $DefaultLabel = $env:AWS_PROFILE }
$AwsProfile = Read-Host "Enter AWS Profile Name [$DefaultLabel]"
if ([string]::IsNullOrWhiteSpace($AwsProfile)) { $AwsProfile = $env:AWS_PROFILE }

$ProfileArgs = @()
if ($AwsProfile) {
    # --profile, not AWS_PROFILE: access keys in the environment override the latter.
    $ProfileArgs = @("--profile", $AwsProfile)
    Write-Host "Using AWS Profile: $AwsProfile"
} else {
    Write-Host "Using AWS Profile: AWS CLI default"
}

# list-functions returns environment variables in plain text, and they often
# hold secrets: keep the other fields and only the names of the variables.
$LambdaQuery = '{Functions: Functions[].{FunctionName: FunctionName, FunctionArn: FunctionArn, Description: Description, Runtime: Runtime, Handler: Handler, Role: Role, PackageType: PackageType, Architectures: Architectures, CodeSize: CodeSize, CodeSha256: CodeSha256, Version: Version, LastModified: LastModified, RevisionId: RevisionId, MemorySize: MemorySize, Timeout: Timeout, EphemeralStorage: EphemeralStorage, VpcConfig: VpcConfig, Layers: Layers, FileSystemConfigs: FileSystemConfigs, DeadLetterConfig: DeadLetterConfig, KMSKeyArn: KMSKeyArn, TracingConfig: TracingConfig, LoggingConfig: LoggingConfig, SnapStart: SnapStart, ImageConfigResponse: ImageConfigResponse, EnvironmentVariableNames: Environment.Variables && keys(Environment.Variables)}}'

$script:Succeeded = 0
$script:Failed = @()

# <Filename>.json only ever holds the result of a successful call. If the call
# fails, the file of an earlier run is renamed to <Filename>.previous.json, so it
# is neither lost nor mistaken for current data.
function Collect-AwsData {
    param($Service, $Filename, [string[]]$AwsArgs)
    $target = Join-Path $OutputPath "$Filename.json"
    $previous = Join-Path $OutputPath "$Filename.previous.json"
    $temp = Join-Path $OutputPath ".collect.tmp"
    Write-Host "Collecting $Service data..."
    $lines = & aws @ProfileArgs @AwsArgs --output json
    $ok = $LASTEXITCODE -eq 0
    if ($ok) {
        try {
            # Out-File would write UTF-16 in Windows PowerShell 5.1; this is UTF-8 without BOM.
            $text = ($lines -join "`n") + "`n"
            [IO.File]::WriteAllText($temp, $text, (New-Object Text.UTF8Encoding $false))
            Move-Item -LiteralPath $temp -Destination $target -Force -ErrorAction Stop
        } catch {
            Write-Host "Error: $_" -ForegroundColor Red
            $ok = $false
        }
    }
    if ($ok) {
        if (Test-Path -LiteralPath $previous) { Remove-Item -LiteralPath $previous -Force }
        $script:Succeeded++
    } else {
        if (Test-Path -LiteralPath $target) {
            Move-Item -LiteralPath $target -Destination $previous -Force
        }
        $script:Failed += $Service
    }
}

# Exchange text with the AWS CLI as UTF-8, whatever the console code page is.
$OldConsoleEncoding = [Console]::OutputEncoding
$OldCliEncoding = $env:AWS_CLI_OUTPUT_ENCODING
try {
    [Console]::OutputEncoding = New-Object Text.UTF8Encoding $false
    $env:AWS_CLI_OUTPUT_ENCODING = "UTF-8"

    # Show which account is about to be read, and stop before touching any file
    # if the credentials do not work or no region is set.
    $Identity = & aws @ProfileArgs sts get-caller-identity --output json
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Error: could not identify the AWS account. No files were changed." -ForegroundColor Red
        exit 1
    }
    $Identity = ($Identity -join "`n") | ConvertFrom-Json
    Write-Host "AWS Account: $($Identity.Account) ($($Identity.Arn))"

    $OutputPath = (New-Item -ItemType Directory -Path $OutputDir -Force -ErrorAction Stop).FullName

    # Collection Process
    Collect-AwsData "EC2 Instances" "ec2_instances" "ec2", "describe-instances"
    Collect-AwsData "VPCs" "vpcs" "ec2", "describe-vpcs"
    Collect-AwsData "Subnets" "subnets" "ec2", "describe-subnets"
    Collect-AwsData "Security Groups" "security_groups" "ec2", "describe-security-groups"
    Collect-AwsData "RDS Instances" "rds_instances" "rds", "describe-db-instances"
    Collect-AwsData "Lambda Functions" "lambda_functions" "lambda", "list-functions", "--query", $LambdaQuery
    Collect-AwsData "S3 Buckets" "s3_buckets" "s3api", "list-buckets"
    Collect-AwsData "IAM Users" "iam_users" "iam", "list-users"
    Collect-AwsData "ELB (v2)" "load_balancers" "elbv2", "describe-load-balancers"
} finally {
    [Console]::OutputEncoding = $OldConsoleEncoding
    $env:AWS_CLI_OUTPUT_ENCODING = $OldCliEncoding
}

if ($Failed.Count -eq 0) {
    Write-Host "------------------------------------------" -ForegroundColor Green
    Write-Host "Collection complete. Files saved in $OutputDir\" -ForegroundColor Green
    Write-Host "------------------------------------------" -ForegroundColor Green
    exit 0
}
Write-Host "------------------------------------------" -ForegroundColor Red
Write-Host "Collection INCOMPLETE: $Succeeded succeeded, $($Failed.Count) failed." -ForegroundColor Red
foreach ($Name in $Failed) { Write-Host "  failed: $Name" -ForegroundColor Red }
Write-Host "See the errors above. Missing files mean 'unknown', not 'no resources'." -ForegroundColor Red
exit 1
