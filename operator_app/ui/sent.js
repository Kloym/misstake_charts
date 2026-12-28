// Отметки относятся к дате окончания. При вводе каждого номера книгу не перечитываем.
let departmentStatus=null
async function loadSentDepartments(force=false){
 if(!force&&departmentStatus?.op===op&&departmentStatus.day===day)return
 const state={op,day,names:new Set()}
 departmentStatus=state
 try{
  const result=await request('/sent-departments',{operator:person().name,day})
  if(!Array.isArray(result.departments))throw Error()
  state.names=new Set(result.departments)
 }catch{
  if(departmentStatus===state)inform('Не удалось обновить отметки отправки. Проверьте доступ к книге.',true)
 }
 // Быстрая смена даты или оператора может поменять порядок ответов.
 if(departmentStatus===state)paintSentDepartments()
}

// На клиент приходят только совпавшие с локальными квитанциями записи.
function showMine(rows,filter){
 const pageSize=40
 return ask('Мои отправки',
  '<p class="explain">'+safe(person().name)+' · С этого рабочего места</p>'+
  (filter.message?'<p role="status" class="mineResult">'+safe(filter.message)+'</p>':'')+
  '<label class="mineSearch">'+ic('Search',18)+'<input type="search" aria-label="Найти отправку" placeholder="Номер, отделение или дата" autocomplete="off"></label>'+
  '<div class="mineRows"></div><div class="minePages"><span></span><button type="button" class="icon" aria-label="Предыдущая страница">'+ic('ChevronLeft',17)+'</button><button type="button" class="icon" aria-label="Следующая страница">'+ic('ChevronRight',17)+'</button></div>',
 {wide:true,back:'Закрыть',setup(form){
  const search=form.querySelector('input'),label=form.querySelector('.minePages span')
  const [prev,next]=form.querySelectorAll('.minePages button')
  search.value=filter.q
  function display(){
   const q=filter.q.trim().toLowerCase()
   const found=[]
   rows.forEach((r,i)=>{
    if(!q||[r.number,r.department,ruDay(r.day),r.at].some(x=>x.toLowerCase().includes(q)))found.push(i)
   })
   const pages=Math.ceil(found.length/pageSize)
   filter.page=Math.max(0,Math.min(filter.page,pages-1))
   const indices=found.slice(filter.page*pageSize,(filter.page+1)*pageSize)
   form.querySelector('.mineRows').innerHTML=indices.map(i=>{
    const row=rows[i]
    return '<div class="mineLine"><div><strong>'+safe(row.number)+'</strong><small>Запись · '+safe(row.at)+'</small></div><div>'+safe(row.department)+'<small>Окончание · '+ruDay(row.day)+'</small></div>'+
     '<button type="button" class="icon" data-answer="edit-'+i+'" aria-label="Исправить '+safe(row.number)+'">'+ic('PencilLine',17)+'</button>'+
     '<button type="button" class="icon bin" data-answer="delete-'+i+'" aria-label="Удалить '+safe(row.number)+'">'+ic('Trash2',17)+'</button></div>'
   }).join('')||'<p class="explain">'+(rows.length?'Совпадений нет.':'Здесь появятся карты, отправленные из этой версии программы.')+'</p>'
   label.textContent=pages>1?'Страница '+(filter.page+1)+' из '+pages:''
   prev.hidden=next.hidden=pages<=1
   prev.disabled=!filter.page;next.disabled=filter.page>=pages-1
   form.querySelector('.dialogContent').scrollTop=0
  }
  search.oninput=()=>{filter.q=search.value;filter.page=0;display()}
  prev.onclick=()=>{filter.page--;display()}
  next.onclick=()=>{filter.page++;display()}
  display();search.focus()
 }})
}
function previewRow(title,row){
 return '<div class="compareRow"><small>'+title+'</small><b>'+safe(row.number)+'</b><span>'+safe(row.department)+' · '+ruDay(row.day)+'</span></div>'
}
async function correction(row){
 const answer=await ask('Исправить карту',
  '<label class="changeLabel">Номер медкарты<input id="changeNumber" autocomplete="off" spellcheck="false" name="number" value="'+safe(row.number)+'" required></label>'+
  metadata(row.department,row.day),{yes:'Далее',setup(form){
   const input=form.elements.number
   input.focus();input.select()
   form.addEventListener('submit',e=>{
    const failure=verifyNumber(input.value.trim().toUpperCase())
    if(failure){e.preventDefault();e.stopImmediatePropagation();inlineError(failure);input.focus()}
   },true)
  }})
 if(answer.action!=='yes')return null
 return {number:answer.number.trim().toUpperCase(),department:person().departments[+answer.department],day:answer.day}
}
async function withBusy(path,data){
 saving=true;frame.inert=true
 try{
  const result=await request(path,data)
  if(result.error)throw Error(result.error)
  return result
 }finally{saving=false;frame.inert=false}
}
async function openSent(){
 const filter={q:'',page:0}
 const operator=person().name
 try{
  let {rows}=await withBusy('/mine',{operator})
  while(true){
   const choice=await showMine(rows,filter)
   filter.message=''
   if(choice.action==='back')return
   const [action,index]=choice.action.split('-'),row=rows[+index],remove=action==='delete'
   const replacement=remove?null:await correction(row)
   if(!remove&&!replacement)continue
   const res=await ask(remove?'Удалить карту из Excel?':'Сохранить исправление?',
    '<p class="explain">'+safe(operator)+'</p>'+previewRow(remove?'Будет удалена':'Было',row)+
    (remove?'':previewRow('Станет',replacement))+
    '<p class="explain">Если отчёт HTML уже разослан, сообщите об изменении составителю. Обновление появится при следующей сборке.</p>',
    {yes:remove?'Удалить из Excel':'Сохранить',danger:remove})
   if(res.action!=='yes')continue
   try{
    await withBusy(remove?'/delete':'/correct',{operator,id:row.id,confirmed:true,replacement})
    loadSentDepartments(true)
    filter.message=remove?'Карта '+row.number+' удалена из Excel.':'В Excel сохранено исправление · '+replacement.number
    filter.page=0
    if(!remove&&filter.q)filter.q=replacement.number
   }catch(err){
    await ask('Проверьте запись','<p class="explain">'+safe(err.message)+'</p>',{back:'Обновить список'})
   }
   rows=(await withBusy('/mine',{operator})).rows
  }
 }catch(err){inform('Проверьте доступ к отправкам. '+err.message,true)}
}
