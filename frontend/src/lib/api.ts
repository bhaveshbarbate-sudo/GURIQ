import {
  AIHealthResponse,
  ApiError,
  AIVerifyResponse,
  ChatRequest,
  ChatResponse,
  Conversation,
  ConversationDetail,
  EvaluationListResponse,
  EvaluationResponse,
  ExerciseIdentityResponse,
  ExerciseListResponse,
  ExerciseSubmitRequest,
  ExerciseSubmitResponse,
  ExerciseVersionResponse,
  EvidenceResponse,
  LoginRequest,
  MemorySearchResponse,
  MissionAttemptResponse,
  MissionCompleteResponse,
  MissionCreateResponse,
  MissionReflectionResponse,
  MissionResponse,
  MissionsTodayResponse,
  OnboardingAdvanceRequest,
  OnboardingCompleteRequest,
  OnboardingStateResponse,
  ProfileResponse,
  ProfileUpdate,
  RoadmapGenerateResponse,
  RoadmapModifyRequest,
  RoadmapModifyResponse,
  RoadmapRebuildRequest,
  RoadmapRebuildResponse,
  RoadmapResponse,
  SignupRequest,
  SkillIdentityResponse,
  SkillListResponse,
  SkillVersionResponse,
  TokenResponse,
  UserAchievementResponse,
  UserProgressResponse,
  UserResponse,
  WeeklyReviewResponse,
  IntroductionStateResponse,
  IntroductionSubmitRequest,
  LessonIdentityResponse,
  LessonListResponse,
  LessonVersionResponse,
} from "./types";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

// Access token is stored in-memory AND in localStorage for persistence across navigation
const TOKEN_STORAGE_KEY = "guriq_access_token";

let accessToken: string | null = null;

/**
 * Get the current access token.
 * @returns The in-memory access token, or null if not set.
 */
export function getToken(): string | null {
  return accessToken;
}

/**
 * Check whether an access token is currently held in memory.
 * @returns True if an access token exists.
 */
export function hasToken(): boolean {
  return !!accessToken;
}

/**
 * Set the access token in memory and persist to localStorage.
 * @param token The access token to store, or null to clear.
 */
export function setToken(token: string | null): void {
  accessToken = token;
  if (token) {
    try {
      localStorage.setItem(TOKEN_STORAGE_KEY, token);
    } catch {
      // localStorage might not be available
    }
  } else {
    try {
      localStorage.removeItem(TOKEN_STORAGE_KEY);
    } catch {
      // ignore
    }
  }
}

/**
 * Restore the access token from localStorage (called on initialization).
 */
export function restoreToken(): void {
  try {
    const stored = localStorage.getItem(TOKEN_STORAGE_KEY);
    if (stored) {
      accessToken = stored;
    }
  } catch {
    // localStorage might not be available
  }
}

/**
 * Remove the access token from memory and localStorage.
 */
export function removeToken(): void {
  accessToken = null;
  try {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
  } catch {
    // ignore
  }
}

export async function refreshAccessToken(): Promise<string | null> {
  try {
    const response = await fetch(`${API_URL}/api/v1/auth/refresh`, {
      method: "POST",
      credentials: "include",
    });

    if (!response.ok) {
      removeToken();
      return null;
    }

    const data: TokenResponse = await response.json();
    setToken(data.access_token);
    return data.access_token;
  } catch {
    removeToken();
    return null;
  }
}

async function request<T>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const url = `${API_URL}${path}`;
  const token = getToken();

  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    Accept: "application/json",
    ...(options.headers as Record<string, string>),
  };

  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  console.log(`[api.request] ${options.method || "GET"} ${url}`);
  const response = await fetch(url, {
    ...options,
    credentials: "include",
    headers,
  });
  console.log(`[api.request] ${options.method || "GET"} ${url} -> ${response.status}`);

  // Handle 401: try to refresh the token once
  if (response.status === 401 && token) {
    const newToken = await refreshAccessToken();
    if (newToken) {
      headers.Authorization = `Bearer ${newToken}`;
      const retryResponse = await fetch(url, {
        ...options,
        credentials: "include",
        headers,
      });
      return _handleResponse<T>(retryResponse);
    }
    removeToken();
    window.dispatchEvent(new Event("guriq:unauthorized"));
  } else if (response.status === 401) {
    removeToken();
  }

  return _handleResponse<T>(response);
}

async function _handleResponse<T>(response: Response): Promise<T> {
  const contentType = response.headers.get("content-type") || "";
  let data: unknown;

  if (contentType.includes("application/json")) {
    data = await response.json();
  } else {
    data = await response.text();
  }

  if (!response.ok) {
    const error: ApiError = {
      status: response.status,
      message: "Something went wrong",
      detail: data,
    };

    if (typeof data === "object" && data !== null) {
      const detail = (data as { detail?: unknown }).detail;
      if (typeof detail === "string") {
        error.message = detail;
      } else if (Array.isArray(detail) && detail.length > 0) {
        error.message = detail.map((d) => (d as { msg?: string }).msg).join(", ");
      }
    } else if (typeof data === "string" && data) {
      error.message = data;
    }

    throw error;
  }

  return data as T;
}

// -------------------- Health --------------------

export async function getHealth(): Promise<{ status: string }> {
  return request<{ status: string }>("/api/v1/health");
}

// -------------------- Auth --------------------

export async function signup(body: SignupRequest): Promise<TokenResponse> {
  return request<TokenResponse>("/api/v1/auth/signup", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export async function login(body: LoginRequest): Promise<TokenResponse> {
  return request<TokenResponse>("/api/v1/auth/login", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export async function logout(): Promise<void> {
  try {
    await request<{ message: string }>("/api/v1/auth/logout", {
      method: "POST",
    });
  } catch {
    // Even if the API call fails, we clear the in-memory token
    removeToken();
  }
}

export async function getMe(): Promise<UserResponse> {
  return request<UserResponse>("/api/v1/users/me");
}

export async function getProfile(): Promise<ProfileResponse> {
  return request<ProfileResponse>("/api/v1/users/me/profile");
}

export async function updateProfile(body: ProfileUpdate): Promise<ProfileResponse> {
  return request<ProfileResponse>("/api/v1/users/me/profile", {
    method: "PUT",
    body: JSON.stringify(body),
  });
}

// -------------------- AI --------------------

export async function getAIHealth(): Promise<AIHealthResponse> {
  return request<AIHealthResponse>("/api/v1/ai/health");
}

export async function chatWithNova(
  body: ChatRequest,
  signal?: AbortSignal
): Promise<ChatResponse> {
  return request<ChatResponse>("/api/v1/ai/chat", {
    method: "POST",
    body: JSON.stringify(body),
    signal,
  });
}

export async function regenerateNova(body: { conversation_id: number }): Promise<ChatResponse> {
  return request<ChatResponse>(`/api/v1/ai/chat/${body.conversation_id}/regenerate`, {
    method: "POST",
  });
}

export async function verifyAI(): Promise<AIVerifyResponse> {
  return request<AIVerifyResponse>("/api/v1/ai/verify", {
    method: "POST",
    body: JSON.stringify({}),
  });
}

// -------------------- Memory --------------------

export interface MemorySearchParams {
  q: string;
  node_type?: string | null;
  limit?: number;
  threshold?: number;
}

export async function searchMemory(params: MemorySearchParams): Promise<MemorySearchResponse> {
  const searchParams = new URLSearchParams();
  searchParams.set("q", params.q);
  if (params.node_type) {
    searchParams.set("node_type", params.node_type);
  }
  if (params.limit !== undefined) {
    searchParams.set("limit", String(params.limit));
  }
  if (params.threshold !== undefined) {
    searchParams.set("threshold", String(params.threshold));
  }
  return request<MemorySearchResponse>(`/api/v1/memory/search?${searchParams.toString()}`);
}

// -------------------- AI Conversations --------------------

export async function getConversations(limit: number = 50): Promise<Conversation[]> {
  return request<Conversation[]>(`/api/v1/ai/conversations?limit=${limit}`);
}

export async function getConversation(conversationId: number): Promise<ConversationDetail> {
  return request<ConversationDetail>(`/api/v1/ai/conversations/${conversationId}`);
}

export async function updateConversationTitle(conversationId: number, title: string): Promise<Conversation> {
  return request<Conversation>(`/api/v1/ai/conversations/${conversationId}`, {
    method: "PATCH",
    body: JSON.stringify({ title }),
  });
}

export async function deleteConversation(conversationId: number): Promise<{ success: boolean }> {
  return request<{ success: boolean }>(`/api/v1/ai/conversations/${conversationId}`, {
    method: "DELETE",
  });
}

// -------------------- Onboarding --------------------

export async function getOnboardingState(): Promise<OnboardingStateResponse> {
  return request<OnboardingStateResponse>("/api/v1/onboarding/state");
}

export async function startOnboarding(): Promise<OnboardingStateResponse> {
  return request<OnboardingStateResponse>("/api/v1/onboarding/start", {
    method: "POST",
    body: JSON.stringify({}),
  });
}

export async function advanceOnboarding(
  body: OnboardingAdvanceRequest
): Promise<OnboardingStateResponse> {
  return request<OnboardingStateResponse>("/api/v1/onboarding/advance", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export async function completeOnboarding(
  body?: OnboardingCompleteRequest
): Promise<OnboardingStateResponse> {
  return request<OnboardingStateResponse>("/api/v1/onboarding/complete", {
    method: "POST",
    body: JSON.stringify(body ?? { confirm: true }),
  });
}

// -------------------- Roadmap --------------------
// The backend exposes canonical plural routes (/api/v1/roadmaps).

/**
 * GET /api/v1/roadmaps — the exact response envelope is not fixed by the
 * brief, so we normalize: it may be a single roadmap object, a list of
 * roadmaps, or a wrapper containing a roadmap/roadmaps field.
 */
export async function getRoadmap(): Promise<RoadmapResponse | null> {
  try {
    const data = await request<unknown>("/api/v1/roadmap");
    return normalizeRoadmap(data);
  } catch (err: any) {
    // 404 means no roadmap exists yet
    if (err.status === 404) return null;
    throw err;
  }
}

function normalizeRoadmap(data: unknown): RoadmapResponse | null {
  if (!data || typeof data !== "object") return null;
  return data as unknown as RoadmapResponse;
}

export async function generateRoadmap(): Promise<RoadmapGenerateResponse | RoadmapResponse> {
  // Backend POST /roadmap takes NO body - it generates from user's profile
  return request<RoadmapGenerateResponse | RoadmapResponse>("/api/v1/roadmap", {
    method: "POST",
  });
}

export async function modifyRoadmap(
  roadmapId: string,
  body: RoadmapModifyRequest
): Promise<RoadmapModifyResponse> {
  return request<RoadmapModifyResponse>(`/api/v1/roadmaps/${roadmapId}`, {
    method: "PATCH",
    body: JSON.stringify(body),
  });
}

export async function rebuildRoadmap(
  body?: RoadmapRebuildRequest
): Promise<RoadmapRebuildResponse> {
  return request<RoadmapRebuildResponse>("/api/v1/roadmaps/rebuild", {
    method: "POST",
    body: JSON.stringify(body ?? {}),
  });
}

// -------------------- Missions --------------------

export async function getTodaysMissions(): Promise<MissionsTodayResponse> {
  return request<MissionsTodayResponse>("/api/v1/missions/today");
}

/**
 * POST /api/v1/missions — asks the backend to generate today's missions.
 * The backend takes NO body - it generates from user's active roadmap.
 */
export async function createMission(): Promise<MissionCreateResponse> {
  // Backend POST /missions takes NO body - it generates from user's active roadmap
  // Note: Backend might expose this at /api/v1/missions or /api/v1/missions/
  return request<MissionCreateResponse>("/api/v1/missions", {
    method: "POST",
    body: JSON.stringify({}),
  });
}

export async function completeMission(missionId: number): Promise<MissionCompleteResponse> {
  return request<MissionCompleteResponse>(`/api/v1/missions/${missionId}/complete`, {
    method: "POST",
    body: JSON.stringify({}),
  });
}

export async function reflectOnMission(
  missionId: number,
  content: string
): Promise<MissionReflectionResponse> {
  return request<MissionReflectionResponse>(`/api/v1/missions/${missionId}/reflection`, {
    method: "POST",
    body: JSON.stringify({ content }),
  });
}

// -------------------- Evaluations --------------------

export async function getEvaluationAttempt(
  attemptId: string
): Promise<EvaluationListResponse | MissionAttemptResponse> {
  return request<EvaluationListResponse | MissionAttemptResponse>(
    `/api/v1/evaluations/attempts/${attemptId}`
  );
}

export async function getEvaluationByType(
  attemptId: string,
  evaluationType: string
): Promise<EvaluationResponse> {
  return request<EvaluationResponse>(
    `/api/v1/evaluations/attempts/${attemptId}/${evaluationType}`
  );
}

// -------------------- Progress --------------------

export async function getUserProgress(): Promise<UserProgressResponse> {
  return request<UserProgressResponse>("/api/v1/progress/");
}

export async function getUserAchievements(): Promise<UserAchievementResponse> {
  return request<UserAchievementResponse>("/api/v1/progress/achievements");
}

export async function getWeeklyReviews(): Promise<WeeklyReviewResponse[]> {
  return request<WeeklyReviewResponse[]>("/api/v1/progress/weekly_reviews");
}

// -------------------- Introduction --------------------

export async function getIntroductionState(): Promise<IntroductionStateResponse> {
  return request<IntroductionStateResponse>("/api/v1/introduction/state");
}

export async function submitIntroduction(
  body: IntroductionSubmitRequest
): Promise<IntroductionStateResponse> {
  return request<IntroductionStateResponse>("/api/v1/introduction/submit", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

// -------------------- Content (Skills / Lessons / Exercises) --------------------

/**
 * GET /api/v1/skills — list all published skills.
 */
export async function listSkills(): Promise<SkillListResponse> {
  return request<SkillListResponse>("/api/v1/skills");
}

/**
 * GET /api/v1/skills/{id} — fetch a single skill by id.
 */
export async function getSkill(id: number): Promise<SkillIdentityResponse> {
  return request<SkillIdentityResponse>(`/api/v1/skills/${id}`);
}

/**
 * GET /api/v1/skills/{id}/versions — fetch the latest version of a skill.
 */
export async function getSkillVersion(id: number): Promise<SkillVersionResponse> {
  return request<SkillVersionResponse>(`/api/v1/skills/${id}/versions`);
}

/**
 * GET /api/v1/lessons — list all published lessons.
 * @param skillId Optional filter by skill id.
 */
export async function listLessons(skillId?: number): Promise<LessonListResponse> {
  const path = skillId !== undefined
    ? `/api/v1/lessons?skill_id=${skillId}`
    : "/api/v1/lessons";
  return request<LessonListResponse>(path);
}

/**
 * GET /api/v1/lessons/{id} — fetch a single lesson by id.
 */
export async function getLesson(id: number): Promise<LessonIdentityResponse> {
  return request<LessonIdentityResponse>(`/api/v1/lessons/${id}`);
}

/**
 * GET /api/v1/lessons/{id}/versions — fetch the latest version of a lesson.
 */
export async function getLessonVersion(id: number): Promise<LessonVersionResponse> {
  return request<LessonVersionResponse>(`/api/v1/lessons/${id}/versions`);
}

/**
 * GET /api/v1/exercises — list all published exercises.
 * @param lessonId Optional filter by lesson id.
 */
export async function listExercises(lessonId?: number): Promise<ExerciseListResponse> {
  const path = lessonId !== undefined
    ? `/api/v1/exercises?lesson_id=${lessonId}`
    : "/api/v1/exercises";
  return request<ExerciseListResponse>(path);
}

/**
 * GET /api/v1/exercises/{id} — fetch a single exercise by id.
 */
export async function getExercise(id: number): Promise<ExerciseIdentityResponse> {
  return request<ExerciseIdentityResponse>(`/api/v1/exercises/${id}`);
}

/**
 * GET /api/v1/exercises/{id}/versions — fetch the latest version of an exercise.
 * IMPORTANT: The solution data is NOT included in this response — only the
 * instructions, expected format, and metadata needed to render the form.
 */
export async function getExerciseVersion(id: number): Promise<ExerciseVersionResponse> {
  return request<ExerciseVersionResponse>(`/api/v1/exercises/${id}/versions`);
}

/**
 * POST /api/v1/exercises/{id}/submit — submit an exercise attempt.
 * The backend enforces an exact version match. If the submitted version
 * does not match the current version of the exercise, the request is rejected.
 */
export async function submitExercise(
  exerciseId: number,
  body: ExerciseSubmitRequest
): Promise<ExerciseSubmitResponse> {
  return request<ExerciseSubmitResponse>(
    `/api/v1/exercises/${exerciseId}/submit`,
    {
      method: "POST",
      body: JSON.stringify(body),
    }
  );
}

/**
 * GET /api/v1/evidence — fetch the current user's evidence history.
 * Evidence is user-isolated: only the authenticated user's submissions are returned.
 */
export async function getEvidence(): Promise<EvidenceResponse[]> {
  return request<EvidenceResponse[]>("/api/v1/evidence");
}

/**
 * GET /api/v1/evidence?version={version} — fetch evidence filtered by version.
 * @param version The exercise version id to filter by.
 */
export async function getEvidenceByVersion(version: number): Promise<EvidenceResponse[]> {
  return request<EvidenceResponse[]>(
    `/api/v1/evidence?version=${version}`
  );
}
