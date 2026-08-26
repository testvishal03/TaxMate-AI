import { AlertTriangle, CheckCircle2, Clock3 } from 'lucide-react'
export function Status({value}:{value:string}){const ok=value==='processed',review=value==='needs_review';return <span className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-bold ${ok?'bg-emerald-50 text-emerald-700':review?'bg-amber-50 text-amber-700':'bg-slate-100 text-slate-600'}`}>{ok?<CheckCircle2 size={13}/>:review?<AlertTriangle size={13}/>:<Clock3 size={13}/>} {value.replace('_',' ')}</span>}

