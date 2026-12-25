const $=q=>document.querySelector(q),$$=q=>Array.from(document.querySelectorAll(q))
const safe=t=>String(t).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
const clockParts=Object.fromEntries(new Intl.DateTimeFormat('ru-RU',{year:'numeric',month:'2-digit',day:'2-digit',timeZone:'Europe/Moscow'}).formatToParts(new Date()).map(x=>[x.type,x.value]))
const today=clockParts.year+'-'+clockParts.month+'-'+clockParts.day
const yesterday=new Date(Date.parse(today+'T00:00:00Z')-86400000).toISOString().slice(0,10)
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
const compact=()=>folded||matchMedia('(max-width:895px)').matches
function calendar(){
 let [y,m]=month.split('-').map(Number),skip=(new Date(y,m-1,1).getDay()+6)%7,num=new Date(y,m,0).getDate(),days=''
 for(let i=1-skip;i<=Math.ceil((skip+num)/7)*7-skip;i++){
 const a=new Date(y,m-1,i),key=a.getFullYear()+'-'+pad(a.getMonth()+1)+'-'+pad(a.getDate()),isMuted=i<1||i>num
 days+='<button type="button"  '+(key>today?'disabled':'')+' class="day '+(isMuted?'dim ':'')+(key===today?'now':'')+'" data-do="day-'+key+'" aria-pressed="'+(key===day)+'" aria-label="'+a.getDate()+' '+genMonths[a.getMonth()]+' '+a.getFullYear()+'">'+a.getDate()+'</button>'
 }
 return '<div class="calTop"><h2>Дата окончания</h2>'+ic('CalendarDays',19)+'</div><div class="month"><span>'+months[m-1]+' '+y+'</span>'+icon('prev','ChevronLeft','Предыдущий месяц',17)+icon('next','ChevronRight','Следующий месяц',17)+'</div><div class="week">'+['Пн','Вт','Ср','Чт','Пт','Сб','Вс'].map(d=>'<span>'+d+'</span>').join('')+'</div><div class="days">'+days+'</div><div class="calFoot"><strong>'+day.split('-').reverse().join('.')+'</strong><button data-do="yesterday" title="Выбрать вчерашний день">Вчера</button></div>'
}
function field(){
return '<form id="form" class="field surface"><label for="number">'+(edit<0?'Номер медкарты':'Изменить номер')+'</label><div class="inputLine"><div class="inputBox"><span>№</span><input id="number" placeholder="Введите номер МК" value="'+safe(pending[draftKey()]||'')+'" maxlength="55" autocomplete="off" spellcheck="false" aria-label="Номер медкарты">'+(edit>=0?icon('cancel','X','Отменить правку',17):'<kbd title="Добавить по Enter">'+ic('CornerDownLeft',15)+'</kbd>')+'</div><button type="submit" class="add" aria-label="'+(edit<0?'Добавить':'Сохранить')+'">'+ic(edit<0?'Plus':'Check',20,2)+'<span>'+(edit<0?'Добавить':'Сохранить')+'</span></button></div></form>'
}
function draftView(){
const a=list()
return '<section class="draft surface"><div class="draftBar"><h2>Черновик<span>'+a.length+'</span></h2>'+(a.length?'<button data-do="undo" class="undo">'+ic('Undo2',16)+'Убрать последнюю</button>':'')+'</div><div class="rows" role="list" aria-label="Номера карт">'+(a.length?a.map((t,i)=>'<div role="listitem" class="row '+(edit===i?'editing':'')+'"><small>'+pad(i+1)+'</small><span title="'+safe(t)+'">'+safe(t)+'</span>'+icon('edit-'+i,'PencilLine','Изменить '+safe(t),17)+icon('remove-'+i,'X','Убрать '+safe(t),18,'remove')+'</div>').join(''):'<div class="empty">'+ic('Files',28)+'<span>Добавьте номер карты</span></div>')+'</div></section>'
}
function summary(short){
const n=list().length
return '<section class="confirmBox surface">'+(!short?'<div class="checkHead"><div class="paperIcon">'+ic('FileCheck2',22)+'</div><div><h2>'+deps[dep]+'</h2><p>'+writtenDay()+'</p></div></div>':'')+'<button class="primary" data-do="confirm" '+(!n?'disabled':'')+'>'+ic('CheckCheck',20,1.9)+'Подтвердить'+(n?' '+n+' '+word(n):' карты')+'</button></section>'
}
function layout(){
 if(compact())return shortHeader()+'<div class="compactBody"><button class="dateBtn" data-do="date" aria-haspopup="dialog" aria-expanded="false">'+ic('CalendarDays',18)+'<span>Дата окончания</span><strong>'+writtenDay()+'</strong>'+ic('ChevronDown',16)+'</button>'+field()+draftView()+summary(true)+'</div>'
 return side()+'<div class="workspace">'+header()+'<div class="bodyGrid"><div class="mainCol">'+field()+draftView()+'</div><div class="rightCol"><section class="calendar surface">'+calendar()+'</section>'+summary(false)+'</div></div></div>'
}
const trigger=a=>$('[data-do="'+a+'"]')
function render(focus=false,scroll=0){
 $('.stage').append($('#note'))
 popup='';anchorBtn='';$('#pop').hidden=true;$('#pop').replaceChildren()
 document.body.dataset.theme=mode
 frame.className=screen==='welcome'?'welcome':compact()?'short':'wide'
 frame.innerHTML=screen==='welcome'?intro():layout()
 $('.draft')?.append($('#note'))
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
 else $('#filterDept').focus({preventScroll:true})
}
function inform(t,isError=false){
 const el=$('#note');clearTimeout(noticeTimer)
 el.hidden=false;el.className=isError?'warning':'';el.innerHTML=ic(isError?'CircleAlert':'CircleCheck',19)+'<span>'+safe(t)+'</span>'+icon('clear','X','Скрыть сообщение',16)
 if(!isError)noticeTimer=setTimeout(()=>{el.hidden=true},3500)
}
const clearNote=()=>{$('#note').hidden=true}
const normalize=t=>t.trim().toUpperCase().replace(/\s/g,'').replaceAll('–','-')
function cancelEdit(){
 if(edit!==-1)pending[draftKey()]=previousText
 edit=-1;previousText=''
}
function apply(){
 const raw=(pending[draftKey()]||'').trim().toUpperCase(),k=normalize(raw),a=list()
 const failure=!raw?'Введите номер медкарты':!(/^[0-9A-ZА-ЯЁ][0-9A-ZА-ЯЁ ./_\-–]*$/.test(raw)&&/[0-9]/.test(raw))?'Проверьте номер медкарты.':a.some((x,i)=>i!==edit&&normalize(x)===k)?'Этот номер уже в черновике':''
 if(failure){inform(failure,true);$('#number').select();return}
 const idx=edit<0?a.length:edit,prev=edit<0?1e6:$('.rows').scrollTop
 if(edit>=0){a[edit]=raw;cancelEdit()}else{a.push(raw);delete pending[draftKey()]}
 render(true,prev)
 if(!matchMedia('(prefers-reduced-motion: reduce)').matches)$$('.row')[idx]?.animate([{background:'var(--selected)'},{background:'transparent'}],{duration:420})
}
async function confirmCards(){
 const a=list()
 if(!a.length||saving)return
 if(edit>=0||pending[draftKey()]?.trim()){inform('Сначала завершите ввод номера.',true);$('#number').focus();return}
 const person=config.staff[op]
 const batch={operator:person.name,department:person.departments[dep],day,cards:[...a]}
 saving=true
 frame.inert=true
 trigger('confirm').textContent='Сохранение…'
 let message,failed=true
 try{
  const result=await request('/confirm',batch)
  if(result.error)message=result.error
  else if(Number.isInteger(result.added)&&Number.isInteger(result.duplicates)&&result.added+result.duplicates===batch.cards.length){
   a.length=0
   failed=false
   message=result.duplicates?'Добавлено '+result.added+' · Уже в книге '+result.duplicates:'Сохранено в Excel · '+result.added
  }else message='Не удалось проверить результат. Повторите подтверждение.'
 }catch{
  message='Связь прервалась. Черновик сохранён в окне. Повторите подтверждение.'
 }finally{
  saving=false
  render(true)
  inform(message,failed)
 }
}
window.addEventListener('beforeunload',event=>{
 if(saving||Object.values(drafts).some(rows=>rows.length)||Object.values(pending).some(t=>t.trim())){
  event.preventDefault()
  event.returnValue=''
 }
})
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
document.addEventListener('submit',e=>{e.preventDefault();if(!saving){clearNote();apply()}})
document.addEventListener('input',e=>{
 const t=e.target
 if(t.id==='number'){clearNote();pending[draftKey()]=t.value}
 if(t.id==='filterDept'){
  const area=popup==='search'?$('.sideList'):$('#pop')
  area.querySelectorAll('.dept').forEach(b=>b.hidden=!b.textContent.toLowerCase().includes(t.value.toLowerCase().trim()))
  area.querySelector('.notFound').hidden=!!area.querySelector('.dept:not([hidden])')
 }
})
document.addEventListener('click',e=>{
 if(saving)return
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
 if(type==='confirm'){confirmCards();return}
 if(type==='fold'||type==='unfold')resize(type==='fold')
 if(type==='op'){cancelEdit();if(op!==n)dep=0;op=n;selectStaff(op);screen='form'}
 if(type==='dep'){cancelEdit();dep=n}
 if(type==='day'||type==='yesterday'){cancelEdit();day=type==='day'?action.slice(4):yesterday;month=day.slice(0,7)}
 let scroll=$('.rows')?.scrollTop||0
 if(type==='remove'||type==='undo'){cancelEdit();list().splice(type==='undo'?-1:n,1)}
 if(type==='cancel')cancelEdit()
 if(type==='edit'){cancelEdit();previousText=pending[draftKey()]||'';edit=n;pending[draftKey()]=list()[n]}
 render(screen==='form',['op','dep','day','yesterday'].includes(type)?0:scroll)
 if(type==='edit')$('#number').select()
})
document.addEventListener('keydown',e=>{
 if(saving)return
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
matchMedia('(max-width:895px)').addEventListener('change',()=>render())
window.addEventListener('resize',()=>{if(popup)hidePanel()})
render()
