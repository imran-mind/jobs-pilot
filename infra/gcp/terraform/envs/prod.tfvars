# project_id and email_from are passed with -var or TF_VAR_*; they are not committed.
env           = "prod"
region        = "asia-south1"
schedule_mode = "scheduler"
create_shared = true

backend_env = {
  MONGODB_DB           = "jobpilot"
  LLM_MODEL_REASONING  = "claude-sonnet-5-5"
  LLM_MODEL_EXTRACTION = "claude-haiku-5-5"
}
