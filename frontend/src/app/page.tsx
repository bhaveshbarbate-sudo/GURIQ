import { PublicNav } from "@/components/landing/public-nav";
import { Hero } from "@/components/landing/hero";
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
        <ProductSection />
        <HowItWorks />
        <NovaSection />
        <FinalCta />
      </main>
      <SiteFooter />
    </div>
  );
}
