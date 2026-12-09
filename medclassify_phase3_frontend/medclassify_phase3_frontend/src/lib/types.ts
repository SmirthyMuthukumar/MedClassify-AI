// Shapes returned by the MedClassify FastAPI backend (see backend/openapi.json).

export type RiskClass = "A" | "B" | "C" | "D";
export type DecisionStatus = "PROPOSED" | "PROPOSED_LOW_CONFIDENCE" | "ABSTAINED";
export type ReviewDecision = "ACCEPTED" | "MODIFIED" | "REJECTED" | "NEEDS_INFO";
export type FactValue = string | number | boolean | null;

export interface FieldOption { value: string; label: string }
export interface FormField {
  name: string;
  type: "text" | "textarea" | "number" | "select" | "tri_state";
  label: string;
  required?: boolean;
  options?: FieldOption[];
}
export interface FormSection {
  id: string;
  title: string;
  show_if: Record<string, FactValue | FactValue[]> | null;
  fields: FormField[];
}
export interface FormSpec { note: string; sections: FormSection[] }

export interface RuleRef { rule: string; heading: string; klass: RiskClass | null; missing?: string[]; inferred_facts?: string[] }

export interface Report {
  report_id: string;
  assessment_id?: string;
  generated_utc: string;
  engine_version: string;
  policy?: string;
  device: { name: string; description: string; intended_purpose: string };
  facts: { fact: string; value: FactValue; source: string }[];
  proposal: {
    decision_status: DecisionStatus;
    proposed_class: RiskClass | null;
    confidence: number;
    support: Partial<Record<RiskClass, number>>;
    candidate_classes: RiskClass[];
    conservative_class_if_forced: RiskClass | null;
    reasons: string[];
  };
  rule_engine: {
    class_: RiskClass | null;
    resolved: boolean;
    deciding_rules: string[];
    applicable: RuleRef[];
    superseded: { rule: string; superseded_by: string[] }[];
    unresolved_higher_class_rules: RuleRef[];
    unresolved_exceptions: RuleRef[];
    questions_for_reviewer: Record<string, string>;
  };
  catalogue: {
    used: boolean;
    best_score: number;
    class_: RiskClass | null;
    basis: string | null;
    conflict: boolean;
    analogues?: { entry_id: string; device_name: string; risk_class: string; name_sim: number }[];
    top_matches: { entry_id: string; device_name: string; risk_class: string; source: string; list_date: string | null; score: number }[];
  };
  ml: null | {
    predicted: RiskClass;
    confidence: number;
    probabilities: Partial<Record<RiskClass, number>>;
    explanation: { method: string; klass: RiskClass; top_features: [string, number][]; base_value_note: string };
  };
  evidence: {
    provisions: { rule: string; document: string; ref_no: string; page: number; version_date: string; version_check: string; excerpt: string }[];
    retrieved_passages: { document: string; ref_no: string | null; page: number; version_date: string | null; date_source: string | null; version_note: string; score: number; excerpt: string }[];
  };
  conflicts: { type: string; detail: string; classes?: string[]; latest_version_class?: string | null; affects_classification?: boolean;
    entries?: { entry_id: string; device_name: string; risk_class: string; source_file: string; source_page: number; list_date: string | null }[] }[];
  pathway_note: string | null;
  limitations: string[];
  review: { review_status: string; reviewer: string | null; reviewer_role?: string | null; final_class: string | null; reviewer_comments: string | null; reviewed_on: string | null };
  narrative: { method: string; text: string };
  disclaimer: string;
}

export interface AssessmentSummary {
  id: string;
  parent_id: string | null;
  revision: number;
  device_name: string;
  decision_status: DecisionStatus;
  proposed_class: RiskClass | null;
  confidence: number;
  review_status: string;
  final_class: RiskClass | null;
  created_at: string;
}
export interface Review {
  id: number; reviewer: string; reviewer_role: string | null; decision: ReviewDecision;
  final_class: RiskClass | null; comments: string | null; created_at: string;
}
export interface Assessment extends AssessmentSummary {
  engine_version: string;
  policy: string;
  request: Record<string, FactValue>;
  report: Report;
  reviews: Review[];
}
export interface Page<T> { total: number; limit: number; offset: number; items: T[] }

export interface Questions {
  assessment_id: string;
  questions: { fact: string; question: string }[];
  unresolved_rules: RuleRef[];
  inferred_facts: { fact: string; value: FactValue; source: string }[];
}
export interface AuditEvent { event: string; actor: string | null; detail: Record<string, unknown> | null; at: string }
export interface Stats {
  total_assessments: number;
  by_decision_status: Record<string, number>;
  by_review_status: Record<string, number>;
  reviewed_with_proposal: number;
  reviewer_agreement_rate: number | null;
}
export interface Meta {
  engine_version: string; policy: string; dense_retrieval: boolean; llm_narrative_available: boolean; disclaimer: string;
  corpus: { catalogue_entries?: number; documents?: number; chunks?: number; catalogue_conflicts?: number; class_counts?: Record<string, number> };
  ml_training: { training_rows: number; conflicted_device_keys_excluded: number };
}
export interface Rule {
  rule_id: string; part: "I" | "II"; heading: string; klass: string; facts: string[]; exceptions: string[]; note: string | null;
  provision?: { version_check: string;
    latest: { title: string; ref_no: string; page: number; version_date: string; text: string } | null;
    superseded: { title: string; ref_no: string; page: number; version_date: string } | null };
}
export interface CatalogueEntry {
  entry_id: string; device_name: string; intended_use: string; risk_class: string; category: string | null;
  source_file: string; source_page: number; list_date: string | null; list_date_source: string | null; name_sim?: number; score?: number;
}
export interface ConflictRow { device_key: string; device_name: string; classes: string; n_entries: number; conflict_type: string;
  resolution: string; latest_class: string | null; basis: string; entries: string }
export interface DocumentRow { doc_id: string; title: string; doc_type: string; family: string; ref_no: string | null;
  version_date: string | null; date_source: string | null; is_latest_in_family: boolean }
export interface AmendmentRow { doc_id: string; ref_no: string; version_date: string; title: string; provisions_amended: string;
  mentions_classification: boolean; after_consolidated_text: boolean }
export interface Passage { chunk_id: string; title: string; ref_no: string | null; doc_type: string; version_date: string | null;
  date_source: string | null; page: number; is_latest: boolean; version_note: string; text: string }
