// Короткий ввод не преобразует основную часть в число. Нули и все цифры остаются в строке.
const endings=['С','СКП','ДС','/1']
const labels=['Стационар','Стационар кратковременного пребывания','Дневной стационар','Ребёнок']
const yearParts={},suffixParts={}
let split=false
let editWhole=false
const fieldSuffix=()=>suffixParts[draftKey()]||preferences[op]?.suffixes[person().departments[dep]]||'С'
const fieldYear=()=>yearParts[draftKey()]??day.slice(2,4)
function parseNumber(s){
 const m=s.trim().toUpperCase().match(/^([0-9]+)-([0-9]{2})(?:-(С|СКП|ДС)|(\/1))$/)
 return m&&{base:m[1],yy:m[2],end:m[3]||m[4]}
}
function makeNumber(base,yy,end){
 return base?base+'-'+yy+(end==='/1'?end:'-'+end):''
}
function rememberParts(part){
 yearParts[draftKey()]=part.yy
 suffixParts[draftKey()]=part.end
}
function resetParts(){
 delete yearParts[draftKey()]
 delete suffixParts[draftKey()]
}
function entryParts(){
 const raw=(pending[draftKey()]||'').trim(),part=parseNumber(raw)
 if(!split||editWhole)return null
 if(part)return part
 if(raw&&!/^\d+$/.test(raw)){
  const partial=raw.match(/^(\d+)-(\d{0,2})(?:-(?:С|СКП|ДС)|\/1)$/)
  if(!partial)return null
  return {base:partial[1],yy:partial[2],end:fieldSuffix()}
 }
 return {base:raw,yy:fieldYear(),end:fieldSuffix()}
}
function entryForm(){
 const part=entryParts(),raw=pending[draftKey()]||''
 const tip=part?'Ввести номер целиком':'Раздельный ввод номера, года и окончания'
 const ctl=icon('switchInput',part?'TextCursorInput':'Columns3',tip,17,'inputMode')
 const fieldTitle=edit>=0?'Изменить номер':'Номер медкарты'
 const add=edit<0?'Добавить':'Сохранить'
 const enterHint='<kbd aria-hidden="true" title="'+add+' по Enter">'+ic('CornerDownLeft',15)+'</kbd>'
 const body=part?
  '<div class="parts"><label><span>Номер</span><input id="number" aria-label="Цифры номера" inputmode="numeric" placeholder="Номер" autocomplete="off" value="'+safe(part.base)+'">'+enterHint+'</label>'+
  '<label><span>Год</span><input id="twoYear" aria-label="Две цифры года" inputmode="numeric" autocomplete="off" value="'+safe(part.yy)+'"></label>'+
  '<button class="suffixBtn" type="button" data-do="suffix" aria-label="Окончание номера" title="'+labels[endings.indexOf(part.end)]+'"><strong>'+part.end+'</strong>'+ic('ChevronDown',15)+'</button></div>':
  '<div class="inputBox"><span>№</span><input id="number" placeholder="Введите номер МК" value="'+safe(raw)+'" autocomplete="off" spellcheck="false" aria-label="Номер медкарты">'+enterHint+'</div>'
 return '<form id="form" class="field surface"><div class="entryHead"><label for="number">'+fieldTitle+'</label><span class="modeText">'+(part?'По частям':'Целиком')+'</span>'+ctl+'</div><div class="inputLine">'+body+
 (edit>=0?icon('cancel','X','Отменить правку',17):'')+
 '<button type="submit" class="add" aria-label="'+add+'">'+ic(edit<0?'Plus':'Check',20,2)+'<span>'+add+'</span></button></div></form>'
}
function readField(){
 const raw=$('#number').value,year=$('#twoYear')
 if(!year){pending[draftKey()]=raw;return}
 const suffix=$('.suffixBtn strong').textContent
 yearParts[draftKey()]=year.value
 suffixParts[draftKey()]=suffix
 pending[draftKey()]=makeNumber(raw.trim(),year.value,suffix)
}
function rememberSuffix(end){
 preferences[op].suffixes[person().departments[dep]]=end
}
function toggleInput(){
 const raw=(pending[draftKey()]||'').trim()
 const part=parseNumber(raw)
 if($('#twoYear')){
  if(raw&&!/^\d{2}$/.test($('#twoYear').value)){inform('Введите две цифры года.',true);return}
  split=false
 }else{
  if(raw&&!part&&!/^\d+$/.test(raw)){inform('Для разделения нужен полный номер или только его цифры.',true);return}
  if(part)rememberParts(part)
  editWhole=false
  split=true
 }
 render(true,$('.rows').scrollTop)
 readField()
 saveDraft()
}
async function chooseSuffix(){
 const active=$('.suffixBtn strong').textContent
 const res=await ask('Окончание номера','<div class="suffixChoices">'+endings.map((end,i)=>
  '<button type="button" data-answer="'+i+'" class="'+(end===active?'picked':'')+'"><strong>'+end+'</strong><span>'+labels[i]+'</span>'+(end===active?ic('Check',17):'')+'</button>').join('')+'</div>')
 if(res.action==='back')return
 const end=endings[+res.action]
 $('.suffixBtn strong').textContent=end
 $('.suffixBtn').title=labels[+res.action]
 readField()
 if(edit<0){rememberSuffix(end);saveDraft()}
 $('#number').focus()
}
function pastedText(text){
 if(typeof text!=='string')return null
 const t=text.replace(/\r?\n$/,'').trim()
 if(/[\r\n\t\u2028\u2029]/.test(text.replace(/\r?\n$/,''))||!t||t.length>55)return null
 // Вставку с именем, примечанием, колонками или формулами целиком отклоняем.
 return /^\d+(?:[-–._/]\d+)*(?:[-–]?[A-ZА-ЯЁ]{1,3})?(?:\/\d+)?$/i.test(t)?t.toUpperCase():null
}
document.addEventListener('beforeinput',e=>{
 const field=e.target
 if(!$('#twoYear')||!['number','twoYear'].includes(field.id)||!e.inputType.startsWith('insert')||!e.data)return
 const len=field.value.length-(field.selectionEnd-field.selectionStart)+e.data.length
 if(!/^\d+$/.test(e.data)||field.id==='twoYear'&&len>2){
  e.preventDefault()
  inform(field.id==='twoYear'?'Год вводится двумя цифрами.':'Здесь вводятся только цифры номера.',true)
 }
})
document.addEventListener('paste',e=>{
 const field=e.target
 if(!['number','twoYear','changeNumber'].includes(field.id))return
 e.preventDefault()
 function reject(msg){
  if(field.id==='changeNumber')inlineError(msg)
  else inform(msg,true)
 }
 const t=pastedText(e.clipboardData?.getData('text/plain'))
 if(!t){reject('Вставьте один номер без других столбцов и текста. Поле не изменено.');return}
 if(field.id==='number'&&$('#twoYear')){
  const part=parseNumber(t)
  if(part){
   if(t.length>55){reject('Слишком длинный номер.');return}
   field.value=part.base
   $('#twoYear').value=part.yy
   $('.suffixBtn strong').textContent=part.end
   $('.suffixBtn').title=labels[endings.indexOf(part.end)]
   readField();clearNote();return
  }
  if(!/^\d+$/.test(t)){reject('Для такого окончания переключитесь на ввод целиком.');return}
 }
 const candidate=field.value.slice(0,field.selectionStart)+t+field.value.slice(field.selectionEnd)
 const limit=field.id==='twoYear'?2:field.id==='number'&&$('#twoYear')?55-3-($('.suffixBtn strong').textContent==='/1'?2:1+$('.suffixBtn strong').textContent.length):55
 if(candidate.length>limit||field.id==='twoYear'&&!/^\d+$/.test(t)){
  reject('Вставка не помещается. Ничего не обрезано, поле не изменено.');return
 }
 field.setRangeText(t,field.selectionStart,field.selectionEnd,'end')
 field.dispatchEvent(new Event('input',{bubbles:true}))
})
document.addEventListener('drop',e=>{
 if(['number','twoYear','changeNumber'].includes(e.target.id)){
  e.preventDefault()
  if(!detailsBox.open)inform('Для вставки одного номера воспользуйтесь Ctrl + V.',true)
 }
})
