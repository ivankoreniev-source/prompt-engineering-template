import React, { useState } from "react";
import { useGenerateTestMutation } from "@/store/api/aiApi";
import type {
  AILanguage,
  GenerateTestDraft,
  GenerateTestResponse,
  PromptVersion,
} from "@/types/ai";
import type { DifficultyLevel, QuestionType } from "@/types/test";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Badge } from "@/components/ui/badge";
import { getApiErrorMessage } from "@/lib/utils";
import { Brain, ChevronDown, ChevronUp, Loader2, Sparkles } from "lucide-react";

interface AiTestGeneratorPanelProps {
  onApplyDraft: (draft: GenerateTestDraft) => void;
}

const QUESTION_TYPE_OPTIONS: { value: QuestionType; label: string }[] = [
  { value: "single_choice", label: "Single Choice" },
  { value: "multiple_choice", label: "Multiple Choice" },
  { value: "true_false", label: "True / False" },
];

export const AiTestGeneratorPanel: React.FC<AiTestGeneratorPanelProps> = ({
  onApplyDraft,
}) => {
  const [generateTest, { isLoading }] = useGenerateTestMutation();

  const [isOpen, setIsOpen] = useState(true);
  const [showReasoning, setShowReasoning] = useState(true);
  const [topic, setTopic] = useState("");
  const [sourceText, setSourceText] = useState("");
  const [questionCount, setQuestionCount] = useState(5);
  const [difficulty, setDifficulty] = useState<DifficultyLevel>("medium");
  const [questionTypes, setQuestionTypes] = useState<QuestionType[]>([
    "single_choice",
  ]);
  const [language, setLanguage] = useState<AILanguage>("uk");
  const [promptVersion, setPromptVersion] =
    useState<PromptVersion>("v2_cot_fewshot");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [lastResult, setLastResult] = useState<GenerateTestResponse | null>(
    null
  );

  const toggleQuestionType = (qt: QuestionType) => {
    setQuestionTypes((prev) => {
      if (prev.includes(qt)) {
        return prev.length > 1 ? prev.filter((item) => item !== qt) : prev;
      }
      return [...prev, qt];
    });
  };

  const handleGenerate = async () => {
    setErrorMsg(null);
    if (topic.trim().length < 3) {
      setErrorMsg("Enter a topic of at least 3 characters.");
      return;
    }

    try {
      const response = await generateTest({
        topic: topic.trim(),
        source_text: sourceText.trim() || undefined,
        question_count: questionCount,
        difficulty,
        question_types: questionTypes,
        language,
        prompt_version: promptVersion,
      }).unwrap();

      setLastResult(response);
      setShowReasoning(true);
      onApplyDraft(response.draft);
    } catch (err: unknown) {
      setErrorMsg(getApiErrorMessage(err, "Failed to generate test with AI"));
    }
  };

  return (
    <Card className="border-primary/30 bg-primary/5 shadow-xs">
      <CardHeader className="pb-3">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Sparkles className="h-5 w-5 text-primary" />
            <div>
              <CardTitle className="text-lg">
                AI Test Generator (Gemini)
              </CardTitle>
              <CardDescription>
                Generate questions, distractors, and inspect post-generation
                reasoning.
              </CardDescription>
            </div>
          </div>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={() => setIsOpen((v) => !v)}
          >
            {isOpen ? (
              <ChevronUp className="h-4 w-4" />
            ) : (
              <ChevronDown className="h-4 w-4" />
            )}
          </Button>
        </div>
      </CardHeader>

      {isOpen && (
        <CardContent className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-1.5 sm:col-span-2">
              <Label htmlFor="ai-topic">Topic *</Label>
              <Input
                id="ai-topic"
                value={topic}
                onChange={(e) => setTopic(e.target.value)}
                placeholder="e.g., Python async/await, HTTP status codes, Prompt Engineering"
              />
            </div>

            <div className="space-y-1.5 sm:col-span-2">
              <Label htmlFor="ai-source">
                Source Material / Notes (optional)
              </Label>
              <Textarea
                id="ai-source"
                value={sourceText}
                onChange={(e) => setSourceText(e.target.value)}
                rows={3}
                placeholder="Paste lecture notes or an article excerpt to ground questions..."
              />
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="ai-count">Questions (1-15)</Label>
              <Input
                id="ai-count"
                type="number"
                min={1}
                max={15}
                value={questionCount}
                onChange={(e) =>
                  setQuestionCount(
                    Math.min(15, Math.max(1, Number(e.target.value) || 1))
                  )
                }
              />
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="ai-difficulty">Difficulty</Label>
              <select
                id="ai-difficulty"
                value={difficulty}
                onChange={(e) =>
                  setDifficulty(e.target.value as DifficultyLevel)
                }
                className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
              >
                <option value="easy">Easy</option>
                <option value="medium">Medium</option>
                <option value="hard">Hard</option>
              </select>
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="ai-language">Language</Label>
              <select
                id="ai-language"
                value={language}
                onChange={(e) => setLanguage(e.target.value as AILanguage)}
                className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
              >
                <option value="uk">Ukrainian (uk)</option>
                <option value="en">English (en)</option>
              </select>
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="ai-prompt-version">Prompt Strategy</Label>
              <select
                id="ai-prompt-version"
                value={promptVersion}
                onChange={(e) =>
                  setPromptVersion(e.target.value as PromptVersion)
                }
                className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
              >
                <option value="v2_cot_fewshot">
                  v2_cot_fewshot (CoT + Few-Shot)
                </option>
                <option value="v1_baseline">v1_baseline (Zero-Shot)</option>
              </select>
            </div>
          </div>

          <div className="space-y-1.5">
            <Label>Allowed Question Types</Label>
            <div className="flex flex-wrap gap-2">
              {QUESTION_TYPE_OPTIONS.map((opt) => {
                const active = questionTypes.includes(opt.value);
                return (
                  <Button
                    key={opt.value}
                    type="button"
                    size="sm"
                    variant={active ? "default" : "outline"}
                    onClick={() => toggleQuestionType(opt.value)}
                  >
                    {opt.label}
                  </Button>
                );
              })}
            </div>
          </div>

          {errorMsg && (
            <div className="rounded-md border border-destructive/30 bg-destructive/10 p-3 text-sm text-destructive">
              {errorMsg}
            </div>
          )}

          <div className="flex items-center justify-end">
            <Button
              type="button"
              disabled={isLoading}
              onClick={handleGenerate}
              className="gap-2"
            >
              {isLoading ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Generating with Gemini...
                </>
              ) : (
                <>
                  <Sparkles className="h-4 w-4" />
                  Generate Draft & Reasoning
                </>
              )}
            </Button>
          </div>

          {lastResult && (
            <div className="mt-4 rounded-lg border border-border bg-background p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2 font-semibold text-sm">
                  <Brain className="h-4 w-4 text-primary" />
                  Post-Generation AI Reasoning
                </div>
                <div className="flex items-center gap-2">
                  <Badge variant="secondary">
                    {lastResult.metadata.model_used}
                  </Badge>
                  <Badge variant="outline">
                    {lastResult.metadata.prompt_version}
                  </Badge>
                  <Badge variant="outline">
                    {lastResult.metadata.latency_ms} ms
                  </Badge>
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    onClick={() => setShowReasoning((v) => !v)}
                  >
                    {showReasoning ? "Hide" : "Show"}
                  </Button>
                </div>
              </div>

              {showReasoning && (
                <div className="space-y-3 text-sm">
                  <div>
                    <p className="font-medium text-foreground">
                      Design Rationale
                    </p>
                    <p className="text-muted-foreground">
                      {lastResult.reasoning.design_rationale}
                    </p>
                  </div>
                  <div>
                    <p className="font-medium text-foreground">
                      Difficulty Justification
                    </p>
                    <p className="text-muted-foreground">
                      {lastResult.reasoning.difficulty_justification}
                    </p>
                  </div>
                  <div className="space-y-2">
                    <p className="font-medium text-foreground">
                      Per-Question Reasoning
                    </p>
                    {lastResult.reasoning.per_question_reasoning.map((item) => (
                      <div
                        key={item.question_index}
                        className="rounded-md bg-muted/50 p-2.5 text-xs space-y-1"
                      >
                        <p className="font-semibold text-foreground">
                          Q{item.question_index + 1}: {item.question_text}
                        </p>
                        <p className="text-muted-foreground">
                          {item.reasoning}
                        </p>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </CardContent>
      )}
    </Card>
  );
};
