# ---------- Runtime identities (per environment) ----------

resource "google_service_account" "backend" {
  account_id   = "jobspilot-backend${local.suffix}"
  display_name = "JobsPilot backend (api, worker, db-init) - ${var.env}"
}

resource "google_service_account" "web" {
  account_id   = "jobspilot-web${local.suffix}"
  display_name = "JobsPilot web (Next.js) - ${var.env}"
}

# Logs and metrics only; no other project roles.
resource "google_project_iam_member" "runtime_telemetry" {
  for_each = {
    for pair in setproduct(
      [google_service_account.backend.email, google_service_account.web.email],
      ["roles/logging.logWriter", "roles/monitoring.metricWriter"],
    ) : "${pair[0]}|${pair[1]}" => pair
  }
  project = var.project_id
  role    = each.value[1]
  member  = "serviceAccount:${each.value[0]}"
}

# ---------- GitHub Actions deployer (shared, keyless via OIDC) ----------

resource "google_service_account" "deployer" {
  count        = var.create_shared ? 1 : 0
  account_id   = "gh-deployer"
  display_name = "GitHub Actions deployer for ${var.github_repository}"
}

resource "google_project_iam_member" "deployer" {
  for_each = var.create_shared ? toset([
    "roles/run.developer",
    "roles/artifactregistry.writer",
  ]) : toset([])
  project = var.project_id
  role    = each.value
  member  = "serviceAccount:${local.deployer_sa}"

  depends_on = [google_service_account.deployer]
}

# The deployer may deploy revisions that run as the runtime SAs of this env.
resource "google_service_account_iam_member" "deployer_acts_as" {
  for_each = {
    backend = google_service_account.backend.name
    web     = google_service_account.web.name
  }
  service_account_id = each.value
  role               = "roles/iam.serviceAccountUser"
  member             = "serviceAccount:${local.deployer_sa}"

  depends_on = [google_service_account.deployer]
}

resource "google_iam_workload_identity_pool" "github" {
  count                     = var.create_shared ? 1 : 0
  workload_identity_pool_id = local.wif_pool_id
  display_name              = "GitHub Actions"
  depends_on                = [google_project_service.apis]
}

resource "google_iam_workload_identity_pool_provider" "github" {
  count                              = var.create_shared ? 1 : 0
  workload_identity_pool_id          = google_iam_workload_identity_pool.github[0].workload_identity_pool_id
  workload_identity_pool_provider_id = local.wif_provider
  display_name                       = "jobs-pilot repo"

  attribute_mapping = {
    "google.subject"       = "assertion.sub"
    "attribute.repository" = "assertion.repository"
    "attribute.ref"        = "assertion.ref"
  }

  # Only this repository can exchange tokens.
  attribute_condition = "assertion.repository == \"${var.github_repository}\""

  oidc {
    issuer_uri = "https://token.actions.githubusercontent.com"
  }
}

resource "google_service_account_iam_member" "deployer_wif" {
  count              = var.create_shared ? 1 : 0
  service_account_id = google_service_account.deployer[0].name
  role               = "roles/iam.workloadIdentityUser"
  member             = "principalSet://iam.googleapis.com/${google_iam_workload_identity_pool.github[0].name}/attribute.repository/${var.github_repository}"
}
