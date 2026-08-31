import { api,download } from './client'
import type { AssistantAnswer, AssistantConversation, AssistantStatus, CanonicalTaxValue, Document, EligibilityQuestion, Extraction, ITRDraft, ITRFieldProvenance, ITRFilingSummary, ITRRecommendation, ITRSchemaDraft, PreFilingReview, PreparationSummary, Readiness, ReconciliationSummary, TaxCalculation, TaxCalculationInput, TaxComparison, TaxProfile, Tokens, User } from '../types'
export const authApi = {
  register:(data:{full_name:string;email:string;password:string})=>api<User>('/auth/register',{method:'POST',body:JSON.stringify(data)}),
  login:(data:{email:string;password:string})=>api<Tokens>('/auth/login',{method:'POST',body:JSON.stringify(data)}),
  me:()=>api<User>('/auth/me'),
  logout:(refresh_token:string)=>api<void>('/auth/logout',{method:'POST',body:JSON.stringify({refresh_token})})
}
export const profileApi = { get:()=>api<TaxProfile>('/tax-profile'), save:(data:TaxProfile)=>api<TaxProfile>('/tax-profile',{method:'PUT',body:JSON.stringify(data)}) }
export const documentsApi = {
  list:()=>api<Document[]>('/documents'), get:(id:string)=>api<Document>(`/documents/${id}`),
  upload:(file:File,documentType:'FORM_16'|'AIS'|'FORM_26AS'|'CAPITAL_GAINS_STATEMENT'='FORM_16')=>{const body=new FormData();body.append('file',file);body.append('document_type',documentType);return api<Document>('/documents/upload',{method:'POST',body})},
  process:(id:string)=>api<Document>(`/documents/${id}/process`,{method:'POST'}), extraction:(id:string)=>api<Extraction>(`/documents/${id}/extraction`),
  remove:(id:string)=>api<void>(`/documents/${id}`,{method:'DELETE'})
}
export const dashboardApi = { readiness:()=>api<Readiness>('/dashboard/readiness') }
export const preparationApi={current:()=>api<PreparationSummary>('/itr-preparation'),start:()=>api<PreparationSummary>('/itr-preparation/start',{method:'POST'}),questions:()=>api<EligibilityQuestion[]>('/itr-preparation/eligibility-questions'),answer:(question_code:string,value:string|number)=>api('/itr-preparation/answers',{method:'POST',body:JSON.stringify({question_code,value})})}
export const canonicalApi={list:()=>api<CanonicalTaxValue[]>('/canonical-tax-data'),confirm:(id:string,data:{confirmed_amount?:string;source_document_id?:string})=>api<CanonicalTaxValue>(`/canonical-tax-data/${id}/confirm`,{method:'POST',body:JSON.stringify(data)}),correct:(id:string,data:{corrected_amount:string;correction_reason:string;explanation?:string})=>api<CanonicalTaxValue>(`/canonical-tax-data/${id}/correct`,{method:'POST',body:JSON.stringify(data)})}
export const reconciliationApi={run:()=>api<ReconciliationSummary>('/reconciliation/run',{method:'POST'}),summary:()=>api<ReconciliationSummary>('/reconciliation/summary')}
export const taxCalculationsApi={
  input:()=>api<TaxCalculationInput>('/tax-calculations/input'),
  run:(regime:'old'|'new')=>api<TaxCalculation>('/tax-calculations/run',{method:'POST',body:JSON.stringify({regime})}),
  compare:()=>api<TaxComparison>('/tax-calculations/compare',{method:'POST'}),
  latest:()=>api<TaxComparison>('/tax-calculations/comparison/latest')
}
export const itrFilingApi={recommendation:()=>api<ITRRecommendation>('/itr/recommendation'),evaluate:()=>api<ITRRecommendation>('/itr/recommendation/evaluate',{method:'POST'}),summary:()=>api<ITRFilingSummary>('/itr/filing-summary'),generate:()=>api<ITRDraft>('/itr-drafts/generate',{method:'POST'}),drafts:()=>api<ITRDraft[]>('/itr-drafts'),draft:(id:string)=>api<ITRDraft>(`/itr-drafts/${id}`),validation:(id:string)=>api(`/itr-drafts/${id}/validation`),export:(id:string)=>download(`/itr-drafts/${id}/export`)}
export const preFilingApi={review:()=>api<PreFilingReview>('/pre-filing-review'),generate:()=>api<ITRSchemaDraft>('/itr-schema-drafts/generate',{method:'POST'}),drafts:()=>api<ITRSchemaDraft[]>('/itr-schema-drafts'),draft:(id:string)=>api<ITRSchemaDraft>(`/itr-schema-drafts/${id}`),provenance:(id:string)=>api<ITRFieldProvenance[]>(`/itr-schema-drafts/${id}/provenance`),export:(id:string)=>download(`/itr-schema-drafts/${id}/export`),reviewPackage:(id:string)=>download(`/itr-schema-drafts/${id}/review-package`)}
export const assistantApi={
  status:()=>api<AssistantStatus>('/assistant/status'),
  conversations:()=>api<AssistantConversation[]>('/assistant/conversations'),
  conversation:(id:string)=>api<AssistantConversation>(`/assistant/conversations/${id}`),
  create:(title?:string)=>api<AssistantConversation>('/assistant/conversations',{method:'POST',body:JSON.stringify({title})}),
  ask:(id:string,message:string,use_my_tax_data:boolean)=>api<AssistantAnswer>(`/assistant/conversations/${id}/messages`,{method:'POST',body:JSON.stringify({message,use_my_tax_data})})
}
