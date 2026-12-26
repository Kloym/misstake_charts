// Модальные окна, общие для переноса черновиков и личных отправок.
const detailsBox=document.getElementById('details')
const ruDay=s=>s.split('-').reverse().join('.')
const person=()=>config.staff[op]
const textOfDay=d=>ruDay(d)
const closeIcon=()=>'<button class="icon" type="button" aria-label="Закрыть" data-answer="back">'+ic('X',19)+'</button>'
function ask(title,body,options={}){
 const {yes='',back='Назад',wide=false,danger=false,setup=null}=options
 return new Promise(resolve=>{
  detailsBox.className=wide?'roomy':''
  detailsBox.innerHTML='<form class="sheetDialog"><div class="reviewTitle"><h2 id="dialogTitle">'+safe(title)+'</h2>'+closeIcon()+'</div><div class="dialogContent">'+body+'</div><div class="dialogError" role="alert" hidden></div><div class="reviewButtons"><button class="returnBtn" type="button" data-answer="back" autofocus>'+safe(back)+'</button>'+
   (yes?'<button class="primary '+(danger?'danger':'')+'" id="accept" type="submit">'+safe(yes)+'</button>':'')+'</div></form>'
  const form=detailsBox.querySelector('form')
  function finish(action){
   const data=Object.fromEntries(new FormData(form))
   detailsBox.oncancel=null
   detailsBox.close()
   detailsBox.replaceChildren()
   resolve({action,...data})
  }
  detailsBox.oncancel=e=>{e.preventDefault();finish('back')}
  form.onclick=e=>{
   const button=e.target.closest('[data-answer]')
   if(button){e.preventDefault();e.stopPropagation();finish(button.dataset.answer)}
  }
  form.onsubmit=e=>{
   e.preventDefault();e.stopPropagation()
   if(yes)finish('yes')
  }
  detailsBox.showModal()
  if(setup)setup(form)
 })
}
function metadata(department,d){
 updateClock()
 return '<fieldset class="metaGroups"><legend>Отделение</legend>'+person().departments.map((name,i)=>
  '<label><input required type="radio" name="department" value="'+i+'" '+(department===name?'checked':'')+'><span>'+ic(symbols[i],17)+safe(name)+'</span></label>').join('')+
  '</fieldset><label class="dateSetting">Дата окончания<input name="day" type="date" required min="1900-01-01" max="'+today+'" value="'+safe(d)+'"></label>'
}
function describeGroup(group,date){
 return '<strong>'+safe(group)+'</strong><span> · '+ruDay(date)+'</span>'
}
function inlineError(message){
 const box=detailsBox.querySelector('.dialogError')
 if(box){box.textContent=message;box.hidden=false}
}
function verifyNumber(s){
 if(!s)return 'Введите номер медкарты.'
 if(s.length>55||!(/^[0-9A-ZА-ЯЁ][0-9A-ZА-ЯЁ ./_\-–]*$/.test(s)&&/[0-9]/.test(s)))return 'Проверьте полный номер медкарты.'
 return ''
}
