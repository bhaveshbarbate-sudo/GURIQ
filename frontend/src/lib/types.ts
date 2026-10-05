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
  full_name?: string | null;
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
  mode: string;
  provider: string;
  model: string;
  credentials_configured: boolean;
  nova_ready: boolean;
}

export interface ChatRequest {
  message: string;
  conversation_id?: string | null;
}

export interface ChatResponse {
  conversation_id: string;
  reply: string;
  provider: string;
  model: string;
}

export interface AIVerifyResponse {
  status: string;
  mode: string;
  provider: string;
  model: string;
  reply?: string | null;
  error?: string | null;
}

export interface Conversation {
  id: number;
  title?: string | null;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface ConversationDetail extends Conversation {
  messages: Message[];
}

export interface Message {
  id: string | number;
  role: "user" | "assistant";
  content: string;
  created_at?: string | null;
}

// -------------------- Memory --------------------

export interface MemorySearchResponse {
  items: MemoryNodeResponse[];
  count: number;
  query: string;
  node_type_filter: string | null;
  limit: number;
  threshold: number;
}

export interface MemoryNodeResponse {
  id: number;
  node_type: string;
  node_id?: number | null;
  content?: string | null;
  metadata_json: Record<string, unknown>;
  created_at: string;
  updated_at: string;
  similarity_score: number;
}

// -------------------- Onboarding --------------------

export interface OnboardingStateResponse {
  status: "not_started" | "in_progress" | "completed";
  current_stage?: "identity" | "goal" | "learning_profile" | null;
  conversation_id?: string | null;
  started_at?: string | null;
  completed_at?: string | null;
  updated_at: string;
}

export interface OnboardingAdvanceRequest {
  stage?: "identity" | "goal" | "learning_profile" | null;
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
  modification_request: string;
}

export interface RoadmapModifyResponse {
  roadmap: RoadmapResponse;
  message?: string | null;
}

export interface RoadmapRebuildRequest {
  reason?: string | null;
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

// -------------------- Progress --------------------

export interface UserProgressResponse {
  id: number | null;
  growth_score: number;
  xp: number;
  level: number;
  current_streak: number;
  longest_streak: number;
}

export interface UserAchievementResponse {
  id: number | null;
  unlocked: Record<string, string>;
  created_at: string | null;
}

export interface WeeklyReviewResponse {
  id: number;
  week_start_date: string;
  completed_count: number;
  attempt_count: number;
  mean_reflection_score: number | null;
  mean_attempt_score: number | null;
  xp_gained: number;
  streak_current: number;
  streak_longest: number;
  top_mission_type: string | null;
  generated_at: string;
}

// -------------------- Introduction --------------------

export interface IntroductionSubmitRequest {
  name?: string | null;
  focus_area?: string | null;
  goal?: string | null;
  challenge?: string | null;
  daily_time?: string | null;
}

export interface IntroductionStateResponse {
  completed: boolean;
  name: string | null;
  focus_area: string | null;
  goal: string | null;
  challenge: string | null;
  daily_time: string | null;
}

// -------------------- Content (Skills / Lessons / Exercises) --------------------

export interface SkillIdentityResponse {
  id: number;
  name: string;
  description?: string | null;
  slug: string;
}

export interface SkillVersionResponse {
  id: number;
  skill_id: number;
  version: number;
  content?: Record<string, unknown> | null;
  created_at?: string;
}

export interface SkillListResponse {
  skills: SkillIdentityResponse[];
}

export interface LessonIdentityResponse {
  id: number;
  name: string;
  description?: string | null;
  slug: string;
  skill_id: number;
}

export interface LessonVersionResponse {
  id: number;
  lesson_id: number;
  version: number;
  content?: Record<string, unknown> | null;
  created_at?: string;
}

export interface LessonListResponse {
  lessons: LessonIdentityResponse[];
}

export interface ExerciseIdentityResponse {
  id: number;
  name: string;
  description?: string | null;
  slug: string;
  lesson_id: number;
  exercise_type: string;
  max_attempts?: number | null;
}

export interface ExerciseVersionResponse {
  id: number;
  exercise_id: number;
  version: number;
  instructions?: string | null;
  expected_format?: Record<string, unknown> | null;
  created_at?: string;
}

export interface ExerciseListResponse {
  exercises: ExerciseIdentityResponse[];
}

export interface ExerciseSubmitRequest {
  attempt_content: Record<string, unknown>;
  version: number;
}

export interface ExerciseSubmitResponse {
  id: number;
  exercise_id: number;
  user_id: number;
  version: number;
  score?: number | null;
  feedback?: string | null;
  submitted_at: string;
}

export interface EvidenceResponse {
  id: number;
  exercise_id: number;
  exercise_name: string;
  skill_id?: number | null;
  skill_name?: string | null;
  lesson_id?: number | null;
  lesson_name?: string | null;
  score?: number | null;
  feedback?: string | null;
  submitted_at: string;
}

// -------------------- UI / App --------------------

export type LoadingState = "idle" | "loading" | "success" | "error";

export interface ApiError {
  status: number;
  message: string;
  detail?: unknown;
}
