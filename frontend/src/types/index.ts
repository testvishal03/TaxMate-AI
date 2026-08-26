export interface User { id: string; full_name: string; email: string; is_active: boolean; created_at: string }
export interface Tokens { access_token: string; refresh_token: string; expires_in: number; user: User }
export interface TaxProfile {
  id?: string; financial_year: string; assessment_year: string; employment_type: 'salaried'|'retired'|'other'; number_of_employers: number; annual_salary: string|null;
  has_form16: boolean; has_ais: boolean; has_form26as: boolean; has_bank_interest: boolean; has_fd_interest: boolean; has_house_property: boolean; has_home_loan: boolean; has_car_loan: boolean; has_life_insurance: boolean; has_health_insurance: boolean; has_nps: boolean; has_mutual_funds: boolean; has_stocks: boolean; has_capital_gains: boolean; has_education_loan: boolean; has_other_income: boolean; preferred_tax_regime: 'old'|'new'|'undecided'
}
export interface Document { id:string; document_type:string; original_filename:string; mime_type:string; file_size:number; processing_status:'uploaded'|'processing'|'processed'|'failed'|'needs_review'; processing_error_code:string|null; uploaded_at:string; processed_at:string|null }
export interface Field { field_name:string; normalized_value:string|null; confidence:string; source_text:string|null; page_number:number|null; needs_review:boolean }
export interface Validation { severity:string; code:string; field_name:string|null; message:string }
export interface Extraction { document_id:string; employee_name:string|null; employee_pan_masked:string|null; employer_name:string|null; employer_tan_masked:string|null; financial_year:string|null; assessment_year:string|null; values:Record<string,string|null>; confidence_score:string; fields:Field[]; validations:Validation[]; explanations:Record<string,string> }
export interface Readiness { score:number; items:{label:string;complete:boolean;detail:string}[]; disclaimer:string }

