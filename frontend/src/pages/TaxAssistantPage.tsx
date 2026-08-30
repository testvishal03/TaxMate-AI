import {FormEvent,useEffect,useRef,useState} from 'react'
import {AlertTriangle,Bot,ExternalLink,MessageSquarePlus,Send,ShieldCheck,Sparkles,UserRound} from 'lucide-react'
import {Link} from 'react-router-dom'
import {assistantApi,canonicalApi} from '../api'
import type {AssistantAction,AssistantConversation,AssistantMessage,AssistantStatus} from '../types'

const suggestions=['What is AIS?','What is Form 26AS?','What am I missing?','Explain my TDS difference.','Explain my 80C deduction.','Why is my estimate provisional?']
const statusStyle:Record<string,string>={grounded:'bg-emerald-50 text-emerald-800',partial:'bg-amber-50 text-amber-800',knowledge_gap:'bg-slate-100 text-slate-700',unsupported:'bg-orange-50 text-orange-800',provider_error:'bg-red-50 text-red-700'}

function ActionProposal({action,onApplied}:{action:AssistantAction;onApplied:()=>Promise<void>}){
  const [dismissed,setDismissed]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState('')
  if(dismissed)return null
  if(action.type!=="PROPOSE_CORRECTION")return action.path?<Link className="mt-4 inline-flex rounded-xl bg-mint px-3 py-2 text-sm font-bold text-moss" to={action.path}>{action.label}</Link>:null
  async function confirmAction(){
    if(!action.canonical_tax_value_id||!action.proposed_amount)return
    if(!confirm(`Update ${action.item_subtype} to ₹${Number(action.proposed_amount).toLocaleString('en-IN')}? This creates an audited correction and makes earlier calculations stale.`))return
    setBusy(true);setError('')
    try{await canonicalApi.correct(action.canonical_tax_value_id,{corrected_amount:action.proposed_amount,correction_reason:action.correction_reason??'other',explanation:'Confirmed from TaxMate Assistant proposal'});setDismissed(true);await onApplied()}
    catch(e){setError(e instanceof Error?e.message:'Correction could not be saved')}
    finally{setBusy(false)}
  }
  return <div className="mt-4 rounded-xl border border-moss/20 bg-mint/50 p-3 text-sm">
    <p className="font-bold">Proposed action: {action.label}</p>
    <p className="mt-1 text-xs text-ink/60">{action.current_amount?`₹${Number(action.current_amount).toLocaleString('en-IN')} → `:''}₹{Number(action.proposed_amount).toLocaleString('en-IN')}</p>
    <p className="mt-2 text-xs text-ink/50">Nothing changes until you confirm.</p>
    <div className="mt-3 flex gap-2"><button className="btn-primary py-2" disabled={busy} onClick={()=>void confirmAction()}>{busy?'Saving…':'Confirm correction'}</button><button className="btn-secondary py-2" disabled={busy} onClick={()=>setDismissed(true)}>Cancel</button></div>
    {error&&<p className="mt-2 text-xs text-red-700">{error}</p>}
  </div>
}

function AssistantBubble({message,onApplied}:{message:AssistantMessage;onApplied:()=>Promise<void>}){
  const assistant=message.role==='assistant',meta=message.context_metadata_json
  return <div className={`flex gap-3 ${assistant?'':'justify-end'}`}>
    {assistant&&<div className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-mint text-moss"><Bot size={19}/></div>}
    <article className={`max-w-[86%] rounded-2xl p-4 ${assistant?'border border-black/5 bg-white shadow-sm':'bg-moss text-white'}`}>
      <div className="whitespace-pre-wrap text-sm leading-6">{message.content}</div>
      {assistant&&<>
        <div className="mt-3 flex flex-wrap gap-2 text-xs font-bold"><span className={`rounded-full px-2.5 py-1 ${statusStyle[message.response_status??'partial']}`}>{message.response_status?.replaceAll('_',' ')}</span><span className="rounded-full bg-cream px-2.5 py-1">{meta.used_user_context?'Used your TaxMate data':'General tax explanation'}</span></div>
        {meta.warnings?.length?<div className="mt-3 rounded-xl bg-amber-50 p-3 text-xs leading-5 text-amber-900">{meta.warnings.join(' ')}</div>:null}
        {meta.actions?.map((action,index)=><ActionProposal key={`${action.canonical_tax_value_id}-${index}`} action={action} onApplied={onApplied}/>)}
        {message.citations_json.length>0&&<div className="mt-4 border-t border-black/5 pt-3"><div className="mb-2 text-xs font-extrabold uppercase tracking-wider text-ink/45">Verified sources</div><div className="space-y-2">{message.citations_json.map(c=><a key={c.chunk_id} href={c.url} target="_blank" rel="noreferrer" className="flex items-start justify-between gap-3 rounded-xl bg-cream p-3 text-xs text-ink hover:bg-mint"><span><b>{c.title}</b><span className="mt-0.5 block text-ink/55">{c.authority}{c.assessment_year?` · AY ${c.assessment_year}`:''}{c.section_heading?` · ${c.section_heading}`:''}</span></span><ExternalLink size={14}/></a>)}</div></div>}
      </>}
    </article>
    {!assistant&&<div className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-ink/5"><UserRound size={18}/></div>}
  </div>
}

export function TaxAssistantPage(){
  const[status,setStatus]=useState<AssistantStatus|null>(null),[conversations,setConversations]=useState<AssistantConversation[]>([]),[active,setActive]=useState<AssistantConversation|null>(null),[input,setInput]=useState(''),[useData,setUseData]=useState(true),[busy,setBusy]=useState(false),[error,setError]=useState(''),end=useRef<HTMLDivElement>(null)
  useEffect(()=>{void Promise.all([assistantApi.status().then(setStatus),assistantApi.conversations().then(items=>{setConversations(items);if(items[0])void assistantApi.conversation(items[0].id).then(setActive)})])},[])
  useEffect(()=>end.current?.scrollIntoView({behavior:'smooth'}),[active?.messages,busy])
  async function reload(){if(active)setActive(await assistantApi.conversation(active.id))}
  async function create(){const item=await assistantApi.create();setConversations(x=>[item,...x]);setActive({...item,messages:[]})}
  async function choose(item:AssistantConversation){setError('');setActive(await assistantApi.conversation(item.id))}
  async function send(value=input){if(!value.trim()||busy)return;setBusy(true);setError('');try{let current=active;if(!current){current=await assistantApi.create();setConversations(x=>[current!,...x]);setActive({...current,messages:[]})}await assistantApi.ask(current.id,value.trim(),useData);setActive(await assistantApi.conversation(current.id));setConversations(await assistantApi.conversations());setInput('')}catch(e){setError(e instanceof Error?e.message:'The assistant is unavailable.')}finally{setBusy(false)}}
  function submit(e:FormEvent){e.preventDefault();void send()}
  if(status&&!status.enabled)return <section className="card text-center"><Bot className="mx-auto text-moss" size={42}/><h1 className="mt-4 text-2xl font-extrabold">AI Assistant is not configured</h1><p className="mt-2 text-sm text-ink/55">Documents, reconciliation, preparation, and deterministic calculation remain available.</p></section>
  return <><header><p className="text-sm font-bold uppercase tracking-[.18em] text-moss">Verified tax guidance</p><h1 className="mt-2 text-3xl font-extrabold">TaxMate Assistant</h1><p className="mt-2 max-w-3xl text-ink/60">Ask for grounded explanations. Proposed corrections always require your confirmation.</p></header><div className="mt-7 grid min-h-[680px] overflow-hidden rounded-2xl border border-black/5 bg-white shadow-soft lg:grid-cols-[260px_1fr]"><aside className="border-b border-black/5 bg-cream/70 p-4 lg:border-b-0 lg:border-r"><button onClick={()=>void create()} className="btn-primary w-full"><MessageSquarePlus size={17}/>New conversation</button><div className="mt-4 space-y-1">{conversations.map(c=><button key={c.id} onClick={()=>void choose(c)} className={`w-full truncate rounded-xl px-3 py-2.5 text-left text-sm font-semibold ${active?.id===c.id?'bg-white text-moss shadow-sm':'text-ink/60 hover:bg-white/70'}`}>{c.title}</button>)}</div><div className="mt-6 rounded-xl border border-moss/10 bg-white p-3 text-xs leading-5 text-ink/55"><ShieldCheck className="mb-2 text-moss" size={18}/>The model cannot silently change authoritative tax data.</div></aside><section className="flex min-w-0 flex-col"><div className="flex-1 space-y-5 overflow-y-auto bg-cream/30 p-5 lg:p-7">{!active?.messages?.length&&<div className="mx-auto max-w-2xl py-8 text-center"><div className="mx-auto grid h-14 w-14 place-items-center rounded-2xl bg-mint text-moss"><Sparkles/></div><h2 className="mt-4 text-xl font-bold">What would you like explained?</h2><div className="mt-5 flex flex-wrap justify-center gap-2">{suggestions.map(q=><button key={q} onClick={()=>void send(q)} className="rounded-full border border-moss/15 bg-white px-3 py-2 text-sm font-semibold text-moss hover:bg-mint">{q}</button>)}</div></div>}{active?.messages?.map(m=><AssistantBubble key={m.id} message={m} onApplied={reload}/>)}{busy&&<div className="flex items-center gap-3 text-sm text-ink/50"><Bot className="text-moss" size={20}/><span className="animate-pulse">Retrieving verified guidance…</span></div>}{error&&<div className="flex gap-2 rounded-xl bg-red-50 p-3 text-sm text-red-700"><AlertTriangle size={18}/>{error}</div>}<div ref={end}/></div><div className="border-t border-black/5 p-4"><label className="mb-3 flex cursor-pointer items-center gap-2 text-xs font-semibold text-ink/60"><input type="checkbox" checked={useData} onChange={e=>setUseData(e.target.checked)} className="accent-moss"/>Use my TaxMate profile and deterministic results</label><form onSubmit={submit} className="flex gap-2"><input className="input mt-0" value={input} onChange={e=>setInput(e.target.value)} maxLength={4000} placeholder="Ask about your tax information…"/><button className="btn-primary px-4" disabled={busy||!input.trim()} aria-label="Send"><Send size={18}/></button></form><div className="mt-2 flex gap-3 text-xs font-bold"><Link to="/itr-preparation" className="text-moss">ITR preparation</Link><Link to="/tax-calculation" className="text-moss">Tax calculation</Link><Link to="/documents" className="text-moss">Documents</Link></div></div></section></div></>
}
