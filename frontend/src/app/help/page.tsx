"use client";

import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { LoadingSpinner } from "@/components/ui/loading-spinner";
import { ProtectedRoute } from "@/components/protected-route";
import { getProfile } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { ProfileResponse } from "@/lib/types";
import { useState, useEffect, useCallback } from "react";
import {
  HelpCircle,
  MessageSquare,
  Mail,
  BookOpen,
  LifeBuoy,
  ArrowRight,
  Search,
  ChevronDown,
  ChevronUp,
  CheckCircle2,
  Send,
  Loader2
} from "lucide-react";
import Link from "next/link";
import { cn } from "@/lib/utils";

export default function HelpPage() {
  return (
    <ProtectedRoute>
      <Help />
    </ProtectedRoute>
  );
}

function Help() {
  const { user } = useAuth();
  const [profile, setProfile] = useState<ProfileResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [searchQuery, setSearchQuery] = useState("");
  const [expandedItems, setExpandedItems] = useState<string[]>([]);
  const [contactForm, setContactForm] = useState({
    subject: "",
    message: "",
  });
  const [submitting, setSubmitting] = useState(false);
  const [submitted, setSubmitted] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const data = await getProfile();
      setProfile(data);
    } catch {
      // Ignore profile load errors for help page
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleSearch = (e: React.ChangeEvent<HTMLInputElement>) => {
    setSearchQuery(e.target.value);
  };

  const toggleExpand = (id: string) => {
    setExpandedItems((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    );
  };

  const handleContactSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!contactForm.subject.trim() || !contactForm.message.trim()) return;

    setSubmitting(true);
    try {
      // In a real app, this would call an API endpoint
      await new Promise((resolve) => setTimeout(resolve, 1000));
      setSubmitted(true);
      setContactForm({ subject: "", message: "" });
      setTimeout(() => setSubmitted(false), 5000);
    } catch {
      // Handle error
    } finally {
      setSubmitting(false);
    }
  };

  const faqs = [
    {
      id: "getting-started",
      question: "How do I get started with GURIQ?",
      answer: "Welcome to GURIQ! After signing up, complete the onboarding process where Nova will learn about your goals, interests, and current skills. Then Nova will generate a personalized roadmap with daily missions tailored to your growth journey.",
      category: "Getting Started"
    },
    {
      id: "roadmap",
      question: "How does the roadmap work?",
      answer: "Your roadmap is a personalized growth plan created by Nova based on your goals and starting point. It's organized into phases, each with a specific focus and duration. As you complete missions and reflect on your progress, Nova evaluates your work and updates the roadmap to keep you on track.",
      category: "Roadmap"
    },
    {
      id: "missions",
      question: "What are missions and how do I complete them?",
      answer: "Missions are daily actionable tasks generated from your roadmap. Each mission has a title, description, and estimated duration. To complete a mission, click 'Complete' on the mission card, then optionally write a reflection about what you learned. Nova will evaluate your reflection and provide feedback.",
      category: "Missions"
    },
    {
      id: "nova",
      question: "How do I chat with Nova?",
      answer: "Click the Nova icon in the sidebar or header to open the Nova chat. You can ask Nova anything about your goals, roadmap, missions, or general learning topics. Nova remembers your conversation history and provides personalized guidance based on your progress.",
      category: "Nova"
    },
    {
      id: "progress",
      question: "How is my growth score calculated?",
      answer: "Your growth score blends mission completion rates, reflection quality, consistency (streaks), and Nova's evaluations. It ranges from 0-100 and updates as you complete missions and stay on track. The score helps you visualize your overall growth momentum.",
      category: "Progress"
    },
    {
      id: "streaks",
      question: "How do streaks work?",
      answer: "Your streak counts consecutive days where you've completed at least one mission. Maintaining a streak builds momentum and contributes to your growth score. If you miss a day, your streak resets to 0, but your longest streak is preserved as a personal best.",
      category: "Progress"
    },
    {
      id: "library",
      question: "What's in the Library?",
      answer: "The Library contains curated skills, lessons, and exercises organized by category. Each skill contains multiple lessons, and each lesson has exercises to practice. You can browse by category, search for specific topics, and track your progress through each skill track.",
      category: "Library"
    },
    {
      id: "account",
      question: "How do I update my profile?",
      answer: "Go to Settings from the user menu in the header. There you can update your name, age, skills, interests, and future goal. This information helps Nova personalize your roadmap and missions.",
      category: "Account"
    },
  ];

  const categories = [...new Set(faqs.map((f) => f.category))].sort();

  const filteredFaqs = faqs.filter((faq) =>
    faq.question.toLowerCase().includes(searchQuery.toLowerCase()) ||
    faq.answer.toLowerCase().includes(searchQuery.toLowerCase()) ||
    faq.category.toLowerCase().includes(searchQuery.toLowerCase())
  );

  if (loading) {
    return (
      <div className="grid min-h-[50vh] place-items-center">
        <LoadingSpinner size="lg" label="Loading help center…" />
      </div>
    );
  }

  return (
    <div className="space-y-8">
      <header>
        <h1 className="text-2xl font-bold tracking-tight text-deep-forest">Help Center</h1>
        <p className="text-sm text-secondary mt-1">Find answers, learn how GURIQ works, or contact support</p>
      </header>

      {/* Search */}
      <Card className="card-elevated">
        <CardContent className="p-5">
          <div className="relative max-w-xl">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-5 w-5 text-muted" aria-hidden="true" />
            <Input
              placeholder="Search help articles…"
              value={searchQuery}
              onChange={handleSearch}
              className="pl-10"
              inputSize="lg"
            />
          </div>
          <p className="mt-3 text-sm text-secondary">
            {filteredFaqs.length} of {faqs.length} articles{searchQuery && ` matching "${searchQuery}"`}
          </p>
        </CardContent>
      </Card>

      {/* Quick Actions */}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <QuickActionCard
          icon={LifeBuoy}
          title="Contact Support"
          description="Can't find what you need? Send us a message."
          onClick={() => document.getElementById("contact")?.scrollIntoView({ behavior: "smooth" })}
        />
        <QuickActionCard
          icon={BookOpen}
          title="Documentation"
          description="Browse detailed guides and tutorials."
          href="/docs"
        />
        <QuickActionCard
          icon={MessageSquare}
          title="Chat with Nova"
          description="Get instant help from your AI mentor."
          href="/nova"
        />
        <QuickActionCard
          icon={ArrowRight}
          title="View Roadmap"
          description="Check your personalized growth plan."
          href="/roadmap"
        />
      </div>

      {/* FAQ by Category */}
      <section className="space-y-8">
        {categories.map((category) => {
          const categoryFaqs = filteredFaqs.filter((f) => f.category === category);
          if (categoryFaqs.length === 0) return null;

          return (
            <div key={category}>
              <h2 className="flex items-center gap-2 text-lg font-semibold text-deep-forest mb-4">
                <span className="px-2 py-0.5 text-xs font-medium bg-primary/10 text-primary rounded">{category}</span>
              </h2>
              <div className="space-y-3">
                {categoryFaqs.map((faq) => (
                  <FAQItem
                    key={faq.id}
                    faq={faq}
                    isExpanded={expandedItems.includes(faq.id)}
                    onToggle={() => toggleExpand(faq.id)}
                  />
                ))}
              </div>
            </div>
          );
        })}
      </section>

      {/* Contact Support */}
      <section id="contact" className="space-y-6 pt-8 border-t border-border">
        <div className="flex items-center justify-between">
          <h2 className="flex items-center gap-2 text-lg font-semibold text-deep-forest">
            <Mail className="h-5 w-5 text-primary" />
            Contact Support
          </h2>
        </div>

        <Card className="card-elevated">
          <CardContent className="p-6">
            <p className="text-secondary mb-6">Can't find what you're looking for? Send us a message and we'll get back to you within 24 hours.</p>

            {submitted && (
              <div className="mb-6 p-4 rounded-lg bg-success/10 text-success text-sm flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4" />
                Thank you! Your message has been sent. We'll respond soon.
              </div>
            )}

            <form onSubmit={handleContactSubmit} className="space-y-4">
              <Input
                label="Subject"
                placeholder="What's this about?"
                value={contactForm.subject}
                onChange={(e) => setContactForm({ ...contactForm, subject: e.target.value })}
                required
              />
              <div>
                <label className="mb-2 block text-sm font-medium text-primary">Message</label>
                <textarea
                  value={contactForm.message}
                  onChange={(e) => setContactForm({ ...contactForm, message: e.target.value })}
                  placeholder="Describe your issue or question in detail…"
                  rows={6}
                  className="input input-md resize-y min-h-[120px]"
                  required
                />
              </div>
              <Button type="submit" isLoading={submitting} leftIcon={<Send className="h-4 w-4" />}>
                {submitting ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Sending…
                  </>
                ) : (
                  "Send Message"
                )}
              </Button>
            </form>
          </CardContent>
        </Card>
      </section>
    </div>
  );
}

function FAQItem({ faq, isExpanded, onToggle }: { faq: { id: string; question: string; answer: string; category: string }; isExpanded: boolean; onToggle: () => void }) {
  return (
    <Card className="card-interactive overflow-hidden">
      <button
        onClick={onToggle}
        className="w-full px-5 py-4 flex items-center justify-between text-left"
        aria-expanded={isExpanded}
      >
        <span className="font-medium text-deep-forest pr-4">{faq.question}</span>
        {isExpanded ? (
          <ChevronUp className="h-5 w-5 text-secondary flex-shrink-0" />
        ) : (
          <ChevronDown className="h-5 w-5 text-secondary flex-shrink-0" />
        )}
      </button>
      {isExpanded && (
        <div className="px-5 pb-5 border-t border-border">
          <p className="text-secondary leading-relaxed">{faq.answer}</p>
        </div>
      )}
    </Card>
  );
}

function QuickActionCard({
  icon: Icon,
  title,
  description,
  onClick,
  href
}: {
  icon: React.ElementType;
  title: string;
  description: string;
  onClick?: () => void;
  href?: string;
}) {
  return (
    <Card className={cn("cursor-pointer transition-all hover:shadow-lg", onClick && "hover:shadow-lg")}>
      <CardContent className="p-5">
        {href ? (
          <Link href={href} className="block">
            <QuickActionContent icon={Icon} title={title} description={description} />
          </Link>
        ) : (
          <button onClick={onClick} className="w-full text-left">
            <QuickActionContent icon={Icon} title={title} description={description} />
          </button>
        )}
      </CardContent>
    </Card>
  );
}

function QuickActionContent({ icon: Icon, title, description }: { icon: React.ElementType; title: string; description: string }) {
  return (
    <div className="flex items-start gap-3">
      <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-primary/10 text-primary shrink-0">
        <Icon className="h-5 w-5" />
      </div>
      <div>
        <p className="font-semibold text-deep-forest">{title}</p>
        <p className="text-sm text-secondary mt-0.5">{description}</p>
      </div>
    </div>
  );
}