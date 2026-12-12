resource "google_secret_manager_secret" "backend" {
  for_each  = local.secret_id
  secret_id = each.value

  replication {
    auto {}
  }

  labels = {
    app = "jobspilot"
    env = var.env
  }

  depends_on = [google_project_service.apis]
}

# Only the backend runtime identity can read secret values.
resource "google_secret_manager_secret_iam_member" "backend_reader" {
  for_each  = google_secret_manager_secret.backend
  secret_id = each.value.id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.backend.email}"
}
