'use strict';
const $=s=>document.querySelector(s), all=s=>Array.from(document.querySelectorAll(s)), id=k=>document.getElementById(k);
const el=(tag,cls,text='')=>{const e=document.createElement(tag);e.className=cls;e.textContent=text;return e};
const btn=(text,fn)=>{const b=el('button','btn btn-secondary btn-sm',text);b.onclick=fn;return b};
let optional={},api,config,defaults,sites,video,perfil,timer,records=[],tab=0,fmt='mp4',selection=new Set(),indices=[];
const send=(op,data={})=>api.request(JSON.stringify({op,...data}));
const formats=['mp4','mp3','m4a'], modes=['clean','shuffle','strip','keep'], labels=['Limpo','Aleatório','Só título','Originais'];
const qualities=(node,f,q)=>{
 const list=f==='mp4'?['best','1080p','720p','480p','360p']:['192','320','128'];
 node.replaceChildren(...list.map(x=>new Option(x==='best'?'Melhor disponível':x+(f==='mp4'?'':' kbps'),x)));
 if(list.includes(q))node.value=q;
};
function toast(text){
 id('toast').textContent=text;id('toast').classList.add('show');
 clearTimeout(timer);timer=setTimeout(()=>id('toast').classList.remove('show'),3800);
}
function go(name){
 all('.screen').forEach(s=>s.classList.toggle('active',s.id==='screen-'+name));
 all('.nav-item').forEach(n=>n.classList.toggle('active',n.dataset.screen===name));
 if(name==='historico')send('refresh');
}
all('.nav-item').forEach(n=>n.onclick=()=>go(n.dataset.screen));
all('.titlebar-btn').forEach((b,i)=>b.onclick=()=>send('window',{action:['min','max','close'][i]}));
$('.titlebar').onmousedown=e=>{if(e.button===0&&!e.target.closest('button'))send('window',{action:'move'})};
$('.titlebar').ondblclick=e=>{if(!e.target.closest('button'))send('window',{action:'max'})};
const grip=el('div','');grip.id='grip';$('.win11-window').append(grip);grip.onmousedown=()=>send('window',{action:'resize'});
for(const screen of ['video','perfil']){
 const card=$('#screen-'+screen+' .card:last-child'), wrap=el('div','form-scroll');
 wrap.append(...Array.from(card.children).slice(0,-1));card.prepend(wrap);
}
all('label.field-label').forEach(l=>{const field=l.parentElement.querySelector('input,select,button');if(field?.id)l.htmlFor=field.id});
for(const key of ['profileDest','videoDest','dest']){
 id(key).addEventListener('mouseenter',()=>id(key).title=id(key).value);
 id(key).nextElementSibling.onclick=()=>send('browse',{key});
}
const menu=id('formatMenu'), trigger=$('.custom-select-wrap button');
function closeMenu(){menu.classList.remove('open');trigger.setAttribute('aria-expanded',false)}
trigger.onclick=()=>{
 if(menu.classList.contains('open'))return closeMenu();
 const rect=trigger.getBoundingClientRect(),parent=trigger.closest('.form-scroll').getBoundingClientRect();
 menu.style.top=parent.bottom-rect.bottom<menu.offsetHeight+6?'auto':'100%';
 menu.style.bottom=menu.style.top==='auto'?'42px':'auto';
 menu.classList.add('open');trigger.setAttribute('aria-expanded',true);
 $('.custom-option.selected').focus({preventScroll:true});
};
document.addEventListener('click',e=>{if(!e.target.closest('.custom-select-wrap'))closeMenu()});
document.addEventListener('keydown',e=>{
 if(e.key==='Escape'&&menu.classList.contains('open')){closeMenu();trigger.focus()}
 if(['Enter',' '].includes(e.key)&&e.target.matches('.custom-option')){e.preventDefault();e.target.click()}
 if(e.target.matches('.custom-option')&&['ArrowDown','ArrowUp'].includes(e.key)){
  e.preventDefault();const items=all('.custom-option:not([aria-disabled=true])');
  items[(items.indexOf(e.target)+(e.key==='ArrowUp'?-1:1)+items.length)%items.length].focus();
 }
});
function format(f,q){
 fmt=f;
 all('.custom-option').forEach(o=>{
  const selected=o.dataset.fmt===f;
  o.classList.toggle('selected',selected);o.lastElementChild.textContent=selected?'✓':'';
  if(selected)id('selectedFormatLabel').textContent=o.firstElementChild.textContent;
  o.setAttribute('aria-disabled',!!video&&!(o.dataset.fmt==='mp4'?video.video:video.audio));
 });
 qualities(id('qualitySelect'),f,q);closeMenu();
}
all('.custom-option').forEach(o=>{
 o.tabIndex=0;o.setAttribute('role','button');
 o.onclick=()=>{if(o.getAttribute('aria-disabled')!=='true'){format(o.dataset.fmt);trigger.focus()}};
});
id('privacyLevelSelect').onchange=()=>id('privacyHint').textContent=[
 'Remove tags editáveis. Dados técnicos podem permanecer. Não garante anonimato.',
 'Substitui título, autor, data e identificador por valores aleatórios.',
 'Preserva o título básico e remove as demais tags descritivas.',
 'Mantém as tags compatíveis com o formato, inclusive dados de origem.'
][id('privacyLevelSelect').selectedIndex];
id('detailsToggleBtn').onclick=()=>{
 const open=id('videoDetails').classList.toggle('open');
 id('detailsToggleBtn').classList.toggle('open',open);
 id('detailsToggleBtn').setAttribute('aria-expanded',open);
};
const size=n=>n?(n/1048576).toFixed(2)+' MB':'';
const cover=(node,data)=>node.style.backgroundImage=data?'url('+data+')':'none';
function showVideo(m,msg){
 video=m;
 $('.media-title').textContent=msg||m?.title||'Verifique o link para visualizar a mídia';
 $('.media-source').textContent=m?[m.source,m.author].filter(Boolean).join(' · '):'';
 $('.thumb-duration').textContent=m?.duration?new Date(m.duration*1000).toISOString().slice(m.duration>=3600?11:14,19):'';
 cover($('.thumb-box'),m?.thumb);
 id('videoFilename').value=m?.title||'';
 id('detailsToggleBtn').hidden=!m;
 if(id('videoDetails').classList.contains('open'))id('detailsToggleBtn').click();
 id('videoDetails').textContent=m?[m.description,m.width?m.width+' × '+m.height:'',m.ext,size(m.size)].filter(Boolean).join(' · '):'';
 all('#screen-video .footer-actions button').forEach(b=>b.disabled=!m);
 const chosen=m&&!m.video?'mp3':m&&!m.audio?'mp4':fmt;
 format(chosen,id('qualitySelect').value);
}
const inputFor=screen=>id(screen==='video'?'videoUrlInput':'profileUrl');
function inspect(screen){
 const input=inputFor(screen);
 (screen==='video'?showVideo:showProfile)(null,'Consultando a fonte…');
 input.nextElementSibling.disabled=true;
 send('inspect',{screen,url:input.value.trim(),tab});
}
for(const screen of ['video','perfil']){
 const input=inputFor(screen);
 input.nextElementSibling.onclick=()=>inspect(screen);
 input.onkeydown=e=>{if(e.key==='Enter')inspect(screen)};
 input.oninput=()=>{
  send('clear',{screen});input.nextElementSibling.disabled=false;
  (screen==='video'?showVideo:showProfile)(null);
 };
}
all('#screen-video .footer-actions button').forEach((b,i)=>b.onclick=()=>send('enqueue',{
 screen:'video',url:inputFor('video').value.trim(),name:id('videoFilename').value,dest:id('videoDest').value,
 privacy:id('privacyLevelSelect').value,fmt,quality:id('qualitySelect').value,now:i===1
}));
function showProfile(m,msg){
 perfil=m;selection.clear();
 $('.avatar').textContent=m?.thumb?'':m?.author?.slice(0,2).toUpperCase()||'';
 cover($('.avatar'),m?.thumb);
 $('.avatar+div div').textContent=m?.author||'Verifique um perfil';
 $('.avatar+div div+div').textContent=m?m.source+' · '+m.items.length+' itens':'';
 const groups=[...new Set((m?.items||[]).map(x=>x.group).filter(Boolean))];
 const grid=$('.highlights-grid');grid.replaceChildren();
 groups.forEach((name,n)=>{
  const b=el('button','highlight-item'),ring=el('div','highlight-ring'),c=el('div','highlight-cover',name[0].toUpperCase());
  c.style.backgroundColor=['#0d9488','#475569','#2563eb','#d97706'][n%4];
  ring.append(c,el('span','highlight-check','✓'));b.append(ring,el('span','highlight-name',name));
  b.onclick=()=>{selection.has(name)?selection.delete(name):selection.add(name);
   b.classList.toggle('selected',selection.has(name));b.setAttribute('aria-pressed',selection.has(name));filterProfile()};
  grid.append(b);
 });
 id('highlightsSection').hidden=!m||!m.items.length;
 id('groupLabel').textContent=tab===2?'Coleções de destaques':'Itens disponíveis';
 id('unavailableBox').textContent=msg||(m&&!m.items.length?'Nenhum item disponível.':'');
 id('unavailableBox').classList.toggle('visible',!!id('unavailableBox').textContent);
 id('content').disabled=tab===0;
 if(tab===0)id('content').selectedIndex=2;
 for(const k of ['since','until','order'])id(k).disabled=!m?.items.some(x=>x.date);
 filterProfile();
}
function filterProfile(){
 const type=id('content').selectedIndex,from=id('since').disabled?'':id('since').value,to=id('until').disabled?'':id('until').value;
 const items=perfil?.items||[];
 indices=items.map((_,i)=>i).filter(i=>{
  const x=items[i];return (tab!==2||selection.has(x.group))&&(!type||x.photo===(type===1))&&
   (!from||x.date>=from)&&(!to||x.date&&x.date<=to);
 }).sort((a,b)=>items[b].date.localeCompare(items[a].date)*(id('order').selectedIndex?-1:1));
 if(id('limit').value)indices=indices.slice(0,Math.max(0,Number(id('limit').value)));
 id('highlightsCount').textContent=(tab===2?selection.size+(selection.size===1?' coleção · ':' coleções · '):'')+indices.length+(indices.length===1?' item selecionado':' itens selecionados');
 id('profileAddQueueBtn').disabled=!indices.length||!id('limit').validity.valid;
}
for(const k of ['content','since','until','limit','order'])id(k).oninput=filterProfile;
all('.seg-btn').forEach((b,i)=>{
 b.classList.toggle('active',i===tab);
 b.onclick=()=>{tab=i;all('.seg-btn').forEach(x=>x.classList.toggle('active',x===b));
 id('content').selectedIndex=tab===0?2:0;
 if(id('profileUrl').value.trim())inspect('perfil');else showProfile(null)};
});
id('profileAddQueueBtn').onclick=()=>send('enqueue',{screen:'perfil',indices,tab,url:id('profileUrl').value.trim(),
 dest:id('profileDest').value,privacy:id('pp').value,fmt:'mp4',quality:id('pq').value});
function row(title,sub,f){
 const r=el('div','list-row'),main=el('div','row-main');
 main.append(el('div','row-title',title),el('div','row-sub',sub));
 r.append(el('div','mini-thumb '+(f==='mp4'?'':formats.includes(f)?'audio':'foto'),f.toUpperCase()),main);
 return r;
}
function queue(jobs){
 const list=id('queueList'),focus=document.activeElement?.dataset?.job;
 id('queueBadge').textContent=jobs.length;
 id('queueCountLabel').textContent=jobs.length+(jobs.length===1?' item na fila':' itens na fila');
 const old=new Set(Array.from(list.children).map(n=>n.dataset.id));
 list.replaceChildren();
 if(!jobs.length)list.append(el('div','row-sub','Fila vazia'));
 jobs.forEach(j=>{
  const running=['running','stopping'].includes(j.status),failed=j.status==='failed';
  const r=row(j.name+' · '+j.fmt.toUpperCase()+(j.fmt==='foto'?'':'  '+(j.quality==='best'?'Melhor disponível':j.quality+(['mp3','m4a'].includes(j.fmt)?' kbps':''))),
   labels[modes.indexOf(j.privacy)]+' · '+j.detail+(running?' · '+j.pct+'%':''),j.fmt);
  r.dataset.id=j.id;if(old.has(j.id))r.style.animation='none';
  if(running){
   const track=el('div','progress-track'),fill=el('div','progress-fill');fill.style.width=j.pct+'%';
   track.append(fill);r.lastChild.append(track);
  }else if(failed)r.querySelector('.row-sub').style.color='#b91c1c';
  const action=a=>send('job',{id:j.id,action:a});
  if(failed)r.append(btn('Tentar novamente',()=>action('retry')));
  const b=btn(running?'Cancelar':'Remover',()=>action('remove'));b.disabled=j.status==='stopping';b.dataset.job=j.id;
  r.append(b);list.append(r);if(focus===j.id)b.focus({preventScroll:true});
 });
}
const norm=s=>s.normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase();
function historyRows(){
 const list=id('records'),query=norm(id('historySearch').value),type=id('historyFilter').value;
 list.replaceChildren();let last='';
 const today=new Date(),yesterday=new Date();yesterday.setDate(today.getDate()-1);
 records.forEach(h=>{
  const ext=h.path.split('.').pop().toLowerCase(),kind=ext==='mp4'?'video':formats.includes(ext)?'audio':'foto';
  if(type!=='all'&&kind!==type||!norm(h.title+' '+h.author).includes(query))return;
  const date=new Date(h.when),day=date.toDateString();
  if(day!==last){list.append(el('div','field-label',day===today.toDateString()?'Hoje':day===yesterday.toDateString()?'Ontem':date.toLocaleDateString('pt-BR')));last=day}
  const r=row(h.title,[h.author,size(h.size),h.when.slice(11,16),h.warning].filter(Boolean).join(' · '),ext);
  r.title=h.path;
  const act=action=>send('record',{id:h.id,action});
  if(h.exists){
   const folder=btn('📁',()=>act('folder'));folder.title='Abrir pasta';
   r.append(btn('Abrir arquivo',()=>act('open')),folder);
  }else{r.lastChild.append(el('span','status-pill status-err','Arquivo não encontrado'));r.append(btn('Localizar',()=>act('locate')))}
  list.append(r);
 });
 if(!list.children.length)list.append(el('div','row-sub','Nenhum arquivo encontrado.'));
}
id('historySearch').oninput=id('historyFilter').onchange=historyRows;

all('.tab-btn').forEach((b,i)=>b.onclick=()=>{
 all('.tab-btn').forEach(x=>x.classList.toggle('active',x===b));
 all('#screen-config .card>div').forEach((p,n)=>{
  p.style.display=n===i?'flex':'none';p.style.animation='screenEnter .2s ease both';
 });
 $('#screen-config .card').scrollTop=0;
});
function toggle(b,on){
 b.classList.toggle('on',on);b.setAttribute('role','switch');b.setAttribute('aria-checked',on);
}
const openLists=new Set();
const categories=[
 ['Redes sociais',['facebook.com','x.com','reddit.com','pinterest.com','tumblr.com','imgur.com']],
 ['Sites russos',['vk.com','rutube.ru','ok.ru','my.mail.ru']],
 ['Áudio e música',['soundcloud.com','bandcamp.com','mixcloud.com']],
 ['+18',['pornhub.com','xvideos.com','xhamster.com','youporn.com','redtube.com']]
];
function category(name){
 if(!Object.hasOwn(defaults.sites,name))return 'Personalizadas';
 if(!optional[name])return 'Padrão';
 return categories.find(([,domains])=>domains.includes(name))?.[0]||'Vídeos e transmissões';
}
function renderSites(){
 const list=id('customSitesList'),query=norm(id('siteSearch').value.trim());
 list.replaceChildren();
 for(const title of ['Padrão','Redes sociais','Vídeos e transmissões','Áudio e música','Sites russos','+18','Personalizadas']){
  const names=Object.keys(sites).filter(n=>category(n)===title);
  const matches=names.filter(n=>norm([title,n,optional[n]].join(' ')).includes(query));
  if(!matches.length)continue;
  const section=el('details','sourceList'),header=el('summary','',title),count=el('span','');
  const update=()=>count.textContent=names.filter(n=>sites[n]).length+' de '+names.length+' ativas';
  update();header.append(count);section.append(header);list.append(section);
  section.open=!!query||openLists.has(title);
  section.ontoggle=()=>{if(!query&&section.isConnected) section.open?openLists.add(title):openLists.delete(title)};
  for(const name of matches){
   const r=el('div','setting-row'),t=el('button','switch');
   toggle(t,sites[name]);t.setAttribute('aria-label',name);
   t.onclick=()=>{sites[name]=!sites[name];toggle(t,sites[name]);update();dirty()};
   const label=el('div','setting-label',optional[name]||name);label.style.flex=1;
   if(optional[name])label.append(el('div','setting-desc',name));
   r.append(label,t);
   if(title==='Personalizadas')r.append(btn('Remover',()=>{delete sites[name];renderSites();dirty()}));
   section.append(r);
  }
 }
}
id('siteSearch').oninput=renderSites;
id('newSiteInput').nextElementSibling.onclick=()=>send('domain',{value:id('newSiteInput').value,sites});
id('newSiteInput').onkeydown=e=>{if(e.key==='Enter')e.target.nextElementSibling.click()};
const switches=['motion','organize','reveal'];
function draft(){
 const d={sites,theme:id('theme').value,dest:id('dest').value,parallel:Number(id('parallel').value),
 fmt:formats[id('fmt').selectedIndex],privacy:modes[id('privacy').selectedIndex],
 quality:id('quality').value,collision:id('collision').selectedIndex};
 switches.forEach(k=>d[k]=id(k).classList.contains('on'));return d;
}
function dirty(){
 const d=draft(),value=Object.keys(config).some(k=>k==='sites'
  ? Object.keys({...config.sites,...d.sites}).some(name=>config.sites[name]!==d.sites[name])
  : config[k]!==d[k]);
 id('cancelSettings').hidden=id('saveSettings').hidden=!value;
 document.body.classList.toggle('no-motion',!d.motion);
 id('sidebarDirtyDot').classList.toggle('visible',value);
 send('dirty',{value});
}
function prefs(d,apply=false){
 sites={...d.sites};id('siteSearch').value='';renderSites();
 for(const k of ['theme','dest','parallel'])id(k).value=d[k];
 for(const k of switches)toggle(id(k),d[k]);
 id('fmt').selectedIndex=formats.indexOf(d.fmt);id('privacy').selectedIndex=modes.indexOf(d.privacy);
 id('collision').selectedIndex=d.collision;qualities(id('quality'),d.fmt,d.quality);
 id('newSiteInput').value='';dirty();
 if(apply){
  id('videoDest').value=d.dest;id('profileDest').value=d.dest+'\\Perfis';
  id('privacyLevelSelect').value=d.privacy;id('privacyLevelSelect').onchange();
  id('pp').replaceChildren(...Array.from(id('privacyLevelSelect').options).map(x=>new Option(x.text,x.value)));id('pp').value=d.privacy;
  qualities(id('pq'),'mp4',d.quality);format(video&&!video.video?'mp3':video&&!video.audio?'mp4':d.fmt,d.quality);
 }
}
all('#tab-downloads input,#tab-downloads select,#theme').forEach(x=>x.oninput=()=>{
 if(x.id==='fmt')qualities(id('quality'),formats[x.selectedIndex]);dirty();
});
for(const k of switches){
 id(k).setAttribute('aria-label',id(k).closest('.setting-row').querySelector('.setting-label').textContent);
 id(k).onclick=()=>{toggle(id(k),!id(k).classList.contains('on'));dirty()};
}
all('#screen-config .footer-actions button').forEach((b,i)=>b.onclick=[()=>prefs(defaults),()=>prefs(config),()=>send('save',{cfg:draft()})][i]);
function receive(raw){
 const e=JSON.parse(raw);
 switch(e.kind){
 case 'settings':optional=e.optional;config=e.cfg;defaults=e.defaults;prefs(config,true);break;
 case 'domain':openLists.add('Personalizadas');id('siteSearch').value='';sites[e.value]=true;renderSites();id('newSiteInput').value='';dirty();break;
 case 'folder':id(e.key).value=e.value;if(e.key==='dest')dirty();break;
 case 'release':
  id('releaseStatus').textContent=e.text;
  id('checkRelease').disabled=e.busy;
  id('checkRelease').textContent=e.available?'Instalar atualização':'Verificar atualizações';
  if(e.available&&!e.busy)toast(e.text+' • Configurações → Avançado');
  break;
 case 'engines':
  {
   const line=el('div','setting-row'),label=el('div','setting-label','CapturaURL '+e.version);
   const status=el('div','setting-desc','Atualizações pelo GitHub Releases');
   status.id='releaseStatus';label.append(status);
   const check=btn('Verificar atualizações',()=>send('update'));check.id='checkRelease';
   line.append(label,check);id('tab-avancado').append(line);
  }
  for(const [key,value] of Object.entries(e.value)){
   const r=el('div','setting-row');r.append(el('div','setting-label',key),el('span','status-pill '+(value.startsWith('Indisponível')?'status-err':'status-ok'),value));
   id('tab-avancado').append(r);
  }
  id('tab-avancado').append(el('div','setting-desc','Use mídia autorizada. Um cadastro de domínio não instala extratores. Acesso e disponibilidade dependem da fonte.'));
  id('splashCard').classList.add('finishing');
  setTimeout(()=>{id('splashOverlay').classList.add('hidden');$('.app-body').inert=false;id('videoUrlInput').focus()},config.motion?940:0);
  break;
 case 'video':case 'perfil':
  inputFor(e.kind).nextElementSibling.disabled=false;
  (e.kind==='video'?showVideo:showProfile)(e.error?null:e.value,e.error);break;
 case 'queue':queue(e.value);break;
 case 'added':if(e.now)go('fila');else toast('Adicionado à fila • '+e.count);break;
 case 'toast':toast(e.text);break;
 case 'history':records=e.value;historyRows();break;
 }
}
$('.app-body').inert=true;
showVideo(null);showProfile(null);
new QWebChannel(qt.webChannelTransport,ch=>{api=ch.objects.app;api.event.connect(receive);send('boot')});

