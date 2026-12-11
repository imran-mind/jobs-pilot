#!/usr/bin/env bash
# One-time setup of the dedicated JobsPilot GCP project. Run by the owner
# (needs permission to create projects and link billing). Idempotent.
#
#   PROJECT_ID=jobspilot-xxxx BILLING_ACCOUNT=XXXXXX-XXXXXX-XXXXXX ./infra/gcp/bootstrap.sh
#
# Then follow docs/deployment.md from "Apply Terraform".
set -euo pipefail

: "${PROJECT_ID:?set PROJECT_ID (globally unique, e.g. jobspilot-<suffix>)}"
: "${BILLING_ACCOUNT:?set BILLING_ACCOUNT (gcloud billing accounts list)}"
REGION="${REGION:-asia-south1}"
STATE_BUCKET="${STATE_BUCKET:-${PROJECT_ID}-tfstate}"

if ! gcloud projects describe "$PROJECT_ID" >/dev/null 2>&1; then
  echo "Creating project $PROJECT_ID"
  gcloud projects create "$PROJECT_ID" --name="JobsPilot"
fi

echo "Linking billing account"
gcloud billing projects link "$PROJECT_ID" --billing-account="$BILLING_ACCOUNT" >/dev/null

echo "Enabling bootstrap APIs"
gcloud services enable \
  serviceusage.googleapis.com cloudresourcemanager.googleapis.com \
  storage.googleapis.com iam.googleapis.com \
  --project "$PROJECT_ID"

if ! gcloud storage buckets describe "gs://$STATE_BUCKET" --project "$PROJECT_ID" >/dev/null 2>&1; then
  echo "Creating Terraform state bucket gs://$STATE_BUCKET"
  gcloud storage buckets create "gs://$STATE_BUCKET" \
    --project "$PROJECT_ID" --location "$REGION" \
    --uniform-bucket-level-access --public-access-prevention
  gcloud storage buckets update "gs://$STATE_BUCKET" --versioning
fi

here="$(cd "$(dirname "$0")" && pwd)"
for env in prod staging; do
  cat > "$here/terraform/envs/$env.backend.hcl" <<HCL
bucket = "$STATE_BUCKET"
prefix = "jobspilot/$env"
HCL
done

echo "Optional: a monthly budget alert (edit the amount)"
echo "  gcloud billing budgets create --billing-account=$BILLING_ACCOUNT --display-name=jobspilot \\"
echo "    --budget-amount=20USD --filter-projects=projects/$PROJECT_ID --threshold-rule=percent=0.5 --threshold-rule=percent=0.9"

echo
echo "Done. Next: docs/deployment.md -> 'Apply Terraform' with PROJECT_ID=$PROJECT_ID"
