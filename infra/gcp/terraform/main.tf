data "google_project" "this" {}

resource "google_project_service" "apis" {
  for_each           = toset(local.services_enabled)
  service            = each.value
  disable_on_destroy = false
}
