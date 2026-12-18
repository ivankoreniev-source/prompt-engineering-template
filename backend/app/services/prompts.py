import json

from app.models.ai import AILanguage, GenerateTestRequest, PromptVersion
from app.models.result import ResultInDb

_LANG_LABELS: dict[AILanguage, str] = {
    "uk": "Ukrainian",
    "en": "English",
}


def build_generate_test_prompts(req: GenerateTestRequest) -> tuple[str, str]:
    """Return (system_instruction, user_prompt) for test generation."""
    lang_name = _LANG_LABELS[req.language]
    allowed_types = ", ".join(qt.value for qt in req.question_types)
    source_block = (
        f'\nSource material to base questions on:\n"""\n{req.source_text.strip()}\n"""'
        if req.source_text and req.source_text.strip()
        else ""
    )

    if req.prompt_version == "v1_baseline":
        system_instruction = (
            f"You are a quiz generator. Write all text in {lang_name}. "
            "Return valid JSON matching the schema, including reasoning fields."
        )
        user_prompt = (
            f"Create a {req.difficulty.value} quiz on the topic: '{req.topic}'.\n"
            f"Number of questions: {req.question_count}.\n"
            f"Allowed question types: {allowed_types}.\n"
            f"{source_block}\n"
            "For true_false questions, use 2 options with keys 'true' and 'false'. "
            "For single_choice and multiple_choice, use 4 options with keys 'A', 'B', 'C', 'D'."
        )
        return system_instruction, user_prompt

    # v2_cot_fewshot
    system_instruction = (
        "You are an expert instructional designer and psychometric assessment specialist.\n"
        f"Write all user-facing text (title, description, category, questions, options, "
        f"explanations, and reasoning) in {lang_name}.\n\n"
        "Follow this step-by-step Chain-of-Thought workflow internally before producing JSON:\n"
        "1. Decompose the topic (and source material, if provided) into distinct sub-concepts\n"
        "   so questions do not overlap.\n"
        "2. Calibrate cognitive demand to the requested difficulty:\n"
        "   - easy: direct recall and foundational definitions.\n"
        "   - medium: conceptual understanding, application, and comparing alternatives.\n"
        "   - hard: edge cases, debugging/analysis, multi-step synthesis, and subtle trade-offs.\n"
        "3. Craft plausible distractors based on real learner misconceptions:\n"
        "   - Avoid 'All of the above', 'None of the above', or joke options.\n"
        "   - Keep option lengths and grammatical structure balanced.\n"
        "4. Verify constraints:\n"
        f"   - Exact question_count = {req.question_count}.\n"
        f"   - Every question_type MUST be one of: {allowed_types}.\n"
        "   - single_choice: 4 options (keys A, B, C, D), exactly 1 key in correct_keys.\n"
        "   - multiple_choice: 4 options (keys A, B, C, D), 2 or 3 keys in correct_keys.\n"
        "   - true_false: 2 options (keys true, false), exactly 1 key in correct_keys.\n"
        "   - Every key in correct_keys MUST exist in that question's options.\n"
        "5. Write explicit, specific post-generation reasoning:\n"
        "   - design_rationale: explain topic coverage and distractor strategy.\n"
        f"   - difficulty_justification: justify why the set matches '{req.difficulty.value}'.\n"
        "   - per-question reasoning: explain what misconception each distractor targets\n"
        "     and why the key is unambiguous.\n\n"
        "Few-shot quality reference (conceptual pattern):\n"
        "- Weak distractor: 'Banana' for a Python question.\n"
        "- Strong distractor: Choosing an off-by-one or mutability misconception, with\n"
        "  reasoning: 'Distractor B targets learners who confuse list.sort() in-place\n"
        "  mutation with sorted() returning a new list.'"
    )

    user_prompt = (
        f"Generate a quiz with the following specification:\n"
        f"- Topic: {req.topic}\n"
        f"- Question count: {req.question_count}\n"
        f"- Difficulty: {req.difficulty.value}\n"
        f"- Allowed question types: {allowed_types}\n"
        f"- Language: {lang_name}"
        f"{source_block}\n\n"
        "Ensure all questions are self-contained, unambiguous, and include thorough reasoning."
    )
    return system_instruction, user_prompt


def build_explain_result_prompts(
    result: ResultInDb,
    language: AILanguage,
    prompt_version: PromptVersion,
) -> tuple[str, str]:
    """Return (system_instruction, user_prompt) for post-test evaluation and explanation."""
    lang_name = _LANG_LABELS[language]

    questions_payload = []
    for item in result.breakdown:
        option_map = {opt.id: opt.text for opt in item.options}
        questions_payload.append(
            {
                "question_id": item.question_id,
                "question_text": item.question_text,
                "question_type": item.question_type.value,
                "options": option_map,
                "user_selected_texts": [option_map.get(oid, oid) for oid in item.user_answers],
                "correct_answer_texts": [option_map.get(oid, oid) for oid in item.correct_answers],
                "is_correct": item.is_correct,
            }
        )

    serialized_breakdown = json.dumps(questions_payload, ensure_ascii=False, indent=2)

    if prompt_version == "v1_baseline":
        system_instruction = (
            f"You are a helpful tutor. Explain the user's quiz results in {lang_name}. "
            "Return valid JSON matching the schema, including reasoning for your diagnosis."
        )
        user_prompt = (
            f"Quiz: {result.test_title}\n"
            f"Score: {result.score}/{result.total_questions} ({result.percentage}%)\n"
            f"Breakdown:\n{serialized_breakdown}\n\n"
            "Provide an overall summary, reasoning, per-question explanations "
            "(preserving exact question_id), and study recommendations."
        )
        return system_instruction, user_prompt

    # v2_cot_fewshot
    system_instruction = (
        "You are an expert diagnostic tutor and learning scientist.\n"
        f"Write all text in {lang_name}.\n\n"
        "Follow this Chain-of-Thought diagnostic process:\n"
        "1. Analyze the full breakdown to identify patterns: are errors clustered around a\n"
        "   specific sub-topic, conceptual confusion, or partial multiple-choice selections?\n"
        "2. Write `reasoning` at the overall level first: step-by-step diagnostic trace\n"
        "   connecting the learner's specific wrong choices to underlying mental models.\n"
        "3. For EVERY question in the breakdown (preserving exact `question_id`):\n"
        "   - `explanation`: address the learner directly, explain why the correct answer(s)\n"
        "     hold, and if they answered wrong, clarify why their selection is incorrect.\n"
        "   - `reasoning`: state the pedagogical/diagnostic reasoning (what misconception the\n"
        "     wrong choice reflects, or what mastery the correct choice confirms).\n"
        "4. Provide 2-4 concrete, actionable `study_recommendations` tied directly to the\n"
        "   observed gaps (or next-level mastery topics if score is 100%).\n\n"
        "Negative constraints:\n"
        "- Never invent question_ids; use the exact `question_id` strings provided.\n"
        "- Cover every question_id present in the breakdown.\n"
        "- Do not give generic advice like 'study harder'; reference the actual concepts."
    )

    user_prompt = (
        f"Analyze this completed quiz attempt:\n"
        f"- Test Title: {result.test_title}\n"
        f"- Score: {result.score}/{result.total_questions} ({result.percentage}%)\n"
        f"- Passed: {result.passed}\n"
        f"- Questions & Answers:\n{serialized_breakdown}"
    )
    return system_instruction, user_prompt
