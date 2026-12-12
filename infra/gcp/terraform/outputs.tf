output "artifact_registry" {
  value = local.ar_repo_url
}

output "workload_identity_provider" {
  description = "Set as GitHub variable GCP_WIF_PROVIDER."
  value       = "projects/${data.google_project.this.number}/locations/global/workloadIdentityPools/${local.wif_pool_id}/providers/${local.wif_provider}"
}

output "deployer_service_account" {
  description = "Set as GitHub variable GCP_DEPLOYER_SA."
  value       = local.deployer_sa
}

output "web_url" {
  value = local.run_url.web
}

output "api_url" {
  value = local.run_url.api
}

output "secret_ids" {
  description = "Add a value to each with: gcloud secrets versions add <id> --data-file=-"
  value       = values(local.secret_id)
}
