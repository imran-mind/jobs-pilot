import type {
  AgentRun,
  DocumentOut,
  MatchCard,
  MatchDetail,
  MatchStats,
  Me,
  Preferences,
  Profile,
  Usage,
} from "@/lib/api/types";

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
  outreach_drafts_enabled: false,
  instant_alerts_enabled: false,
  alert_threshold: 90,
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

export const activeMe: Me = {
  ...me,
  onboarding_step: "done",
  agent: { status: "active", paused_until: null, next_digest_at: "2026-12-12T02:30:00Z" },
};

export const matchCard: MatchCard = {
  id: "m_1",
  score: 92,
  status: "sent",
  has_tailored_resume: true,
  created_at: "2026-12-11T01:45:00Z",
  why_fits: ["8 yrs Java + Kafka at Flipkart", "Payments domain", "Senior level matches"],
  gaps: ["No Go experience listed"],
  job: {
    id: "j_1",
    title: "Senior Backend Engineer, Payments",
    company: "Northwind Pay",
    location: "Bangalore, IN",
    work_mode: "hybrid",
    salary: { amount_min: 4_800_000, amount_max: 6_200_000, currency: "INR", period: "year" },
    posted_at: "2026-12-10T02:30:00Z",
    apply_url: "https://boards.example.com/northwind/1",
    source: "greenhouse",
  },
};

export const matchDetail: MatchDetail = {
  ...matchCard,
  job: {
    ...matchCard.job,
    url: "https://boards.example.com/northwind/1",
    description_text: "Build the ledger and payouts platform.",
    company_info: {
      about: "Northwind Pay runs payouts for 40,000 merchants.",
      size: "201-500",
      industry: "Fintech",
      website: "https://northwind.example.com",
    },
  },
  breakdown: {
    skills: 90,
    seniority: 100,
    domain: 85,
    semantic: 80,
    llm_adjustment: 0,
    stale_penalty: 0,
  },
  requirements: [
    { text: "5+ years Java", kind: "must", status: "met", evidence_ids: ["exp_1"] },
    { text: "Go", kind: "nice", status: "missing", evidence_ids: [] },
  ],
  filters: {},
  filter_notes: {},
  profile_version: 1,
  tailored_resume: { status: "ready", changes: 4 },
  feedback: [],
};

export const matchStats: MatchStats = {
  range: "week",
  sent: 31,
  applied: 5,
  good_fit: 3,
  tailored: 9,
  est_hours_saved: 7.9,
};

export const usage: Usage = {
  range: "month",
  since: "2026-12-01T00:00:00+05:30",
  calls: 42,
  input_tokens: 120000,
  output_tokens: 9000,
  cost_usd: 0.4312,
  by_graph: [
    {
      graph: "tailoring",
      calls: 4,
      input_tokens: 40000,
      output_tokens: 6000,
      cost_usd: 0.3,
      models: [],
    },
    {
      graph: "matching",
      calls: 37,
      input_tokens: 79000,
      output_tokens: 2900,
      cost_usd: 0.13,
      models: [],
    },
    {
      graph: "profile_ingestion",
      calls: 1,
      input_tokens: 1000,
      output_tokens: 100,
      cost_usd: 0.0012,
      models: [],
    },
  ],
};
