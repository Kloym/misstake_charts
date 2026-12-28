const $=q=>document.querySelector(q),$$=q=>Array.from(document.querySelectorAll(q))
const safe=t=>String(t).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
let today,yesterday
function updateClock(){
 const clockParts=Object.fromEntries(new Intl.DateTimeFormat('ru-RU',{year:'numeric',month:'2-digit',day:'2-digit',timeZone:'Europe/Moscow'}).formatToParts(new Date()).map(x=>[x.type,x.value]))
 today=clockParts.year+'-'+clockParts.month+'-'+clockParts.day
 yesterday=new Date(Date.parse(today+'T00:00:00Z')-86400000).toISOString().slice(0,10)
}
updateClock()
let mode=0,op=0,dep=0,day=yesterday,month=yesterday.slice(0,7),screen='welcome',folded=false,edit=-1,previousText='',popup='',anchorBtn='',noticeTimer
let saving=false,wideSize=null
const months=['Январь','Февраль','Март','Апрель','Май','Июнь','Июль','Август','Сентябрь','Октябрь','Ноябрь','Декабрь']
const genMonths=['января','февраля','марта','апреля','мая','июня','июля','августа','сентября','октября','ноября','декабря']
const draftKey=()=>op+'-'+dep+'-'+day, drafts={},pending={}
const list=()=>drafts[draftKey()]??=[]
const pad=n=>String(n).padStart(2,'0')
const writtenDay=()=>Number(day.slice(8))+' '+genMonths[Number(day.slice(5,7))-1]+' '+day.slice(0,4)
const word=n=>n%100>=11&&n%100<=14?'карт':n%10===1?'карту':n%10>1&&n%10<5?'карты':'карт'
const frame=$('#frame')
const narrowViewport=matchMedia('(max-width:895px)')
const compact=()=>folded||narrowViewport.matches
function calendar(){
 updateClock()
 let [y,m]=month.split('-').map(Number),skip=(new Date(y,m-1,1).getDay()+6)%7,num=new Date(y,m,0).getDate(),days=''
 for(let i=1-skip;i<=Math.ceil((skip+num)/7)*7-skip;i++){
 const a=new Date(y,m-1,i),key=a.getFullYear()+'-'+pad(a.getMonth()+1)+'-'+pad(a.getDate()),isMuted=i<1||i>num
 days+='<button type="button"  '+(key>today?'disabled':'')+' class="day '+(isMuted?'dim ':'')+(key===today?'now':'')+'" data-do="day-'+key+'" aria-pressed="'+(key===day)+'" aria-label="'+a.getDate()+' '+genMonths[a.getMonth()]+' '+a.getFullYear()+'">'+a.getDate()+'</button>'
 }
 return '<div class="calTop"><h2>Дата окончания</h2>'+ic('CalendarDays',19)+'</div><div class="month"><span>'+months[m-1]+' '+y+'</span>'+icon('prev','ChevronLeft','Предыдущий месяц',17)+icon('next','ChevronRight','Следующий месяц',17)+'</div><div class="week">'+['Пн','Вт','Ср','Чт','Пт','Сб','Вс'].map(d=>'<span>'+d+'</span>').join('')+'</div><div class="days">'+days+'</div><div class="calFoot"><strong>'+day.split('-').reverse().join('.')+'</strong><button data-do="yesterday" title="Выбрать вчерашний день">Вчера</button></div>'
}
function draftView(){
const a=list()
const removed=removedRows.get(draftKey())?.at(-1)
const restore=removed?'<button data-do="restore" class="restoreBtn" title="Вернуть '+safe(removed.value)+'">'+ic('Undo2',15)+'Вернуть</button>':''
return '<section class="draft surface"><div class="draftBar"><h2>Черновик<span>'+a.length+'</span></h2>'+'<div class="removeTools">'+restore+(a.length?'<button data-do="undo" class="undo">'+(removed?'':'<span>'+ic('Undo2',16)+'</span>')+'Убрать последнюю</button>':'')+'</div>'+'</div><div class="rows" role="list" aria-label="Номера карт">'+(a.length?a.map((t,i)=>'<div role="listitem" class="row '+(edit===i?'editing':'')+'"><small>'+pad(i+1)+'</small><span title="'+safe(t)+'">'+safe(t)+'</span>'+icon('edit-'+i,'PencilLine','Изменить '+safe(t),17)+icon('remove-'+i,'X','Убрать '+safe(t),18,'remove')+'</div>').join(''):'<div class="empty">'+ic('Files',28)+'<span>Добавьте номер карты</span></div>')+'</div>'+draftMenu()+'</section>'
}
function summary(short){
const n=list().length
return '<section class="confirmBox surface">'+(!short?'<div class="checkHead"><div class="paperIcon">'+ic('FileCheck2',22)+'</div><div><h2 title="'+deps[dep]+'">'+departmentCaption()+'</h2><p>'+writtenDay()+'</p></div></div>':'')+'<button class="primary" data-do="confirm" '+(!n?'disabled':'')+'>'+ic('CheckCheck',20,1.9)+'Проверить'+(n?' '+n+' '+word(n):' карты')+'</button></section>'
}
function layout(){
 if(compact())return shortHeader()+'<div class="compactBody"><button class="dateBtn" data-do="date" aria-haspopup="dialog" aria-expanded="false">'+ic('CalendarDays',18)+'<span>Дата окончания</span><strong>'+writtenDay()+'</strong>'+ic('ChevronDown',16)+'</button>'+entryForm()+draftView()+summary(true)+'</div>'
 return side()+'<div class="workspace">'+header()+'<div class="bodyGrid"><div class="mainCol">'+entryForm()+draftView()+'</div><div class="rightCol"><section class="calendar surface">'+calendar()+'</section>'+summary(false)+'</div></div></div>'
}
const trigger=a=>$('[data-do="'+a+'"]')
function revealDepartment(root){
 root.querySelector('.dept[aria-pressed=true]')?.scrollIntoView({block:'nearest',container:'nearest'})
}
function render(focus=false,scroll=0){
 const departmentScroll=$('.sideList .departments')?.scrollTop||0
 $('.stage').append($('#note'))
 popup='';anchorBtn='';$('#pop').hidden=true;$('#pop').replaceChildren()
 document.body.dataset.theme=mode
 frame.className=screen==='welcome'?'welcome':compact()?'short':'wide'
 frame.innerHTML=screen==='welcome'?intro():layout()
 if(screen==='form'){
  loadSentDepartments()
  paintSentDepartments()
 }
 const departments=$('.sideList .departments')
 if(departments){
  departments.scrollTop=departmentScroll
  revealDepartment(departments)
 }
 $('.draft')?.append($('#note'))
 showState()
 frame.inert=saving
 if(focus)$('#number')?.focus({preventScroll:true})
 if($('.rows'))$('.rows').scrollTop=scroll
}
function hidePanel(restore=false){
 if(!popup)return
 if(popup==='search'){const box=$('.sideList');box.querySelector('.railFilter').remove();box.querySelector('.sectionLabel').hidden=false;box.querySelector('.notFound').remove();box.querySelectorAll('.dept').forEach(el=>el.hidden=false)}
 const old=anchorBtn;popup='';anchorBtn='';$('#pop').hidden=true;$('#pop').replaceChildren()
 trigger(old)?.setAttribute('aria-expanded','false')
 if(restore)trigger(old)?.focus({preventScroll:true})
}
function panel(which){
 if(popup===which){hidePanel(true);return}
 hidePanel();popup=which;anchorBtn=which
 if(which==='search'){
  const box=$('.sideList')
  box.querySelector('.sectionLabel').hidden=true
  box.insertAdjacentHTML('afterbegin','<div class="filter railFilter">'+ic('Search',16)+'<input autocomplete="off" id="filterDept" placeholder="Поиск" aria-label="Найти отделение">'+icon('dismiss','X','Закрыть поиск',15)+'</div>')
  box.insertAdjacentHTML('beforeend','<div class="notFound" hidden>Ничего не найдено</div>')
  $('#filterDept').focus({preventScroll:true});return
 }
 const root=$('#pop'),a=trigger(which),r=a.getBoundingClientRect(),b=frame.getBoundingClientRect(),local=n=>n-b.x
 a.setAttribute('aria-expanded','true')
 const isOp=which==='operator',isDate=which==='date',label=isOp?'Выберите оператора':isDate?'Дата окончания':'Отделения'
 root.className=which;root.hidden=false;root.setAttribute('aria-label',label)
 root.innerHTML=(isDate?calendar():'<div class="panelTitle"><strong>'+label+'</strong>'+icon('dismiss','X','Закрыть список',17)+'</div>'+(isOp?profileMenu():'<label class="filter">'+ic('Search',17)+'<input autocomplete="off" id="filterDept" placeholder="Найти отделение" aria-label="Найти отделение"></label>'+departmentList()+'<div class="notFound" hidden>Ничего не найдено</div>'))
 const w=Math.min(b.width-22,frame.classList.contains('short')?b.width-26:isOp?$('.calendar').offsetWidth:294)
 root.style.height=isOp&&!compact()?$('.calendar').offsetHeight+'px':'auto';root.style.width=w+'px';root.style.left=Math.max(11,Math.min(b.width-w-11,isOp?(compact()?local(r.right)-w:local($('.calendar').getBoundingClientRect().left)):which==='search'?15:local(r.left)))+'px'
 root.style.top=Math.max(8,Math.min(isOp&&!compact()?$('.calendar').getBoundingClientRect().top-b.y:r.bottom-b.y+7,b.height-root.offsetHeight-10))+'px'
 if(isOp)root.querySelector('[aria-pressed=true]')?.focus({preventScroll:true})
 else if(isDate)root.querySelector('.day[aria-pressed=true]')?.focus({preventScroll:true})
 else {
  paintSentDepartments()
  revealDepartment(root)
  $('#filterDept').focus({preventScroll:true})
 }
}
function inform(t,isError=false){
 const el=$('#note');clearTimeout(noticeTimer)
 el.hidden=false;el.className=isError?'warning':'';el.innerHTML=ic(isError?'CircleAlert':'CircleCheck',19)+'<span>'+safe(t)+'</span>'+icon('clear','X','Скрыть сообщение',16)
 if(!isError)noticeTimer=setTimeout(()=>{el.hidden=true},3500)
}
const clearNote=()=>{$('#note').hidden=true}
const normalize=t=>t.trim().toUpperCase().replace(/\s/g,'').replaceAll('–','-')
function cancelEdit(){
 if(edit!==-1){pending[draftKey()]=previousText;resetParts()}
 edit=-1;previousText='';editWhole=false
}
function apply(){
 readField()
 const raw=(pending[draftKey()]||'').trim().toUpperCase(),k=normalize(raw),a=list()
 if($('#twoYear')){
  if(!/^\d+$/.test($('#number').value)){inform('Введите цифры номера.',true);$('#number').select();return}
  if(!/^\d{2}$/.test($('#twoYear').value)){inform('Введите две цифры года.',true);$('#twoYear').select();return}
 }
 const failure=verifyNumber(raw)||(a.some((x,i)=>i!==edit&&normalize(x)===k)?'Этот номер уже в черновике.':'')
 if(failure){inform(failure,true);$('#number').select();return}
 if(edit<0&&$('#twoYear'))rememberSuffix($('.suffixBtn strong').textContent)
 resetParts()
 const idx=edit<0?a.length:edit,prev=edit<0?1e6:$('.rows').scrollTop
 if(edit>=0){a[edit]=raw;cancelEdit()}else{a.push(raw);delete pending[draftKey()]}
 render(true,prev);saveDraft()
 if(!matchMedia('(prefers-reduced-motion: reduce)').matches)$$('.row')[idx]?.animate([{background:'var(--selected)'},{background:'transparent'}],{duration:420})
}
window.addEventListener('beforeunload',event=>{
 if(saving||dirty.size||Object.values(pending).some(t=>t.trim())){
  event.preventDefault()
  event.returnValue=''
 }
})
// При ручном изменении ширины и переходе в КИС сохраняем положение окна.
let layerUpdate=Promise.resolve()
function syncWindowLayer(){
 layerUpdate=layerUpdate.then(async()=>{
  const narrow=compact()
  const result=await request('/topmost',{narrow})
  if(!result.applied&&narrow===compact())inform('Не удалось изменить закрепление окна. Перезапустите Картотеку.',true)
 }).catch(()=>inform('Не удалось обновить закрепление окна.',true))
}
function resize(narrow){
 if(narrow)wideSize={width:outerWidth,height:outerHeight,x:screenX,y:screenY}
 folded=narrow
 const size=narrow?{width:402,height:outerHeight}:wideSize||{width:1156,height:698}
 request('/size',{narrow}).then(answer=>{
  if(answer.resized||narrow!==folded)return
  window.resizeTo(size.width,size.height)
  if(wideSize)window.moveTo(narrow?wideSize.x+wideSize.width-402:wideSize.x,wideSize.y)
 }).catch(()=>inform('Измените ширину окна вручную.'))
}
function flip(direction){
 const [y,m]=month.split('-').map(Number),d=new Date(y,m-1+direction,1)
 month=d.getFullYear()+'-'+pad(d.getMonth()+1)
 const parent=popup==='date'?$('#pop'):$('.calendar')
 parent.innerHTML=calendar();parent.querySelector(direction<0?'[data-do=prev]':'[data-do=next]').focus({preventScroll:true})
}
document.addEventListener('submit',e=>{
 if(e.target.id!=='form')return
 e.preventDefault()
 if(!saving&&!reviewSession&&!detailsBox.open){clearNote();apply()}
})
document.addEventListener('input',e=>{
 const t=e.target
 if(t.id==='number'||t.id==='twoYear'){clearNote();readField()}
 if(t.id==='filterDept'){
  const area=popup==='search'?$('.sideList'):$('#pop')
  area.querySelectorAll('.dept').forEach(b=>b.hidden=!b.textContent.toLowerCase().includes(t.value.toLowerCase().trim()))
  area.querySelector('.notFound').hidden=!!area.querySelector('.dept:not([hidden])')
 }
})
document.addEventListener('click',async e=>{
 if(saving||reviewSession||detailsBox.open)return
 const action=e.target.closest('[data-do]')?.dataset.do
 if(popup&&popup!=='search'&&!e.target.closest('#pop')&&action!==anchorBtn){
  hidePanel(true);e.preventDefault();return
 }
 if(popup==='search'&&!e.target.closest('.sideList'))hidePanel()
 if(!action)return
 const [type,str]=action.split('-'),n=+str
 clearNote()
 if(type==='clear')return
 if(type==='dismiss'){hidePanel(true);return}
 if(['operator','departments','date','search'].includes(type)){panel(type);return}
 if(type==='theme'){
   mode=n;document.body.dataset.theme=mode
   $$('.palettes button').forEach((el,i)=>el.setAttribute('aria-pressed',mode===i))
   return
 }
 if(type==='prev'||type==='next'){flip(type==='prev'?-1:1);return}
 if(type==='switchInput'){toggleInput();return}
 if(type==='suffix'){await chooseSuffix();return}
 if(type==='mine'){await openSent();return}
 if(type==='confirm'){confirmCards();return}
 if(edit>=0&&['op','dep','day','yesterday','edit','remove','undo','restore','drafts','move'].includes(type)
       &&pending[draftKey()]!==list()[edit]){
  hidePanel()
  inform('Сохраните исправление или отмените его клавишей Esc.',true)
  $('#number').focus()
  return
 }
 if(type==='fold'||type==='unfold')resize(type==='fold')
 if(type==='drafts'){await openDrafts();return}
 if(type==='move'){await transfer();return}
 if(['op','dep','day','yesterday'].includes(type)){
  hidePanel()
  updateClock()
  const date=type==='day'?action.slice(4):yesterday
  if(screen==='form'){
   if(type==='op'?op===n:type==='dep'?dep===n:date===day){$('#number').focus();return}
   if(edit<0&&pending[draftKey()]?.trim()){inform('Завершите ввод номера или очистите поле.',true);$('#number').focus();return}
   const target=type==='op'?config.staff[n].name:type==='dep'?person().departments[n]:ruDay(date)
   if(!await checkTransition(target))return
   if(dirty.has(op)){await saves;if(dirty.has(op)){inform('Повторите сохранение черновика.',true);return}}
  }
  cancelEdit()
  if(type==='op'){await selectOperator(n);return}
  if(type==='dep')dep=n
  else {day=date;month=day.slice(0,7)}
 }
 let scroll=$('.rows')?.scrollTop||0
 if(type==='restore'){cancelEdit();restoreCard();return}
 if(type==='remove'||type==='undo'){cancelEdit();removeCard(type==='undo'?list().length-1:n)}
 if(type==='cancel')cancelEdit()
 if(type==='edit'){
  cancelEdit();previousText=pending[draftKey()]||'';edit=n;pending[draftKey()]=list()[n]
  // При правке произвольного полного номера год и окончание автоматически не добавляем.
  editWhole=split&&!parseNumber(list()[n])
 }
 render(screen==='form',['op','dep','day','yesterday'].includes(type)?0:scroll)
 if(type==='edit')$('#number').select()
})
document.addEventListener('keydown',e=>{
 if(saving||reviewSession||detailsBox.open)return
 if(!popup&&e.key==='Enter'&&!e.isComposing&&e.target.matches('#form .parts input')){
  e.preventDefault()
  if(!e.repeat)e.target.form.requestSubmit()
  return
 }
 if(screen==='form'&&e.ctrlKey&&!e.altKey&&!e.shiftKey&&e.code==='KeyZ'&&edit<0&&!popup
    &&!pending[draftKey()]&&e.target.id!=='twoYear'&&removedRows.get(draftKey())?.length){
  e.preventDefault();clearNote();restoreCard();return
 }
 if(e.key==='Escape'){
  if(popup){hidePanel(true);return}
  clearNote();if(edit>=0){cancelEdit();render(true,$('.rows')?.scrollTop)}
 }
 const area=popup==='search'?$('.sideList'):popup?$('#pop'):screen==='welcome'?$('.people'):null
 if(!area)return
 const keys=['ArrowDown','ArrowUp','ArrowLeft','ArrowRight','Home','End']
 const vs=[...area.querySelectorAll('button:not([hidden]):not([disabled]):not([data-do="dismiss"])')].filter(el=>el.getClientRects().length)
 if(popup==='search'&&e.key==='Tab'){hidePanel(true);return}
 if(popup&&e.key==='Tab'){
  const items=[...area.querySelectorAll('button:not([hidden]):not([disabled]),input')],i=items.indexOf(document.activeElement)
  if(e.shiftKey&&i<=0||!e.shiftKey&&i===items.length-1){e.preventDefault();items[e.shiftKey?items.length-1:0].focus()}return
 }
 const idx=vs.indexOf(document.activeElement),filter=document.activeElement?.id==='filterDept'
 if(filter&&e.key==='Enter'){e.preventDefault();vs[0]?.click();return}
 if(!keys.includes(e.key)||!vs.length||filter&&!['ArrowDown','ArrowUp'].includes(e.key))return
 e.preventDefault()
 const delta=popup==='date'&&e.key.startsWith('Arrow')&&['ArrowDown','ArrowUp'].includes(e.key)?7:1
 let j=e.key==='Home'?0:e.key==='End'?vs.length-1:e.key==='ArrowDown'||e.key==='ArrowRight'?(idx<0?0:idx+delta):idx<0?vs.length-1:idx-delta
 vs[(j+vs.length)%vs.length].focus()
})
narrowViewport.addEventListener('change',()=>{
 if(!narrowViewport.matches)folded=false
 render()
 syncWindowLayer()
})
window.addEventListener('blur',()=>{if(compact()&&!document.hidden)syncWindowLayer()})
if(narrowViewport.matches)syncWindowLayer()
window.addEventListener('resize',()=>{if(popup)hidePanel()})
render()
