// Сверка всей пачки перед единственной записью. Повторный клик не отправляет её дважды.
let reviewSession=null
const reviewBox=document.getElementById('review')
const removedRows=new Map()

function drawReview(batch,report){
 const details=report.details
 const blocked=details.filter(x=>x.state==='stop').length
 const skipped=details.filter(x=>x.state==='skip').length
 const count=details.length-skipped-blocked
 const rows=details.map(({state,note},i)=>{
  const mark=state==='stop'?'CircleAlert':state==='skip'?'CheckCheck':'Check'
  const editButton='<button type="button" class="icon" data-fix="'+i+'" title="Исправить номер" aria-label="Исправить номер в строке '+(i+1)+'">'+ic('PencilLine',17)+'</button>'
  return '<li class="reviewRow '+state+'"><span>'+pad(i+1)+'</span>'+ic(mark,17)+'<div><b>'+safe(batch.cards[i])+'</b>'+(note?'<p>'+safe(note)+'</p>':'')+'</div>'+editButton+'</li>'
 }).join('')
 let summary='В черновике '+details.length
 if(skipped)summary+=' · Уже в книге '+skipped
 if(blocked)summary+=' · Требуют исправления '+blocked
 const hint=blocked?'<div class="stopMsg">Есть конфликт. Исправьте отмеченные номера или вернитесь к выбору отделения. Вся пачка останется в черновике.</div>':
    ''
 const action=count?'Записать '+count+' '+word(count):'Убрать повторы из черновика'
 reviewBox.innerHTML='<section class="reviewBody"><div class="reviewTitle"><h2 id="reviewTitle">Проверка перед записью</h2><button class="icon" data-back aria-label="Закрыть проверку">'+ic('X',19)+'</button></div>'+
 '<div class="reviewInfo"><div><small>Оператор</small><strong>'+safe(batch.operator)+'</strong></div><div><small>Отделение</small><strong>'+safe(batch.department)+'</strong></div><div><small>Дата окончания</small><strong>'+day.split('-').reverse().join('.')+'</strong></div></div>'+
 '<div class="reviewCount">'+summary+'</div><ol class="reviewList">'+rows+'</ol>'+hint+
 '<div class="reviewButtons"><button data-back class="returnBtn" autofocus>К черновику</button>'+
 (blocked?'':'<button id="write" class="primary">'+action+'</button>')+'</div></section>'
 reviewBox.showModal()
 const attention=reviewBox.querySelector('.reviewRow.stop')
 if(attention) attention.scrollIntoView({block:'nearest'})
}
async function confirmCards(){
 const a=list()
 if(!a.length||saving||reviewSession)return
 if(edit>=0||pending[draftKey()]?.trim()){inform('Сначала завершите ввод номера.',true);$('#number').focus();return}
 const person=config.staff[op]
 const batch={operator:person.name,department:person.departments[dep],day,cards:[...a]}
 const scroll=$('.rows').scrollTop
 saving=true
 frame.inert=true
 trigger('confirm').textContent='Проверяю…'
 let error=''
 try{
  await saves
  if(dirty.has(op)){error='Сначала повторите сохранение черновика на этом ПК.';return}
  const report=await request('/review',batch)
  if(report.error)error=report.error
  else{
   reviewSession={ticket:report.ticket,key:draftKey(),scroll,amount:a.length}
   drawReview(batch,report)
  }
 }catch{
  reviewSession=null
  error='Не удалось проверить книгу. Черновик остался в окне.'
 }finally{
  saving=false
  render(false,scroll)
  if(error)inform(error,true)
 }
}
function returnToDraft(fix){
 const session=reviewSession
 if(!session)return
 reviewSession=null
 reviewBox.close()
 reviewBox.replaceChildren()
 request('/cancel',{ticket:session.ticket}).catch(()=>{})
 if(fix!==undefined){
  trigger('edit-'+fix)?.click()
  $('.row.editing')?.scrollIntoView({block:'nearest'})
 }else trigger('confirm')?.focus({preventScroll:true})
}
async function commitReviewed(){
 const session=reviewSession
 if(!session||saving||!reviewBox.open||!$('#write')||$('#write').disabled)return
 saving=true
 frame.inert=true
 reviewSession=null
 reviewBox.close()
 reviewBox.replaceChildren()
 trigger('confirm').textContent='Сохранение…'
 let message,failed=true
 try{
  const result=await request('/confirm',{ticket:session.ticket})
  if(result.error)message=result.error
  else if(Number.isInteger(result.added)&&Number.isInteger(result.duplicates)&&result.added+result.duplicates===session.amount){
   loadSentDepartments(true)
   drafts[session.key].length=0
   removedRows.delete(session.key)
   await saveDraft()
   failed=false
   message=result.duplicates?'Добавлено '+result.added+' · Уже в книге '+result.duplicates:'Сохранено в Excel · '+result.added
  }else message='Не удалось проверить результат. Повторите сверку.'
 }catch{
  message='Связь прервалась. Черновик остался в окне. Повторите сверку.'
 }finally{
  saving=false
  render(true,failed?session.scroll:0)
  if(dirty.has(op)&&!failed)inform('Excel обновлён. Повторите сохранение локального черновика.',true)
  else inform(message,failed)
 }
}
reviewBox.addEventListener('cancel',e=>{e.preventDefault();returnToDraft()})
reviewBox.addEventListener('click',e=>{
 const button=e.target.closest('button')
 if(!button)return
 e.stopPropagation()
 if(button.hasAttribute('data-back'))returnToDraft()
 else if(button.dataset.fix!==undefined)returnToDraft(Number(button.dataset.fix))
 else if(button.id==='write')commitReviewed()
})

function removeCard(index){
 const [value]=list().splice(index,1)
 if(!value)return
 const stack=removedRows.get(draftKey())||[]
 stack.push({value,index})
 removedRows.set(draftKey(),stack)
 saveDraft()
}
function restoreCard(){
 const stack=removedRows.get(draftKey())
 if(!stack?.length)return
 const item=stack.pop()
 if(!stack.length)removedRows.delete(draftKey())
 if(list().some(t=>normalize(t)===normalize(item.value))){
  render(false,$('.rows').scrollTop)
  inform('Этот номер уже в черновике.',true)
  return
 }
 const index=Math.min(item.index,list().length)
 list().splice(index,0,item.value)
 saveDraft()
 render(true,$('.rows').scrollTop)
 $$('.row')[index]?.scrollIntoView({block:'nearest'})
}
