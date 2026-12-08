import { PublicNav } from "@/components/landing/public-nav";
import { Hero } from "@/components/landing/hero";
import { ChallengeSection } from "@/components/landing/challenge-section";
import { SolutionSection } from "@/components/landing/solution-section";
import { ProductSection } from "@/components/landing/product-section";
import { HowItWorks } from "@/components/landing/how-it-works";
import { NovaSection } from "@/components/landing/nova-section";
import { FinalCta } from "@/components/landing/final-cta";
import { SiteFooter } from "@/components/landing/site-footer";

export default function LandingPage() {
  return (
    <div className="landing-mesh min-h-screen overflow-x-clip">
      <PublicNav />
      <main>
        <Hero />
        <ChallengeSection />
        <SolutionSection />
        <HowItWorks />
        <NovaSection />
        <ProductSection />
        <FinalCta />
      </main>
      <SiteFooter />
    </div>
  );
}
