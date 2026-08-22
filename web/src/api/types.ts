export type VocabularyType = "word" | "phrase";
export type ReviewStatus = "learning" | "mastered";
export type PromptSide = "english" | "chinese";
export type ReviewResult = "remembered" | "fuzzy" | "forgotten" | "mistaken";

export interface VocabularyCandidate {
  english: string;
  chinese: string;
  type: VocabularyType;
  example: string;
}

export interface WriteStats {
  found: number;
  added: number;
  skipped: number;
}

export interface TranslationPair {
  speaker: string | null;
  chinese: string;
  english: string;
}

export interface TranslationRecord {
  id: string;
  created_at: string;
  model: string;
  original_dialogue: string;
  pairs: TranslationPair[];
  vocabulary: VocabularyCandidate[];
  stats: WriteStats;
  report_markdown_path: string;
}

export interface CorrectionIssue {
  original: string;
  suggestion: string;
  explanation: string;
  type: "语法" | "用词" | "搭配" | "语气" | "不自然表达";
}

export interface CorrectionRecord {
  id: string;
  created_at: string;
  model: string;
  original_dialogue: string;
  corrected_dialogue: string;
  issues: CorrectionIssue[];
  vocabulary: VocabularyCandidate[];
  stats: WriteStats;
  report_markdown_path: string;
}

export interface ReviewCard {
  item_id: string;
  prompt_side: PromptSide;
  prompt: string;
  answer: string;
}

export interface ReviewState {
  stage: number;
  status: ReviewStatus;
  next_review_at: string;
  last_reviewed_at: string | null;
  last_result: ReviewResult | null;
  last_prompt_side: PromptSide | null;
}

export interface WordbookItem {
  id: string;
  english: string;
  normalized_english: string;
  chinese: string;
  type: VocabularyType;
  example: string;
  source: "translation" | "correction";
  created_at: string;
  review: ReviewState;
}

export interface WordbookResponse {
  items: WordbookItem[];
  total: number;
}
