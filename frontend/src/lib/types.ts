// NOTE: These types mirror the FastAPI backend schemas as described in the project brief.
// When the backend is running, verify exact field names against http://localhost:8000/openapi.json
// and update this file accordingly.

// -------------------- Auth --------------------

export interface TokenResponse {
  access_token: string;
  token_type: string;
}

export interface LoginRequest {
  email: string;
  password: string;
}

export interface SignupRequest {
  email: string;
  password: string;
}

export interface UserResponse {
  id: number;
  email: string;
  created_at?: string;
}

// -------------------- Profile --------------------

export interface ProfileResponse {
  id: number;
  name?: string | null;
  age?: number | null;
  skills?: string | null;
  interests?: string | null;
  future_goal?: string | null;
}

export interface ProfileUpdate {
  name?: string | null;
  age?: number | null;
  skills?: string | null;
  interests?: string | null;
  future_goal?: string | null;
}

// -------------------- AI --------------------

export interface AIHealthResponse {
  status: string;
  healthy: boolean;
  detail?: string | null;
}

export interface ChatRequest {
  message: string;
  context?: Record<string, unknown> | null;
}

export interface ChatResponse {
  reply: string;
  message_id?: string;
  created_at?: string;
  metadata?: Record<string, unknown> | null;
}

export interface AIVerifyResponse {
  verified: boolean;
  detail?: string | null;
}

// -------------------- Onboarding --------------------

export interface OnboardingStateResponse {
  started: boolean;
  completed: boolean;
  current_step?: string | null;
  current_step_index?: number;
  total_steps?: number;
  data?: Record<string, unknown> | null;
  messages?: OnboardingMessage[] | null;
}

export interface OnboardingMessage {
  role: "nova" | "user";
  content: string;
  created_at?: string;
}

export interface OnboardingAdvanceRequest {
  answer?: Record<string, unknown> | string | null;
}

export interface OnboardingCompleteRequest {
  confirm?: boolean;
  final_data?: Record<string, unknown> | null;
}

// -------------------- Roadmap --------------------

export interface RoadmapResponse {
  id: number;
  goal?: string | null;
  duration_days?: number;
  summary?: string | null;
  phases?: RoadmapPhaseResponse[] | null;
  created_at?: string;
  updated_at?: string;
}

export interface RoadmapTaskResponse {
  id?: number;
  title: string;
  description?: string | null;
  status?: string;
  duration_days?: number;
}

export interface RoadmapPhaseResponse {
  id?: number;
  title: string;
  description?: string | null;
  order?: number;
  duration_days?: number;
  status?: string;
  tasks?: RoadmapTaskResponse[] | null;
}

export interface RoadmapMilestone {
  id?: string;
  title: string;
  description?: string | null;
  order?: number;
  completed?: boolean;
  tasks?: RoadmapTask[] | null;
}

export interface RoadmapTask {
  id?: string;
  title: string;
  description?: string | null;
  completed?: boolean;
}

export interface RoadmapGenerateResponse {
  roadmap: RoadmapResponse;
  message?: string | null;
}

export interface RoadmapModifyRequest {
  title?: string | null;
  description?: string | null;
  goal?: string | null;
  phases?: RoadmapPhaseResponse[] | null;
}

export interface RoadmapModifyResponse {
  roadmap: RoadmapResponse;
  message?: string | null;
}

export interface RoadmapRebuildRequest {
  reason?: string | null;
  feedback?: string | null;
  keep_completed?: boolean;
}

export interface RoadmapRebuildResponse {
  roadmap: RoadmapResponse;
  message?: string | null;
}

// -------------------- Missions --------------------

export interface MissionResponse {
  id: number;
  date: string;
  mission_type: string;
  difficulty: string;
  title: string;
  description: string;
  rationale: string;
  is_completed: boolean;
  created_at: string;
  updated_at: string;
}

export interface MissionsTodayResponse {
  date: string;
  missions: MissionResponse[];
}

export interface MissionCreateResponse {
  missions: MissionResponse[];
  generated: boolean;
}

export interface MissionCompleteResponse {
  mission: MissionResponse;
  attempt: MissionAttemptResponse;
}

export interface MissionReflectionResponse {
  reflection: ReflectionResponse;
}

export interface ReflectionResponse {
  id: number;
  mission_id: number;
  attempt_id: number;
  content: string;
  created_at: string;
  updated_at: string;
}

export interface MissionAttemptResponse {
  id: number;
  mission_id: number;
  status: string;
  started_at: string;
  completed_at?: string | null;
  abandoned_at?: string | null;
  created_at: string;
  updated_at: string;
}

// -------------------- Evaluations --------------------

export interface EvaluationResponse {
  id?: number;
  attempt_id: number;
  evaluation_type: string;
  score?: number;
  feedback?: string;
  metrics?: Record<string, unknown>;
  created_at?: string;
}

export interface EvaluationListResponse {
  attempt_id: number;
  evaluations: EvaluationResponse[];
}

// -------------------- Errors --------------------

export interface ValidationError {
  loc: (string | number)[];
  msg: string;
  type: string;
}

export interface HTTPValidationError {
  detail: ValidationError[] | string;
}

// -------------------- UI / App --------------------

export type LoadingState = "idle" | "loading" | "success" | "error";

export interface ApiError {
  status: number;
  message: string;
  detail?: unknown;
}
