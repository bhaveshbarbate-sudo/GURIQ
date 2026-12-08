/**
 * Mock API responses for visual testing
 * Matches the TypeScript types in src/lib/types.ts
 * Designed to render pages that match reference images (page_2.png, page_3.png, page_4.png)
 */

export const mockProfile = {
  id: 1,
  name: "Alex Chen",
  age: 28,
  skills: "TypeScript, React, Node.js, Python",
  interests: "AI, Machine Learning, Full-stack development",
  future_goal: "Become an AI Engineer at a top tech company"
};

export const mockMissionsToday = {
  date: new Date().toISOString().split('T')[0],
  missions: [
    {
      id: 1,
      date: new Date().toISOString().split('T')[0],
      mission_type: "learning",
      difficulty: "Medium",
      title: "Build a REST API with Node.js",
      description: "Create a complete REST API with Express.js including authentication, validation, and error handling. Focus on clean architecture and proper separation of concerns.",
      rationale: "APIs are the backbone of modern applications. This will strengthen your backend skills for the AI Engineer path.",
      is_completed: false,
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString()
    },
    {
      id: 2,
      date: new Date().toISOString().split('T')[0],
      mission_type: "practice",
      difficulty: "Easy",
      title: "Review TypeScript Generics",
      description: "Complete the TypeScript generics exercises. Focus on constraint syntax, conditional types, and mapped types.",
      rationale: "Strong TypeScript skills are essential for building maintainable AI applications.",
      is_completed: true,
      created_at: new Date(Date.now() - 86400000).toISOString(),
      updated_at: new Date().toISOString()
    },
    {
      id: 3,
      date: new Date().toISOString().split('T')[0],
      mission_type: "project",
      difficulty: "Hard",
      title: "Deploy ML Model to Production",
      description: "Take a trained model and deploy it using Docker and FastAPI. Set up monitoring, logging, and health checks.",
      rationale: "Production ML engineering requires deployment skills. This bridges the gap between model training and real-world impact.",
      is_completed: false,
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString()
    }
  ]
};

export const mockRoadmap = {
  id: 1,
  goal: "Become an AI Engineer",
  duration_days: 90,
  summary: "A focused 90-day path from full-stack developer to AI Engineer, covering ML fundamentals, model deployment, and production systems.",
  phases: [
    {
      id: 1,
      title: "ML Foundations & Python Mastery",
      description: "Master Python for ML, understand core ML concepts, and build your first models with scikit-learn.",
      order: 1,
      duration_days: 30,
      status: "completed"
    },
    {
      id: 2,
      title: "Deep Learning with PyTorch",
      description: "Learn neural networks, CNNs, RNNs, and transformers. Build and train models on real datasets.",
      order: 2,
      duration_days: 35,
      status: "in_progress"
    },
    {
      id: 3,
      title: "MLOps & Production Deployment",
      description: "Deploy models with Docker, FastAPI, and Kubernetes. Implement monitoring, CI/CD, and model versioning.",
      order: 3,
      duration_days: 25,
      status: "not_started"
    }
  ],
  created_at: new Date(Date.now() - 2592000000).toISOString(),
  updated_at: new Date().toISOString()
};

export const mockUserProgress = {
  id: 1,
  growth_score: 68,
  xp: 1250,
  level: 3,
  current_streak: 5,
  longest_streak: 12
};

export const mockUserAchievements = {
  id: 1,
  unlocked: {
    "first_mission": "2024-01-15T10:30:00Z",
    "week_streak": "2024-01-22T14:15:00Z",
    "first_reflection": "2024-01-16T09:00:00Z",
    "level_3_reached": "2024-02-01T16:45:00Z"
  },
  created_at: "2024-01-15T10:30:00Z"
};

export const mockWeeklyReviews = [
  {
    id: 1,
    week_start_date: "2024-02-05",
    completed_count: 3,
    attempt_count: 4,
    mean_reflection_score: 85,
    mean_attempt_score: 78,
    xp_gained: 280,
    streak_current: 5,
    streak_longest: 12,
    top_mission_type: "learning",
    generated_at: "2024-02-12T08:00:00Z"
  },
  {
    id: 2,
    week_start_date: "2024-01-29",
    completed_count: 4,
    attempt_count: 5,
    mean_reflection_score: 82,
    mean_attempt_score: 75,
    xp_gained: 320,
    streak_current: 4,
    streak_longest: 12,
    top_mission_type: "practice",
    generated_at: "2024-02-05T08:00:00Z"
  },
  {
    id: 3,
    week_start_date: "2024-01-22",
    completed_count: 2,
    attempt_count: 3,
    mean_reflection_score: 78,
    mean_attempt_score: 72,
    xp_gained: 180,
    streak_current: 3,
    streak_longest: 12,
    top_mission_type: "learning",
    generated_at: "2024-01-29T08:00:00Z"
  }
];

export const mockConversations = [
  {
    id: 1,
    title: "Planning my AI Engineer roadmap",
    created_at: "2024-02-01T10:00:00Z",
    updated_at: "2024-02-10T14:30:00Z"
  },
  {
    id: 2,
    title: "Understanding transformer architecture",
    created_at: "2024-02-05T09:15:00Z",
    updated_at: "2024-02-08T16:20:00Z"
  },
  {
    id: 3,
    title: "Career transition advice",
    created_at: "2024-01-28T11:30:00Z",
    updated_at: "2024-02-01T12:00:00Z"
  }
];

export const mockConversationDetail = {
  id: 1,
  title: "Planning my AI Engineer roadmap",
  created_at: "2024-02-01T10:00:00Z",
  updated_at: "2024-02-10T14:30:00Z",
  messages: [
    {
      id: "msg-1",
      role: "user",
      content: "I want to transition from full-stack development to AI Engineering. Can you help me create a 90-day roadmap?",
      created_at: "2024-02-01T10:00:00Z"
    },
    {
      id: "msg-2",
      role: "assistant",
      content: "Absolutely! I'll help you build a focused 90-day roadmap. Based on your full-stack background, we'll focus on three phases: ML Foundations (30 days), Deep Learning with PyTorch (35 days), and MLOps/Production Deployment (25 days). Let me break this down...",
      created_at: "2024-02-01T10:00:30Z"
    },
    {
      id: "msg-3",
      role: "user",
      content: "That sounds great. What should I focus on in the first week?",
      created_at: "2024-02-01T10:05:00Z"
    },
    {
      id: "msg-4",
      role: "assistant",
      content: "Week 1: Python for ML mastery. Focus on NumPy, Pandas, Matplotlib/Seaborn, and scikit-learn basics. Complete the 'Python for Data Science' exercises on your platform. Set up your environment with Jupyter and virtual environments.",
      created_at: "2024-02-01T10:05:30Z"
    }
  ]
};

export const mockAIHealth = {
  status: "healthy",
  mode: "production",
  provider: "openai",
  model: "gpt-4-turbo",
  credentials_configured: true,
  nova_ready: true
};

// Chart data for learning progress (matches dashboard chart)
export const mockChartData = [
  { label: "Week 1", value: 45 },
  { label: "Week 2", value: 52 },
  { label: "Week 3", value: 58 },
  { label: "Week 4", value: 65 },
  { label: "Week 5", value: 68 }
];

// Skill progress data for progress page
export const mockSkillProgress = [
  { name: "Problem Solving", progress: 73, color: "primary" },
  { name: "Communication", progress: 68, color: "success" },
  { name: "Technical Skills", progress: 58, color: "warning" }
];