// На диске идентификаторами служат фамилия и название отделения, не позиции в меню.
const preferences={},dirty=new Set()
let saves=Promise.resolve()
const draftsFor=i=>Object.entries(drafts).filter(([k,a])=>k.startsWith(i+'-')&&a.length)
function unpackKey(key){
 const [owner,dept,...date]=key.split('-')
 return {i:+owner,j:+dept,d:date.join('-')}
}
function showState(){
 const el=$('#localState')
 if(!el)return
 const p=preferences[op]
 const text=p?.error?'Повторить сохранение':dirty.has(op)?'Сохраняю…':p?.at?'Черновики · '+p.at.slice(-5):'Черновики на ПК'
 el.textContent=text
 el.classList.toggle('unsaved',Boolean(p?.error))
 el.title=p?.error||'Открыть сохранённые черновики'
}
function saveDraft(){
 const i=op,p=preferences[i]
 if(!p)return saves
 const generation=++p.generation
 dirty.add(i);showState()
 const state={split,suffixes:{...p.suffixes},drafts:draftsFor(i).map(([k,a])=>{
  const {j,d}=unpackKey(k)
  return {department:config.staff[i].departments[j],day:d,cards:[...a]}
 })}
 saves=saves.then(async()=>{
  try{
   const r=await request('/drafts',{operator:config.staff[i].name,revision:p.revision,state})
   if(r.error)throw Error(r.error)
   p.revision=r.revision;p.at=r.at;p.error=''
   if(generation===p.generation)dirty.delete(i)
  }catch(err){
   p.error=err.message||'Нет связи с программой.'
   if(i===op)inform('Черновик не сохранён на ПК. '+p.error,true)
  }
  showState()
 })
 return saves
}
function draftMenu(){
 const local='<button type="button" class="localState" data-do="drafts">'+ic('Files',16)+'<span id="localState"></span></button>'
 const move=list().length?'<button type="button" data-do="move" class="moveText" title="Перенести весь черновик в другое отделение или на другую дату">'+ic('ArrowRightLeft',16)+'Перенести</button>':''
 return '<div class="draftFooter">'+local+move+'</div>'
}
async function selectOperator(i){
 const previous=op
 saving=true;frame.inert=true
 try{
  await saves
  if(dirty.has(previous))throw Error('Сначала сохраните черновики на этом ПК.')
  const r=await request('/resume',{operator:config.staff[i].name})
  if(r.error)throw Error(r.error)
  for(const key of Object.keys(drafts))if(key.startsWith(i+'-'))delete drafts[key]
  for(const batch of r.drafts){
   const j=config.staff[i].departments.indexOf(batch.department)
   if(j>=0)drafts[i+'-'+j+'-'+batch.day]=batch.cards
  }
  preferences[i]={revision:r.revision,at:r.at,suffixes:r.suffixes||{},error:'',generation:0}
  split=!!r.split
  updateClock();op=i;dep=0;selectStaff(op);day=yesterday;month=day.slice(0,7);screen='form'
 }catch(e){
  saving=false;frame.inert=false
  inform('Не удалось открыть профиль. '+e.message,true)
  return
 }
 saving=false;render(true)
 if(draftsFor(i).length)await openDrafts(true)
}
async function openDrafts(start=false){
 await saves
 if(dirty.has(op)){await saveDraft();return}
 while(true){
  const entries=draftsFor(op)
  const rows=entries.map(([key,items],i)=>{
   const {j,d}=unpackKey(key)
   return '<div class="restoreLine"><button type="button" data-answer="open-'+i+'"><div>'+describeGroup(person().departments[j],d)+'<p>В списке — '+items.length+'</p></div>'+ic('ChevronRight',18)+'</button><button type="button" class="icon" data-answer="discard-'+i+'" aria-label="Удалить черновик">'+ic('Trash2',17)+'</button></div>'
  }).join('')
  const result=await ask(start?'Есть незавершённые карты':'Черновики на этом ПК',
   '<p class="explain">'+safe(person().name)+(entries.length?' · Последнее сохранение '+safe(preferences[op].at||''):'')+'</p>'+
   (rows||'<p class="explain">Сохранённых черновиков нет.</p>'),{back:start?'Перейти к вводу':'Закрыть'})
  if(result.action==='back')return
  const [action,index]=result.action.split('-'),[key,items]=entries[+index]
  const {j,d}=unpackKey(key)
  if(action==='open'){
   cancelEdit();dep=j;day=d;month=d.slice(0,7);render(true);return
  }
  const ok=await ask('Удалить черновик?',describeGroup(person().departments[j],d)+'<p class="explain">Будет удалено с этого ПК — '+items.length+'. Отправленные карты останутся в Excel.</p>',{yes:'Удалить черновик',danger:true})
  if(ok.action==='yes'){
   delete drafts[key];removedRows.delete(key)
   if(key===draftKey())cancelEdit()
   await saveDraft();render(true)
   if(dirty.has(op)||!draftsFor(op).length)return
  }
 }
}
async function checkTransition(target){
 if(!list().length)return true
 const current=describeGroup(person().departments[dep],day)
 const answer=await ask('Оставить черновик?',current+'<p class="explain">Не отправлено карт — '+list().length+'. Список останется на этом ПК, его можно открыть через «Черновики».</p><p class="explain">Перейти в «'+safe(target)+'»?</p>',{yes:'Оставить и перейти',back:'Остаться'})
 return answer.action==='yes'
}
async function transfer(){
 const oldKey=draftKey(),source=list()
 if(!source.length)return
 if(edit>=0||pending[oldKey]?.trim()){inform('Сначала завершите ввод номера.',true);return}
 const res=await ask('Перенести весь черновик',
  '<p class="explain">Откуда · '+describeGroup(person().departments[dep],day)+'</p><p class="explain">Карт для переноса — '+source.length+'</p>'+
  metadata(person().departments[dep],day),{yes:'Далее'})
 if(res.action!=='yes')return
 const j=Number(res.department),next=op+'-'+j+'-'+res.day
 if(next===oldKey)return
 const destination=drafts[next]||[],other=new Set(destination.map(normalize))
 if(source.some(s=>other.has(normalize(s)))){
  inform('В выбранном черновике уже есть такой номер. Оба списка оставлены без изменений.',true);return
 }
 const verify=await ask('Подтвердите перенос', '<p class="explain">Из · '+describeGroup(person().departments[dep],day)+'</p><p class="explain">В · '+describeGroup(person().departments[j],res.day)+'</p>'+
 '<p class="explain">Переносится — '+source.length+'. В новом списке будет '+(destination.length+source.length)+'. В Excel пока ничего не записывается.</p>',{yes:'Перенести'})
 if(verify.action!=='yes')return
 drafts[next]=[...destination,...source]
 delete drafts[oldKey];removedRows.delete(oldKey)
 dep=j;day=res.day;month=day.slice(0,7)
 render(true);saveDraft()
 inform('Перенесено карт — '+source.length+'. Номера не изменены.')
}
