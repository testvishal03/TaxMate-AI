import type { Tokens } from '../types'

const API_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:8000/api'
const ACCESS = 'taxmate_access', REFRESH = 'taxmate_refresh'

export const tokenStore = {
  access: () => localStorage.getItem(ACCESS), refresh: () => localStorage.getItem(REFRESH),
  save: (tokens: Tokens) => { localStorage.setItem(ACCESS, tokens.access_token); localStorage.setItem(REFRESH, tokens.refresh_token) },
  clear: () => { localStorage.removeItem(ACCESS); localStorage.removeItem(REFRESH) }
}

export class ApiError extends Error { constructor(public code:string, message:string, public status:number){ super(message) } }

let refreshing: Promise<boolean> | null = null
async function refreshTokens(): Promise<boolean> {
  const token = tokenStore.refresh(); if (!token) return false
  const response = await fetch(`${API_URL}/auth/refresh`, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({refresh_token:token})})
  if (!response.ok) { tokenStore.clear(); return false }
  tokenStore.save(await response.json() as Tokens); return true
}

export async function api<T>(path:string, init:RequestInit = {}, retry=true):Promise<T> {
  const headers = new Headers(init.headers); const access = tokenStore.access()
  if (access) headers.set('Authorization', `Bearer ${access}`)
  if (!(init.body instanceof FormData) && init.body) headers.set('Content-Type','application/json')
  const response = await fetch(`${API_URL}${path}`, {...init, headers})
  if (response.status === 401 && retry && tokenStore.refresh()) {
    refreshing ??= refreshTokens().finally(()=>{refreshing=null}); if (await refreshing) return api<T>(path, init, false)
  }
  if (!response.ok) { const body = await response.json().catch(()=>null) as {error?:{code?:string;message?:string}}|null; throw new ApiError(body?.error?.code ?? 'REQUEST_FAILED', body?.error?.message ?? 'Something went wrong.', response.status) }
  if (response.status === 204) return undefined as T
  return response.json() as Promise<T>
}

export async function download(path:string,retry=true):Promise<{blob:Blob;filename:string}> {
  const headers=new Headers(),access=tokenStore.access();if(access)headers.set('Authorization',`Bearer ${access}`)
  const response=await fetch(`${API_URL}${path}`,{headers})
  if(response.status===401&&retry&&tokenStore.refresh()){refreshing??=refreshTokens().finally(()=>{refreshing=null});if(await refreshing)return download(path,false)}
  if(!response.ok){const body=await response.json().catch(()=>null) as {error?:{code?:string;message?:string}}|null;throw new ApiError(body?.error?.code??'REQUEST_FAILED',body?.error?.message??'Download failed.',response.status)}
  const disposition=response.headers.get('Content-Disposition')??'';const filename=/filename="?([^";]+)"?/.exec(disposition)?.[1]??'taxmate_itr_draft.json'
  return {blob:await response.blob(),filename}
}
