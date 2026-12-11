import type { components } from "./schema";

export type Schemas = components["schemas"];
export type Me = Schemas["MeOut"];
export type AgentRun = Schemas["AgentRunOut"];
export type DocumentOut = Schemas["DocumentOut"];
export type DocumentKind = DocumentOut["kind"];
export type Profile = Schemas["ProfileOut"];
export type Experience = Schemas["Experience"];
export type Skill = Schemas["Skill"];
export type Conflict = Schemas["Conflict"];
export type ExperienceIn = Schemas["ExperienceIn"];
export type Preferences = Schemas["PreferencesOut"];
export type PreferencesIn = Schemas["PreferencesContent"];
export type PreferenceLocation = Schemas["Location"];
export type ThresholdPreview = Schemas["ThresholdPreview"];
