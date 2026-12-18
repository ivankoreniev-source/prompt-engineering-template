import { baseApi } from "./baseApi";
import type {
  ExplainResultRequest,
  ExplainResultResponse,
  GenerateTestRequest,
  GenerateTestResponse,
} from "@/types/ai";

export const aiApi = baseApi.injectEndpoints({
  endpoints: (builder) => ({
    generateTest: builder.mutation<GenerateTestResponse, GenerateTestRequest>({
      query: (body) => ({
        url: "/ai/generate-test",
        method: "POST",
        body,
      }),
    }),
    explainResult: builder.mutation<
      ExplainResultResponse,
      ExplainResultRequest
    >({
      query: (body) => ({
        url: "/ai/explain-result",
        method: "POST",
        body,
      }),
    }),
  }),
});

export const { useGenerateTestMutation, useExplainResultMutation } = aiApi;
