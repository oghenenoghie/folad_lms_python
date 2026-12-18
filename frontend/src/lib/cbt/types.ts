// Mirrors apps/cbt serializers. Money-like decimals arrive as strings.

export type AttemptStatus = "not_started" | "in_progress" | "submitted" | "expired" | "abandoned";

export type QuestionType =
  | "single_choice"
  | "multiple_choice"
  | "true_false"
  | "short_answer"
  | "long_answer"
  | "numeric"
  | "matching"
  | "ordering"
  | "drag_drop"
  | "hotspot"
  | "label_diagram"
  | "image_selection";

export type MyAttemptSummary = {
  public_id: string;
  status: AttemptStatus;
  started_at: string | null;
  submitted_at: string | null;
  expires_at: string | null;
  score: string;
  percentage: string;
  grade: string;
  passed: boolean;
};

export type MyCandidate = {
  public_id: string;
  candidate_number: string;
  extra_time_minutes: number;
  is_eligible: boolean;
  exam: {
    public_id: string;
    code: string;
    name: string;
    exam_type: string;
    status: string;
    subject: string;
    duration_minutes: number;
    total_marks: string;
    pass_mark: string;
    instructions: unknown;
    start_at: string;
    end_at: string;
  };
  attempt: MyAttemptSummary | null;
};

export type QuestionBlock = {
  block_type: string;
  content: Record<string, unknown>;
  order: number;
};

export type DeliveredOption = { label: string; content: { text?: string } & Record<string, unknown>; order: number };

export type DeliveredQuestion = {
  exam_question: string;
  marks: string;
  snapshot: {
    question_type: QuestionType;
    difficulty: string;
    marks: string;
    blocks: QuestionBlock[];
    options: DeliveredOption[];
  };
  response: Record<string, unknown> | null;
  flagged: boolean;
};

export type AttemptDetail = {
  attempt: MyAttemptSummary & { exam: string; candidate: string; question_order: string[]; flagged_for_review: boolean };
  questions: DeliveredQuestion[];
};

export type ProctorEvent =
  | "tab_hidden"
  | "tab_visible"
  | "fullscreen_exit"
  | "fullscreen_enter"
  | "window_blur"
  | "window_focus"
  | "copy_attempt"
  | "paste_attempt"
  | "right_click"
  | "disconnect"
  | "reconnect";

export type ExamStatus = "draft" | "scheduled" | "open" | "closed" | "marking" | "published" | "archived";

export type StaffExam = {
  public_id: string;
  code: string;
  name: string;
  exam_type: string;
  duration_minutes: number;
  total_marks: string;
  pass_mark: string;
  status: ExamStatus;
  start_at: string;
  end_at: string;
  published_at: string | null;
};

export type StaffQuestion = {
  public_id: string;
  code: string;
  question_type: string;
  difficulty: string;
  marks: string;
  status: string;
  blocks: QuestionBlock[];
  created_at: string;
};

export type LiveCandidate = {
  candidate: string;
  candidate_number: string;
  student_name: string;
  is_eligible: boolean;
  status: AttemptStatus;
  answered_count: number;
  total_questions: number;
  seconds_remaining: number | null;
  flagged_for_review: boolean;
  last_activity_at: string | null;
};

export type ExamSummary = {
  total_candidates: number;
  attempts_started: number;
  finalized_attempts: number;
  average_score: string | null;
  average_percentage: string | null;
  pass_rate: string | null;
  score_distribution: unknown;
};

export type ItemAnalysis = {
  exam_question: string;
  question_code: string;
  answered_count: number;
  correct_count: number;
  facility_index: string | number | null;
  discrimination_index: string | number | null;
};

export type StaffAttempt = MyAttemptSummary & {
  exam: string;
  candidate: string;
  flagged_for_review: boolean;
  created_at: string;
};

export type StaffAnswer = {
  public_id: string;
  exam_question: string;
  response: Record<string, unknown>;
  is_correct: boolean | null;
  marks_awarded: string | null;
  graded_at: string | null;
  time_spent_seconds: number;
  flagged: boolean;
  answered_at: string | null;
};

export type AttemptEventRow = { public_id: string; event_type: ProctorEvent; created_at: string };

export type StaffExamQuestion = {
  public_id: string;
  effective_marks: string;
  snapshot: { question_type: QuestionType; blocks: QuestionBlock[] } | null;
};
