import { getOnboardingState, getIntroductionState } from "./api";

/**
 * Determines where a user should land after successful authentication.
 *
 * Flow: auth → introduction (if not completed) → onboarding (if incomplete) → dashboard.
 */
export async function routeAfterAuth(): Promise<string> {
  console.log("[routeAfterAuth] Starting...");
  try {
    console.log("[routeAfterAuth] Calling getIntroductionState()");
    const introState = await getIntroductionState();
    console.log("[routeAfterAuth] getIntroductionState returned:", introState);
    if (!introState.completed) {
      console.log("[routeAfterAuth] Introduction not completed, returning /introduction");
      return "/introduction";
    }
    console.log("[routeAfterAuth] Introduction completed, calling getOnboardingState()");
    const onboardingState = await getOnboardingState();
    console.log("[routeAfterAuth] getOnboardingState returned:", onboardingState);
    return onboardingState.status === "completed" ? "/dashboard" : "/onboarding";
  } catch (err) {
    console.error("[routeAfterAuth] Error:", err);
    return "/dashboard";
  }
}