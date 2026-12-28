const glyphs = {"Stethoscope":"<path d=\"M11 2v2\" /><path d=\"M5 2v2\" /><path d=\"M5 3H4a2 2 0 0 0-2 2v4a6 6 0 0 0 12 0V5a2 2 0 0 0-2-2h-1\" /><path d=\"M8 15a6 6 0 0 0 12 0v-3\" /><circle cx=\"20\" cy=\"10\" r=\"2\" />","Brain":"<path d=\"M12 18V5\" /><path d=\"M15 13a4.17 4.17 0 0 1-3-4 4.17 4.17 0 0 1-3 4\" /><path d=\"M17.598 6.5A3 3 0 1 0 12 5a3 3 0 1 0-5.598 1.5\" /><path d=\"M17.997 5.125a4 4 0 0 1 2.526 5.77\" /><path d=\"M18 18a4 4 0 0 0 2-7.464\" /><path d=\"M19.967 17.483A4 4 0 1 1 12 18a4 4 0 1 1-7.967-.517\" /><path d=\"M6 18a4 4 0 0 1-2-7.464\" /><path d=\"M6.003 5.125a4 4 0 0 0-2.526 5.77\" />","HeartPulse":"<path d=\"M2 9.5a5.5 5.5 0 0 1 9.591-3.676.56.56 0 0 0 .818 0A5.49 5.49 0 0 1 22 9.5c0 2.29-1.5 4-3 5.5l-5.492 5.313a2 2 0 0 1-3 .019L5 15c-1.5-1.5-3-3.2-3-5.5\" /><path d=\"M3.22 13H9.5l.5-1 2 4.5 2-7 1.5 3.5h5.27\" />","Bone":"<path d=\"M17 10c.7-.7 1.69 0 2.5 0a2.5 2.5 0 1 0 0-5 .5.5 0 0 1-.5-.5 2.5 2.5 0 1 0-5 0c0 .81.7 1.8 0 2.5l-7 7c-.7.7-1.69 0-2.5 0a2.5 2.5 0 0 0 0 5c.28 0 .5.22.5.5a2.5 2.5 0 1 0 5 0c0-.81-.7-1.8 0-2.5Z\" />","PanelRightClose":"<rect width=\"18\" height=\"18\" x=\"3\" y=\"3\" rx=\"2\" /><path d=\"M15 3v18\" /><path d=\"m8 9 3 3-3 3\" />","Minus":"<path d=\"M5 12h14\" />","Minimize2":"<path d=\"m14 10 7-7\" /><path d=\"M20 10h-6V4\" /><path d=\"m3 21 7-7\" /><path d=\"M4 14h6v6\" />","Square":"<rect width=\"18\" height=\"18\" x=\"3\" y=\"3\" rx=\"2\" />","X":"<path d=\"M18 6 6 18\" /><path d=\"m6 6 12 12\" />","Sun":"<circle cx=\"12\" cy=\"12\" r=\"4\" /><path d=\"M12 2v2\" /><path d=\"M12 20v2\" /><path d=\"m4.93 4.93 1.41 1.41\" /><path d=\"m17.66 17.66 1.41 1.41\" /><path d=\"M2 12h2\" /><path d=\"M20 12h2\" /><path d=\"m6.34 17.66-1.41 1.41\" /><path d=\"m19.07 4.93-1.41 1.41\" />","MoonStar":"<path d=\"M18 5h4\" /><path d=\"M20 3v4\" /><path d=\"M20.985 12.486a9 9 0 1 1-9.473-9.472c.405-.022.617.46.402.803a6 6 0 0 0 8.268 8.268c.344-.215.825-.004.803.401\" />","Check":"<path d=\"M20 6 9 17l-5-5\" />","ChevronRight":"<path d=\"m9 18 6-6-6-6\" />","Search":"<path d=\"m21 21-4.34-4.34\" /><circle cx=\"11\" cy=\"11\" r=\"8\" />","ChevronDown":"<path d=\"m6 9 6 6 6-6\" />","PanelRightOpen":"<rect width=\"18\" height=\"18\" x=\"3\" y=\"3\" rx=\"2\" /><path d=\"M15 3v18\" /><path d=\"m10 15-3-3 3-3\" />","CalendarDays":"<path d=\"M8 2v4\" /><path d=\"M16 2v4\" /><rect width=\"18\" height=\"18\" x=\"3\" y=\"4\" rx=\"2\" /><path d=\"M3 10h18\" /><path d=\"M8 14h.01\" /><path d=\"M12 14h.01\" /><path d=\"M16 14h.01\" /><path d=\"M8 18h.01\" /><path d=\"M12 18h.01\" /><path d=\"M16 18h.01\" />","ChevronLeft":"<path d=\"m15 18-6-6 6-6\" />","CornerDownLeft":"<path d=\"M20 4v7a4 4 0 0 1-4 4H4\" /><path d=\"m9 10-5 5 5 5\" />","Plus":"<path d=\"M5 12h14\" /><path d=\"M12 5v14\" />","Undo2":"<path d=\"M9 14 4 9l5-5\" /><path d=\"M4 9h10.5a5.5 5.5 0 0 1 5.5 5.5a5.5 5.5 0 0 1-5.5 5.5H11\" />","PencilLine":"<path d=\"M13 21h8\" /><path d=\"m15 5 4 4\" /><path d=\"M21.174 6.812a1 1 0 0 0-3.986-3.987L3.842 16.174a2 2 0 0 0-.5.83l-1.321 4.352a.5.5 0 0 0 .623.622l4.353-1.32a2 2 0 0 0 .83-.497z\" />","Files":"<path d=\"M15 2h-4a2 2 0 0 0-2 2v11a2 2 0 0 0 2 2h8a2 2 0 0 0 2-2V8\" /><path d=\"M16.706 2.706A2.4 2.4 0 0 0 15 2v5a1 1 0 0 0 1 1h5a2.4 2.4 0 0 0-.706-1.706z\" /><path d=\"M5 7a2 2 0 0 0-2 2v11a2 2 0 0 0 2 2h8a2 2 0 0 0 1.732-1\" />","FileCheck2":"<path d=\"M10.5 22H6a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h8a2.4 2.4 0 0 1 1.706.706l3.588 3.588A2.4 2.4 0 0 1 20 8v6\" /><path d=\"M14 2v5a1 1 0 0 0 1 1h5\" /><path d=\"m14 20 2 2 4-4\" />","CheckCheck":"<path d=\"M18 6 7 17l-5-5\" /><path d=\"m22 10-7.5 7.5L13 16\" />","ArrowUpRight":"<path d=\"M7 7h10v10\" /><path d=\"M7 17 17 7\" />","CircleAlert":"<circle cx=\"12\" cy=\"12\" r=\"10\" /><line x1=\"12\" x2=\"12\" y1=\"8\" y2=\"12\" /><line x1=\"12\" x2=\"12.01\" y1=\"16\" y2=\"16\" />","CircleCheck":"<circle cx=\"12\" cy=\"12\" r=\"10\" /><path d=\"m9 12 2 2 4-4\" />","ArrowDown":"<path d=\"M12 5v14\" /><path d=\"m19 12-7 7-7-7\" />","ArrowUp":"<path d=\"m5 12 7-7 7 7\" /><path d=\"M12 19V5\" />","ArrowLeft":"<path d=\"m12 19-7-7 7-7\" /><path d=\"M19 12H5\" />","ArrowRight":"<path d=\"M5 12h14\" /><path d=\"m12 5 7 7-7 7\" />","Home":"<path d=\"M15 21v-8a1 1 0 0 0-1-1h-4a1 1 0 0 0-1 1v8\" /><path d=\"M3 10a2 2 0 0 1 .709-1.528l7-6a2 2 0 0 1 2.582 0l7 6A2 2 0 0 1 21 10v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z\" />","Columns3":"<rect width=\"18\" height=\"18\" x=\"3\" y=\"3\" rx=\"2\" /><path d=\"M9 3v18\" /><path d=\"M15 3v18\" />","TextCursorInput":"<path d=\"M12 20h-1a2 2 0 0 1-2-2 2 2 0 0 1-2 2H6\" /><path d=\"M13 8h7a2 2 0 0 1 2 2v4a2 2 0 0 1-2 2h-7\" /><path d=\"M5 16H4a2 2 0 0 1-2-2v-4a2 2 0 0 1 2-2h1\" /><path d=\"M6 4h1a2 2 0 0 1 2 2 2 2 0 0 1 2-2h1\" /><path d=\"M9 6v12\" />","Inbox":"<polyline points=\"22 12 16 12 14 15 10 15 8 12 2 12\" /><path d=\"M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z\" />","ArrowRightLeft":"<path d=\"m16 3 4 4-4 4\" /><path d=\"M20 7H4\" /><path d=\"m8 21-4-4 4-4\" /><path d=\"M4 17h16\" />","Trash2":"<path d=\"M10 11v6\" /><path d=\"M14 11v6\" /><path d=\"M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6\" /><path d=\"M3 6h18\" /><path d=\"M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2\" />"}
glyphs.Scalpel='<path d="m9 12 9.5-9.5a2.1 2.1 0 0 1 3 3L12 15M4 17l5-5 3 3-4 4c-2 2-4 2-6 2l2-4Z"/><path d="m13 8 3 3M14 21h8"/>'
const ic=(k,s=18,w=1.75)=>'<svg width="'+s+'" height="'+s+'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="'+w+'" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+glyphs[k]+'</svg>'
const icon=(a,k,title,s=18,cls='')=>'<button class="icon '+cls+'" type="button" data-do="'+a+'" title="'+title+'" aria-label="'+title+'">'+ic(k,s)+'</button>'
const logo='<div class="brand"><svg aria-hidden="true" width="32" height="32" viewBox="0 0 36 36"><path d="M3 9a5 5 0 0 1 5-5h5v28H8a5 5 0 0 1-5-5Z" fill="currentColor"/><path d="M15.5 15 24 4h9L22 18l11 14H22l-6.5-9Z" fill="currentColor"/><path d="M15.5 15 24 4h9L22 18l-3.1 3.9-3.4-4.1Z" fill="var(--logo)"/></svg><span>Картотека</span>'+(config.test?'<small>Тест</small>':'')+'</div>'

const escapeName=s=>s.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
const ops=config.staff.map(s=>escapeName(s.name))
let deps, symbols
function selectStaff(i){
 deps=config.staff[i].departments.map(escapeName)
 symbols=deps.map(d=>{
  const name=d.toLowerCase()
  if(name.includes('хирург'))return 'Scalpel'
  if(name.includes('травм'))return 'Bone'
  if(name.includes('неврол'))return 'Brain'
  if(name.includes('кардио'))return 'HeartPulse'
  return 'Stethoscope'
 })
}
selectStaff(0)
function face(i,size=36){
 i=i%5
 const [paper,hair,shirt,skin]=[
 ['#e3def3','#3d3031','#77679d','#ffdabd'],['#e1e9fa','#bc7140','#415878','#f9d1af'],['#f5e1d4','#7b4831','#c46245','#f5c2a0'],['#e3e1dc','#292630','#39405d','#e2ac89'],['#f3dfe7','#b48657','#a85d72','#ffdcbd']][i]
 const backs=['M15 49C8 34 10 14 26 10C46 6 55 18 53 47L43 52 21 51Z','M14 45Q8 10 31 9Q56 7 51 46Q39 54 14 45','M14 48Q9 45 12 36Q5 29 14 20C13 8 35 2 43 12Q58 14 54 29Q60 36 52 47L32 54Z','M14 44Q14 39 15 28Q14 10 30 9Q51 5 50 32L49 43Q38 49 14 44','M9 49Q17 44 14 26Q13 8 31 8Q53 6 51 31Q51 43 56 48L42 52H16Z']
 const fronts=['M16 33Q12 11 31 11Q53 11 49 35L46 29Q34 25 31 17Q27 25 19 27L18 33Z','M14 36Q14 10 33 11Q52 12 50 30L45 31Q33 28 27 19Q25 26 20 29L18 38Z','M12 32Q8 12 32 10Q51 10 51 35Q46 35 44 28Q35 28 30 19Q26 26 20 26L18 35Z','M15 26Q12 9 32 10Q49 8 50 32L45 27L40 19V25H26L25 20L23 25H19L18 33Z','M13 31Q15 9 34 10Q54 12 50 37L43 29L40 18Q34 26 20 27L16 34Z']
 return '<svg aria-hidden="true" width="'+size+'" height="'+size+'" class="portrait" viewBox="0 0 64 64"><rect width="64" height="64" fill="'+paper+'"/><g fill="'+hair+'">'+(i===1?'<circle cx="35" cy="10" r="10"/>':'')+'<path d="'+backs[i]+'"/></g><path fill="'+shirt+'" d="M4 66Q6 51 26 48H39Q59 51 60 66Z"/><path fill="'+skin+'" d="M26 39V48L23 49Q32 61 41 49L38 48V39Z"/><path d="M26 43Q31 51 38 47V39Z" fill="#b77462" opacity=".42"/><ellipse cx="32" cy="29" rx="14" ry="17.5" fill="'+skin+'"/><path fill="'+hair+'" d="'+fronts[i]+'"/><g fill="#382c30"><ellipse cx="26" cy="31" rx="1.25" ry="1.8"/><ellipse cx="38" cy="31" rx="1.25" ry="1.8"/></g><path d="M29.5 39.1q2.5 2 5 0" fill="none" stroke="#984941" stroke-linecap="round" stroke-width="1.5"/>'+(i===1||i===3?'<g fill="none" stroke="#473e48" stroke-width="1.35"><circle cx="25.5" cy="31" r="5.1"/><circle cx="38.5" cy="31" r="5.1"/><path d="M31 31h2"/></g>':'')+'<path d="M22 49 32 55 27 60 19 50ZM42 49 32 55 37 60 45 50" fill="#fff" opacity=".88"/></svg>'
}
const actions=(small=false)=>small?'':'<div class="window">'+icon('fold','PanelRightClose','Узкое окно рядом с КИС',18,'fold')+'</div>'
function palettes(){return '<div class="palettes" role="group" aria-label="Оформление">'+['Сумерки','Закат'].map((name,i)=>'<button data-do="theme-'+i+'" aria-label="'+name+'" aria-pressed="'+(mode===i)+'" title="'+name+'">'+ic(i?'Sun':'MoonStar',16)+name+'</button>').join('')+'</div>'}
function profileMenu(full=false){
return '<div class="people" role="group" aria-label="Выбор оператора">'+ops.map((n,i)=>'<button data-do="op-'+i+'" class="person '+(!full&&i===op?'chosen':'')+'" '+(!full?'aria-pressed="'+(i===op)+'"':'')+'>'+face(i,full?39:33)+'<span>'+n+'</span>'+ic(!full&&i===op?'Check':'ChevronRight',full?18:16)+'</button>').join('')+'</div>'
}
// Одинаковая отметка в боковой панели, узком окне и списке выбора.
function paintSentDepartments(){
 for(const button of $$('.dept,.shortDept')){
  const label=button.querySelector('span')
  const name=label.textContent
  const sent=departmentStatus.names.has(name)
  if(sent===button.classList.contains('sent'))continue
  const i=button.classList.contains('shortDept')?dep:Number(button.dataset.do.split('-')[1])
  button.classList.toggle('sent',sent)
  button.firstElementChild.outerHTML=ic(sent?'CircleCheck':symbols[i],20,sent?2:1.75)
  const title=sent?name+' · Есть отправленные карты за '+ruDay(day):name
  button.title=label.title=title
  button.setAttribute('aria-label',title)
 }
}
function departmentList(){
return '<div class="departments" role="group" aria-label="Выбор отделения">'+deps.map((n,i)=>'<button class="dept" data-do="dep-'+i+'" aria-pressed="'+(i===dep)+'">'+ic(symbols[i],20)+'<span title="'+n+'">'+n+'</span>'+(i===dep?ic('Check',16,2.1):'')+'</button>').join('')+'</div>'
}
function side(){
return '<aside class="rail"><div class="railTop">'+logo+'</div><div class="sideList"><div class="sectionLabel">Отделения'+icon('search','Search','Найти отделение',17)+'</div>'+departmentList()+'</div><div class="landscape">'+palettes()+'</div></aside>'
}
function userChip(){
return '<button class="userChip" aria-haspopup="dialog" aria-expanded="false" aria-label="Сменить оператора, '+ops[op]+'" data-do="operator">'+face(op,36)+'<span><b>'+ops[op]+'</b><small>Оператор</small></span>'+ic('ChevronDown',16)+'</button>'
}
// При сокращении заголовка номер отделения всегда остаётся на виду.
function departmentCaption(){
 const name=deps[dep],suffix=name.match(/ \d+(?:-\d+)?$/)
 return suffix?'<span class="deptStem">'+name.slice(0,suffix.index)+'</span>'+suffix[0]:name
}
function header(){
return '<header><div class="location"><span>'+(config.test?'Тестовый режим':'Стационар')+'</span>'+ic('ChevronRight',16)+'<h1 title="'+deps[dep]+'">'+departmentCaption()+'</h1></div><div class="topTools"><button data-do="mine" class="mineBtn">'+ic('Inbox',18)+'Мои отправки</button>'+userChip()+actions()+'</div></header>'
}
function shortHeader(){
return '<header class="slimHead">'+logo+'<div class="window">'+icon('mine','Inbox','Мои отправки',18)+icon('unfold','PanelRightOpen','Полное окно',18)+'</div></header><div class="shortContext"><button class="shortDept" data-do="departments" aria-haspopup="dialog" aria-expanded="false">'+ic(symbols[dep],20)+'<span title="'+deps[dep]+'">'+departmentCaption()+'</span>'+ic('ChevronDown',17)+'</button>'+userChip()+'</div>'
}
function intro(){
return '<section class="intro"><div class="cover">'+logo+palettes()+'</div><div class="greeting">'+actions(true)+'<div class="greetBody"><div class="hint">Стационар</div><h1>Выберите оператора</h1>'+profileMenu(true)+'</div></div></section>'
}