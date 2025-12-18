import subprocess
import string
import itertools
import sys
import csv
import json
from pathlib import Path

# =============================
# ENV LOADING
# =============================

def load_env():
    env = {}
    env_path = Path(".env")

    if not env_path.exists():
        raise RuntimeError(
            ".env file not found. Create one with SF_TARGET and SF_OBJECTS."
        )

    for line in env_path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        env[key.strip()] = value.strip()

    return env


ENV = load_env()

SF_TARGET = ENV.get("SF_TARGET")
SF_OBJECTS_RAW = ENV.get("SF_OBJECTS")

if not SF_TARGET:
    raise RuntimeError("SF_TARGET is required in .env")

if not SF_OBJECTS_RAW:
    raise RuntimeError("SF_OBJECTS is required in .env")

ALLOWED_TARGETS = {"CreteSandbox", "Prod"}

if SF_TARGET not in ALLOWED_TARGETS:
    raise RuntimeError(
        f"Invalid SF_TARGET '{SF_TARGET}'. Allowed values: {', '.join(ALLOWED_TARGETS)}"
    )

SF_OBJECTS = {obj.strip() for obj in SF_OBJECTS_RAW.split(",") if obj.strip()}

if not SF_OBJECTS:
    raise RuntimeError("SF_OBJECTS must contain at least one object")

print(f"🎯 Target Salesforce Org: {SF_TARGET}")
print(f"📦 Objects to Scan: {', '.join(sorted(SF_OBJECTS))}")

# =============================
# PROD SAFETY CONFIRMATION
# =============================

if SF_TARGET == "Prod":
    confirm = input(
        "⚠️  You are about to run against PRODUCTION.\n"
        "Type 'PROD' to continue: "
    )
    if confirm != "PROD":
        raise RuntimeError("Aborted: Production confirmation failed.")

# =============================
# CONFIG
# =============================

CSV_OUTPUT_FILE = "missing_field_helper_seed.csv"

ALLOWED_CHARS = (
    string.ascii_uppercase +
    string.digits +
    "!@#$%^&*()_+=.:-"
)

TEXT_LENGTH_MAX = 255

# =============================
# SF CLI QUERY (WINDOWS SAFE)
# =============================

def sf_query(query: str, tooling: bool = False):
    clean_query = " ".join(query.split())

    if sys.platform.startswith("win"):
        cmd = (
            "sf data query "
            f"--target-org {SF_TARGET} "
            f"{'--use-tooling-api ' if tooling else ''}"
            "--json "
            f'--query "{clean_query}"'
        )
        result = subprocess.run(
            cmd,
            shell=True,
            capture_output=True,
            text=True
        )
    else:
        cmd = [
            "sf", "data", "query",
            "--target-org", SF_TARGET,
            "--json", "--query", clean_query
        ]
        if tooling:
            cmd.insert(5, "--use-tooling-api")

        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True
        )

    if result.returncode != 0:
        raise RuntimeError(
            f"SF CLI query failed:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
        )

    return json.loads(result.stdout)["result"]["records"]

# =============================
# ID GENERATOR
# =============================

def generate_ids(existing_ids: set):
    for combo in itertools.product(ALLOWED_CHARS, repeat=3):
        token = "".join(combo)
        if token not in existing_ids:
            yield token

# =============================
# MAIN
# =============================

def main():
    print("🔍 Querying FieldDefinition metadata (Tooling API)...")

    object_filter = ", ".join(f"'{obj}'" for obj in sorted(SF_OBJECTS))

    field_defs = sf_query(
        f"""
        SELECT QualifiedApiName,
               EntityDefinition.QualifiedApiName,
               DataType,
               Length
        FROM FieldDefinition
        WHERE EntityDefinition.QualifiedApiName IN ({object_filter})
        """,
        tooling=True
    )

    print("🔍 Querying existing Missing_Fields_Helper__c records...")

    existing_helpers = sf_query(
        """
        SELECT Object_API_Name__c,
               Field_API_Name__c,
               Missing_Field_Helper_ID__c
        FROM Missing_Fields_Helper__c
        """
    )

    existing_pairs = {
        (r["Object_API_Name__c"], r["Field_API_Name__c"])
        for r in existing_helpers
    }

    existing_ids = {
        r["Missing_Field_Helper_ID__c"].upper()
        for r in existing_helpers
        if r.get("Missing_Field_Helper_ID__c")
    }

    id_gen = generate_ids(existing_ids)
    output = []

    for f in field_defs:
        obj = f["EntityDefinition"]["QualifiedApiName"]
        field = f["QualifiedApiName"]
        dtype = f["DataType"]
        length = f.get("Length") or 0

        if (obj, field) in existing_pairs:
            continue

        if dtype == "String" and length <= TEXT_LENGTH_MAX:
            continue

        output.append({
            "Object_API_Name__c": obj,
            "Field_API_Name__c": field,
            "Missing_Field_Helper_ID__c": next(id_gen),
        })

    with open(CSV_OUTPUT_FILE, "w", newline="", encoding="utf-8") as csvfile:
        writer = csv.DictWriter(
            csvfile,
            fieldnames=[
                "Object_API_Name__c",
                "Field_API_Name__c",
                "Missing_Field_Helper_ID__c",
                
            ]
        )
        writer.writeheader()
        writer.writerows(output)

    print(f"✅ Generated {len(output)} new records → {CSV_OUTPUT_FILE}")

# =============================
# ENTRY POINT
# =============================

if __name__ == "__main__":
    main()
