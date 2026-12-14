/* 오늘루틴 화면 동작
   - 운동 종목 목록은 서버의 data/exercises.json 을 /api/exercises 로 받아 쓴다.
   - 내 정보가 없으면 처음 사용 안내(온보딩)를 보여 준다. */
const PARTS = [
  {k:"가슴", c:"var(--p-chest)"},{k:"등", c:"var(--p-back)"},{k:"하체", c:"var(--p-legs)"},
  {k:"어깨", c:"var(--p-shoulder)"},{k:"팔", c:"var(--p-arm)"},{k:"코어", c:"var(--p-core)"}
];
const PAIN_AREAS = ["어깨","허리","고관절","무릎","발목","손목","팔꿈치","목"];
const colorOf = p => (PARTS.find(x=>x.k===p)||{c:"var(--muted)"}).c;
const $ = s => document.querySelector(s);
const esc = s => String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const ymd = d => { const z=new Date(d); z.setMinutes(z.getMinutes()-z.getTimezoneOffset()); return z.toISOString().slice(0,10); };
const addDays = (s,n) => { const d=new Date(s+"T00:00:00"); d.setDate(d.getDate()+n); return ymd(d); };
const TODAY = ymd(new Date());
const DOW = ["일","월","화","수","목","금","토"];
function toast(m){ const t=$("#toast"); t.textContent=m; t.hidden=false; clearTimeout(toast.h); toast.h=setTimeout(()=>t.hidden=true,2400); }

/* 받침에 맞춰 조사 붙이기: 을/를, 으로/로, 이/가 */
function jong(w){ const c=(w||"").trim().slice(-1); if(c<"가"||c>"힣") return -1; return (c.charCodeAt(0)-0xAC00)%28; }
const eul = w => w + (jong(w)>0 ? "을" : "를");
const ro  = w => w + (jong(w)>0 && jong(w)!==8 ? "으로" : "로");
const iga = w => w + (jong(w)>0 ? "이" : "가");

/* 두 번 눌러야 실행되는 버튼 (브라우저 confirm 대신) */
function armButton(btn, label, action){
  if (btn.dataset.armed){ delete btn.dataset.armed; btn.classList.remove("armed"); btn.textContent=btn.dataset.label; action(); return; }
  btn.dataset.label = btn.dataset.label || btn.textContent;
  btn.dataset.armed="1"; btn.classList.add("armed"); btn.textContent=label;
  setTimeout(()=>{ if(btn.dataset.armed){ delete btn.dataset.armed; btn.classList.remove("armed"); btn.textContent=btn.dataset.label; } },3000);
}

/* ---------- 서버 통신 ---------- */
async function api(path, opts={}){
  const res = await fetch(path, {headers:{"Content-Type":"application/json"}, credentials:"same-origin", ...opts});
  const data = await res.json().catch(()=>({}));
  if(res.status===401 && !path.startsWith("/api/auth/")){ showAuth("로그인이 끝났어요. 다시 로그인해 주세요."); }
  if(!res.ok){ const err=new Error(data.error || "요청 실패"); err.status=res.status; throw err; }
  return data;
}
let EXERCISES = [];
let profile = null;
const store = {
  logs:[], listeners:[],
  async load(){ this.logs = await api("/api/logs"); this.emit(); },
  async add(rec, noReload){ const r=await api("/api/logs",{method:"POST",body:JSON.stringify(rec)}); if(!noReload) await this.load(); return r; },
  async remove(id){ await api("/api/logs/"+id,{method:"DELETE"}); await this.load(); },
  async clear(){ await api("/api/logs",{method:"DELETE"}); await this.load(); },
  view(){ return this.logs; },
  emit(){ this.listeners.forEach(f=>f()); }
};
const findEx = name => { const k=String(name||"").replace(/\s/g,""); return EXERCISES.find(e=>[e.name,...e.aliases].some(n=>n.replace(/\s/g,"")===k)); };
const partOf = name => (findEx(name)||{}).part || "기타";
function lastOf(logs,name){ return logs.filter(l=>l.name===name).sort((a,b)=>b.date.localeCompare(a.date)||b.createdAt-a.createdAt)[0]; }
function recentSummary(logs, days){ const from=addDays(TODAY,-days+1); return logs.filter(l=>l.date>=from).sort((a,b)=>b.date.localeCompare(a.date)); }

/* ---------- 종목 선택 상자 (부위별 묶음 + 직접 입력) ---------- */
function exerciseSelect(id){
  const groups = PARTS.map(p=>`<optgroup label="${p.k}">${EXERCISES.filter(e=>e.part===p.k).map(e=>`<option value="${esc(e.name)}">${esc(e.name)} · ${e.equipment}</option>`).join("")}</optgroup>`).join("");
  return `<select id="${id}"><option value="">종목을 고르세요</option>${groups}<option value="__custom">직접 입력…</option></select>
    <input id="${id}Custom" class="custom-name" placeholder="종목 이름" hidden>`;
}
function bindExerciseSelect(id, onChange){
  const sel=$("#"+id), custom=$("#"+id+"Custom");
  sel.addEventListener("change",()=>{ custom.hidden = sel.value!=="__custom"; if(!custom.hidden) custom.focus(); onChange&&onChange(selectedName(id)); });
  custom.addEventListener("input",()=>onChange&&onChange(selectedName(id)));
}
const selectedName = id => { const v=$("#"+id).value; return v==="__custom" ? $("#"+id+"Custom").value.trim() : v; };

/* ---------- 내 정보 입력 양식 (온보딩과 내 정보 탭에서 같이 사용) ---------- */
function chipGroup(id, values, selected, multi){
  return `<div class="chips" id="${id}" ${multi?"":"data-single"}>${values.map(v=>`<button type="button" class="chip" data-v="${v}" aria-pressed="${multi?(selected||[]).includes(v):selected===v}">${v}</button>`).join("")}</div>`;
}
function profileForm(px, p){
  p = p || {};
  return `<div class="pf">
    <div class="field"><label class="label" for="${px}H">키 (cm)</label><input id="${px}H" type="number" inputmode="decimal" min="100" max="230" value="${p.height??""}" placeholder="175"></div>
    <div class="field"><label class="label" for="${px}Wt">몸무게 (kg)</label><input id="${px}Wt" type="number" inputmode="decimal" min="30" max="250" value="${p.weight??""}" placeholder="70"></div>
    <div class="field"><label class="label" for="${px}Age">나이</label><input id="${px}Age" type="number" inputmode="numeric" min="10" max="100" value="${p.age??""}" placeholder="23"></div>
    <div class="field"><p class="label">성별</p>${chipGroup(px+"Sex",["남","여"],p.sex)}</div>
    <div class="field full"><p class="label">운동 경력</p>${chipGroup(px+"Exp",["입문","초급","중급"],p.experience||"입문")}
      <p class="note" style="margin:6px 0 0">입문 3개월 미만 · 초급 1년 미만 · 중급 1년 이상</p></div>
    <div class="field full"><p class="label">목표</p>${chipGroup(px+"Goal",["근비대","근력","다이어트","체력·건강"],p.goal||"근비대")}</div>
    <div class="field full"><p class="label">운동 장소</p>${chipGroup(px+"Place",["헬스장","홈짐","맨몸"],p.place||"헬스장")}
      <p class="note" style="margin:6px 0 0">홈짐은 덤벨·케틀벨, 맨몸은 기구 없이 할 수 있는 종목만 추천해요.</p></div>
    <div class="field full"><label class="label" for="${px}Days">주 몇 회 운동할 계획인가요</label><input id="${px}Days" type="number" min="1" max="7" inputmode="numeric" value="${p.days_per_week??3}"></div>
    ${px==="ob" ? `<div class="field full"><p class="label">평소 조심해야 하는 부위 (여러 개 선택)</p>${chipGroup(px+"Inj",PAIN_AREAS,p.injuries||[],true)}
      <p class="note" style="margin:6px 0 0">나중에 <b>내 정보 &gt; 내 몸 상태</b>에서 언제든 바꿀 수 있어요.</p></div>` : ""}
    ${px==="me" ? `<div class="field full"><label class="label" for="meSplit">주간 분할</label>
      <select id="meSplit"><option value="">자동 (주 운동 횟수에 맞춰)</option>${["전신","상하체","밀기·당기기·하체","부위별"].map(t=>`<option ${p.split===t?"selected":""}>${t}</option>`).join("")}</select>
      <p class="note" style="margin:6px 0 0">전신: 매번 여러 부위 · 상하체: 상체/하체 번갈아 · 밀기·당기기·하체: 가슴·어깨 / 등 / 하체 · 부위별: 가슴/등/하체/어깨</p></div>` : ""}
    <div class="field full"><label class="label" for="${px}Memo">코치에게 알려 줄 것 (선택)</label><input id="${px}Memo" maxlength="200" value="${esc(p.memo||"")}" placeholder="예) 스쿼트 자세가 아직 불안해요"></div>
  </div>`;
}
function readProfile(px){
  const one = id => (document.querySelector(`#${id} .chip[aria-pressed="true"]`)||{}).dataset?.v;
  return { height:$("#"+px+"H").value, weight:$("#"+px+"Wt").value, age:$("#"+px+"Age").value,
    sex:one(px+"Sex"), experience:one(px+"Exp"), goal:one(px+"Goal"), place:one(px+"Place"),
    days_per_week:$("#"+px+"Days").value, injuries:[...document.querySelectorAll(`#${px}Inj .chip[aria-pressed="true"]`)].map(c=>c.dataset.v),
    memo:$("#"+px+"Memo").value, split: $("#meSplit") && px==="me" ? $("#meSplit").value : (profile&&profile.split)||"" };
}

/* 칩 클릭 (문서 전체에 한 번만 연결) */
document.addEventListener("click",e=>{
  const c=e.target.closest(".chip"); if(!c) return; const g=c.closest(".chips"); if(!g||g.dataset.manual!==undefined) return;
  if (g.hasAttribute("data-single")) g.querySelectorAll(".chip").forEach(x=>x.setAttribute("aria-pressed", x===c));
  else c.setAttribute("aria-pressed", c.getAttribute("aria-pressed")!=="true");
});
const pick = id => [...document.querySelectorAll(id+' .chip[aria-pressed="true"]')].map(c=>c.dataset.v);

/* ---------- 온보딩 ---------- */
function showStep(n){
  [1,2,3].forEach(i=>$("#ob"+i).hidden = i!==n);
  document.querySelectorAll(".steps li").forEach(li=>{ const s=+li.dataset.step; li.className = s===n?"on":(s<n?"done":""); });
  window.scrollTo(0,0);
}
function startOnboarding(){
  $("#main").hidden=true; $("#onboard").hidden=false;
  $("#obProfile").innerHTML = profileForm("ob", profile);
  showStep(1);
}
$("#agree").addEventListener("change",e=>$("#ob1Next").disabled=!e.target.checked);
$("#ob1Next").addEventListener("click",()=>showStep(2));
$("#ob2Back").addEventListener("click",()=>showStep(1));
$("#ob3Back").addEventListener("click",()=>showStep(2));
$("#ob2Next").addEventListener("click", async ()=>{
  try{ profile = await api("/api/profile",{method:"PUT",body:JSON.stringify(readProfile("ob"))}); obPreIds=new Set(store.logs.map(l=>l.id)); renderObStep3(); showStep(3); }
  catch(e){ toast(e.message); }
});
let obPreIds = new Set();  // 3단계에 들어오기 전부터 있던 기록 (예시 기록일 수 있음)
function renderObStep3(){
  const pre=store.logs.filter(l=>obPreIds.has(l.id)), n=pre.length, box=$("#obExisting");
  box.hidden = !n;
  if(n){
    box.innerHTML = `시작 전부터 저장돼 있던 기록이 <b>${n}개</b> 있어요. 내가 직접 한 운동이 아니라면 지우고 시작하세요. 지금 추가하는 기록은 지워지지 않아요. <button class="btn ghost danger" id="obClear" type="button" style="margin-top:8px">기존 기록 모두 지우기</button>`;
    $("#obClear").addEventListener("click",e=>armButton(e.currentTarget,"한 번 더 누르면 지워요",async()=>{
      for(const l of pre){ await api("/api/logs/"+l.id,{method:"DELETE"}).catch(()=>{}); }
      await store.load(); obPreIds=new Set(); renderObStep3(); toast("기존 기록을 지웠어요"); }));
  }
  const mine = store.logs.slice(0,12);
  $("#obList").innerHTML = mine.map(l=>{ const d=new Date(l.date+"T00:00:00");
    return `<div class="mini"><span>${esc(l.name)} <span class="meta">${l.date.slice(2).replace(/-/g,".")}(${DOW[d.getDay()]}) · ${esc(l.feel)}</span></span><span class="num">${l.weight}kg × ${l.reps} × ${l.sets}</span><button class="del" data-id="${l.id}" aria-label="삭제">✕</button></div>`; }).join("");
}
$("#obList").addEventListener("click",async e=>{ const b=e.target.closest(".del"); if(!b) return; await store.remove(b.dataset.id); renderObStep3(); });
$("#obAdd").addEventListener("click", async ()=>{
  const name=selectedName("obName"); if(!name){ toast("종목을 골라 주세요"); return; }
  try{
    const date=$("#obDate").value||addDays(TODAY,-7);
    if(date>TODAY){ toast("오늘 이후 날짜는 넣을 수 없어요"); return; }
    await store.add({date,name,weight:+$("#obW").value||0,reps:+$("#obR").value||0,sets:+$("#obS").value||1,feel:pick("#obFeel")[0]||"적당"});
    const pref=pick("#obPref")[0];
    if(pref && findEx(name)) await setPref(name, pref, $("#obReason").value.trim(), true);
    renderObStep3(); toast(name+" 추가했어요"); $("#obName").value=""; $("#obNameCustom").hidden=true;
    $("#obReason").value=""; $("#obReason").hidden=true;
    document.querySelectorAll("#obPref .chip").forEach(c=>c.setAttribute("aria-pressed", c.dataset.v===""));
  }catch(e){ toast(e.message); }
});
$("#obPref").addEventListener("click",()=>setTimeout(()=>{ $("#obReason").hidden = !pick("#obPref")[0]; },0));
function setObDate(days){
  $("#obDate").value = addDays(TODAY,-days);
  document.querySelectorAll("#obDateChips .chip").forEach(c=>c.setAttribute("aria-pressed", +c.dataset.days===days));
}
$("#obDateChips").addEventListener("click",e=>{ const c=e.target.closest(".chip"); if(c) setObDate(+c.dataset.days); });
$("#obDate").addEventListener("input",()=>document.querySelectorAll("#obDateChips .chip").forEach(c=>c.setAttribute("aria-pressed","false")));
$("#obDone").addEventListener("click",()=>{ loadPlan(); $("#onboard").hidden=true; $("#main").hidden=false; renderMe(); window.scrollTo(0,0); });

/* ---------- 탭 ---------- */
const TABS=["today","log","week","me"];
document.querySelectorAll(".tab").forEach(b=>b.addEventListener("click",()=>{
  document.querySelectorAll(".tab").forEach(x=>x.setAttribute("aria-selected", x===b));
  TABS.forEach(t=>$("#panel-"+t).hidden = t!==b.dataset.tab);
  $("#chatFab").hidden = b.dataset.tab!=="today" || !R;  // 코치 버튼은 오늘 루틴 탭에서만
  if(b.dataset.tab==="me") loadAiUsage();
  if(b.dataset.tab==="week") loadReviews();
}));

/* ---------- 오늘 루틴 ---------- */
$("#partChips").innerHTML = PARTS.map(p=>`<button class="chip" data-v="${p.k}">${p.k}</button>`).join("");
const EXAMPLE_TEXTS = ["어제 하체 해서 다리가 뻐근해요","어깨가 좀 불편해요","오늘은 등 위주로 할래요","잠을 못 자서 몸이 무거워요"];
$("#exampleTexts").dataset.manual="";
$("#exampleTexts").innerHTML = EXAMPLE_TEXTS.map(t=>`<button type="button" class="chip" style="font-size:.8rem">${t}</button>`).join("");
$("#exampleTexts").addEventListener("click",e=>{ const c=e.target.closest(".chip"); if(!c) return; const ta=$("#situation"); ta.value = ta.value ? ta.value.replace(/\s*$/," ")+c.textContent : c.textContent; ta.focus(); });

let R = null;        // 화면에 떠 있는 오늘 루틴
let lastOpt = null;  // 루틴을 만들 때 쓴 조건 (챗봇에 같이 보냄)

$("#genBtn").addEventListener("click", async ()=>{
  const opt = { time:+pick("#timeChips")[0]||45, cond:pick("#condChips")[0]||"보통", parts:pick("#partChips"), text:$("#situation").value.trim() };
  const btn=$("#genBtn"); btn.disabled=true; $("#aiStatus").textContent="";
  $("#routineBox").innerHTML = `<div class="card stack" style="gap:10px"><p class="label" style="margin:0">내 정보와 기록, 오늘 상황을 살펴보는 중이에요</p><div class="skel" style="width:60%"></div><div class="skel"></div><div class="skel" style="width:80%"></div></div>`;
  try{
    const routine = await api("/api/routine",{method:"POST",body:JSON.stringify(opt)});
    $("#aiStatus").textContent = routine.source==="rule" ? (routine.message || "AI를 쓸 수 없어 기본 규칙으로 루틴을 만들었어요.") : "";
    const isNew = !!R;
    R = routine; lastOpt = opt;
    R.exercises.forEach(e=>{ e.checked=true; e.feel="적당"; ensureSets(e); });
    renderRoutine();
    chatReady(isNew);
  }catch(e){
    $("#routineBox").innerHTML=""; $("#aiStatus").textContent="루틴을 만들지 못했어요. 서버가 켜져 있는지 확인해 주세요.";
  }
  btn.disabled=false; btn.textContent="다시 짜기";
});

/* 종목 하나의 예상 시간(분): 서버 ai_coach.est_minutes 와 같은 계산
   세트 × (횟수 × 4초, 'n초' 종목은 n초) + (세트-1) × 휴식 + 준비 시간(바벨 3분, 맨몸 30초, 그 외 1분) */
const WARMUP_MIN = 5;
/* 종목 하나의 예상 시간(분). pace = 내 운동 속도 (실제 ÷ 예상, 기록이 쌓이면 서버가 계산해 줌) */
function estMinutes(e, pace=(R&&R.pace)||1){
  const sets=Math.max(1,+e.sets||1), reps=Math.max(1,+e.reps||10);
  const rest = e.rest || (e.type==="복합" ? 120 : 60);
  const work = /초/.test(e.rep_range||"") ? reps : reps*4;
  const setup = {"바벨":180,"스미스머신":180,"맨몸":30}[e.equipment] ?? 60;
  return (sets*work + (sets-1)*rest + setup)/60*pace;
}
const fmtMin = m => m<1 ? "1분 미만" : `약 ${Math.round(m)}분`;
function updateTimes(){
  if(!R) return;
  let total=WARMUP_MIN;
  R.exercises.forEach((e,i)=>{ const m=estMinutes(e); total+=m; const el=$("#t"+i); if(el) el.textContent=fmtMin(m); });
  const limit = lastOpt ? lastOpt.time : null;
  const lo = limit ? Math.round(limit*0.75) : null;
  const over = limit && total > limit + 0.5, under = limit && total < lo - 0.5;
  const el=$("#totalTime");
  const pace=(R&&R.pace)||1;
  el.innerHTML = `예상 시간 <b>${fmtMin(total)}</b>${limit?` / 목표 ${lo}~${limit}분`:""} <span class="meta">(워밍업 ${WARMUP_MIN}분 포함${pace!==1?` · 내 속도 ${pace}배 반영`:""})</span>`;
  el.classList.toggle("over", !!(over||under));
  const tip=$("#overTip");
  tip.textContent = over ? "가용 시간을 넘어요. 세트를 줄이거나 코치에게 \"시간이 부족해요\"라고 물어보세요."
                  : under ? "가용 시간보다 많이 짧아요. 세트를 늘리거나 코치에게 원하는 부위를 추가해 달라고 해 보세요." : "";
  tip.hidden = !(over||under);
}

/* 자세 영상: 영상을 퍼오지 않고 유튜브 검색 결과로 연결만 한다 (새 탭) */
const videoUrl = name => "https://www.youtube.com/results?search_query=" + encodeURIComponent(`${name} 자세`);
const videoLink = name => `<a class="video-link" href="${videoUrl(name)}" target="_blank" rel="noopener noreferrer">자세 영상 보기 ↗</a>`;

function exerciseRow(e,i){
  const feel = e.feel||"적당";
  return `<div class="ex" data-i="${i}">
    <input type="checkbox" id="ck${i}" ${e.checked!==false?"checked":""} aria-label="${esc(e.name)} 완료">
    <div style="min-width:0">
      <label class="ex-name" for="ck${i}"><span class="meta" style="font-family:var(--f-mono)">${i+1}</span> ${esc(e.name)}<span class="prog ${doneCount(e)===e.setlog.length?"full":""}" id="prog${i}">${doneCount(e)}/${e.setlog.length}</span> <span class="part" style="background:${colorOf(e.part)}">${esc(e.part)}</span><span class="meta">${esc(e.equipment||"")}${e.equipment==="덤벨"?" (한 손 무게)":""}${e.rest?` · 휴식 ${e.rest}초`:""}</span><span class="time" id="t${i}"></span></label>
      <div class="ex-note">${esc(e.note)}</div>
      <div class="ex-nums">
        <label><input id="w${i}" type="number" step="0.5" min="0" value="${+e.weight||0}" aria-label="무게">kg</label>
        <label><input id="r${i}" type="number" min="1" value="${+e.reps||10}" aria-label="횟수">회</label>
        <label><input id="s${i}" type="number" min="1" max="10" value="${+e.sets||3}" aria-label="세트">세트</label>
      </div>
      <div class="setlist" aria-label="${esc(e.name)} 세트 체크">
        ${ensureSets(e).map((st,k)=>`<div class="setrow ${st.done?"done":""}">
          <span class="sn">${k+1}</span>
          <label><input data-sw="${k}" type="number" step="0.5" min="0" value="${st.w}" aria-label="${k+1}세트 무게">kg</label>
          <label><input data-sr="${k}" type="number" min="0" value="${st.r}" aria-label="${k+1}세트 횟수">회</label>
          <button type="button" class="setbtn" data-set="${i}:${k}" aria-pressed="${!!st.done}">${st.done?"✓ 완료":"완료"}</button>
        </div>`).join("")}
      </div>
      <div class="cue-row">${e.cue?`<details><summary>자세 팁</summary><p>${esc(e.cue)}</p></details>`:""}${videoLink(e.name)}</div>
      ${(e.alternatives||[]).length?`<div class="alts">기구가 사용 중이면 ${e.alternatives.map((a,j)=>`<button type="button" class="chip" data-swap="${i}:${j}">${esc(a.name)}${a.weight?` ${a.weight}kg`:""}</button>`).join("")}</div>`:""}
      <div class="row" style="justify-content:space-between;margin-top:8px">
        <div class="feel chips" data-single id="fe${i}" style="margin-top:0">
          ${["쉬움","적당","힘듦"].map(f=>`<button type="button" class="chip" data-v="${f}" aria-pressed="${f===feel}">${f}</button>`).join("")}
        </div>
        <button type="button" class="ask" data-ask="${i}">코치에게 묻기</button>
      </div>
      ${findEx(e.name)?prefBar(e.name, i):""}
    </div></div>`;
}
/* 종목 카드 아래 '이 운동은 좋아요 / 별로예요' */
function prefBar(name, i){
  const ex=findEx(name), p=((profile&&profile.prefs)||{})[ex.id];
  const cur=p?p.pref:"";
  return `<div class="prefbar" data-prefrow="${i}">이 운동은
    <button type="button" class="chip" data-p="like" aria-pressed="${cur==="like"}">좋아요</button>
    <button type="button" class="chip" data-p="dislike" aria-pressed="${cur==="dislike"}">별로예요</button>
    <span class="prefreason" ${cur?"":"hidden"} style="display:contents">
      <input maxlength="80" placeholder="이유 한 줄 (선택)" value="${esc(p&&p.reason||"")}" aria-label="${esc(name)} 이유">
      <button type="button" class="btn ghost" data-savereason>이유 저장</button>
    </span>
  </div>`;
}

/* 화면에서 고친 무게·횟수·체크·체감을 R 에 옮겨 둔다 (다시 그려도 사라지지 않게) */
function syncRoutine(){
  if(!R) return;
  R.exercises.forEach((e,i)=>{
    if(!$("#w"+i)) return;
    e.weight=+$("#w"+i).value||0; e.reps=+$("#r"+i).value||0; e.sets=Math.min(10,+$("#s"+i).value||1);
    e.checked=$("#ck"+i).checked; e.feel=pick("#fe"+i)[0]||"적당";
    const row=$(`.ex[data-i="${i}"]`);
    (e.setlog||[]).forEach((st,k)=>{
      const w=row.querySelector(`[data-sw="${k}"]`), r=row.querySelector(`[data-sr="${k}"]`);
      if(w) st.w=+w.value||0; if(r) st.r=+r.value||0;
    });
  });
}

/* ---------- 운동 중 모드: 세트 체크 + 휴식 타이머 ---------- */
function ensureSets(e){
  const n=Math.max(1,Math.min(10,+e.sets||3));
  e.setlog = e.setlog || [];
  while(e.setlog.length<n) e.setlog.push({w:+e.weight||0, r:+e.reps||10, done:false});
  if(e.setlog.length>n) e.setlog = e.setlog.slice(0,n);
  return e.setlog;
}
const doneCount = e => (e.setlog||[]).filter(s=>s.done).length;
function updateProgress(){
  if(!R) return;
  R.exercises.forEach((e,i)=>{ const p=$("#prog"+i); if(p){ p.textContent=`${doneCount(e)}/${e.setlog.length}`; p.classList.toggle("full", doneCount(e)===e.setlog.length); } });
}
let wakeLock=null, audioCtx=null;
async function keepAwake(){ try{ if(!wakeLock && navigator.wakeLock) wakeLock = await navigator.wakeLock.request("screen"); }catch(e){} }
function beep(){
  try{
    audioCtx = audioCtx || new (window.AudioContext||window.webkitAudioContext)();
    [0,0.25].forEach(t=>{ const o=audioCtx.createOscillator(), g=audioCtx.createGain();
      o.frequency.value=880; g.gain.value=.15; o.connect(g); g.connect(audioCtx.destination);
      o.start(audioCtx.currentTime+t); o.stop(audioCtx.currentTime+t+0.15); });
  }catch(e){}
  try{ navigator.vibrate && navigator.vibrate([200,100,200]); }catch(e){}
}
const rest = { end:0, timer:null, label:"" };
const fmtClock = sec => `${Math.floor(sec/60)}:${String(sec%60).padStart(2,"0")}`;
function startRest(seconds, label){
  rest.end = Date.now() + seconds*1000; rest.label = label;
  $("#restLabel").textContent = label; $("#restBar").classList.remove("end");
  $("#restBar").hidden=false; document.body.classList.add("resting");
  clearInterval(rest.timer); rest.timer=setInterval(tickRest,250); tickRest();
  try{ audioCtx = audioCtx || new (window.AudioContext||window.webkitAudioContext)(); audioCtx.resume&&audioCtx.resume(); }catch(e){}
}
function tickRest(){
  const left=Math.max(0,Math.ceil((rest.end-Date.now())/1000));
  $("#restClock").textContent = fmtClock(left);
  if(left<=0){
    clearInterval(rest.timer); beep();
    $("#restBar").classList.add("end"); $("#restLabel").textContent="휴식 끝 · 다음 세트를 시작하세요";
    setTimeout(()=>{ if(Date.now()>=rest.end){ stopRest(); } }, 6000);
  }
}
function stopRest(){ clearInterval(rest.timer); $("#restBar").hidden=true; document.body.classList.remove("resting"); }
$("#restPlus").addEventListener("click",()=>{ rest.end = Math.max(rest.end, Date.now()) + 30000; $("#restBar").classList.remove("end"); $("#restLabel").textContent=rest.label; clearInterval(rest.timer); rest.timer=setInterval(tickRest,250); tickRest(); });
$("#restSkip").addEventListener("click", stopRest);
function toggleSet(i,k){
  syncRoutine();
  const e=R.exercises[i], st=e.setlog[k];
  st.done=!st.done;
  const row=$(`.ex[data-i="${i}"]`), btn=row.querySelector(`[data-set="${i}:${k}"]`);
  btn.closest(".setrow").classList.toggle("done", st.done); btn.textContent = st.done?"✓ 완료":"완료"; btn.setAttribute("aria-pressed", st.done);
  updateProgress();
  if(!st.done) return;
  $("#ck"+i).checked=true; e.checked=true; keepAwake();
  if(!R.startedAt) R.startedAt = Date.now();   // 첫 세트를 끝낸 시각 = 운동 시작
  const nextK=e.setlog.findIndex(s=>!s.done);
  let label;
  if(nextK>=0) label=`${e.name} ${nextK+1}세트 전 휴식`;
  else { const ni=R.exercises.findIndex((x,j)=>j>i && doneCount(x)<x.setlog.length); label = ni>=0 ? `다음 종목: ${R.exercises[ni].name}` : "모든 세트를 끝냈어요"; }
  if(nextK<0 && R.exercises.every(x=>doneCount(x)===x.setlog.length)){ stopRest(); toast("모든 세트를 끝냈어요. 아래에서 기록을 저장하세요"); return; }
  startRest(e.rest || (e.type==="복합"?120:60), label);
}
function renderRows(flashIndex){
  $("#exRows").innerHTML = R.exercises.map(exerciseRow).join("");
  $("#routineTitle").textContent = routineTitle();
  updateTimes();
  if(flashIndex!=null){ const el=$(`.ex[data-i="${flashIndex}"]`); if(el){ el.classList.add("flash"); } }
}
function routineTitle(){
  const parts=[]; R.exercises.forEach(e=>{ if(!parts.includes(e.part)) parts.push(e.part); });
  return `${parts.join("·")} ${R.exercises.length}종목`;
}
function renderRoutine(){
  const ai = R.source==="ai";
  $("#routineBox").innerHTML = `<div class="card stack">
    <div class="routine-head"><p class="big" id="routineTitle"></p><span class="badge ${ai?"ai":""}">${ai?"AI 추천":"기본 규칙"}</span></div>
    ${R.situation_reply?`<p class="coach"><small>COACH</small>${esc(R.situation_reply)}</p>`:""}
    ${R.reason?`<p class="reason">${esc(R.reason)}</p>`:""}
    ${R.warmup?`<p class="note" style="margin:0">워밍업 · ${esc(R.warmup)}</p>`:""}
    ${(R.cautions||[]).length?`<ul class="warn-list">${R.cautions.map(c=>`<li>${esc(c)}</li>`).join("")}</ul>`:""}
    <p class="total-time" id="totalTime"></p>
    <p class="note" id="overTip" hidden style="margin:-8px 0 0">가용 시간을 넘어요. 세트를 줄이거나 코치에게 "시간이 부족해요"라고 물어보세요.</p>
    <div id="exRows"></div>
    <p class="note" style="margin:0">세트를 마칠 때마다 <b>완료</b>를 누르면 휴식 타이머가 시작돼요. 세트별 무게·횟수와 체감이 다음 추천에 반영돼요.</p>
    <button class="btn" id="saveRoutine">체크한 운동 기록하기</button>
  </div>`;
  renderRows();
  $("#exRows").addEventListener("input",ev=>{
    const id=ev.target.id||"", m=id.match(/^([wrs])(\d+)$/);
    if(m){
      const i=+m[2], e=R.exercises[i];
      if(m[1]==="s"){ syncRoutine(); ensureSets(e); renderRows(); setTimeout(()=>{ const el=$("#s"+i); if(el){ el.focus(); } },0); return; }
      // 계획 무게·횟수를 바꾸면 아직 안 한 세트에도 반영
      const v=+ev.target.value||0; const row=$(`.ex[data-i="${i}"]`);
      e.setlog.forEach((st,k)=>{ if(!st.done){ if(m[1]==="w") st.w=v; else st.r=v; const inp=row.querySelector(m[1]==="w"?`[data-sw="${k}"]`:`[data-sr="${k}"]`); if(inp) inp.value=v; } });
    }
    syncRoutine(); updateTimes();
  });
  $("#exRows").addEventListener("click",e=>{
    const sb=e.target.closest("[data-set]");
    if(sb){ const [i,k]=sb.dataset.set.split(":").map(Number); toggleSet(i,k); return; }
    const sw=e.target.closest("[data-swap]");
    if(sw){
      syncRoutine();
      const [i,j]=sw.dataset.swap.split(":").map(Number); const cur=R.exercises[i], alt=cur.alternatives[j];
      R.exercises[i]={...cur, setlog:null, name:alt.name, part:alt.part, weight:alt.weight, cue:alt.cue, equipment:alt.equipment, type:alt.type||cur.type, rep_range:alt.rep_range||cur.rep_range,
        note:`${cur.name} 대신 하는 종목이에요.`, alternatives:[{name:cur.name,part:cur.part,weight:cur.weight,cue:cur.cue,equipment:cur.equipment}, ...cur.alternatives.filter((_,k)=>k!==j)]};
      ensureSets(R.exercises[i]); renderRows(i); return;
    }
    const pb=e.target.closest(".prefbar [data-p], .prefbar [data-savereason]");
    if(pb){
      const row=pb.closest(".prefbar"), i=+row.dataset.prefrow, name=R.exercises[i].name;
      const input=row.querySelector("input");
      if(pb.dataset.savereason!==undefined){
        const cur=row.querySelector('[data-p][aria-pressed="true"]');
        if(cur) setPref(name, cur.dataset.p, input.value.trim());
        return;
      }
      const on = pb.getAttribute("aria-pressed")!=="true";
      setPref(name, on?pb.dataset.p:null, on?input.value.trim():"").then(()=>{ syncRoutine(); renderRows(); });
      return;
    }
    const ask=e.target.closest("[data-ask]");
    if(ask){ const ex=R.exercises[+ask.dataset.ask]; openChat(`${ex.name} 자리가 없어요. 어떻게 할까요?`); }
  });
  $("#saveRoutine").addEventListener("click", async ()=>{
    syncRoutine();
    const b=$("#saveRoutine"); b.disabled=true; let n=0; const prs=[];
    stopRest();
    for (const e of R.exercises){
      if(!e.checked) continue;
      const done=(e.setlog||[]).filter(s=>s.done && s.r>0);
      const rec={date:TODAY,name:e.name,part:e.part,weight:e.weight,reps:e.reps,sets:e.sets,feel:e.feel};
      if(done.length) rec.detail = done.map(s=>({weight:s.w, reps:s.r}));  // 세트별로 실제 한 무게·횟수
      try{ const r=await store.add(rec, true); n++; if(r&&r.pr) prs.push(r.pr); }catch(err){}
    }
    await store.load().catch(()=>{});
    await loadPlan();
    toast(n?`${n}개 종목을 기록했어요`:"저장하지 못했어요. 다시 시도해 주세요");
    if(prs.length){
      const box=document.createElement("div"); box.className="pr-banner";
      box.innerHTML = `<b>개인 최고 기록 ${prs.length}개</b><br>` + prs.map(p=>p.bodyweight
        ? `${esc(p.name)} ${p.reps}회 (이전 최고 ${p.prev}회)`
        : `${esc(p.name)} ${p.weight}kg × ${p.reps}회 · 추정 1RM ${p.e1rm}kg (이전 ${p.prev}kg)`).join("<br>");
      b.before(box);
    }
    if(n) showSummary(prs.length, await saveWorkout());
    b.textContent = n?"기록 완료":"체크한 운동 기록하기"; if(!n) b.disabled=false;
  });
}

/* ---------- 운동 끝 요약 카드 ---------- */
function workoutSummary(prCount){
  const rows = R.exercises.filter(e=>e.checked).map(e=>{
    const done=(e.setlog||[]).filter(s=>s.done && s.r>0);
    const sets = done.length ? done : Array.from({length:+e.sets||1},()=>({w:+e.weight||0, r:+e.reps||0}));
    return { name:e.name, part:e.part, sets:sets.length,
             reps:sets.reduce((a,s)=>a+s.r,0), volume:sets.reduce((a,s)=>a+s.w*s.r,0) };
  });
  const parts=[]; rows.forEach(r=>{ if(!parts.includes(r.part)) parts.push(r.part); });
  const minutes = R.startedAt ? Math.max(1, Math.round((Date.now()-R.startedAt)/60000)) : null;
  const w = plan && plan.week;
  return { rows, parts, minutes, prCount,
    sets: rows.reduce((a,r)=>a+r.sets,0), reps: rows.reduce((a,r)=>a+r.reps,0),
    volume: Math.round(rows.reduce((a,r)=>a+r.volume,0)),
    week: w ? {done:w.done.length, planned:w.planned} : null,
    next: plan && plan.today ? plan.today.name : "" };
}
function summaryText(s){
  return [`오늘루틴 · ${TODAY}`,
    `${s.parts.join("·")} ${s.rows.length}종목 ${s.sets}세트${s.minutes?` · ${s.minutes}분`:""}`,
    ...s.rows.map(r=>`- ${r.name} ${r.sets}세트${r.volume?` (${Math.round(r.volume).toLocaleString()}kg)`:` (${r.reps}회)`}`),
    `총 볼륨 ${s.volume.toLocaleString()}kg`,
    s.week?`이번 주 ${s.week.done}/${s.week.planned}회`:""].filter(Boolean).join("\n");
}
/* 루틴 기록 시 한 번: 예상 시간(1배속 기준)과 실제 걸린 시간을 서버에 남긴다 → 내 운동 속도 계산에 쓰임 */
function plannedVsActual(){
  if(!R.startedAt) return {planned:null, actual:null};
  // 실제 시간은 '첫 세트 완료'부터 재니까, 예상 시간에서도 워밍업과 첫 종목의 준비·첫 세트를 뺀다
  let planned=0, first=true;
  R.exercises.forEach(e=>{
    const done=doneCount(e); if(!e.checked || !done) return;
    planned += estMinutes({...e, sets:done}, 1);
    if(first){ const one=estMinutes({...e, sets:1, rest:0}, 1); planned -= one; first=false; }
  });
  return {planned:Math.round(planned*10)/10, actual:Math.round((Date.now()-R.startedAt)/6000)/10};
}
function doneTitle(){
  const done=R.exercises.filter(e=>e.checked), parts=[];
  done.forEach(e=>{ if(!parts.includes(e.part)) parts.push(e.part); });
  return `${parts.join("·")} ${done.length}종목`;
}
async function saveWorkout(){
  const t=plannedVsActual();
  try{
    const r = await api("/api/workouts",{method:"POST",body:JSON.stringify({date:TODAY, title:doneTitle(), planned_minutes:t.planned, actual_minutes:t.actual})});
    return r.id;
  }catch(e){ return null; }
}
const REVIEW_TAGS = ["좋았어요","너무 힘들었어요","너무 쉬웠어요","시간이 부족했어요","지루했어요","기구가 붐볐어요"];
function reviewForm(){
  return `<div class="sum-rate" id="sumRate">
    <p class="label" style="margin:0">오늘 루틴은 어땠어요?</p>
    <div class="stars" role="radiogroup" aria-label="별점">${[1,2,3,4,5].map(n=>`<button type="button" role="radio" aria-checked="false" data-star="${n}" aria-label="${n}점">★</button>`).join("")}</div>
    <div class="chips" id="rateTags" data-manual>${REVIEW_TAGS.map(t=>`<button type="button" class="chip" data-v="${t}" aria-pressed="false">${t}</button>`).join("")}</div>
    <input id="rateComment" maxlength="120" placeholder="한 줄 평 (선택) 예) 로우 기구 대기가 길었어요">
    <button type="button" class="btn ghost" id="rateSave" disabled>평가 저장</button>
    <p class="note" style="margin:0">평가는 다음 추천에 반영돼요. 예를 들어 '너무 힘들었어요'를 고르면 다음에는 무게를 조금 낮춰요.</p>
  </div>`;
}
function bindReview(box, workoutId){
  let rating=0;
  const stars=[...box.querySelectorAll("[data-star]")];
  const paint=()=>stars.forEach(b=>{ const on=+b.dataset.star<=rating; b.classList.toggle("on",on); b.setAttribute("aria-checked", +b.dataset.star===rating); });
  stars.forEach(b=>b.addEventListener("click",()=>{ rating=+b.dataset.star; paint(); $("#rateSave").disabled=false; }));
  $("#rateTags").addEventListener("click",e=>{ const c=e.target.closest(".chip"); if(c) c.setAttribute("aria-pressed", c.getAttribute("aria-pressed")!=="true"); });
  $("#rateSave").addEventListener("click", async ()=>{
    const tags=[...box.querySelectorAll('#rateTags [aria-pressed="true"]')].map(c=>c.dataset.v);
    try{
      await api(`/api/workouts/${workoutId}/rating`,{method:"POST",body:JSON.stringify({rating, tags, comment:$("#rateComment").value.trim()})});
      $("#sumRate").innerHTML = `<p class="note" style="margin:0">평가를 저장했어요 (${"★".repeat(rating)}${"☆".repeat(5-rating)}${tags.length?` · ${esc(tags.join(", "))}`:""}). 다음 추천에 반영할게요.</p>`;
    }catch(e){ toast(e.message||"저장하지 못했어요"); }
  });
}
function showSummary(prCount, workoutId){
  const s=workoutSummary(prCount);
  const old=$("#summaryCard"); if(old) old.remove();
  const box=document.createElement("div"); box.id="summaryCard"; box.className="summary-card";
  box.innerHTML = `<div class="sum-head"><small>오늘 운동 끝</small><b>${esc(fmtDate(TODAY))}</b></div>
    <p class="sum-title">${esc(s.parts.join("·"))} ${s.rows.length}종목</p>
    <div class="sum-stats">
      <div><b>${s.minutes??"–"}</b><span>${s.minutes?"분":"시간 기록 없음"}</span></div>
      <div><b>${s.sets}</b><span>세트</span></div>
      <div><b>${s.volume.toLocaleString()}</b><span>kg 볼륨</span></div>
      <div><b>${s.prCount}</b><span>최고 기록</span></div>
    </div>
    <ul class="sum-list">${s.rows.map(r=>`<li><span class="part" style="background:${colorOf(r.part)}">${esc(r.part)}</span> ${esc(r.name)} <span class="meta">${r.sets}세트 · ${r.volume?`${Math.round(r.volume).toLocaleString()}kg`:`${r.reps}회`}</span></li>`).join("")}</ul>
    ${s.week?`<div class="sum-week"><div class="sum-bar"><i style="width:${Math.min(100,Math.round(s.week.done/s.week.planned*100))}%"></i></div>
      <span>이번 주 ${s.week.done}/${s.week.planned}회${s.week.done>=s.week.planned?" · 목표 달성":""}${s.next?` · 다음 차례 ${esc(s.next)}`:""}</span></div>`:""}
    <button type="button" class="btn ghost" id="copySummary">요약 복사하기</button>
    ${workoutId?reviewForm():""}`;
  $("#saveRoutine").after(box);
  if(workoutId) bindReview(box, workoutId);
  $("#copySummary").addEventListener("click", async ()=>{
    try{ await navigator.clipboard.writeText(summaryText(s)); toast("요약을 복사했어요"); }
    catch(e){ toast("복사하지 못했어요. 화면을 캡처해 주세요"); }
  });
  box.scrollIntoView({behavior:"smooth", block:"center"});
}

/* ---------- 주간 분할 ---------- */
let plan = null;
async function loadPlan(){
  try{ plan = await api("/api/split"); }catch(e){ return; }
  const t=plan.today;
  $("#splitHint").innerHTML = `<span>오늘 차례</span> <b>${esc(t.name)}</b> <span class="meta">${t.parts.join("·")}</span>
    <button type="button" class="btn ghost" id="useSplit">이 부위로 고르기</button><p class="note">${esc(t.reason)} (${esc(t.type)} 분할)</p>`;
  $("#splitHint").hidden=false;
  $("#useSplit").addEventListener("click",()=>{ document.querySelectorAll("#partChips .chip").forEach(c=>c.setAttribute("aria-pressed", t.parts.includes(c.dataset.v))); });
  renderPlan();
}
function renderPlan(){
  if(!plan) return;
  const w=plan.week, idx=plan.today.index;
  $("#planType").textContent = `${w.type} 분할 · 주 ${w.planned}회 목표`;
  $("#planDays").innerHTML = w.plan.map((d,k)=>{
    const did=w.done.filter(x=>x.parts.some(p=>d.parts.includes(p)) && x.parts.filter(p=>d.parts.includes(p)).length>=Math.min(2,d.parts.length));
    return `<div class="plan-day ${k===idx?"next":""} ${did.length?"done":""}"><b>${esc(d.name)}</b><span class="meta">${d.parts.join("·")}</span>
      <span class="meta">${did.length?`이번 주 ${did.length}번 (${did.map(x=>fmtDate(x.date)).join(", ")})`:(k===idx?"오늘 차례":"아직")}</span></div>`; }).join("");
  const n=w.done.length;
  $("#planNote").textContent = `이번 주 ${n}/${w.planned}회 운동했어요.` + (n>=w.planned ? " 목표를 채웠어요." : ` 목표까지 ${w.planned-n}회 남았어요.`);
}

/* ---------- 코치 챗봇 ---------- */
const chatHistory = [];
const QUICK = ["무게가 너무 무거워요","시간이 15분 줄었어요","세트 사이에 얼마나 쉬어요?","이 순서로 하면 되나요?"];
$("#chatQuick").innerHTML = QUICK.map(q=>`<button type="button" class="chip">${q}</button>`).join("");
$("#chatQuick").hidden = true;
$("#chatQuick").addEventListener("click",e=>{ const c=e.target.closest(".chip"); if(c && R) sendChat(c.textContent); });

function chatReady(isNew){
  $("#chatInput").disabled=false; $("#chatSend").disabled=false; $("#chatQuick").hidden=false;
  $("#chatEmpty").hidden=true; $("#chatFab").hidden=false;
  addMsg("coach", isNew ? `새 루틴(${routineTitle()})을 받았어요. 이제 이 루틴 기준으로 답할게요.` : `오늘은 ${routineTitle()} 루틴이에요. 기구 자리가 없거나 무게가 맞지 않으면 물어봐 주세요.`);
}
function addMsg(role, text, extra){
  const el=document.createElement("div");
  el.className="msg "+(role==="user"?"me":"bot");
  el.textContent=text;
  if(extra) el.append(extra);
  $("#chatLog").append(el); $("#chatLog").scrollTop=$("#chatLog").scrollHeight;
  if(role!=="system") chatHistory.push({role, text});
  return el;
}
function openChat(prefill){
  const input=$("#chatInput"); input.value=prefill||"";
  $("#chat").scrollIntoView({behavior: matchMedia("(prefers-reduced-motion: reduce)").matches?"auto":"smooth", block:"start"});
  setTimeout(()=>input.focus({preventScroll:true}),300);
}
$("#chatFab").addEventListener("click",()=>openChat(""));
if("IntersectionObserver" in window){
  new IntersectionObserver(([en])=>{ $("#chatFab").classList.toggle("off", en.isIntersecting); $("#chatFab").style.visibility = en.isIntersecting?"hidden":"visible"; }).observe($("#chat"));
}
$("#chatForm").addEventListener("submit",e=>{ e.preventDefault(); const q=$("#chatInput").value.trim(); if(q) sendChat(q); });

async function sendChat(q){
  if(!R) return;
  syncRoutine();
  $("#chatInput").value=""; $("#chatSend").disabled=true;
  addMsg("user", q);
  const typing=document.createElement("p"); typing.className="typing"; typing.textContent="코치가 답하는 중이에요..."; $("#chatLog").append(typing);
  try{
    const res = await api("/api/chat",{method:"POST",body:JSON.stringify({
      message:q, history:chatHistory.slice(0,-1).slice(-8), opt:lastOpt,
      routine:R.exercises.map(e=>({name:e.name,part:e.part,weight:e.weight,reps:e.reps,sets:e.sets,note:e.note}))
    })});
    typing.remove();
    const extra=document.createElement("div");
    if((res.actions||[]).length){
      const acts=document.createElement("div"); acts.className="acts";
      res.actions.forEach(a=>{
        const b=document.createElement("button"); b.type="button"; b.textContent=a.label;
        b.addEventListener("click",()=>{ if(applyAction(a)){ b.disabled=true; b.textContent="적용함 · "+a.label; } });
        acts.append(b);
      });
      extra.append(acts);
    }
    if(res.note){ const s=document.createElement("span"); s.className="sub"; s.textContent=res.note; extra.append(s); }
    $("#chatBadge").hidden=false; $("#chatBadge").textContent = res.source==="ai"?"AI":"기본 규칙"; $("#chatBadge").classList.toggle("ai", res.source==="ai");
    addMsg("coach", res.reply, extra);
  }catch(e){
    typing.remove(); addMsg("system","답을 받지 못했어요. 서버가 켜져 있는지 확인해 주세요.");
  }
  $("#chatSend").disabled=false;
}

/* 챗봇이 제안한 변경을 루틴에 적용 */
function applyAction(a){
  syncRoutine();
  if(a.type==="exclude"){ setExcluded(a.target, true); return true; }
  if(a.type==="add"){
    if(R.exercises.some(e=>e.name===a.exercise.name)){ toast("이미 루틴에 있는 종목이에요"); return false; }
    const ne={...a.exercise, checked:true, feel:"적당"}; ensureSets(ne); R.exercises.push(ne); renderRows(R.exercises.length-1);
    toast(`${eul(a.exercise.name)} 루틴 맨 뒤에 넣었어요`); return true;
  }
  const i = R.exercises.findIndex(e=>e.name===a.target);
  if(i<0){ toast(`${iga(a.target)} 이미 루틴에 없어요`); return false; }
  if(a.type==="replace"){
    if(R.exercises.some(e=>e.name===a.exercise.name)){ toast("이미 루틴에 있는 종목이에요"); return false; }
    R.exercises[i] = {...a.exercise, checked:true, feel:"적당"}; ensureSets(R.exercises[i]); renderRows(i);
    toast(`${eul(a.target)} ${ro(a.exercise.name)} 바꿨어요`);
  } else if(a.type==="move_last"){
    const [ex]=R.exercises.splice(i,1); R.exercises.push(ex); renderRows(R.exercises.length-1);
    toast(`${eul(a.target)} 맨 뒤로 옮겼어요`);
  } else if(a.type==="remove"){
    R.exercises.splice(i,1); renderRows(); toast(`오늘 루틴에서 ${eul(a.target)} 뺐어요`);
  } else if(a.type==="exclude"){
    setExcluded(a.target, true);
    return true;
  } else if(a.type==="set_weight"){
    R.exercises[i].weight=a.weight; R.exercises[i].setlog.forEach(st=>{ if(!st.done) st.w=a.weight; }); renderRows(i); toast(`${a.target} 무게를 ${a.weight}kg으로 바꿨어요`);
  }
  return true;
}

/* ---------- 기록 ---------- */
function onLogExercise(name){
  const ex=findEx(name), last=lastOf(store.logs, ex?ex.name:name);
  $("#fInfo").innerHTML = ex ? `${esc(`${ex.part} · ${ex.area} · ${ex.equipment} · 권장 ${ex.rep_range}회${last?` · 지난 기록 ${last.weight}kg × ${last.reps}`:""}`)} · ${videoLink(ex.name)}` : "";
  if(last){ $("#fW").value=last.weight; $("#fR").value=last.reps; $("#fS").value=last.sets; }
}
$("#logForm").addEventListener("submit", async e=>{
  e.preventDefault();
  const name=selectedName("fName"); if(!name){ toast("종목을 골라 주세요"); return; }
  try{
    await store.add({date:$("#fDate").value||TODAY,name,weight:+$("#fW").value||0,reps:+$("#fR").value||0,sets:+$("#fS").value||1,feel:pick("#feelChips")[0]||"적당"});
    toast("기록했어요");
  }catch(err){ toast(err.message||"저장하지 못했어요"); }
});
function renderLogs(){
  const logs=store.view().slice().sort((a,b)=>b.date.localeCompare(a.date)||b.createdAt-a.createdAt);
  if(!logs.length){ $("#logList").innerHTML=`<div class="banner">아직 기록이 없어요. 위에서 첫 운동을 기록하거나, <b>오늘 루틴</b> 탭에서 AI 루틴을 받아 운동한 뒤 기록해 보세요.</div>`; return; }
  const by={}; logs.forEach(l=>(by[l.date]=by[l.date]||[]).push(l));
  $("#logList").innerHTML = Object.keys(by).map(d=>{
    const dd=new Date(d+"T00:00:00"); const vol=by[d].reduce((s,l)=>s+(l.detail?l.detail.reduce((a,x)=>a+x.weight*x.reps,0):l.weight*l.reps*l.sets),0);
    return `<div class="day"><div class="day-h"><span>${d.replace(/-/g,".")} (${DOW[dd.getDay()]})</span><span>총 볼륨 ${vol.toLocaleString()}kg</span></div>
    ${by[d].map(l=>`<div class="log"><div class="nm"><span class="part" style="background:${colorOf(l.part)}">${esc(l.part)}</span>${esc(l.name)} <span class="fe">${esc(l.feel)}</span></div>
      <div class="num">${l.weight}kg × ${l.reps} × ${l.sets}</div>
      <button class="del" data-id="${esc(l.id)}" aria-label="삭제" title="삭제">✕</button>
      ${l.detail?`<div class="detail">세트별 ${l.detail.map(x=>`${x.weight}×${x.reps}`).join(" · ")}</div>`:""}</div>`).join("")}</div>`;
  }).join("");
}
$("#logList").addEventListener("click", async e=>{
  const b=e.target.closest(".del"); if(!b) return;
  if (b.dataset.armed){ try{ await store.remove(b.dataset.id); toast("삭제했어요"); }catch(err){ toast("삭제하지 못했어요"); } }
  else { b.dataset.armed="1"; b.textContent="삭제?"; b.style.color="var(--bad)"; setTimeout(()=>{ if(b.isConnected){ delete b.dataset.armed; b.textContent="✕"; b.style.color=""; } },2500); }
});

/* ---------- 주간 ---------- */
function renderWeek(){
  const logs=store.view(); const w=recentSummary(logs,7);
  const dates=new Set(w.map(l=>l.date));
  $("#weekDays").innerHTML = [...Array(7)].map((_,i)=>{ const d=addDays(TODAY,i-6); const dd=new Date(d+"T00:00:00");
    return `<div class="wd ${dates.has(d)?"on":""} ${d===TODAY?"today":""}"><i>${dd.getDate()}</i>${DOW[dd.getDay()]}</div>`; }).join("");
  const sets={}; PARTS.forEach(p=>sets[p.k]=0); w.forEach(l=>{ if(l.part in sets) sets[l.part]+=l.sets; });
  const max=Math.max(10,...Object.values(sets));
  $("#partBars").innerHTML = PARTS.map(p=>`<div class="bar ${sets[p.k]<6?"low":""}"><span>${p.k}</span><div class="track"><div class="fill" style="width:${sets[p.k]/max*100}%;background:${p.c}"></div></div><span class="v">${sets[p.k]}세트</span></div>`).join("");
  const vol=w.reduce((s,l)=>s+l.weight*l.reps*l.sets,0);
  $("#weekStats").innerHTML = [[dates.size+"일","운동한 날 (최근 7일)"],[w.reduce((s,l)=>s+l.sets,0),"총 세트"],[(vol/1000).toFixed(1)+"t","총 볼륨"]]
    .map(([n,k])=>`<div class="card stat"><div class="n">${n}</div><div class="k">${k}</div></div>`).join("");
  loadGrowth(); renderPlan();
}
let growth=null;
async function loadGrowth(){
  try{ growth = await api("/api/progress"); }catch(e){ return; }
  const names=Object.keys(growth.series).sort((a,b)=>growth.series[b].length-growth.series[a].length);
  const sel=$("#trendSel"), cur=sel.value;
  sel.innerHTML=names.map(n=>`<option>${esc(n)}</option>`).join(""); if(names.includes(cur)) sel.value=cur;
  renderTrend();
  $("#prList").innerHTML = growth.prs.length ? growth.prs.slice(0,8).map(p=>`<div class="list-item"><span>${esc(p.name)} <span class="meta">${fmtDate(p.date)}</span></span>
    <span class="num">${p.bodyweight?`${p.reps}회`:`${p.weight}kg×${p.reps} · 1RM ${p.e1rm}kg`}</span></div>`).join("") : `<span class="note">최근 30일 안에 세운 기록이 없어요. 같은 종목을 꾸준히 기록하면 여기에 보여요.</span>`;
  $("#plateauList").innerHTML = growth.plateaus.length ? growth.plateaus.map(p=>`<div class="list-item"><span>${esc(p.name)}</span>
    <span class="meta">${p.hard?"마지막이 힘들었어요 · 무게를 10% 낮추고 횟수를 늘려 보세요":"반복 수나 비슷한 종목으로 변화를 줘 보세요"}</span></div>`).join("") : `<span class="note">정체된 종목이 없어요.</span>`;
  $("#deloadBox").hidden = !growth.deload; if(growth.deload) $("#deloadBox").textContent = "쉬어 가는 주 권장 · " + growth.deload.message;
}
function renderTrend(){
  const name=$("#trendSel").value, metric=pick("#trendMetric")[0]||"e1rm";
  const raw=(growth&&growth.series[name])||[];
  const bw = raw.length && raw.every(p=>p.bodyweight);
  const pts=raw.map(p=>[p.date, bw ? p.reps : (metric==="e1rm"?p.e1rm:p.weight)]);
  const unit = bw ? "회" : "kg";
  if(pts.length<2){ $("#trendChart").innerHTML=`<p class="note" style="margin:0">${pts.length?"기록이 2번 이상 쌓이면 변화가 보여요.":"아직 기록이 없어요."}</p>`; return; }
  const W=560,H=150,pl=36,pr=12,pt=12,pb=24;
  const vs=pts.map(p=>p[1]); let lo=Math.min(...vs), hi=Math.max(...vs); if(lo===hi){lo-=5;hi+=5;} const pad=(hi-lo)*.15; lo=Math.max(0,lo-pad); hi+=pad;
  const x=i=>pl+i*(W-pl-pr)/(pts.length-1), y=v=>pt+(hi-v)/(hi-lo)*(H-pt-pb);
  const line=pts.map((p,i)=>`${i?"L":"M"}${x(i).toFixed(1)},${y(p[1]).toFixed(1)}`).join("");
  const ticks=[lo,(lo+hi)/2,hi];
  const last=pts.length-1;
  $("#trendChart").innerHTML = `<div style="overflow-x:auto"><svg viewBox="0 0 ${W} ${H}" width="100%" style="min-width:300px;display:block" role="img" aria-label="${esc(name)} 성장 그래프">
    ${ticks.map(t=>`<line x1="${pl}" x2="${W-pr}" y1="${y(t)}" y2="${y(t)}" stroke="var(--line)" stroke-width="1"/><text x="${pl-6}" y="${y(t)+3}" text-anchor="end">${Math.round(t)}</text>`).join("")}
    <path d="${line} L${x(last)},${H-pb} L${x(0)},${H-pb}Z" fill="var(--accent)" fill-opacity=".12"/>
    <path d="${line}" fill="none" stroke="var(--accent)" stroke-width="2"/>
    ${pts.map((p,i)=>`<circle cx="${x(i)}" cy="${y(p[1])}" r="${i===last?4.5:2.5}" fill="${i===last?"var(--fg)":"var(--accent)"}"/>`).join("")}
    <text x="${x(0)}" y="${H-6}">${pts[0][0].slice(5).replace("-",".")}</text>
    <text x="${x(last)}" y="${H-6}" text-anchor="end">${pts[last][0].slice(5).replace("-",".")}</text>
    <text x="${x(last)-8}" y="${y(pts[last][1])-9}" text-anchor="end" style="fill:var(--fg)">${pts[last][1]}${unit}</text>
  </svg></div>`;
}
$("#trendMetric").addEventListener("click",()=>setTimeout(renderTrend,0));
$("#trendSel").addEventListener("change",renderTrend);

/* ---------- 루틴 평가와 운동 속도 ---------- */
async function loadReviews(){
  let d; try{ d = await api("/api/workouts"); }catch(e){ return; }
  const r=d.ratings;
  $("#reviewAvg").textContent = r.count ? `평균 ★ ${r.average} · ${r.count}번 평가` : "";
  const timed=d.workouts.filter(w=>w.planned_minutes>=10 && w.actual_minutes>=5).length;
  $("#paceNote").innerHTML = d.pace!==1
    ? `내 운동 속도는 예상 시간의 <b>${d.pace}배</b>예요. ${d.pace>1?"쉬는 시간이 길거나 기구를 기다리는 편이라":"예상보다 빨리 끝내는 편이라"} 루틴 길이를 여기에 맞춰 짜요.`
    : (timed<2 ? `세트를 체크하며 운동하고 기록하면 실제 걸린 시간을 재요. 2번 이상 쌓이면 루틴 길이를 내 속도에 맞춰요. (지금 ${timed}번)` : "실제 걸린 시간이 예상과 거의 같아요.");
  $("#reviewTags").innerHTML = r.tags.map(([t,n])=>`<span class="chip" style="cursor:default">${esc(t)} ${n}</span>`).join("");
  $("#reviewList").innerHTML = r.recent.length ? r.recent.map(w=>`<li><span class="meta">${fmtDate(w.date)}</span> ${esc(w.title||"")} <b class="stars-txt">${"★".repeat(w.rating)}${"☆".repeat(5-w.rating)}</b>${w.comment?`<br><span class="note">"${esc(w.comment)}"</span>`:""}</li>`).join("")
    : `<li class="note">운동을 기록한 뒤 요약 카드에서 별점을 남기면 여기에 모여요.</li>`;
}
async function loadAiUsage(){
  try{ const m=await api("/api/auth/me"); const a=m.ai;
    $("#aiUsage").textContent = `오늘 AI 사용 ${a.used}/${a.limit}회 · 다 쓰면 기본 규칙으로 추천하고, 자정에 다시 채워져요.`;
  }catch(e){}
}

/* ---------- AI 주간 피드백 ---------- */
$("#weekAiBtn").addEventListener("click", async ()=>{
  const b=$("#weekAiBtn"); const out=$("#weekAi"); b.disabled=true; out.textContent="기록을 읽는 중이에요...";
  try{ const r = await api("/api/feedback",{method:"POST"}); out.textContent = r.text; }
  catch(e){ out.textContent="피드백을 받지 못했어요. 서버가 켜져 있는지 확인해 주세요."; }
  b.disabled=false; b.textContent="다시 받기";
});

/* ---------- 내 정보 탭 ---------- */
function renderMe(){
  $("#meProfile").innerHTML = profileForm("me", profile);
  renderBmi(); renderExcluded(); renderPrefs(); renderBody();
  $("#meUser").textContent = me ? me.username : "";
}
/* ---------- 내 몸 상태 ---------- */
const BODY_STATES = ["괜찮음","조심","아픔"];
const NUDGE_DAYS = 14;
function bodyOf(p){
  const b = {...((p&&p.body)||{})};
  ((p&&p.injuries)||[]).forEach(a=>{ if(!b[a]) b[a]={status:"조심",note:"",updated:null}; });
  return b;
}
const fmtDate = d => d ? d.slice(5).replace("-","/") : "";
function painDislikes(area){
  return Object.entries((profile&&profile.prefs)||{}).filter(([,p])=>p.pref==="dislike" && p.analysis && p.analysis.category==="통증·불편" && p.analysis.pain_area===area)
    .map(([id])=>(EXERCISES.find(e=>e.id===id)||{}).name).filter(Boolean);
}
function renderBody(){
  const body=bodyOf(profile);
  $("#bodyRows").innerHTML = PAIN_AREAS.map(area=>{
    const v=body[area]||{status:"괜찮음",note:"",updated:null}, st=v.status||"괜찮음";
    const rel=painDislikes(area);
    return `<div class="body-row" data-area="${area}">
      <span class="area">${area}</span>
      <span class="seg" role="group" aria-label="${area} 상태">${BODY_STATES.map(s=>`<button type="button" data-s="${s}" aria-pressed="${s===st}">${s}</button>`).join("")}</span>
      <span class="when">${v.updated?`${fmtDate(v.updated)} 기록`:""}</span>
      ${st!=="괜찮음"?`<div class="memo"><input maxlength="80" value="${esc(v.note||"")}" placeholder="어떤 상태인지 한 줄 (선택) 예) 오래 앉으면 뻐근해요" aria-label="${area} 메모"><button type="button" class="btn ghost" data-memo>메모 저장</button></div>`:""}
      ${rel.length?`<div class="related">${st==="괜찮음"?"좋아졌다면 다시 추천받을 수 있어요:":"이 부위 통증 때문에 뺀 종목:"} ${rel.map(n=>`<button type="button" class="chip" data-unpain="${esc(n)}">${esc(n)} 다시 추천</button>`).join("")}</div>`:""}
    </div>`;
  }).join("");
  const log=((profile&&profile.body_log)||[]).slice().reverse();
  $("#bodyLog").innerHTML = log.length ? log.slice(0,15).map(l=>`<li>${fmtDate(l.date)} <b>${l.area}</b> ${l.from===l.to?`메모 수정`:`${l.from} → ${l.to}`}${l.note?` · ${esc(l.note)}`:""}</li>`).join("") : "<li>아직 없어요.</li>";
  const dates=Object.values(body).map(v=>v.updated).filter(Boolean).sort();
  $("#bodyUpdated").textContent = dates.length ? `마지막 수정 ${fmtDate(dates[dates.length-1])}` : "";
  renderNudge();
}
async function setBody(area, status, note){
  try{
    const r = await api("/api/profile/body",{method:"POST",body:JSON.stringify({area,status,note})});
    profile = r.profile; renderBody();
    toast(status==="괜찮음" ? `${area} 상태를 '괜찮음'으로 바꿨어요. 다음 추천부터 반영돼요` : `${area}: ${status}로 저장했어요`);
  }catch(e){ if(e.status!==401) toast(e.message); }
}
$("#bodyRows").addEventListener("click",e=>{
  const row=e.target.closest(".body-row"); if(!row) return;
  const area=row.dataset.area, seg=e.target.closest("[data-s]");
  const memo=row.querySelector(".memo input");
  if(seg){ if(seg.getAttribute("aria-pressed")!=="true") setBody(area, seg.dataset.s, seg.dataset.s==="괜찮음"?"":(memo?memo.value.trim():"")); return; }
  if(e.target.closest("[data-memo]")){ const cur=row.querySelector('[data-s][aria-pressed="true"]').dataset.s; setBody(area, cur, memo.value.trim()); return; }
  const un=e.target.closest("[data-unpain]"); if(un){ setPref(un.dataset.unpain,null,"").then(renderBody); }
});
/* 오늘 탭: 오래된 '조심/아픔' 상태 다시 확인 */
function renderNudge(){
  const box=$("#bodyNudge"); if(!box) return;
  const old=Object.entries(bodyOf(profile)).filter(([,v])=>v.status!=="괜찮음" && (!v.updated || (new Date(TODAY)-new Date(v.updated))/864e5 >= NUDGE_DAYS));
  if(!old.length){ box.hidden=true; return; }
  const [area,v]=old[0];
  const ago = v.updated ? `${Math.round((new Date(TODAY)-new Date(v.updated))/864e5)}일 전에` : "예전에";
  box.innerHTML = `<span>${ago} <b>${area}</b> 상태를 '${v.status}'으로 적었어요. 지금은 어떤가요?</span>
    <button type="button" class="btn ghost" data-nudge="괜찮음">괜찮아졌어요</button>
    <button type="button" class="btn ghost" data-nudge="${v.status}">아직 ${v.status==="아픔"?"아파요":"조심해야 해요"}</button>`;
  box.dataset.area=area; box.hidden=false;
}
$("#bodyNudge").addEventListener("click",e=>{ const b=e.target.closest("[data-nudge]"); if(b) setBody($("#bodyNudge").dataset.area, b.dataset.nudge, ""); });

/* 운동 선호 */
async function setPref(name, pref, reason, quiet){
  try{
    profile = await api("/api/profile/prefs",{method:"POST",body:JSON.stringify({name,pref,reason})});
    renderPrefs();
    if(!quiet){
      const a=(((profile.prefs||{})[findEx(name).id])||{}).analysis;
      toast(!pref ? `${name} 선호를 지웠어요` : a ? `저장했어요 · 이유 분석: ${a.category}` : `${name}: ${pref==="like"?"좋아요":"별로예요"}로 저장했어요`);
    }
  }catch(e){ if(e.status!==401) toast(e.message); }
}
function renderPrefs(){
  const prefs=(profile&&profile.prefs)||{};
  const item=([id,p])=>{ const ex=EXERCISES.find(e=>e.id===id); if(!ex) return "";
    const a=p.analysis;
    return `<div class="pref-item"><span>${esc(ex.name)} <span class="meta">${ex.part}</span></span>
      ${p.reason?`<span class="why">${a?`<span class="cat">${esc(a.category)}</span>`:""}${esc(p.reason)}</span>`:""}
      <button class="del" data-unpref="${esc(ex.name)}" aria-label="${esc(ex.name)} 선호 지우기">✕</button></div>`; };
  const ent=Object.entries(prefs);
  $("#likeList").innerHTML = ent.filter(([,p])=>p.pref==="like").map(item).join("") || `<span class="note">아직 없어요.</span>`;
  $("#dislikeList").innerHTML = ent.filter(([,p])=>p.pref==="dislike").map(item).join("") || `<span class="note">아직 없어요.</span>`;
  if(typeof renderBody==="function" && $("#bodyRows")) renderBody();
}
document.addEventListener("click",e=>{ const b=e.target.closest("[data-unpref]"); if(b) setPref(b.dataset.unpref,null,""); });
$("#prefSave").addEventListener("click", async ()=>{
  const name=selectedName("prefName"); if(!name){ toast("종목을 골라 주세요"); return; }
  const b=$("#prefSave"); b.disabled=true; b.textContent="저장 중...";
  await setPref(name, pick("#prefPick")[0]||"like", $("#prefReason").value.trim());
  $("#prefReason").value=""; $("#prefName").value=""; b.disabled=false; b.textContent="저장";
});

/* 계정 */
$("#logoutBtn").addEventListener("click", async ()=>{ await api("/api/auth/logout",{method:"POST"}).catch(()=>{}); location.reload(); });
$("#pwSave").addEventListener("click", async ()=>{
  try{ await api("/api/auth/password",{method:"POST",body:JSON.stringify({old:$("#pwOld").value,new:$("#pwNew").value})});
    $("#pwOld").value=""; $("#pwNew").value=""; toast("비밀번호를 바꿨어요"); }
  catch(e){ toast(e.message); }
});
$("#delAcct").addEventListener("click", e=>armButton(e.currentTarget,"한 번 더 누르면 탈퇴해요", async ()=>{
  try{ await api("/api/auth/delete",{method:"POST",body:JSON.stringify({password:$("#delPw").value})}); location.reload(); }
  catch(err){ toast(err.message); }
}));

/* 추천하지 않는 종목 */
async function setExcluded(name, on){
  try{
    profile = await api("/api/profile/excluded",{method:"POST",body:JSON.stringify({name,on})});
    renderExcluded();
    toast(on ? `앞으로 ${eul(name)} 추천하지 않아요` : `${eul(name)} 다시 추천해요`);
  }catch(e){ toast(e.message); }
}
function renderExcluded(){
  const ids = (profile&&profile.excluded)||[];
  const names = ids.map(id=>(EXERCISES.find(e=>e.id===id)||{}).name).filter(Boolean);
  $("#excludedList").innerHTML = names.length
    ? names.map(n=>`<button type="button" class="chip" data-unex="${esc(n)}" title="다시 추천받기">${esc(n)} ✕</button>`).join("")
    : `<span class="note">아직 없어요.</span>`;
}
$("#excludedList").addEventListener("click",e=>{ const b=e.target.closest("[data-unex]"); if(b) setExcluded(b.dataset.unex,false); });
$("#exclAdd").addEventListener("click",()=>{ const n=selectedName("exclName"); if(!n){ toast("종목을 골라 주세요"); return; } setExcluded(n,true); $("#exclName").value=""; });
function renderBmi(){
  if(!profile||!profile.height||!profile.weight){ $("#bmi").textContent=""; return; }
  const bmi = profile.weight/((profile.height/100)**2);
  $("#bmi").textContent = `BMI ${bmi.toFixed(1)}`;
}
$("#meSave").addEventListener("click", async ()=>{
  try{ profile = await api("/api/profile",{method:"PUT",body:JSON.stringify(readProfile("me"))}); renderBmi(); renderWeek(); loadPlan(); toast("저장했어요. 다음 추천부터 반영돼요"); }
  catch(e){ toast(e.message); }
});
$("#showGuide").addEventListener("click", ()=>{ startOnboarding(); });
$("#clearAll").addEventListener("click", e=>armButton(e.currentTarget,"한 번 더 누르면 모두 지워요", async ()=>{
  try{ await store.clear(); toast("모든 운동 기록을 지웠어요"); }catch(err){ toast("지우지 못했어요"); }
}));

/* ---------- 시작 ---------- */
$("#todayLabel").textContent = TODAY.replace(/-/g,".")+" "+DOW[new Date().getDay()]+"요일";
$("#fDate").value = TODAY; $("#fDate").max = TODAY; $("#obDate").max = TODAY; setObDate(7);
store.listeners.push(()=>{ renderLogs(); renderWeek(); $("#dataCount").textContent=`저장된 운동 기록 ${store.logs.length}개`; });

/* ---------- 로그인 화면 ---------- */
let me = null;
let authMode = "login";
function setAuthMode(m){
  authMode=m;
  $("#authLoginTab").setAttribute("aria-selected", m==="login"); $("#authSignupTab").setAttribute("aria-selected", m==="signup");
  $("#authPw2Box").hidden = m!=="signup";
  $("#authPw").autocomplete = m==="signup" ? "new-password" : "current-password";
  $("#authSubmit").textContent = m==="signup" ? "가입하고 시작하기" : "로그인";
  $("#authErr").hidden=true;
}
$("#authLoginTab").addEventListener("click",()=>setAuthMode("login"));
$("#authSignupTab").addEventListener("click",()=>setAuthMode("signup"));
function showAuth(msg){
  me=null;
  ["#main","#onboard","#chatFab"].forEach(id=>$(id).hidden=true);
  $("#who").hidden=true; $("#auth").hidden=false;
  if(msg){ $("#authErr").textContent=msg; $("#authErr").hidden=false; }
  setTimeout(()=>$("#authId").focus(),50);
}
$("#authForm").addEventListener("submit", async e=>{
  e.preventDefault();
  const username=$("#authId").value.trim().toLowerCase(), password=$("#authPw").value;
  const err=$("#authErr"); err.hidden=true;
  if(authMode==="signup" && password!==$("#authPw2").value){ err.textContent="비밀번호 확인이 맞지 않아요."; err.hidden=false; return; }
  const b=$("#authSubmit"); b.disabled=true;
  try{
    await api(`/api/auth/${authMode}`,{method:"POST",body:JSON.stringify({username,password})});
    $("#authPw").value=""; $("#authPw2").value="";
    await enterApp();
  }catch(ex){ err.textContent=ex.message; err.hidden=false; }
  b.disabled=false;
});

async function enterApp(){
  me = await api("/api/auth/me");
  profile = await api("/api/profile");
  await store.load();
  $("#auth").hidden=true;
  $("#whoName").textContent=me.username; $("#who").hidden=false;
  if(!profile) startOnboarding();
  else { $("#main").hidden=false; renderMe(); loadPlan(); }
}

(async function init(){
  try{
    EXERCISES = await api("/api/exercises");
  }catch(e){
    document.querySelector(".wrap").insertAdjacentHTML("beforeend",`<div class="banner">서버에 연결하지 못했어요. PyCharm에서 app.py 가 실행 중인지 확인해 주세요.</div>`);
    return;
  }
  $("#fNameBox").innerHTML = exerciseSelect("fName"); bindExerciseSelect("fName", onLogExercise);
  $("#obNameBox").innerHTML = exerciseSelect("obName"); bindExerciseSelect("obName");
  const noCustom = id => exerciseSelect(id).replace(/<option value="__custom">직접 입력…<\/option>/,"");
  $("#exclAddBox").innerHTML = noCustom("exclName"); bindExerciseSelect("exclName");
  $("#prefNameBox").innerHTML = noCustom("prefName"); bindExerciseSelect("prefName");
  try{ await enterApp(); }
  catch(e){ if(e.status===401) showAuth(); }
})();

/* ---------- 앱처럼 설치 (PWA) ---------- */
if("serviceWorker" in navigator){
  window.addEventListener("load",()=>navigator.serviceWorker.register("/sw.js").catch(()=>{}));
}
