import type { AgentRun, DocumentOut, Me, Preferences, Profile } from "@/lib/api/types";

/** Fictional persona "Ravi Menon". */
export const me: Me = {
  id: "u_ravi",
  email: "ravi.menon@example.com",
  name: "Ravi Menon",
  timezone: "Asia/Kolkata",
  onboarding_step: "profile",
  plan: "early_access",
  agent: { status: "draft", paused_until: null },
};

export const resumeDoc: DocumentOut = {
  id: "doc_resume",
  kind: "resume",
  filename: "ravi_resume.pdf",
  size_bytes: 52_000,
  parse_status: "parsed",
  parse_summary: { roles: 3, skills: 12 },
  parse_error: null,
  updated_at: "2026-12-11T02:30:00Z",
};

export const profile: Profile = {
  version: 1,
  status: "current",
  pending_run_id: null,
  headline: "Senior backend engineer",
  summary: "Backend engineer with 8 years building payments and search systems.",
  seniority: "senior",
  years_experience: 8,
  domains: ["e-commerce"],
  contact: {
    name: "Ravi Menon",
    location: "Bangalore",
    email: null,
    phone: null,
    linkedin_url: null,
  },
  experiences: [
    {
      id: "exp_1",
      title: "SDE III",
      company: "Flipkart",
      start: "2021-03",
      end: null,
      location: "Bangalore",
      skills: ["Java", "Kafka"],
      sources: ["resume", "linkedin_pdf"],
      bullets: [{ id: "exp_1_b1", text: "Led checkout service rewrite", sources: ["resume"] }],
    },
  ],
  skills: [
    {
      id: "skill_java",
      name: "Java",
      canonical: "java",
      years_used: 6,
      last_used: "2026-12",
      evidence: ["exp_1"],
      user_added: false,
    },
  ],
  conflicts: [],
  education: [],
  certifications: [],
  updated_at: "2026-12-11T02:30:00Z",
};

export const draftProfile: Profile = {
  ...profile,
  version: 0,
  status: "draft",
  pending_run_id: "run_1",
  conflicts: [
    {
      id: "c_title_exp_1",
      field: "experiences.exp_1.title",
      label: "Your title at Flipkart",
      resolved_value: null,
      options: [
        { source: "resume", value: "SDE III" },
        { source: "linkedin_pdf", value: "Senior Software Engineer" },
      ],
    },
  ],
};

export const preferences: Preferences = {
  saved: false,
  target_titles: ["Senior Software Engineer"],
  locations: [
    { label: "Bangalore", kind: "city", city: "Bangalore", country_code: "IN", region: null },
  ],
  work_modes: ["onsite", "hybrid", "remote"],
  salary_floor: null,
  company_sizes: [],
  excluded_industries: [],
  excluded_companies: [],
  work_authorization: [],
  notice_period_days: null,
  match_threshold: 75,
  max_jobs_per_digest: 10,
  delivery_time: "08:00",
  frequency: "daily",
  tailored_resumes_enabled: true,
  tailor_top_k: 3,
};

export function run(status: AgentRun["status"], extra: Partial<AgentRun> = {}): AgentRun {
  return {
    id: "run_1",
    graph: "profile_ingestion",
    status,
    step: null,
    stats: {},
    output_ref: {},
    needs_input: null,
    error: null,
    started_at: "2026-12-11T02:30:00Z",
    finished_at: null,
    ...extra,
  };
}

export function apiError(code: string, message: string, status: number) {
  return { body: { error: { code, message, details: {} } }, init: { status } };
}
