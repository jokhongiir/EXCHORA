import { useEffect, useMemo, useState } from 'react';
import { ArrowDownUp, ArrowRight, BadgeCheck, CircleHelp, FileClock, LayoutDashboard, RefreshCw, ShieldCheck } from 'lucide-react';

type Rate = { id:number; from_code:string; to_code:string; rate:string; commission_percent:string; min_amount:string; max_amount:string; is_active:boolean };
type ExchangeRequest = { id:number; request_number:string; from_code:string; to_code:string; from_amount:string; to_amount:string; applied_rate:string; commission_amount:string; status:string; created_at:string; history?:Array<{old_status:string|null;new_status:string;comment?:string;created_at:string}> };
type UserProfile = { telegram_id:string; first_name?:string; last_name?:string; username?:string; created_at:string };
type Quote = { amount:string; rate:string; commission_amount:string; receive_amount:string; from_code:string; to_code:string };
type View = 'overview'|'rates'|'requests'|'profile';
const statusText:Record<string,string>={PENDING:'Новая',REVIEWING:'Проверяется',WAITING_PAYMENT:'Ожидает оплату',PAYMENT_REVIEW:'Проверка оплаты',PROCESSING:'В обработке',COMPLETED:'Завершена',REJECTED:'Отклонена',CANCELLED:'Отменена',EXPIRED:'Истекла'};
const supported=new Set(['USD','RUB','UZS','KZT']);
const money=(value:string|number,code:string)=>`${new Intl.NumberFormat('ru-RU',{maximumFractionDigits:2}).format(Number(value)||0)} ${code}`;

export default function UserMiniApp({api,auth,rates,requests,onRequests,onAdmin}:{api:string;auth:string;rates:Rate[];requests:ExchangeRequest[];onRequests:(items:ExchangeRequest[])=>void;onAdmin:()=>void}){
 const [view,setView]=useState<View>('overview');
 const [directionId,setDirectionId]=useState(0);
 const [amount,setAmount]=useState('100');
 const [quote,setQuote]=useState<Quote|null>(null);
 const [quoteError,setQuoteError]=useState('');
 const [profile,setProfile]=useState<UserProfile|null>(null);
 const [detail,setDetail]=useState<ExchangeRequest|null>(null);
 const [loading,setLoading]=useState(false);
 const [notice,setNotice]=useState('');
 const [statusFilter,setStatusFilter]=useState('ALL');
 const available=useMemo(()=>rates.filter(r=>r.is_active&&supported.has(r.from_code)&&supported.has(r.to_code)),[rates]);
 const direction=available.find(r=>r.id===directionId)||available[0];

 useEffect(()=>{if(!direction&&available.length)return; if(direction&&direction.id!==directionId)setDirectionId(direction.id)},[available,direction,directionId]);
 useEffect(()=>{
   if(!auth){onRequests([]);setProfile(null);return}
   const headers={Authorization:`Bearer ${auth}`};
   fetch(`${api}/exchange-requests?limit=50`,{headers}).then(async r=>{if(!r.ok)throw new Error();onRequests(await r.json())}).catch(()=>onRequests([]));
   fetch(`${api}/auth/me`,{headers}).then(async r=>{if(!r.ok)throw new Error();setProfile(await r.json())}).catch(()=>setProfile(null));
 },[api,auth,onRequests]);
 useEffect(()=>{
   if(!direction||!amount){setQuote(null);setQuoteError('');return}
   const controller=new AbortController();
   const timer=window.setTimeout(async()=>{
     setLoading(true);setQuoteError('');
     try{const response=await fetch(`${api}/quote`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({direction_id:direction.id,amount}),signal:controller.signal});const data=await response.json();if(!response.ok)throw new Error(data.detail||'Не удалось рассчитать сумму');setQuote(data)}
     catch(error){if(!controller.signal.aborted){setQuote(null);setQuoteError(error instanceof Error?error.message:'Ошибка расчёта')}}
     finally{if(!controller.signal.aborted)setLoading(false)}
   },250);
   return()=>{window.clearTimeout(timer);controller.abort()};
 },[api,direction,amount]);
 function notify(text:string){setNotice(text);window.setTimeout(()=>setNotice(''),3000)}
 async function createRequest(){
   if(!auth){notify('Откройте Mini App через Telegram-бота, чтобы авторизоваться.');return}
   if(!direction||!quote){notify(quoteError||'Выберите доступное направление и сумму.');return}
   try{const response=await fetch(`${api}/exchange-requests`,{method:'POST',headers:{Authorization:`Bearer ${auth}`,'Content-Type':'application/json'},body:JSON.stringify({direction_id:direction.id,amount,user_note:'',idempotency_key:crypto.randomUUID()})});const data=await response.json();if(!response.ok)throw new Error(data.detail||'Заявку создать не удалось');onRequests([data,...requests]);setView('requests');notify(`Заявка ${data.request_number} создана`)}catch(error){notify(error instanceof Error?error.message:'Ошибка сети')}
 }
 async function openDetails(item:ExchangeRequest){
   if(!auth)return;
   try{const response=await fetch(`${api}/exchange-requests/${item.id}`,{headers:{Authorization:`Bearer ${auth}`}});const data=await response.json();if(!response.ok)throw new Error(data.detail);setDetail(data)}catch(error){notify(error instanceof Error?error.message:'Заявку загрузить не удалось')}
 }
 async function cancelRequest(item:ExchangeRequest){
   try{const response=await fetch(`${api}/exchange-requests/${item.id}/cancel`,{method:'POST',headers:{Authorization:`Bearer ${auth}`}});const data=await response.json();if(!response.ok)throw new Error(data.detail);onRequests(requests.map(r=>r.id===item.id?data:r));if(detail?.id===item.id)setDetail(data);notify('Заявка отменена')}catch(error){notify(error instanceof Error?error.message:'Отмена не удалась')}
 }
 const filtered=requests.filter(r=>statusFilter==='ALL'||r.status===statusFilter);
 return <>
  <header className="mobile-head"><div className="brand"><div className="brand-icon">E</div><span>EXCHORA</span></div><div className="user-avatar">{profile?.first_name?.slice(0,1)||'E'}</div></header>
  <main className="user-main">
   <div className="hello"><div><div className="eyebrow">EXCHORA · ОБМЕН ВАЛЮТ</div><h1>{view==='overview'?`Здравствуйте${profile?.first_name?`, ${profile.first_name}`:''}`:view==='rates'?'Актуальные курсы':view==='requests'?'Мои заявки':'Ваш профиль'}</h1><p>{view==='overview'?'Быстрый расчёт и создание заявки':view==='rates'?'Курсы, установленные оператором':view==='requests'?'Статусы и детали ваших операций':'Данные Telegram аккаунта'}</p></div><button className="icon-btn" onClick={()=>window.location.reload()} aria-label="Обновить"><RefreshCw size={16}/></button></div>

   {view==='overview'&&<>
    <section className="hero-card"><div className="hero-glow"/><div className="hero-top"><div><div className="eyebrow light">ОБМЕН ПОД КОНТРОЛЕМ ОПЕРАТОРА</div><h2>Просто выбрать.<br/>Понятно получить.</h2></div><div className="hero-mark">E</div></div><div className="hero-bottom"><span><span className="live-dot"/>Серверный расчёт курса</span><span>{available.length} направлений</span></div></section>
    <div className="section-title"><div><h2>Рассчитать обмен</h2><p>Сумма пересчитывается по данным сервера</p></div></div>
    <section className="exchange-card">
     <label className="currency-caption" htmlFor="direction-select">НАПРАВЛЕНИЕ ОБМЕНА</label>
     <select id="direction-select" className="direction-select" value={direction?.id||''} onChange={e=>setDirectionId(Number(e.target.value))} disabled={!available.length}>{available.length?available.map(r=><option key={r.id} value={r.id}>{r.from_code} → {r.to_code}</option>):<option value="">Курсы пока недоступны</option>}</select>
     <div className="currency-box"><div className="currency-caption">ВЫ ОТПРАВЛЯЕТЕ</div><div className="currency-row"><input aria-label="Сумма отправления" type="number" min="0" value={amount} onChange={e=>setAmount(e.target.value)}/><strong>{direction?.from_code||'—'}</strong></div><div className="limit">{direction?`Лимит: ${money(direction.min_amount,direction.from_code)} — ${money(direction.max_amount,direction.from_code)}`:'Нет доступных направлений'}</div></div>
     <div className="swap"><span/><span className="swap-static"><ArrowDownUp size={16}/></span><span/></div>
     <div className="currency-box receive-box"><div className="currency-caption">ВЫ ПОЛУЧАЕТЕ</div><div className="currency-row"><output>{quote?Number(quote.receive_amount).toLocaleString('ru-RU',{maximumFractionDigits:2}):'—'}</output><strong>{direction?.to_code||'—'}</strong></div><div className="limit">{quote?`Курс: 1 ${quote.from_code} = ${Number(quote.rate).toLocaleString('ru-RU')} ${quote.to_code}`:loading?'Расчёт…':quoteError}</div></div>
     <div className="fee-line"><span>Комиссия</span><b>{quote?money(quote.commission_amount,quote.to_code):'—'}</b></div>
     <button className="exchange-btn" onClick={createRequest} disabled={!direction||!quote}>Создать заявку <ArrowRight size={17}/></button>
     <div className="safe-note"><ShieldCheck size={14}/> Условия окончательно фиксируются сервером</div>
    </section>
    <div className="section-title recent-title"><div><h2>Последние заявки</h2><p>Заявок всего: {requests.length}</p></div><button className="text-btn" onClick={()=>setView('requests')}>Все заявки <ArrowRight size={15}/></button></div>
    {requests.slice(0,3).map(r=><RequestCard key={r.id} item={r} onOpen={openDetails}/>)}
    {!requests.length&&<div className="empty-mini"><FileClock size={18}/><span>{auth?'Заявок пока нет':'Откройте приложение через бота для входа'}</span></div>}
    <div className="support-card"><div className="support-icon"><CircleHelp size={18}/></div><div><b>Поддержка</b><small>Свяжитесь с оператором через Telegram</small></div><BadgeCheck size={16}/></div>
   </>}

   {view==='rates'&&<section className="rates-list">{available.length?available.map(r=><button className="rate-row-card" key={r.id} onClick={()=>{setDirectionId(r.id);setView('overview')}}><div className="rate-currency-pair"><div className="rate-code"><Flag code={r.from_code}/><b>{r.from_code}</b></div><ArrowRight size={16}/><div className="rate-code"><Flag code={r.to_code}/><b>{r.to_code}</b></div><span className="tag">{r.is_active?'Доступен':'Выключен'}</span></div><div className="rate-row-bottom"><span>1 {r.from_code}</span><b>{Number(r.rate).toLocaleString('ru-RU')} {r.to_code}</b></div><div className="rate-limits">Комиссия {r.commission_percent}% · от {money(r.min_amount,r.from_code)}</div></button>):<div className="empty-panel"><div className="empty-icon">↗</div><h3>Курсы пока недоступны</h3><p>Не удалось получить данные с сервера.</p></div>}</section>}

   {view==='requests'&&<section className="request-list-page"><div className="filter-pills">{[['ALL','Все'],['PENDING','Новые'],['PROCESSING','В обработке'],['COMPLETED','Завершённые']].map(([value,label])=><button key={value} className={statusFilter===value?'chosen':''} onClick={()=>setStatusFilter(value)}>{label}</button>)}</div>{filtered.length?filtered.map(r=><RequestCard key={r.id} item={r} onOpen={openDetails} onCancel={r.status==='PENDING'?cancelRequest:undefined}/>):<div className="empty-panel"><div className="empty-icon"><FileClock size={20}/></div><h3>Заявок нет</h3><p>Создайте заявку на главной странице обмена.</p><button className="primary-btn" onClick={()=>setView('overview')}>К обмену</button></div>}</section>}

   {view==='profile'&&<section className="profile-panel"><div className="profile-identity"><div className="profile-avatar">{profile?.first_name?.slice(0,1)||'E'}</div><div><b>{[profile?.first_name,profile?.last_name].filter(Boolean).join(' ')||'Пользователь EXCHORA'}</b><small>{profile?.username?`@${profile.username}`:auth?'Telegram профиль':'Откройте через Telegram'}</small></div></div><div className="profile-facts"><div><span>Telegram ID</span><b>{profile?.telegram_id||'—'}</b></div><div><span>Заявок</span><b>{requests.length}</b></div><div><span>Регистрация</span><b>{profile?.created_at?new Date(profile.created_at).toLocaleDateString('ru-RU'):'—'}</b></div><div><span>Поддерживаемые валюты</span><b>USD · RUB · UZS · KZT</b></div></div><div className="profile-note"><ShieldCheck size={17}/><span>Обменные заявки проверяются оператором. Создание заявки не подтверждает получение средств.</span></div><button className="outline-btn profile-refresh" onClick={()=>window.location.reload()}><RefreshCw size={15}/> Обновить профиль</button></section>}
  </main>
  <nav className="bottom-nav" aria-label="Навигация"><NavButton active={view==='overview'} label="Обзор" icon="⌂" onClick={()=>setView('overview')}/><NavButton active={view==='rates'} label="Курсы" icon="⇄" onClick={()=>setView('rates')}/><NavButton active={view==='requests'} label="Заявки" icon="▤" onClick={()=>setView('requests')}/><NavButton active={view==='profile'} label="Профиль" icon="◉" onClick={()=>setView('profile')}/></nav>
  <button className="admin-shortcut" onClick={onAdmin} title="Панель оператора"><LayoutDashboard size={15}/></button>
  {notice&&<div className="toast">{notice}</div>}
  {detail&&<div className="modal-back" onClick={()=>setDetail(null)}><section className="modal request-detail-modal" onClick={e=>e.stopPropagation()}><button className="modal-x" onClick={()=>setDetail(null)}>×</button><div className="eyebrow">ЗАЯВКА {detail.request_number}</div><h2>{detail.from_code} → {detail.to_code}</h2><div className="detail-amount">{money(detail.from_amount,detail.from_code)} <ArrowRight size={15}/> {money(detail.to_amount,detail.to_code)}</div><p>Курс {detail.applied_rate} · комиссия {money(detail.commission_amount,detail.to_code)}</p><span className={'pill '+detail.status}><i/>{statusText[detail.status]||detail.status}</span><h3>История статусов</h3><div className="history-list">{detail.history?.map((h,i)=><div key={i}><i/><span><b>{statusText[h.new_status]||h.new_status}</b><small>{new Date(h.created_at).toLocaleString('ru-RU')}</small></span></div>)}</div>{['PENDING','REVIEWING','WAITING_PAYMENT'].includes(detail.status)&&<button className="outline-btn cancel-request" onClick={()=>cancelRequest(detail)}>Отменить заявку</button>}</section></div>}
 </>;
}

function Flag({code}:{code:string}){const flags:Record<string,string>={USD:'🇺🇸',UZS:'🇺🇿',RUB:'🇷🇺',KZT:'🇰🇿'};return <span className="currency-flag">{flags[code]||'◈'}</span>}
function NavButton({active,label,icon,onClick}:{active:boolean;label:string;icon:string;onClick:()=>void}){return <button className={active?'active':''} onClick={onClick}><span>{icon}</span>{label}</button>}
function RequestCard({item,onOpen,onCancel}:{item:ExchangeRequest;onOpen:(item:ExchangeRequest)=>void;onCancel?:(item:ExchangeRequest)=>void}){return <div className="mini-request request-card"><button className="request-card-main" onClick={()=>onOpen(item)}><div className="request-icon"><ArrowDownUp size={16}/></div><div className="mini-request-info"><b>{item.from_code} <ArrowRight size={12}/> {item.to_code}</b><small>{item.request_number} · {new Date(item.created_at).toLocaleDateString('ru-RU')}</small></div><div className="mini-request-end"><b>{money(item.from_amount,item.from_code)}</b><small className={'status '+item.status}>{statusText[item.status]||item.status}</small></div></button>{onCancel&&<button className="request-cancel-link" onClick={()=>onCancel(item)}>Отменить</button>}</div>}
