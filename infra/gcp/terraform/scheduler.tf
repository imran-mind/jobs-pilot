# schedule_mode = "scheduler": Cloud Scheduler starts short Cloud Run jobs instead of
# keeping the APScheduler worker alive. Both commands are idempotent and claim work
# atomically in MongoDB, so a late or doubled trigger is harmless.

locals {
  scheduled = var.deploy_services && var.schedule_mode == "scheduler"

  scheduled_jobs = local.scheduled ? {
    tick = {
      args     = ["cli", "tick"]
      schedule = var.tick_schedule
      timeout  = "1800s" # a digest for one user takes minutes, not more
    }
    ingest = {
      args     = ["cli", "run-ingest"]
      schedule = var.ingest_schedule
      timeout  = "3000s"
    }
  } : {}
}

resource "google_cloud_run_v2_job" "scheduled" {
  for_each            = local.scheduled_jobs
  name                = "jobspilot-${each.key}${local.suffix}"
  location            = var.region
  deletion_protection = false

  template {
    task_count = 1
    template {
      service_account = google_service_account.backend.email
      max_retries     = 0 # the next trigger is the retry
      timeout         = each.value.timeout

      containers {
        image = local.placeholder_image
        args  = each.value.args

        resources {
          limits = {
            cpu    = "1"
            memory = "1Gi"
          }
        }

        dynamic "env" {
          for_each = local.backend_env
          content {
            name  = env.key
            value = env.value
          }
        }

        dynamic "env" {
          for_each = toset(local.mounted_secrets)
          content {
            name = env.value
            value_source {
              secret_key_ref {
                secret  = google_secret_manager_secret.backend[env.value].secret_id
                version = "latest"
              }
            }
          }
        }
      }
    }
  }

  lifecycle {
    ignore_changes = [
      template[0].template[0].containers[0].image,
      client,
      client_version,
    ]
  }

  depends_on = [google_secret_manager_secret_iam_member.backend_reader]
}

resource "google_service_account" "scheduler" {
  count        = local.scheduled ? 1 : 0
  account_id   = "jobspilot-scheduler${local.suffix}"
  display_name = "Cloud Scheduler trigger for JobsPilot jobs - ${var.env}"
}

# The scheduler identity may start these jobs and nothing else.
resource "google_cloud_run_v2_job_iam_member" "scheduler_runs" {
  for_each = google_cloud_run_v2_job.scheduled
  location = var.region
  name     = each.value.name
  role     = "roles/run.invoker"
  member   = "serviceAccount:${google_service_account.scheduler[0].email}"
}

resource "google_cloud_scheduler_job" "scheduled" {
  for_each         = google_cloud_run_v2_job.scheduled
  name             = each.value.name
  region           = var.region
  schedule         = local.scheduled_jobs[each.key].schedule
  time_zone        = "Etc/UTC"
  attempt_deadline = "60s" # only the start call; the job itself runs up to its own timeout

  retry_config {
    retry_count = 1
  }

  http_target {
    http_method = "POST"
    uri         = "https://run.googleapis.com/v2/${each.value.id}:run"

    oauth_token {
      service_account_email = google_service_account.scheduler[0].email
    }
  }

  depends_on = [google_project_service.apis, google_cloud_run_v2_job_iam_member.scheduler_runs]
}
