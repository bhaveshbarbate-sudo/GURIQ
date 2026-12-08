"use client";

import { LoadingSpinner } from "@/components/ui/loading-spinner";
import { ErrorState } from "@/components/ui/error-state";
import { EmptyState } from "@/components/ui/empty-state";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Tabs, TabPanel } from "@/components/ui/tabs";
import { NovaMascot } from "@/components/nova-mascot";
import { listSkills, listLessons, listExercises } from "@/lib/api";
import { SkillIdentityResponse, SkillListResponse, LessonIdentityResponse, LessonListResponse, ExerciseIdentityResponse, ExerciseListResponse } from "@/lib/types";
import { useEffect, useState, useCallback, useMemo } from "react";
import { Search, Filter, BookOpen, Target, Sparkles, ArrowRight, ChevronDown, Book, ScrollText, Dumbbell, X, Map, ListTodo, BarChart3, Trophy, Sparkles as SparklesIcon } from "lucide-react";
import Link from "next/link";
import { cn } from "@/lib/utils";

export default function SkillsPage() {
  const [skills, setSkills] = useState<SkillIdentityResponse[]>([]);
  const [lessons, setLessons] = useState<LessonIdentityResponse[]>([]);
  const [exercises, setExercises] = useState<ExerciseIdentityResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState("");
  const [activeTab, setActiveTab] = useState("skills");
  const [selectedCategory, setSelectedCategory] = useState<string>("all");
  const [showFilters, setShowFilters] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [skillsData, lessonsData, exercisesData] = await Promise.all([
        listSkills(),
        listLessons(),
        listExercises(),
      ]);
      setSkills(skillsData.skills ?? []);
      setLessons(lessonsData.lessons ?? []);
      setExercises(exercisesData.exercises ?? []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load library.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  // Extract unique categories from skills
  const categories = useMemo(() => {
    const cats = new Set<string>();
    skills.forEach((skill) => {
      const name = skill.name.toLowerCase();
      if (name.includes("program") || name.includes("code") || name.includes("develop")) cats.add("Programming");
      else if (name.includes("design") || name.includes("ui") || name.includes("ux")) cats.add("Design");
      else if (name.includes("data") || name.includes("analy") || name.includes("sql")) cats.add("Data & Analytics");
      else if (name.includes("writ") || name.includes("communicat") || name.includes("present")) cats.add("Communication");
      else if (name.includes("lead") || name.includes("manag") || name.includes("product")) cats.add("Leadership");
      else cats.add("General");
    });
    return Array.from(cats).sort();
  }, [skills]);

  // Filter content based on search and category
  const filteredSkills = useMemo(() => {
    return skills.filter((skill) => {
      const matchesSearch = searchQuery === "" ||
        skill.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
        (skill.description && skill.description.toLowerCase().includes(searchQuery.toLowerCase()));

      const matchesCategory = selectedCategory === "all" ||
        (() => {
          const name = skill.name.toLowerCase();
          if (selectedCategory === "Programming") return name.includes("program") || name.includes("code") || name.includes("develop");
          if (selectedCategory === "Design") return name.includes("design") || name.includes("ui") || name.includes("ux");
          if (selectedCategory === "Data & Analytics") return name.includes("data") || name.includes("analy") || name.includes("sql");
          if (selectedCategory === "Communication") return name.includes("writ") || name.includes("communicat") || name.includes("present");
          if (selectedCategory === "Leadership") return name.includes("lead") || name.includes("manag") || name.includes("product");
          return true; // General
        })();

      return matchesSearch && matchesCategory;
    });
  }, [skills, searchQuery, selectedCategory]);

  const filteredLessons = useMemo(() => {
    return lessons.filter((lesson) => {
      const matchesSearch = searchQuery === "" ||
        lesson.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
        (lesson.description && lesson.description.toLowerCase().includes(searchQuery.toLowerCase()));
      return matchesSearch;
    });
  }, [lessons, searchQuery]);

  const filteredExercises = useMemo(() => {
    return exercises.filter((exercise) => {
      const matchesSearch = searchQuery === "" ||
        exercise.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
        (exercise.description && exercise.description.toLowerCase().includes(searchQuery.toLowerCase()));
      return matchesSearch;
    });
  }, [exercises, searchQuery]);

  if (loading) {
    return (
      <div className="flex items-center justify-center min-h-[calc(100vh-288px)]">
        <LoadingSpinner size="lg" label="Loading library…" />
      </div>
    );
  }

  if (error) {
    return <ErrorState title="Library unavailable" message={error} onRetry={load} />;
  }

  const tabs = [
    { id: "skills", label: "Skills", count: filteredSkills.length, icon: <Target className="h-4 w-4" /> },
    { id: "lessons", label: "Lessons", count: filteredLessons.length, icon: <Book className="h-4 w-4" /> },
    { id: "exercises", label: "Exercises", count: filteredExercises.length, icon: <Dumbbell className="h-4 w-4" /> },
  ];

  const hasActiveFilters = searchQuery !== "" || selectedCategory !== "all";

  const getTotalCount = () => {
    if (activeTab === "skills") return filteredSkills.length;
    if (activeTab === "lessons") return filteredLessons.length;
    return filteredExercises.length;
  };

  const getAllCount = () => {
    if (activeTab === "skills") return skills.length;
    if (activeTab === "lessons") return lessons.length;
    return exercises.length;
  };

  return (
    <div className="space-y-8">
      {/* Header */}
      <header className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-deep-forest">Library</h1>
          <p className="mt-2 text-slate-600">
            Browse skills, lessons, and exercises. Use search and filters to find what you need.
          </p>
        </div>
        <div className="flex-shrink-0">
          <NovaMascot size="md" variant="focused" />
        </div>
      </header>

      {/* Search & Filters */}
      <div className="card-elevated p-5">
        <div className="flex flex-col sm:flex-row gap-4">
          {/* Search */}
          <div className="flex-1 relative">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-5 w-5 text-muted" aria-hidden="true" />
            <Input
              placeholder="Search skills, lessons, exercises…"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="pl-10"
              inputSize="md"
            />
          </div>

          {/* Category Filter */}
          <div className="relative">
            <Filter className="absolute left-3 top-1/2 -translate-y-1/2 h-5 w-5 text-muted" aria-hidden="true" />
            <select
              value={selectedCategory}
              onChange={(e) => setSelectedCategory(e.target.value)}
              className="input input-md pl-10 pr-10 appearance-none cursor-pointer"
            >
              <option value="all">All Categories</option>
              {categories.map((cat) => (
                <option key={cat} value={cat}>{cat}</option>
              ))}
            </select>
            <ChevronDown className="absolute right-3 top-1/2 -translate-y-1/2 h-5 w-5 text-muted pointer-events-none" aria-hidden="true" />
          </div>

          {/* Clear Filters */}
          {hasActiveFilters && (
            <Button variant="ghost" size="sm" onClick={() => { setSearchQuery(""); setSelectedCategory("all"); }} leftIcon={<X size={14} />}>
              Clear
            </Button>
          )}

          {/* Mobile Filter Toggle */}
          <Button variant="outline" size="sm" className="lg:hidden" onClick={() => setShowFilters(!showFilters)} leftIcon={<Filter size={14} />}>
            Filters
          </Button>
        </div>

        {/* Results Summary */}
        <div className="mt-4 flex flex-wrap items-center gap-4 text-sm text-secondary">
          <span>{getTotalCount()} of {getAllCount()} items</span>
          {hasActiveFilters && (
            <div className="flex items-center gap-2">
              <Badge variant="outline" className="text-xs">
                {searchQuery && `Search: "${searchQuery}"`}
              </Badge>
              <Badge variant="outline" className="text-xs">
                {selectedCategory !== "all" && `Category: ${selectedCategory}`}
              </Badge>
            </div>
          )}
        </div>
      </div>

      {/* Featured / Recommended Section */}
      {filteredSkills.length > 0 && filteredSkills.length <= 3 && (
        <section className="space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-lg font-semibold text-deep-forest">Recommended for you</h2>
            <span className="text-sm text-muted">Based on your roadmap</span>
          </div>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {filteredSkills.slice(0, 3).map((skill) => (
              <SkillCard key={skill.id} skill={skill} featured />
            ))}
          </div>
        </section>
      )}

      {/* Content Tabs */}
      <section className="space-y-4">
        <Tabs tabs={tabs} activeTab={activeTab} onChange={setActiveTab} variant="default" />

        <TabPanel tabId="skills" activeTab={activeTab}>
          {filteredSkills.length === 0 ? (
            <EmptyState
              icon={BookOpen}
              title={hasActiveFilters ? "No matching skills" : "Skills Library — Coming Soon"}
              description={hasActiveFilters
                ? "Try adjusting your search or filters to find what you're looking for."
                : "The skills library is being populated with curated content. Skills, lessons, and exercises will appear here once available."}
              actionLabel="Clear filters"
              onAction={() => { setSearchQuery(""); setSelectedCategory("all"); }}
              variant="content"
            />
          ) : (
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {filteredSkills.map((skill) => (
                <SkillCard key={skill.id} skill={skill} />
              ))}
            </div>
          )}
        </TabPanel>

        <TabPanel tabId="lessons" activeTab={activeTab}>
          {filteredLessons.length === 0 ? (
            <EmptyState
              icon={Book}
              title={hasActiveFilters ? "No matching lessons" : "No lessons yet"}
              description={hasActiveFilters
                ? "Try adjusting your search to find what you're looking for."
                : "Lessons will appear here once skills are added."}
            />
          ) : (
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {filteredLessons.map((lesson) => (
                <LessonCard key={lesson.id} lesson={lesson} />
              ))}
            </div>
          )}
        </TabPanel>

        <TabPanel tabId="exercises" activeTab={activeTab}>
          {filteredExercises.length === 0 ? (
            <EmptyState
              icon={Dumbbell}
              title={hasActiveFilters ? "No matching exercises" : "No exercises yet"}
              description={hasActiveFilters
                ? "Try adjusting your search to find what you're looking for."
                : "Exercises will appear here once lessons are added."}
            />
          ) : (
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {filteredExercises.map((exercise) => (
                <ExerciseCard key={exercise.id} exercise={exercise} />
              ))}
            </div>
          )}
        </TabPanel>
      </section>

      {/* Categories Overview */}
      {categories.length > 0 && (
        <section className="space-y-4">
          <h2 className="text-lg font-semibold text-deep-forest">Browse by Category</h2>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {categories.map((category) => (
              <CategoryCard
                key={category}
                category={category}
                count={skills.filter((s) => {
                  const name = s.name.toLowerCase();
                  if (category === "Programming") return name.includes("program") || name.includes("code") || name.includes("develop");
                  if (category === "Design") return name.includes("design") || name.includes("ui") || name.includes("ux");
                  if (category === "Data & Analytics") return name.includes("data") || name.includes("analy") || name.includes("sql");
                  if (category === "Communication") return name.includes("writ") || name.includes("communicat") || name.includes("present");
                  if (category === "Leadership") return name.includes("lead") || name.includes("manag") || name.includes("product");
                  return true;
                }).length}
                isActive={selectedCategory === category}
                onClick={() => setSelectedCategory(selectedCategory === category ? "all" : category)}
              />
            ))}
          </div>
        </section>
      )}
    </div>
  );
}

function SkillCard({ skill, featured = false }: { skill: SkillIdentityResponse; featured?: boolean }) {
  return (
    <Card className={cn("h-full overflow-hidden transition-all shadow-sm", featured && "ring-2 ring-primary/20")}>
      <CardHeader className="flex items-start justify-between gap-4">
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 mb-2">
            <Sparkles size={14} className="text-primary" />
            <CardTitle className="text-lg">{skill.name}</CardTitle>
            {featured && <Badge variant="primary" className="text-xs">Recommended</Badge>}
          </div>
          {skill.description && (
            <p className="mt-2 text-sm text-slate-600 line-clamp-2">{skill.description}</p>
          )}
        </div>
        <div className="flex-shrink-0">
          <Target className="h-8 w-8 text-primary" />
        </div>
      </CardHeader>
      <CardContent>
        <Link
          href={`/content/skills/${skill.id}`}
          className="inline-flex items-center gap-2 text-sm font-medium text-primary hover:underline w-full justify-center"
        >
          View lessons
          <ArrowRight size={14} />
        </Link>
      </CardContent>
    </Card>
  );
}

function LessonCard({ lesson }: { lesson: LessonIdentityResponse }) {
  return (
    <Card className="h-full overflow-hidden shadow-sm">
      <CardHeader className="flex items-start justify-between gap-4">
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 mb-2">
            <ScrollText size={14} className="text-primary" />
            <CardTitle className="text-lg">{lesson.name}</CardTitle>
          </div>
          {lesson.description && (
            <p className="mt-2 text-sm text-slate-600 line-clamp-2">{lesson.description}</p>
          )}
        </div>
        <div className="flex-shrink-0">
          <Book className="h-8 w-8 text-primary" />
        </div>
      </CardHeader>
      <CardContent>
        <Link
          href={`/content/lessons/${lesson.id}`}
          className="inline-flex items-center gap-2 text-sm font-medium text-primary hover:underline w-full justify-center"
        >
          Start lesson
          <ArrowRight size={14} />
        </Link>
      </CardContent>
    </Card>
  );
}

function ExerciseCard({ exercise }: { exercise: ExerciseIdentityResponse }) {
  return (
    <Card className="h-full overflow-hidden shadow-sm">
      <CardHeader className="flex items-start justify-between gap-4">
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 mb-2">
            <Dumbbell size={14} className="text-primary" />
            <CardTitle className="text-lg">{exercise.name}</CardTitle>
          </div>
          {exercise.description && (
            <p className="mt-2 text-sm text-slate-600 line-clamp-2">{exercise.description}</p>
          )}
        </div>
        <div className="flex-shrink-0">
          <Badge variant="outline" className="text-xs">
            {exercise.exercise_type.replace("_", " ")}
          </Badge>
        </div>
      </CardHeader>
      <CardContent>
        <Link
          href={`/content/exercises/${exercise.id}`}
          className="inline-flex items-center gap-2 text-sm font-medium text-primary hover:underline w-full justify-center"
        >
          Start exercise
          <ArrowRight size={14} />
        </Link>
      </CardContent>
    </Card>
  );
}

function CategoryCard({ category, count, isActive, onClick }: { category: string; count: number; isActive: boolean; onClick: () => void }) {
  const icons: Record<string, React.ElementType> = {
    "Programming": () => <svg className="h-5 w-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M10 20l4-16m4 4l4 4-4 4M6 16l-4-4 4-4" /></svg>,
    "Design": () => <svg className="h-5 w-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M7 21a4 4 0 01-4-4V5a2 2 0 012-2h4a2 2 0 012 2v12a4 4 0 01-4 4zm0 0h12a2 2 0 002-2v-4a2 2 0 00-2-2h-2.343M11 7.343l1.657-1.657a2 2 0 012.828 0l2.829 2.829a2 2 0 010 2.828l-8.486 8.485M7 17a2 2 0 114 0 2 2 0 01-4 0z" /></svg>,
    "Data & Analytics": () => <svg className="h-5 w-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z" /></svg>,
    "Communication": () => <svg className="h-5 w-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8 12h4M8 12l2-2m0 0l2 2m-2-2v8" /></svg>,
    "Leadership": () => <svg className="h-5 w-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M17 20h5v-2a3 3 0 00-5.356-1.857M17 20H7m10 0v-2c0-.656-.126-1.283-.356-1.857M7 20H2v-2a3 3 0 015.356-1.857M7 20v-2c0-.656.126-1.283.356-1.857m0 0a5.002 5.002 0 019.288 0M15 7a3 3 0 11-6 0 3 3 0 016 0zm6 3a2 2 0 11-4 0 2 2 0 014 0zM7 10a2 2 0 11-4 0 2 2 0 014 0z" /></svg>,
    "General": () => <BookOpen className="h-5 w-5" />,
  };

  const Icon = icons[category] || icons["General"];

  return (
    <button
      onClick={onClick}
      className={cn(
        "relative flex flex-col items-center gap-3 p-5 rounded-xl border transition-all",
        isActive
          ? "bg-primary/5 border-primary/30 shadow-md shadow-primary/10"
          : "bg-white border-border hover:shadow-md hover:border-primary/20"
      )}
    >
      <div className={cn(
        "flex h-12 w-12 items-center justify-center rounded-xl shadow-sm",
        isActive ? "bg-primary/10 text-primary" : "bg-muted text-secondary"
      )}>
        <Icon />
      </div>
      <div className="text-center">
        <p className="font-semibold text-deep-forest">{category}</p>
        <p className="text-xs text-muted">{count} skill{count !== 1 ? "s" : ""}</p>
      </div>
      {isActive && (
        <div className="absolute -bottom-2 left-1/2 -translate-x-1/2 w-2 h-2 rounded-full bg-primary" />
      )}
    </button>
  );
}

/* Quick Actions Panel for Skills Page */
function SkillsQuickActions() {
  const quickActions = [
    { icon: Map, label: "View Roadmap", href: "/roadmap" },
    { icon: ListTodo, label: "View Missions", href: "/missions" },
    { icon: BarChart3, label: "View Progress", href: "/progress" },
    { icon: Trophy, label: "Chat with Nova", href: "/nova" },
  ];

  return (
    <section className="space-y-4">
      <h2 className="text-lg font-semibold text-deep-forest">Quick Actions</h2>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {quickActions.map((action) => (
          <Link key={action.label} href={action.href}>
            <button className="flex items-center gap-2 px-4 py-3 text-sm font-medium text-secondary hover:bg-white hover:text-deep-forest rounded-lg transition-colors text-left shadow-sm border border-slate-200/60 w-full justify-start">
              <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-primary/10 text-primary">
                <action.icon size={16} />
              </span>
              <span>{action.label}</span>
              <ArrowRight size={14} className="ml-auto" />
            </button>
          </Link>
        ))}
      </div>
    </section>
  );
}