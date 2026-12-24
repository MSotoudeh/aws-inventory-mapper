"""End-to-end tests: run the real collectors and the real AWS CLI against moto.

Every collector found on this machine is tested: Bash (not on Windows, where
`bash` may be WSL), PowerShell 7 and Windows PowerShell 5.1.
"""

import io
import json
import os
import shutil
import stat
import subprocess
import sys
import zipfile
from pathlib import Path

import boto3
import pytest
from moto.server import ThreadedMotoServer

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
WINDOWS = sys.platform == "win32"
MAIN_ACCOUNT = "123456789012"
OTHER_ACCOUNT = "222222222222"
TAG = "وب-سرور é"
SECRET = "SuperSecret123"
FILES = {
    "ec2_instances",
    "vpcs",
    "subnets",
    "security_groups",
    "rds_instances",
    "lambda_functions",
    "s3_buckets",
    "iam_users",
    "load_balancers",
}

SHELLS = {}
if not WINDOWS and shutil.which("bash"):
    # /bin/bash is what the shebang uses (Bash 3.2 on macOS).
    SHELLS["bash"] = ["/bin/bash", str(SCRIPTS / "collect-aws-inventory.sh")]
for exe in ("pwsh", "powershell"):
    if shutil.which(exe):
        SHELLS[exe] = [
            shutil.which(exe), "-NoProfile", "-ExecutionPolicy", "Bypass",
            "-File", str(SCRIPTS / "collect-aws-inventory.ps1"),
        ]  # fmt: skip


def seed(endpoint):
    def client(service):
        return boto3.client(
            service,
            region_name="us-east-1",
            endpoint_url=endpoint,
            aws_access_key_id="testing",
            aws_secret_access_key="testing",
        )

    ec2 = client("ec2")
    vpc = ec2.create_vpc(CidrBlock="10.0.0.0/16")["Vpc"]["VpcId"]
    subnets = [
        ec2.create_subnet(
            VpcId=vpc, CidrBlock=f"10.0.{i}.0/24", AvailabilityZone=f"us-east-1{zone}"
        )["Subnet"]["SubnetId"]
        for i, zone in enumerate("ab")
    ]
    ec2.run_instances(
        ImageId=ec2.describe_images()["Images"][0]["ImageId"],
        MinCount=3,
        MaxCount=3,
        SubnetId=subnets[0],
        TagSpecifications=[
            {"ResourceType": "instance", "Tags": [{"Key": "Name", "Value": TAG}]}
        ],
    )
    client("rds").create_db_instance(
        DBInstanceIdentifier="db1",
        DBInstanceClass="db.t3.micro",
        Engine="postgres",
        AllocatedStorage=20,
        MasterUsername="admin1",
        MasterUserPassword="not-a-real-password",
    )
    iam = client("iam")
    iam.create_user(UserName="alice")
    role = iam.create_role(RoleName="lambda", AssumeRolePolicyDocument="{}")
    code = io.BytesIO()
    with zipfile.ZipFile(code, "w") as archive:
        archive.writestr("app.py", "def handler(event, context): pass")
    for name, extra in {
        "with-env": {"Environment": {"Variables": {"DB_PASSWORD": SECRET}}},
        "without-env": {},
    }.items():
        client("lambda").create_function(
            FunctionName=name,
            Runtime="python3.12",
            Role=role["Role"]["Arn"],
            Handler="app.handler",
            Code={"ZipFile": code.getvalue()},
            **extra,
        )
    client("s3").create_bucket(Bucket="inventory-test")
    client("elbv2").create_load_balancer(Name="alb", Subnets=subnets)
    return client("sts").assume_role(
        RoleArn=f"arn:aws:iam::{OTHER_ACCOUNT}:role/x", RoleSessionName="other"
    )["Credentials"]


@pytest.fixture(scope="session")
def aws():
    server = ThreadedMotoServer(ip_address="127.0.0.1", port=0)
    server.start()
    host, port = server.get_host_and_port()
    endpoint = f"http://{host}:{port}"
    yield {"endpoint": endpoint, "other_account": seed(endpoint)}
    server.stop()


@pytest.fixture
def env(aws, tmp_path):
    """Environment with isolated AWS config and no credentials of the caller."""
    keys = "aws_access_key_id=testing\naws_secret_access_key=testing\n"
    config = tmp_path / "config"
    config.write_text(
        f"[default]\nregion=us-east-1\n{keys}"
        f"[profile noregion]\n{keys}"
        f"[profile yamlout]\nregion=us-east-1\noutput=yaml\n{keys}"
    )
    clean = {k: v for k, v in os.environ.items() if not k.upper().startswith("AWS_")}
    return {
        **clean,
        "AWS_CONFIG_FILE": str(config),
        "AWS_SHARED_CREDENTIALS_FILE": str(tmp_path / "no-credentials"),
        "AWS_ENDPOINT_URL": aws["endpoint"],
        "AWS_EC2_METADATA_DISABLED": "true",
        "NO_PROXY": "127.0.0.1",
        "no_proxy": "127.0.0.1",
    }


@pytest.fixture(params=sorted(SHELLS))
def command(request):
    return SHELLS[request.param]


def run(command, env, cwd, answer=""):
    result = subprocess.run(
        command,
        input=answer.encode() + b"\n",
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        env=env,
        cwd=cwd,
        timeout=180,
    )
    output = result.stdout.decode("utf-8", "replace")
    print(output)
    return result.returncode, output


def load(folder):
    """Parse the output files; strict UTF-8, so UTF-16 or a BOM fails."""
    return {
        path.stem: json.loads(path.read_bytes().decode("utf-8"))
        for path in (folder / "aws_inventory").iterdir()
    }


def test_collects_everything(command, env, tmp_path):
    code, output = run(command, env, tmp_path)
    assert code == 0
    assert "Collection complete" in output
    assert MAIN_ACCOUNT in output

    data = load(tmp_path)
    assert set(data) == FILES
    instances = [i for r in data["ec2_instances"]["Reservations"] for i in r["Instances"]]
    assert len(instances) == 3
    assert instances[0]["Tags"][0]["Value"] == TAG
    assert data["rds_instances"]["DBInstances"][0]["DBInstanceIdentifier"] == "db1"
    assert data["iam_users"]["Users"][0]["UserName"] == "alice"
    assert data["s3_buckets"]["Buckets"][0]["Name"] == "inventory-test"
    assert data["load_balancers"]["LoadBalancers"][0]["LoadBalancerName"] == "alb"
    assert len(data["subnets"]["Subnets"]) >= 2
    assert data["vpcs"]["Vpcs"] and data["security_groups"]["SecurityGroups"]

    # Lambda: names of environment variables, never their values.
    functions = {f["FunctionName"]: f for f in data["lambda_functions"]["Functions"]}
    assert functions["with-env"]["EnvironmentVariableNames"] == ["DB_PASSWORD"]
    assert not functions["without-env"]["EnvironmentVariableNames"]
    assert functions["with-env"]["Runtime"] == "python3.12"
    for path in (tmp_path / "aws_inventory").iterdir():
        assert SECRET.encode() not in path.read_bytes()


@pytest.mark.parametrize("profile", ["typo", "noregion"])
def test_unusable_profile_touches_nothing(command, env, tmp_path, profile):
    folder = tmp_path / "aws_inventory"
    folder.mkdir()
    (folder / "vpcs.json").write_text('{"old": true}')
    code, output = run(command, env, tmp_path, profile)
    assert code == 1
    assert "Collection complete" not in output
    assert load(tmp_path) == {"vpcs": {"old": True}}


def test_partial_failure_is_reported(command, env, tmp_path):
    """EC2 is unreachable, the other services work."""
    env = {**env, "AWS_ENDPOINT_URL_EC2": "http://127.0.0.1:1", "AWS_MAX_ATTEMPTS": "1"}
    folder = tmp_path / "aws_inventory"
    folder.mkdir()
    for name in ("vpcs", "s3_buckets"):
        (folder / f"{name}.json").write_text('{"old": true}')
    code, output = run(command, env, tmp_path)
    assert code == 1
    assert "5 succeeded, 4 failed" in output
    assert "failed: VPCs" in output
    data = load(tmp_path)
    ec2 = {"ec2_instances", "vpcs", "subnets", "security_groups"}
    assert set(data) == FILES - ec2 | {"vpcs.previous"}
    assert data["vpcs.previous"] == {"old": True}
    assert data["s3_buckets"]["Buckets"]


def test_success_removes_previous_file(command, env, tmp_path):
    folder = tmp_path / "aws_inventory"
    folder.mkdir()
    (folder / "vpcs.previous.json").write_text('{"old": true}')
    code, _ = run(command, env, tmp_path)
    assert code == 0
    assert set(load(tmp_path)) == FILES


def with_keys_of_other_account(env, aws):
    credentials = aws["other_account"]
    return {
        **env,
        "AWS_ACCESS_KEY_ID": credentials["AccessKeyId"],
        "AWS_SECRET_ACCESS_KEY": credentials["SecretAccessKey"],
        "AWS_SESSION_TOKEN": credentials["SessionToken"],
    }


def test_chosen_profile_beats_keys_in_environment(command, env, aws, tmp_path):
    code, output = run(command, with_keys_of_other_account(env, aws), tmp_path, "default")
    assert code == 0
    assert MAIN_ACCOUNT in output and OTHER_ACCOUNT not in output
    assert load(tmp_path)["vpcs"]["Vpcs"][0]["OwnerId"] == MAIN_ACCOUNT


def test_keys_in_environment_without_any_profile(command, env, aws, tmp_path):
    env = with_keys_of_other_account(env, aws)
    env["AWS_CONFIG_FILE"] = str(tmp_path / "no-config")
    env["AWS_DEFAULT_REGION"] = "us-east-1"
    code, output = run(command, env, tmp_path)
    assert code == 0
    assert OTHER_ACCOUNT in output


def test_preset_profile_and_yaml_output(command, env, tmp_path):
    """Enter keeps AWS_PROFILE, and files are JSON whatever the profile says."""
    code, output = run(command, {**env, "AWS_PROFILE": "yamlout"}, tmp_path)
    assert code == 0
    assert "Using AWS Profile: yamlout" in output
    assert set(load(tmp_path)) == FILES


def test_missing_aws_cli(command, env, tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    env = {k: v for k, v in env.items() if k.upper() != "PATH"}
    code, output = run(command, {**env, "PATH": str(empty)}, tmp_path)
    assert code == 1
    assert "AWS CLI is not installed" in output
    assert not (tmp_path / "aws_inventory").exists()


@pytest.mark.skipif("bash" not in SHELLS, reason="needs the Bash collector")
def test_bash_output_is_private(env, tmp_path):
    folder = tmp_path / "aws_inventory"
    folder.mkdir(mode=0o755)
    code, _ = run(SHELLS["bash"], env, tmp_path)
    assert code == 0
    assert stat.S_IMODE(folder.stat().st_mode) == 0o700
    assert {stat.S_IMODE(p.stat().st_mode) for p in folder.iterdir()} == {0o600}


@pytest.mark.skipif(not WINDOWS, reason="needs cmd.exe")
@pytest.mark.parametrize("answer, expected", [("", 0), ("typo", 1)])
def test_windows_wrapper(env, tmp_path, answer, expected):
    shutil.copytree(SCRIPTS, tmp_path / "scripts")
    wrapper = tmp_path / "scripts" / "run-collect.bat"
    code, _ = run(["cmd", "/c", str(wrapper)], env, tmp_path / "scripts", answer)
    assert code == expected
    assert (tmp_path / "aws_inventory").exists() == (expected == 0)
