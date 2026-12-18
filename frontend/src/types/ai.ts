import type {
  DifficultyLevel,
  QuestionInput,
  QuestionType,
} from "@/types/test";

export type PromptVersion = "v1_baseline" | "v2_cot_fewshot";
export type AILanguage = "uk" | "en";

export interface AIMetadata {
  model_used: string;
  prompt_version: PromptVersion;
  latency_ms: number;
}

export interface GenerateTestRequest {
  topic: string;
  source_text?: string;
  question_count: number;
  difficulty: DifficultyLevel;
  question_types: QuestionType[];
  language: AILanguage;
  prompt_version: PromptVersion;
}

export interface QuestionReasoningItem {
  question_index: number;
  question_text: string;
  reasoning: string;
}

export interface GenerationReasoning {
  design_rationale: string;
  difficulty_justification: string;
  per_question_reasoning: QuestionReasoningItem[];
}

export interface GenerateTestDraft {
  title: string;
  description: string;
  category: string;
  difficulty: DifficultyLevel;
  questions: QuestionInput[];
}

export interface GenerateTestResponse {
  draft: GenerateTestDraft;
  reasoning: GenerationReasoning;
  metadata: AIMetadata;
}

export interface ExplainResultRequest {
  result_id: string;
  language: AILanguage;
  prompt_version: PromptVersion;
}

export interface QuestionExplanationItem {
  question_id: string;
  is_correct: boolean;
  explanation: string;
  reasoning: string;
}

export interface ExplainResultResponse {
  result_id: string;
  overall_summary: string;
  reasoning: string;
  question_explanations: QuestionExplanationItem[];
  study_recommendations: string[];
  metadata: AIMetadata;
}
