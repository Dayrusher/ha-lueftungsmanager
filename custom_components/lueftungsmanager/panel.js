const esc = s => String(s??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
const temp = v => v == null ? '—' : v.toFixed(1).replace('.',',')+' °C'
const btn = (op,title,id='') => `<button data-op="${op}" data-id="${esc(id)}">${esc(title)}</button>`
const check = (k,title,on) => `<label><input type="checkbox" name="${k}" ${on?'checked':''}> ${esc(title)}</label>`
const clock = t => t>0 ? `<strong data-end="${t}"></strong>` : ''
const icon = name => `<ha-icon icon="mdi:${name}"></ha-icon>`
class LMPanel extends HTMLElement {
 constructor(){
  super()
  this.attachShadow({mode:'open'})
  this.shadowRoot.addEventListener('click',e=>{if(e.target.closest('[data-op]'))this.handle(e.target.closest('[data-op]').dataset)})
 }
 connectedCallback(){this.timer=setInterval(()=>this.tick(),1000);this.draw()}
 disconnectedCallback(){clearInterval(this.timer)}
 set hass(h){
  this.h=h
  const d=h.states['sensor.lueftungsmanager']?.attributes
  if(d!==this.d){this.d=d;if(!this.editing)this.draw()}
 }
 tick(){
  for(const el of this.shadowRoot.querySelectorAll('[data-end]')){
   let n=Math.max(0,Math.ceil(+el.dataset.end-Date.now()/1000))
   if(el.nextElementSibling?.tagName==="PROGRESS")el.nextElementSibling.value=n
   el.textContent=[...(n>=3600?[Math.floor(n/3600)]:[]),Math.floor(n/60)%60,n%60].map(x=>String(x).padStart(2,'0')).join(':')
  }
 }
 async handle({op,id}){
  let data={}
  if(op==='menu'){this.dispatchEvent(new CustomEvent('hass-toggle-menu',{bubbles:true,composed:true}));return}
  if(['home','rooms','config','edit'].includes(op)){
   this.scrollTop=0;this.page=op;this.id=id;this.editing=['config','edit'].includes(op);this.draw();return
  }
  if(op==='sort'){
   this.page='sort';this.editing=true;this.order=this.d.order.slice();this.draw();return
  }
  if(op==='up'||op==='down'){
   const a=this.order.indexOf(id),b=a+(op==='up'?-1:1)
   if(a<0||b<0||b>=this.order.length)return
   this.order.splice(b,0,this.order.splice(a,1)[0])
   this.draw()
   const row=this.shadowRoot.querySelectorAll('.sortrow')[b]
   row.querySelector(`[data-op="${op}"]:enabled`)?.focus()
   row.scrollIntoView({block:'nearest'})
   return
  }
  if(op==='save'&&this.page==='sort'){
   op='order';data={order:this.order}
  }else if(op==='save'){
   const f=this.shadowRoot.querySelector('form')
   if(!f.reportValidity())return
   const x=new FormData(f)
   if(this.page==='config'){
    op='settings'
    data=this.settingsData(f)
    if(this.d.cfg.observe&&!data.observe&&!confirm('Automatische Benachrichtigungen an die ausgewählten Geräte einschalten?'))return
   }else{
    op='room';id=this.id
    data={name:x.get('name').trim(),temp:x.get('temp'),humidity:x.get('humidity'),enabled:x.has('enabled'),contacts:{},doors:x.getAll('contact').filter(k=>x.get('symbol_'+k)==='door')}
    for(const k of x.getAll('contact'))data.contacts[k]=x.has('sleep_'+k)
    if(!Object.keys(data.contacts).length){alert('Mindestens einen Kontakt auswählen.');return}
   }
  }
  if(['delete','reset'].includes(op)&&!confirm(op==='delete'?'Raum und Schlafzuordnungen entfernen?':'Vorgang zurücksetzen und neu bewerten?'))return
  try{
   await this.h.callService('lueftungsmanager','bedienen',{op,id,data})
   if(this.editing){this.scrollTop=0;this.page=(op==='room'||op==='order')?'rooms':'home';this.editing=false}
   this.draw()
  }catch(e){alert(e.message||String(e))}
 }
 name(k){return this.h.states[k]?.attributes.friendly_name||k}
 area(id){
  const e=this.h.entities?.[id],dev=this.h.devices?.[e?.device_id]
  return e?.area_id||dev?.area_id
 }
 picker(k,title,selected){
  const multi=k==='contact'
  const box=this.shadowRoot.querySelector('#'+k)
  const doors=new Set(this.d.rooms[this.id]?.doors||[])
  const symbol=i=>`<label class="symbol">Symbol <select name="symbol_${esc(i)}"><option value="window" ${doors.has(i)?'':'selected'}>Fenster</option><option value="door" ${doors.has(i)?'selected':''}>Tür</option></select></label>`
  const chosen=new Map(multi?Object.entries(selected):selected?[[selected,true]]:[])
  const none=k==='temp'?'Ohne Thermometer – nur Stoßlüften':'Ohne Luftfeuchtigkeitssensor'
  box.innerHTML=`<h3>${title}</h3><div class="chosen"></div><details><summary>${multi?'Kontakt hinzufügen':'Sensor auswählen oder wechseln'}</summary>
  <input type="search" aria-label="${title} suchen" placeholder="Name, Gerät oder Entitäts-ID">
  <label><input type="checkbox">Weitere ${multi?'binäre Sensoren':'Sensoren'} anzeigen</label><div class="results"></div></details>`
  const [query,all]=box.querySelectorAll('details input')
  const results=box.querySelector('.results'),current=box.querySelector('.chosen')
  const info=i=>{
   const e=this.h.entities?.[i],d=this.h.devices?.[e?.device_id],a=this.h.states[i]
   const device=d?.name_by_user||d?.name||''
   const value=!a||['unknown','unavailable'].includes(a.state)?'nicht verfügbar':multi?(a.state==='on'?'offen':'geschlossen'):a.state+' '+(a.attributes.unit_of_measurement||'')
   return `<span><b>${esc(this.name(i))} · ${esc(value)}</b><small>${esc([this.h.areas?.[this.area(i)]?.name,device,i].filter(Boolean).join(' · '))}</small></span>`
  }
  const render=()=>{
   current.innerHTML=[...chosen].map(([i,on])=>`<div class="item"><input type="hidden" name="${k}" value="${esc(i)}">${info(i)}${k!=='outside'?`<button type="button" data-remove="${esc(i)}">Entfernen</button>`:''}${multi?symbol(i)+check('sleep_'+i,'Schlafprüfung',on):''}</div>`).join('')||(!multi?`<input type="hidden" name="${k}" value=""><p>${none}</p>`:'<p>Noch kein Kontakt zugeordnet</p>')
   search()
  }
  const search=()=>{
   const norm=x=>String(x||'').toLowerCase().replaceAll('ß','ss').replaceAll('ü','ue').replaceAll('ä','ae').replaceAll('ö','oe')
   const tokens=norm(query.value).split(/\s+/)
   const area=this.area(this.shadowRoot.querySelector('[name=contact]')?.value)||Object.keys(this.h.areas||{}).find(a=>norm(this.h.areas[a].name)===norm(this.shadowRoot.querySelector('[name=name]')?.value))
   const hits=[]
   for(const [i,s] of Object.entries(this.h.states)){
    if(!i.startsWith(multi?'binary_sensor.':'sensor.')||chosen.has(i)||i==='sensor.lueftungsmanager')continue
    const a=s.attributes,dc=a.device_class
    const ok=multi?['window','door','opening','garage_door'].includes(dc):k==='humidity'?dc==='humidity'||(a.unit_of_measurement==='%'&&/humidity|feucht/i.test(i+this.name(i))):dc==='temperature'||['°C','°F'].includes(a.unit_of_measurement)
    if(!ok&&!all.checked)continue
    const d=this.h.devices?.[this.h.entities?.[i]?.device_id],ar=this.area(i)
    const hay=norm([i,this.name(i),d?.name,d?.name_by_user,this.h.areas?.[ar]?.name].join(' '))
    if(tokens.every(x=>hay.includes(x)))hits.push([i,(ok?2:0)+(area&&ar===area?1:0)])
   }
   hits.sort((a,b)=>b[1]-a[1]||this.name(a[0]).localeCompare(this.name(b[0]),'de'))
   results.innerHTML=hits.map(([i])=>`<button type="button" data-add="${esc(i)}">${info(i)}＋</button>`).join('')||'<p>Keine passenden Treffer</p>'
  }
  query.oninput=all.onchange=search
  box.querySelector('details').ontoggle=search
  current.onchange=e=>{
   const field=e.target
   if(field.name.startsWith('symbol_')){
    const key=field.name.slice(7)
    if(field.value==='door')doors.add(key);else doors.delete(key)
   }else if(field.name.startsWith('sleep_'))chosen.set(field.name.slice(6),field.checked)
  }
  current.onclick=e=>{const i=e.target.dataset.remove;if(i){chosen.delete(i);render()}}
  results.onclick=e=>{
   const i=e.target.closest('[data-add]')?.dataset.add
   if(!i)return
   if(!multi){chosen.clear();box.querySelector('details').open=false}
   chosen.set(i,true);query.value='';render()
  }
  render()
 }
 outputs(c){
  const root=this.shadowRoot, form=root.querySelector('form')
  const get=id=>root.querySelector('#'+id)
  const browseOptions=async service_data=>(await this.h.callWS({
   type:'call_service',domain:'lueftungsmanager',service:'browse',service_data,return_response:true
  })).response
  const browsers=new Map()
  for(const dev of Object.values(this.h.devices||{})){
   for(const [domain,id] of dev.identifiers||[]){
    if(domain==='browser_mod'&&id)browsers.set(id,dev.name_by_user||dev.name||id)
   }
  }
  const pretty=id=>browsers.get(id)||this.name(id)
  const item=(id,title)=>`<button type="button" data-choice="${esc(id)}"><span>${esc(title)}<small>${esc(id)}</small></span> ＋</button>`
  const choose=(box,title,domain,selected,add)=>{
   box.innerHTML=`<details><summary>${title}</summary><input type="search" aria-label="${title}" placeholder="Name oder ID suchen"><div class="results"></div></details>`
   const input=box.querySelector('input'), results=box.querySelector('.results')
   const render=()=>{
    const q=input.value.trim(), term=q.toLowerCase()
    const ids=domain==='browser'?[...browsers.keys()]:Object.keys(this.h.states).filter(i=>!domain||i.startsWith(domain+'.'))
    const hits=ids.filter(i=>!selected.includes(i)&&(i+' '+pretty(i)).toLowerCase().includes(term)).sort((a,b)=>pretty(a).localeCompare(pretty(b),'de'))
    results.innerHTML=hits.slice(0,40).map(i=>item(i,pretty(i))).join('')
    if(domain==='browser'&&q&&!/[,\s]/.test(q)&&!ids.includes(q)&&!selected.includes(q)&&!['this','all','*'].includes(term))results.innerHTML+=item(q,'Browser-ID übernehmen')
    if(domain==='browser'&&!q)results.insertAdjacentHTML('beforeend','<small>Fehlt ein Gerät? Browser-ID aus Browser Mod eingeben.</small>')
    if(!results.innerHTML)results.textContent=domain==='browser'?'Browser-ID aus Browser Mod eingeben':'Keine Treffer'
    if(hits.length>40)results.innerHTML+='<small>Weitere Treffer über die Suche</small>'
   }
   box.querySelector('details').ontoggle=()=>{if(box.querySelector('details').open)render()}
   input.oninput=render
   input.onkeydown=e=>{if(e.key==='Enter')e.preventDefault()}
   results.onclick=e=>{const el=e.target.closest('[data-choice]');if(el)add(el.dataset.choice)}
  }
  const remove=(id,label)=>`<button type="button" aria-label="${esc(label)} entfernen" data-drop="${esc(id)}">Entfernen</button>`
  const select=(box,label,domain,value,multi,change)=>{
   let ids=value.split(',').map(i=>i.trim()).filter(Boolean)
   const draw=()=>{
    box.innerHTML=`<strong class="targetLabel">${label}</strong>`+ids.map(i=>`<div class="target">${esc(pretty(i))}${remove(i,pretty(i))}</div>`).join('')+'<div class="select"></div>'
    const set=next=>{ids=next;change(ids.join(','));draw()}
    for(const el of box.querySelectorAll('[data-drop]'))el.onclick=()=>set(ids.filter(i=>i!==el.dataset.drop))
    choose(box.querySelector('.select'),label+(multi?' hinzufügen':' auswählen'),domain,ids,i=>set(multi?[...ids,i]:[i]))
   }
   draw()
  }
  const values={...c}
  for(const [key,title,domain,multi] of [
   ['player','Media Player','media_player',true],['tts','Sprachdienst','tts'],['volume_helper','Lautstärke in %','input_number'],
   ['priority','Vorrangliste','todo'],['inhibit','Stummschaltung bei Aktivität','',true]
  ])select(get('out_'+key),title,domain,c[key],multi,v=>values[key]=v)
  const tabs=c.browser.split(',').map((id,n)=>({id,screen:c.screen.split(',')[n]||'',foreground:c.foreground.split(',')[n]||''})).filter(t=>t.id||t.screen||t.foreground)
  const drawTabs=()=>{
   const box=get('tablets')
   box.innerHTML=tabs.map((t,n)=>`<div class="item"><div class="target"><b>${esc(browsers.get(t.id)||t.id||'Ohne Browser-ID')}</b>${remove(n,'Tablet')}</div><small>${esc(t.id)}</small><div class="screen"></div><div class="foreground"></div></div>`).join('')+'<div class="addTab"></div>'
   box.querySelectorAll('.item').forEach((el,n)=>{
    const t=tabs[n]
    el.querySelector('[data-drop]').onclick=()=>{tabs.splice(n,1);drawTabs()}
    select(el.querySelector('.screen'),'Bildschirm','switch',t.screen,false,v=>t.screen=v)
    select(el.querySelector('.foreground'),'Vordergrund','button',t.foreground,false,v=>t.foreground=v)
   })
   choose(box.querySelector('.addTab'),'Tablet hinzufügen','browser',tabs.map(t=>t.id),id=>{
    if(tabs.length===1&&!tabs[0].id)tabs[0].id=id
    else tabs.push({id,screen:'',foreground:''})
    drawTabs()
   })
  }
  drawTabs()
  browseOptions({tablets:true}).then(({devices})=>{
   if(!form.isConnected)return
   for(const [id,title] of Object.entries(devices))browsers.set(id,title)
   if(!get('tablets').querySelector('details[open]'))drawTabs()
  }).catch(()=>{})
  this.outputData=()=>({
   ...Object.fromEntries(['player','tts','volume_helper','priority','inhibit'].map(k=>[k,values[k]])),
   browser:tabs.map(t=>t.id).join(','),screen:tabs.map(t=>t.screen).join(','),foreground:tabs.map(t=>t.foreground).join(',')
  })
  const media=get('media'), chime=form.elements.namedItem('chime')
  const browse=async(path=[])=>{
   media.textContent='Medien werden geladen …'
   try{
    const result=await browseOptions(path.length?{location:path.at(-1)}:{})
    const entries=(result.children||[]).filter(x=>x.can_expand||x.can_play&&(x.media_class==='music'||x.media_content_type?.startsWith('audio')))
    media.innerHTML=(path.length?'<button type="button" data-back>← Zurück</button>':'')+entries.map((x,i)=>`<button type="button" data-media="${i}">${x.can_expand?'▸ ':'♪ '}${esc(x.title)}</button>`).join('')
    if(!entries.length)media.innerHTML+='<small>Keine Audiodateien gefunden. Alternativ URL eintragen.</small>'
    media.onclick=e=>{
     if(e.target.hasAttribute('data-back'))return browse(path.slice(0,-1))
     const x=entries[e.target.dataset.media]
     if(!x)return
     if(x.can_expand)return browse([...path,x.media_content_id])
     chime.value=x.media_content_id
     media.textContent=x.title
    }
   }catch{media.textContent='Medienbrowser nicht verfügbar. Bitte Medien-URL eintragen.'}
  }
  get('browse').onclick=()=>browse()
  get('preview').onclick=async e=>{
   if(!form.reportValidity()||!confirm('Jetzt eine echte Testmeldung an die ausgewählten Geräte senden? Auch im Beobachtungsmodus können Ton und Sprache laufende Wiedergaben unterbrechen.'))return
   const button=e.currentTarget, status=get('previewStatus')
   button.disabled=true;status.textContent='Test läuft …'
   try{
    await this.h.callService('lueftungsmanager','bedienen',{op:'test',data:this.settingsData(form)})
    status.textContent='Test gesendet. Bitte die Ausgabe an den Geräten prüfen.'
   }catch(err){status.textContent=err.message||String(err)}
   finally{button.disabled=false}
  }
 }
 settingsData(form){
  const x=new FormData(form),data={}
  for(const [k,v] of Object.entries(this.d.cfg))data[k]=typeof v==='boolean'?x.has(k):typeof v==='number'?Number(x.get(k)):x.get(k)
  return Object.assign(data,this.outputData())
 }
 settings(c){
  const field=(k,name,u,hint,min,max)=>`<label>${name} <small>${u} · ${hint}</small><input type="number" step="${['low','high'].includes(k)?'0.1':'1'}" min="${min}" max="${max}" name="${k}" value="${c[k]}" required></label>`
  return `<form class="grid">
  <section><h2>Allgemein</h2>${check('active','Automatik aktiv',c.active)}<small>Die Schlafprüfung bleibt unabhängig aktiv.</small><div id="outside"></div></section>
  <section><h2>Temperaturgrenzen</h2>${field('low','Mindestaußentemperatur für Dauerlüften','°C','Darunter läuft ein Timer.',-40,50)}${field('high','Obere Komforttemperatur','°C','Darüber nur unbegrenzt lüften, wenn es draußen kühler ist als im Raum.',-40,50)}</section>
  <section><h2>Zeiteinstellungen</h2>${field('minutes','Stoßlüftungsdauer','Minuten','Zeit bis zur ersten Warnung.',1,180)}${field('extra','Lüftungsverlängerung','Minuten','Zusatzzeit je Verlängerung.',1,180)}${field('hours','Wohnungsweite Pausendauer','Stunden','Gilt ab der nächsten Pause.',1,168)}</section>
  <section><h2>Akustische Warnung</h2>${check('sound','Warnton abspielen',c.sound)}${check('speech','Sprachausgabe aktivieren',c.speech)}
  <label>Ansagetext<textarea name="message" rows="3" required maxlength="300">${esc(c.message)}</textarea></label><small>Der konfigurierte Sprachdienst erhält den Ansagetext. Bei aktivem Warnton folgt die Ansage nach zwei Sekunden.</small>
  ${field('repeat','Warnwiederholungsintervall','Sekunden','Wartezeit nach jeder Ausgabe.',5,3600)}</section>
  <section><h2>Tablet und Benachrichtigungen</h2>${check('popup','Gemeinsames Tablet-Popup',c.popup)}${check('observe','Beobachtungsmodus',c.observe)}<small>Im Beobachtungsmodus laufen die Timer ohne Ton, Sprache und Popup.</small></section>
  <section><h2>Erweiterte Einstellungen</h2>${field('stable','Temperaturstabilisierung','Sekunden','So lange muss eine Änderung bestehen, bevor die Lüftungsart wechselt.',0,3600)}${field('age','Maximales Messwertalter','Minuten','Ältere Temperaturwerte erlauben nur Stoßlüften.',1,1440)}
  <details><summary>Vorrang und Stummschaltung</summary><small>Eine nicht leere Liste oder aktive Sperren verhindern die Ausgabe.</small><div id="out_priority"></div><div id="out_inhibit"></div></details></section>
  <section class="outputs"><details><summary>Ausgabeziele · Tablets und Media Player</summary>
  <div class="grid"><div><h3>Tablets</h3><small>Browser Mod auswählen oder die Browser-ID eingeben. Bildschirm und Vordergrund sind optional.</small><div id="tablets"></div></div>
  <div><h3>Audio</h3><div id="out_player"></div><div id="out_tts"></div><div id="out_volume_helper"></div></div>
  <div><h3>Warnton</h3><label>Medien-URL oder Medien-ID<input name="chime" value="${esc(c.chime)}"></label><small>Keine Zugangsdaten eintragen.</small>
  <button type="button" id="browse">Medien durchsuchen</button><div class="results" id="media"></div></div></div>
  <button type="button" id="preview">Benachrichtigung testen</button><small role="status" id="previewStatus"></small></details></section></form>`
 }
 card(i,r,manage,c){
  const manual=i==='manual'
  const color=({'Geschlossen':'#258452','Dauerlüften':'#008581','Stoßlüften':'#2275ca','Warnung':'#cf3434','Quittiert':'#8654bc','Pausiert':'#bb6700','Kontakt unklar':'#bb6700'})[r.status]||'#7c8893'
  const symbol=manual?'timer-outline':/bad/i.test(r.name)?'shower':/kinder/i.test(r.name)?'teddy-bear':/wohn/i.test(r.name)?'sofa-outline':/schlaf/i.test(r.name)?'bed-outline':/küche/i.test(r.name)?'stove':'home-outline'
  const error=!manual&&[!r.temp?'Ohne Thermometer · nur Stoßlüften':r.inside==null?'Temperatur fehlt oder ist veraltet':'',r.humidity&&r.moisture==null?'Luftfeuchte nicht verfügbar':''].filter(Boolean).join(' · ')
  return `<section style="--state:${color}"><div class="line"><h2>${icon(symbol)} ${esc(r.name)}</h2><span class="pill">${r.status==='Warnung'?'Zeit abgelaufen':r.status}</span></div>
  ${manual?'':`<div class="values">${icon('thermometer')} ${temp(r.inside)} ${r.humidity?icon('water-percent')+' '+(r.moisture==null?'—':Math.round(r.moisture)+' %'):''}</div>`}
  ${r.status==='Stoßlüften'?clock(r.end)+`<progress max="${Math.max(1,r.end-r.start)}"></progress>`:''}
  ${Object.entries(r.values||{}).map(([k,v])=>`<p>${icon(!['on','off'].includes(v)?'alert-outline':r.doors?.includes(k)?(v==='on'?'door-open':'door-closed'):(v==='on'?'window-open-variant':'window-closed-variant'))} ${esc(this.name(k))} · ${v==='on'?'offen':v==='off'?'geschlossen':'nicht erreichbar'}${manage&&r.contacts[k]?' · Schlafprüfung':''}</p>`).join('')}
  ${error?`<p class="error">${icon('alert-circle-outline')} ${error}</p>`:''}
  <div class="actions">${manage?btn('edit','Bearbeiten',i)+btn('reset','Zurücksetzen',i)+btn('delete','Entfernen',i):(r.status==='Warnung'?btn('extend','＋ '+c.extra+' Min.',i):'')+(manual||r.since&&r.status!=='Quittiert'?btn('ack',manual?'Beenden':'Quittieren',i):'')}</div></section>`
 }
 draw(){
  if(!this.d)return
  const {cfg:c,rooms,outside,pause,tablet_error}=this.d
  const admin=this.h.user.is_admin,manage=this.page==='rooms'
  const list=(this.d.order||Object.keys(rooms)).filter(i=>i!=='manual'&&rooms[i]).map(i=>[i,rooms[i]])
  if(!manage&&rooms.manual)list.push(['manual',rooms.manual])
  if(!manage)list.sort((a,b)=>Number(b[1].status==='Warnung')-Number(a[1].status==='Warnung'))
  const count=list.flatMap(([,r])=>Object.values(r.values||{})).filter(x=>x==='on').length
  const doorCount=list.reduce((n,[,x])=>n+(x.doors||[]).filter(k=>x.values[k]==='on').length,0)
  const alarms=list.filter(([,r])=>r.status==='Warnung').length
  const r=rooms[this.id]||{enabled:true,contacts:{}}
  let body=''
  if(this.page==='sort'){
   body=`<section><h2>Räume sortieren</h2>${this.order.map((key,n)=>{
    const name=esc(rooms[key]?.name||'Raum entfernt')
    const arrow=(op,label,glyph,disabled)=>`<button data-op="${op}" data-id="${esc(key)}" aria-label="${name} nach ${label}" ${disabled?'disabled':''}>${glyph}</button>`
    return `<div class="sortrow"><span>${n+1}. ${name}</span>${arrow('up','oben','↑',!n)}${arrow('down','unten','↓',n===this.order.length-1)}</div>`
   }).join('')}</section>`
  }else if(this.page==='edit'){
   body=`<form><section><h2>${this.id?'Raum bearbeiten':'Raum hinzufügen'}</h2><label>Name<input name="name" required maxlength="60" value="${esc(r.name)}"></label>${check('enabled','Überwachung aktiv',r.enabled)}</section>
   <section><div id="contact"></div><small>Die Schlafprüfung gilt je Kontakt, auch bei deaktivierter Überwachung.</small></section>
   <div class="grid"><section id="temp"></section><section id="humidity"></section></div></form>`
  }else if(this.page==='config')body=this.settings(c)
  else body=`${manage?btn('edit','＋ Raum hinzufügen')+(list.length>1&&this.d.order?btn('sort','↕ Räume sortieren'):''):`<section class="summary"><div class="line"><div class="values">${icon('weather-partly-cloudy')} ${temp(outside)} außen</div><b>Automatik ${c.active?'aktiv':'aus'}</b></div>
  <p>${icon('window-open-variant')} ${count-doorCount} Fenster offen${doorCount?' · '+doorCount+(doorCount===1?' Tür offen':' Türen offen'):''}　 ${icon('bell-outline')} ${alarms} ${alarms===1?'Warnung':'Warnungen'}</p>
  ${outside==null?'<p class="error">Außentemperatur fehlt oder ist veraltet · nur Stoßlüften</p>':''}
  ${pause?'Pause für alle Räume '+clock(pause)+btn('resume','Pause beenden'):btn('pause',c.hours+' Std. pausieren')+btn('manual','10 Min. lüften')}</section>`}
  <div class="grid cards">${list.map(([i,x])=>this.card(i,x,manage,c)).join('')}</div>`
  this.shadowRoot.innerHTML=`<style>
  :host{display:block;height:100%;overflow:auto;background:var(--primary-background-color);color:var(--primary-text-color);font:16px/1.45 var(--primary-font-family,system-ui);--accent:var(--primary-color,#008abc);--edge:var(--divider-color,#8885)}
  main{max-width:1080px;margin:auto;padding:0 clamp(10px,2vw,24px) 32px}
  nav,footer,.line{display:flex;align-items:center;flex-wrap:wrap;gap:6px;justify-content:space-between}
  nav,footer{position:sticky;top:0;background:var(--primary-background-color);padding:10px 0;z-index:2;justify-content:flex-start}
  footer{top:auto;bottom:0}
  button,input,textarea,summary{font:inherit;border:1px solid var(--edge);border-radius:13px;padding:11px;background:var(--card-background-color);color:inherit;max-width:100%;box-sizing:border-box}
  button,summary{cursor:pointer;margin:3px 2px;min-height:46px;font-weight:550;font-size:15px}
  button:hover,summary:hover,.summary,.chosen .item{background:color-mix(in srgb,var(--accent) 8%,var(--card-background-color))}
  button[data-op=save],button[data-op=extend],button[data-op=resume]{background:var(--accent);color:var(--text-primary-color,white)}
  button[data-op=delete]{color:var(--error-color,#ce4545)}
  .grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(330px,100%),1fr));gap:14px;align-items:start}
  .grid.cards,form.grid{align-items:stretch}
  .cards>section{display:flex;flex-direction:column}
  .cards p{margin:8px 0}
  .actions{margin-top:auto}
  .actions:empty{display:none}
  .sortrow{display:flex;align-items:center;border-top:1px solid var(--edge);padding:5px 0}
  .sortrow span{flex:1;min-width:0}
  .sortrow button{min-width:46px;font-size:20px}
  .sortrow button:disabled{opacity:.3;cursor:default}
  section{min-width:0;padding:clamp(14px,2vw,22px);background:var(--ha-card-background,var(--card-background-color));border-radius:var(--ha-card-border-radius,20px);border:1px solid var(--edge);overflow-wrap:anywhere}
  .summary,form>section{margin-bottom:14px}
  h2,h3{font-size:20px;margin:6px 0 12px}h3{font-size:17px}
  .pill{border-radius:20px;background:color-mix(in srgb,var(--state) 16%,transparent);padding:6px 12px;font-weight:600;font-size:14px}
  .pill:before{content:'';display:inline-block;width:10px;height:10px;border-radius:50%;background:var(--state);margin-right:7px}
  .values,strong{display:block;font-size:25px;font-weight:550;letter-spacing:-.4px;margin:8px 0}
  strong{font-size:36px;font-variant-numeric:tabular-nums}progress{width:100%;accent-color:var(--state)}
  ha-icon{color:var(--state,var(--accent));vertical-align:middle}.error ha-icon{color:var(--warning-color,orange)}
  label{display:block;margin:14px 0;font-weight:500;cursor:pointer}small,textarea,input:not([type=checkbox]){display:block;width:100%;margin-top:5px}
  input[type=checkbox]{width:22px;height:22px;vertical-align:middle;accent-color:var(--accent)}
  small{color:var(--secondary-text-color);font-size:14px;font-weight:400;overflow-wrap:anywhere}
  .item{padding:12px;border-radius:14px;margin:6px 0}.item label{display:inline-block;margin:4px}
  .symbol select{font:inherit;padding:10px 14px;min-height:44px;background:var(--card-background-color);color:inherit;border:1px solid var(--edge);border-radius:12px;margin:0 10px 0 6px}
  .outputs{grid-column:1/-1}.outputs>details>summary{font-size:19px}
  .outputs .grid{margin:14px 0}.outputs .grid>div{min-width:0}
  .target{display:flex;align-items:center;justify-content:space-between;gap:6px;overflow-wrap:anywhere}
  .targetLabel{font-size:16px;margin:12px 0 4px;letter-spacing:normal}
  #preview{background:var(--accent);color:var(--text-primary-color,white)}
  .results{max-height:300px;overflow:auto}.results button{display:flex;justify-content:space-between;text-align:left;width:98%;overflow-wrap:anywhere}
  @media(max-width:560px){nav button{font-size:13px;padding:8px;margin:0}nav{gap:4px}h2{font-size:18px}.values{font-size:21px}}
  </style><main><nav>${btn('menu','☰')}${btn('home','Übersicht')}${admin?btn('rooms','Räume')+btn('config','Einstellungen'):''}</nav>
  ${c.observe?'<p>Beobachtungsmodus · keine Tablet-Ausgabe</p>':''}${esc(tablet_error)}${body}${this.editing?'<footer>'+btn('save','Speichern')+btn(this.page==='sort'?'rooms':'home','Abbrechen')+'</footer>':''}</main>`
  const f=this.shadowRoot.querySelector('form')
  if(f)f.onsubmit=e=>e.preventDefault()
  if(this.page==='edit'){
   this.picker('contact','Fensterkontakte',r.contacts)
   this.picker('temp','Raumtemperatur',r.temp)
   this.picker('humidity','Luftfeuchtigkeit · nur Anzeige',r.humidity)
  }else if(this.page==='config'){this.picker('outside','Außentemperatur',c.outside);this.outputs(c)}
  this.tick()
 }
}
if(!customElements.get('lm-panel'))customElements.define('lm-panel',LMPanel)
