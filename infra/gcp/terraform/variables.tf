variable "project_id" {
  description = "Dedicated GCP project for JobsPilot (created by bootstrap.sh)."
  type        = string
}

variable "region" {
  description = "Region for Cloud Run and Artifact Registry. asia-south1 (Mumbai) is close to the owner and to an Atlas cluster in the same region."
  type        = string
  default     = "asia-south1"
}

variable "env" {
  description = "Environment name, used as a suffix on every resource: staging or prod."
  type        = string

  validation {
    condition     = contains(["staging", "prod"], var.env)
    error_message = "env must be staging or prod."
  }
}

variable "github_repository" {
  description = "owner/name of the only GitHub repository allowed to deploy via Workload Identity Federation."
  type        = string
  default     = "imran-mind/jobs-pilot"
}

variable "create_shared" {
  description = "Create project-wide resources (Artifact Registry, Workload Identity pool, deployer SA). Set true in exactly one environment (prod) and false in the others."
  type        = bool
  default     = false
}

variable "deploy_services" {
  description = "Create Cloud Run services and the db-init job. Keep false on the first apply, add secret values, then set true (see docs/deployment.md)."
  type        = bool
  default     = false
}

variable "email_from" {
  description = "Sender for OTP and digest emails, on your Resend-verified domain, e.g. \"JobPilot <digest@example.com>\". Pass with -var or TF_VAR_email_from."
  type        = string
}

variable "backend_env" {
  description = "Non-secret backend environment variables (MONGODB_DB, model IDs, TRUSTED_PROXY_HOPS, ...). ENV, APP_BASE_URL, EMAIL_PROVIDER, EMAIL_FROM and FAKE_LLM are set by Terraform."
  type        = map(string)
  default     = {}
}

variable "optional_secrets" {
  description = "Secrets the backend reads only if present (e.g. LANGSMITH_API_KEY). They are created but only mounted when listed in mount_optional_secrets."
  type        = list(string)
  default     = ["LANGSMITH_API_KEY"]
}

variable "mount_optional_secrets" {
  description = "Optional secrets that have a value and should be mounted."
  type        = list(string)
  default     = []
}

variable "api_max_instances" {
  type    = number
  default = 2
}

variable "web_max_instances" {
  type    = number
  default = 2
}

variable "api_min_instances" {
  description = "0 keeps cost near zero for a personal tool (cold start of a few seconds)."
  type        = number
  default     = 0
}

variable "schedule_mode" {
  description = <<-EOT
    How scheduled work (ingestion, daily digests, weekly insights) runs:
    "scheduler" (default, free-tier friendly): Cloud Scheduler starts short Cloud Run jobs (`cli tick`, `cli run-ingest`); nothing runs between ticks.
    "worker": the always-on APScheduler worker service (1 vCPU 24/7, roughly $50/month).
    "none": nothing scheduled; run jobs by hand (staging).
  EOT
  type        = string
  default     = "scheduler"

  validation {
    condition     = contains(["scheduler", "worker", "none"], var.schedule_mode)
    error_message = "schedule_mode must be scheduler, worker or none."
  }
}

variable "tick_schedule" {
  description = "Cron (UTC) for `cli tick` (due digests + insights). Digests are claimed 45 min before delivery, so every 15 min is enough."
  type        = string
  default     = "*/15 * * * *"
}

variable "ingest_schedule" {
  description = "Cron (UTC) for `cli run-ingest`."
  type        = string
  default     = "0 */3 * * *"
}
