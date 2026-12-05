export interface User {
  id: number;
  username: string;
  full_name: string;
  role: 'admin' | 'engineer' | 'head_office';
  packages: string[];
}

export interface DemoUser {
  username: string;
  full_name: string;
  role: string;
  packages: string[];
  password: string;
}

export interface DocumentItem {
  id: number;
  doc_key: string;
  title: string;
  filename: string;
  doc_type: string;
  authority_rank: number;
  date_of_issue: string;
  effective_date: string;
  package: string;
  amends_doc_key?: string | null;
  amends_clause?: string | null;
  status: 'queued' | 'processing' | 'ready' | 'failed';
  error_reason?: string | null;
  version: number;
  is_active: boolean;
  page_count: number;
  ocr_pages_count: number;
  chunk_count: number;
  created_at: string;
  updated_at: string;
}

export interface Citation {
  index: number;
  chunk_id: number;
  document_id: number;
  doc_key: string;
  doc_title: string;
  page_number: number;
  chunk_type: string;
  clause_number?: string | null;
  snippet: string;
  highlight_rects: number[][];
  score: number;
}

export interface TableMatch {
  doc_title: string;
  page_number: number;
  headers: string[];
  matched_rows: string[][];
}

export interface ConflictPosition {
  document_id: number;
  doc_title: string;
  doc_type: string;
  date_of_issue: string;
  effective_date: string;
  page_number: number;
  snippet: string;
}

export interface ConflictInfo {
  detected: boolean;
  reason: string;
  positions: ConflictPosition[];
}

export interface ChatMessage {
  id: number;
  conversation_id: number;
  role: 'user' | 'assistant';
  content: string;
  citations: Citation[];
  closest_passages: Citation[];
  conflict_info?: ConflictInfo | null;
  table_matches: TableMatch[];
  not_found: boolean;
  as_on_date?: string | null;
  retrieval_ms: number;
  llm_ms: number;
  total_ms: number;
  prompt_tokens: number;
  completion_tokens: number;
  estimated_cost_usd: number;
  model_used: string;
  created_at?: string;
}

export interface Conversation {
  id: number;
  title: string;
  as_on_date?: string | null;
  created_at: string;
  updated_at: string;
  messages: ChatMessage[];
}

export interface FeedbackItem {
  id: number;
  rating: 'up' | 'down';
  comment: string;
  username: string;
  user_role: string;
  question: string;
  answer_preview: string;
  model_used: string;
  created_at: string;
}

export interface AdminMetrics {
  summary: {
    total_answers: number;
    avg_total_ms: number;
    avg_retrieval_ms: number;
    avg_llm_ms: number;
    total_cost_usd: number;
    total_documents: number;
    total_chunks: number;
  };
  recent_answers: {
    id: number;
    model_used: string;
    retrieval_ms: number;
    llm_ms: number;
    total_ms: number;
    prompt_tokens: number;
    completion_tokens: number;
    estimated_cost_usd: number;
    not_found: boolean;
    created_at: string;
  }[];
}
