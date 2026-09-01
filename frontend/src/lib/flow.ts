import { getOnboardingState, getIntroductionState } from "./api";

/**
 * Determines where a user should land after successful authentication.
 *
 * Flow: auth → introduction (if not completed) → onboarding (if incomplete) → dashboard.
 */
export async function routeAfterAuth(): Promise<string> {
  try {
    const introState = await getIntroductionState();
    if (!introState.completed) {
      return "/introduction";
    }
    const onboardingState = await getOnboardingState();
    return onboardingState.status === "completed" ? "/dashboard" : "/onboarding";
  } catch {
    return "/dashboard";
  }
}
