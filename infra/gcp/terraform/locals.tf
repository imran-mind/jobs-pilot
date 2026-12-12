locals {
  suffix = var.env == "prod" ? "" : "-${var.env}"

  # Artifact Registry repo and deployer SA are shared by all environments.
  ar_repo_id   = "jobspilot"
  ar_repo_url  = "${var.region}-docker.pkg.dev/${var.project_id}/${local.ar_repo_id}"
  deployer_sa  = "gh-deployer@${var.project_id}.iam.gserviceaccount.com"
  wif_pool_id  = "github"
  wif_provider = "jobs-pilot"

  # Placeholder image so Terraform can create services before CI pushes real images.
  # CI owns the image tag afterwards (lifecycle.ignore_changes).
  placeholder_image = "us-docker.pkg.dev/cloudrun/container/hello"

  # Required backend secrets (docs/architecture.md §6). Values are added by hand
  # with `gcloud secrets versions add`, never through Terraform or the repo.
  required_secrets = [
    "MONGODB_URI",
    "ANTHROPIC_API_KEY",
    "VOYAGE_API_KEY",
    "ADZUNA_APP_ID",
    "ADZUNA_APP_KEY",
    "RESEND_API_KEY",
    "SESSION_SECRET",
    "SIGNING_SECRET",
    "OTP_SECRET",
    "FILE_ENCRYPTION_KEY",
    "ALLOWED_EMAILS",
  ]

  all_secrets     = concat(local.required_secrets, var.optional_secrets)
  mounted_secrets = concat(local.required_secrets, var.mount_optional_secrets)

  # Secret Manager IDs are per environment: e.g. MONGODB_URI-staging.
  secret_id = { for s in local.all_secrets : s => "${replace(s, "_", "-")}${local.suffix}" }

  services_enabled = [
    "run.googleapis.com",
    "artifactregistry.googleapis.com",
    "secretmanager.googleapis.com",
    "iam.googleapis.com",
    "iamcredentials.googleapis.com",
    "sts.googleapis.com",
    "logging.googleapis.com",
    "monitoring.googleapis.com",
    "cloudscheduler.googleapis.com",
  ]
}
