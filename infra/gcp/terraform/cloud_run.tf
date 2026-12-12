# Cloud Run services are created with a placeholder image; CI deploys real
# images with `gcloud run deploy --image ...`, so Terraform ignores image drift.
#
# Backend image contract (see docs/deployment.md):
#   args ["api"]          -> FastAPI on $PORT
#   args ["worker"]       -> APScheduler loop, plus /healthz on $PORT
#   args ["cli", ...]     -> app.cli (e.g. db-init)

locals {
  # Deterministic Cloud Run URLs avoid a dependency cycle between api and web.
  run_url = {
    for s in ["api", "web"] :
    s => "https://jobspilot-${s}${local.suffix}-${data.google_project.this.number}.${var.region}.run.app"
  }

  backend_env = merge(
    {
      # The app only knows development/test/production; staging runs as production
      # (real secrets, Secure cookies, FAKE_LLM refused) against its own DB and keys.
      ENV            = "production"
      APP_BASE_URL   = local.run_url.web # https: turns on Secure cookie + HSTS
      EMAIL_PROVIDER = "resend"
      EMAIL_FROM     = var.email_from
      FAKE_LLM       = "false"
    },
    var.backend_env,
  )
}

resource "google_cloud_run_v2_service" "api" {
  count               = var.deploy_services ? 1 : 0
  name                = "jobspilot-api${local.suffix}"
  location            = var.region
  ingress             = "INGRESS_TRAFFIC_ALL"
  deletion_protection = var.env == "prod"

  template {
    service_account                  = google_service_account.backend.email
    max_instance_request_concurrency = 40
    timeout                          = "300s"

    scaling {
      min_instance_count = var.api_min_instances
      max_instance_count = var.api_max_instances
    }

    containers {
      image = local.placeholder_image
      args  = ["api"]

      resources {
        limits = {
          cpu    = "1"
          memory = "1Gi"
        }
        cpu_idle          = true
        startup_cpu_boost = true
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

      startup_probe {
        http_get {
          path = "/api/v1/health"
        }
        initial_delay_seconds = 2
        period_seconds        = 3
        failure_threshold     = 20
      }
    }
  }

  lifecycle {
    ignore_changes = [
      template[0].containers[0].image,
      client,
      client_version,
    ]
  }

  depends_on = [google_secret_manager_secret_iam_member.backend_reader]
}

resource "google_cloud_run_v2_service" "worker" {
  count               = var.deploy_services && var.schedule_mode == "worker" ? 1 : 0
  name                = "jobspilot-worker${local.suffix}"
  location            = var.region
  ingress             = "INGRESS_TRAFFIC_INTERNAL_ONLY"
  deletion_protection = var.env == "prod"

  template {
    service_account = google_service_account.backend.email

    # APScheduler is a long-running loop: exactly one instance, CPU always on.
    scaling {
      min_instance_count = 1
      max_instance_count = 1
    }

    containers {
      image = local.placeholder_image
      args  = ["worker"]

      resources {
        limits = {
          cpu    = "1"
          memory = "1Gi"
        }
        cpu_idle = false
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

      startup_probe {
        http_get {
          path = "/healthz"
        }
        period_seconds    = 5
        failure_threshold = 12
      }

      liveness_probe {
        http_get {
          path = "/healthz"
        }
        period_seconds    = 30
        failure_threshold = 3
      }
    }
  }

  lifecycle {
    ignore_changes = [
      template[0].containers[0].image,
      client,
      client_version,
    ]
  }

  depends_on = [google_secret_manager_secret_iam_member.backend_reader]
}

resource "google_cloud_run_v2_service" "web" {
  count               = var.deploy_services ? 1 : 0
  name                = "jobspilot-web${local.suffix}"
  location            = var.region
  ingress             = "INGRESS_TRAFFIC_ALL"
  deletion_protection = var.env == "prod"

  template {
    service_account = google_service_account.web.email

    scaling {
      min_instance_count = 0
      max_instance_count = var.web_max_instances
    }

    containers {
      image = local.placeholder_image

      resources {
        limits = {
          cpu    = "1"
          memory = "512Mi"
        }
        cpu_idle          = true
        startup_cpu_boost = true
      }

      # Next.js rewrites /api/* to this origin (same-origin cookies for the browser).
      env {
        name  = "API_ORIGIN"
        value = local.run_url.api
      }
      env {
        name  = "NEXT_TELEMETRY_DISABLED"
        value = "1"
      }
    }
  }

  lifecycle {
    ignore_changes = [
      template[0].containers[0].image,
      client,
      client_version,
    ]
  }
}

# api and web are public (auth is the app's email one-time code); the worker is not.
resource "google_cloud_run_v2_service_iam_member" "public" {
  for_each = var.deploy_services ? {
    api = google_cloud_run_v2_service.api[0].name
    web = google_cloud_run_v2_service.web[0].name
  } : {}
  location = var.region
  name     = each.value
  role     = "roles/run.invoker"
  member   = "allUsers"
}

# One-off job: create indexes and the vector search index before each deploy.
resource "google_cloud_run_v2_job" "db_init" {
  count               = var.deploy_services ? 1 : 0
  name                = "jobspilot-db-init${local.suffix}"
  location            = var.region
  deletion_protection = false

  template {
    task_count = 1
    template {
      service_account = google_service_account.backend.email
      max_retries     = 1
      timeout         = "600s"

      containers {
        image = local.placeholder_image
        args  = ["cli", "db-init"]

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
