import React, { useState } from "react";
import { useExplainResultMutation } from "@/store/api/aiApi";
import type {
  AILanguage,
  ExplainResultResponse,
  PromptVersion,
} from "@/types/ai";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { getApiErrorMessage } from "@/lib/utils";
import {
  BookOpen,
  Brain,
  ChevronDown,
  ChevronUp,
  Loader2,
  Sparkles,
} from "lucide-react";

interface AiResultAnalysisPanelProps {
  resultId: string;
  analysis: ExplainResultResponse | null;
  onAnalysisComplete: (data: ExplainResultResponse) => void;
}

export const AiResultAnalysisPanel: React.FC<AiResultAnalysisPanelProps> = ({
  resultId,
  analysis,
  onAnalysisComplete,
}) => {
  const [explainResult, { isLoading }] = useExplainResultMutation();
  const [language, setLanguage] = useState<AILanguage>("uk");
  const [promptVersion, setPromptVersion] =
    useState<PromptVersion>("v2_cot_fewshot");
  const [showReasoning, setShowReasoning] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const handleAnalyze = async () => {
    setErrorMsg(null);
    try {
      const response = await explainResult({
        result_id: resultId,
        language,
        prompt_version: promptVersion,
      }).unwrap();
      onAnalysisComplete(response);
      setShowReasoning(true);
    } catch (err: unknown) {
      setErrorMsg(
        getApiErrorMessage(err, "Failed to generate AI result analysis")
      );
    }
  };

  return (
    <Card className="border-primary/30 bg-primary/5 shadow-xs">
      <CardHeader className="pb-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Sparkles className="h-5 w-5 text-primary" />
            <div>
              <CardTitle className="text-lg">
                AI Diagnostic Analysis & Reasoning
              </CardTitle>
              <CardDescription>
                Get personalized feedback, study recommendations, and diagnostic
                reasoning.
              </CardDescription>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label="Analysis language"
              value={language}
              onChange={(e) => setLanguage(e.target.value as AILanguage)}
              className="h-9 rounded-md border border-input bg-background px-2.5 text-xs"
            >
              <option value="uk">Ukrainian</option>
              <option value="en">English</option>
            </select>

            <select
              aria-label="Prompt strategy"
              value={promptVersion}
              onChange={(e) =>
                setPromptVersion(e.target.value as PromptVersion)
              }
              className="h-9 rounded-md border border-input bg-background px-2.5 text-xs"
            >
              <option value="v2_cot_fewshot">v2_cot_fewshot</option>
              <option value="v1_baseline">v1_baseline</option>
            </select>

            <Button
              type="button"
              size="sm"
              disabled={isLoading}
              onClick={handleAnalyze}
              className="gap-1.5"
            >
              {isLoading ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Analyzing...
                </>
              ) : (
                <>
                  <Sparkles className="h-4 w-4" />
                  {analysis ? "Re-analyze" : "Analyze with AI"}
                </>
              )}
            </Button>
          </div>
        </div>
      </CardHeader>

      <CardContent className="space-y-4">
        {errorMsg && (
          <div className="rounded-md border border-destructive/30 bg-destructive/10 p-3 text-sm text-destructive">
            {errorMsg}
          </div>
        )}

        {analysis && (
          <div className="space-y-4 rounded-lg border border-border bg-background p-4">
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant="secondary">{analysis.metadata.model_used}</Badge>
              <Badge variant="outline">
                {analysis.metadata.prompt_version}
              </Badge>
              <Badge variant="outline">{analysis.metadata.latency_ms} ms</Badge>
            </div>

            <div className="space-y-1">
              <h4 className="text-sm font-semibold text-foreground">
                Overall Summary
              </h4>
              <p className="text-sm text-muted-foreground">
                {analysis.overall_summary}
              </p>
            </div>

            {analysis.study_recommendations.length > 0 && (
              <div className="space-y-1.5">
                <h4 className="text-sm font-semibold text-foreground flex items-center gap-1.5">
                  <BookOpen className="h-4 w-4 text-primary" />
                  Study Recommendations
                </h4>
                <ul className="list-disc pl-5 text-sm text-muted-foreground space-y-1">
                  {analysis.study_recommendations.map((rec, idx) => (
                    <li key={idx}>{rec}</li>
                  ))}
                </ul>
              </div>
            )}

            <div className="rounded-md border border-border bg-muted/40 p-3 space-y-2">
              <button
                type="button"
                onClick={() => setShowReasoning((v) => !v)}
                className="flex w-full items-center justify-between text-sm font-semibold text-foreground"
              >
                <span className="flex items-center gap-1.5">
                  <Brain className="h-4 w-4 text-primary" />
                  Diagnostic Reasoning
                </span>
                {showReasoning ? (
                  <ChevronUp className="h-4 w-4" />
                ) : (
                  <ChevronDown className="h-4 w-4" />
                )}
              </button>
              {showReasoning && (
                <p className="text-xs leading-relaxed text-muted-foreground whitespace-pre-line">
                  {analysis.reasoning}
                </p>
              )}
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  );
};
