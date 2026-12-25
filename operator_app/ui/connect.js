// Этот модуль открывается только в окне запущенной программы.
const sessionKey = location.hash.slice(1)
async function request(path, data = {}) {
 const response = await fetch(path, {
  method:'POST', cache:'no-store', credentials:'omit', redirect:'error',
  headers:{'Content-Type':'application/json','X-Session':sessionKey},
  body:JSON.stringify(data)
 })
 const payload=await response.json()
 if(!response.ok && !payload.error)throw Error('Ошибка сохранения')
 return payload
}
const config=await request('/start')
if(config.test){
 document.title='Картотека · Тестовый режим'
 document.body.classList.add('testing')
}
