# project_id is passed with -var or TF_VAR_project_id; it is not committed.
env           = "staging"
region        = "asia-south1"
deploy_worker = false
create_shared = false

backend_env = {
  MONGODB_DB           = "jobspilot_staging"
  LLM_MODEL_REASONING  = "claude-sonnet-5-5"
  LLM_MODEL_EXTRACTION = "claude-haiku-5-5"
}
