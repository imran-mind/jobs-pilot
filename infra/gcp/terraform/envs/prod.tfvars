# project_id is passed with -var or TF_VAR_project_id; it is not committed.
env           = "prod"
region        = "asia-south1"
deploy_worker = true
create_shared = true

backend_env = {
  MONGODB_DB           = "jobspilot"
  LLM_MODEL_REASONING  = "claude-sonnet-5-5"
  LLM_MODEL_EXTRACTION = "claude-haiku-5-5"
}
