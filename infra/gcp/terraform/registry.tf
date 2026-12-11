resource "google_artifact_registry_repository" "images" {
  count         = var.create_shared ? 1 : 0
  location      = var.region
  repository_id = local.ar_repo_id
  format        = "DOCKER"
  description   = "JobsPilot container images (backend, frontend)"

  # Keep the 15 most recent versions of each image, drop the rest.
  cleanup_policy_dry_run = false
  cleanup_policies {
    id     = "keep-recent"
    action = "KEEP"
    most_recent_versions {
      keep_count = 15
    }
  }
  cleanup_policies {
    id     = "delete-old"
    action = "DELETE"
    condition {
      older_than = "2592000s" # 30 days
    }
  }

  depends_on = [google_project_service.apis]
}
