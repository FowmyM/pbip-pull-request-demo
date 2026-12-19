"""Deploy the PBIP semantic model and report to a Fabric workspace with fabric-cicd."""

import argparse
import time

import requests
from azure.identity import AzureCliCredential, InteractiveBrowserCredential
from fabric_cicd import FabricWorkspace, append_feature_flag, publish_all_items

PBI_API = "https://api.powerbi.com/v1.0/myorg"
PBI_SCOPE = "https://analysis.windows.net/powerbi/api/.default"

parser = argparse.ArgumentParser(description="Deploy PBIP items to a Fabric workspace")
parser.add_argument("--workspace-id", required=True, help="Target workspace ID")
parser.add_argument("--environment", default="prod", help="Key used in parameter.yml")
parser.add_argument("--auth", choices=["cli", "browser"], default="cli",
                    help="cli = az login (pipelines and laptops); browser = interactive sign-in")
parser.add_argument("--refresh", action="store_true", help="Refresh the semantic model after deploying")
args = parser.parse_args()

credential = AzureCliCredential() if args.auth == "cli" else InteractiveBrowserCredential()

# Fail the run if the model can't be bound to its Prod connection, instead of logging and carrying on.
append_feature_flag("enable_strict_semantic_model_binding")

workspace = FabricWorkspace(
    workspace_id=args.workspace_id,
    environment=args.environment,
    repository_directory=".",
    item_type_in_scope=["SemanticModel", "Report"],
    token_credential=credential,
)
publish_all_items(workspace)

if args.refresh:
    headers = {"Authorization": f"Bearer {credential.get_token(PBI_SCOPE).token}"}
    datasets = requests.get(f"{PBI_API}/groups/{args.workspace_id}/datasets", headers=headers, timeout=60)
    datasets.raise_for_status()
    for ds in datasets.json()["value"]:
        url = f"{PBI_API}/groups/{args.workspace_id}/datasets/{ds['id']}/refreshes"
        requests.post(url, headers=headers, json={"notifyOption": "NoNotification"}, timeout=60).raise_for_status()
        print(f"Refresh started for '{ds['name']}'")
        while True:
            time.sleep(15)
            last = requests.get(f"{url}?$top=1", headers=headers, timeout=60).json()["value"][0]
            if last["status"] != "Unknown":  # "Unknown" means still running
                break
        print(f"Refresh {last['status']} for '{ds['name']}'")
        if last["status"] != "Completed":
            raise SystemExit(f"Refresh failed: {last.get('serviceExceptionJson', '')}")
