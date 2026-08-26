import { getOnboardingState } from "./api";

/**
 * Determines where a user should land after successful authentication.
 *
 * Flow: auth → onboarding (if incomplete) → dashboard.
 * If the onboarding endpoint cannot be reached we fall back to the dashboard,
 * which itself never leaves the user on a blank screen.
 */
export async function routeAfterAuth(): Promise<"/onboarding" | "/dashboard"> {
  try {
    const state = await getOnboardingState();
    return state.status === "completed" ? "/dashboard" : "/onboarding";
  } catch {
    return "/dashboard";
  }
}
