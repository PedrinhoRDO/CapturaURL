'use strict';
const $=s=>document.querySelector(s), all=s=>Array.from(document.querySelectorAll(s)), id=k=>document.getElementById(k);
const el=(tag,cls,text='')=>{const e=document.createElement(tag);e.className=cls;e.textContent=text;return e};
const btn=(text,fn)=>{const b=el('button','btn btn-secondary btn-sm',text);b.onclick=fn;return b};
let optional={},api,config,defaults,sites,video,perfil,timer,records=[],tab=1,fmt='mp4',selection=new Set(),indices=[];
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
function nameMode(){
 const field=id('videoFilename'),random=id('privacyLevelSelect').value==='shuffle';
 field.readOnly=random;
 if(random&&video){
  if(field.dataset.original===undefined)field.dataset.original=field.value;
  field.value='Nome aleatório ao salvar';
 }else if(field.dataset.original!==undefined){
  field.value=field.dataset.original;delete field.dataset.original;
 }
}
id('privacyLevelSelect').onchange=()=>{nameMode();id('privacyHint').textContent=[
 'Remove os dados descritivos do arquivo. Informações técnicas permanecem. O download não é anônimo.',
 'Gera nome de arquivo e campos descritivos aleatórios. Preserva os dados técnicos de reprodução.',
 'Preserva o título básico e remove as demais tags descritivas.',
 'Mantém as tags compatíveis com o formato, inclusive dados de origem.'
][id('privacyLevelSelect').selectedIndex]};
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
 delete id('videoFilename').dataset.original;id('videoFilename').value=m?.title||'';nameMode();
 id('detailsToggleBtn').hidden=!m;
 if(id('videoDetails').classList.contains('open'))id('detailsToggleBtn').click();
 id('videoDetails').textContent=m?[m.description,m.width?m.width+' × '+m.height:'',m.ext,size(m.size)].filter(Boolean).join(' · '):'';
 all('#screen-video .footer-actions button').forEach(b=>b.disabled=!m);
 const chosen=m&&!m.video?'mp3':m&&!m.audio?'mp4':fmt;
 format(chosen,id('qualitySelect').value);
}
const inputFor=screen=>id(screen==='video'?'videoUrlInput':'profileUrl');
function individualLink(link){
 try{
  const u=new URL(link),h=u.hostname.replace(/^(www\.|m\.)/,'');
  return (h==='instagram.com'&&/^\/(p|reels?|tv)\/[\w-]+/.test(u.pathname))||
   (h==='youtube.com'&&!u.searchParams.has('list')&&(u.pathname==='/watch'||/^\/(shorts|embed)\//.test(u.pathname)))||
   h==='youtu.be'||(h==='tiktok.com'&&/\/video\/\d+/.test(u.pathname))||
   (h==='vimeo.com'&&/^\/\d+\/?$/.test(u.pathname))||
   (h==='loom.com'&&/^\/(share|embed)\//.test(u.pathname))||
   /\.(mp4|webm|mov|m4a|mp3|mkv)$/i.test(u.pathname);
 }catch{return false}
}
let profileRevision=0, profileHeader=null;
const tabMemory=new Map(),readyTabs=new Set();
function forgetProfile(){
 profileRevision++;tabMemory.clear();readyTabs.clear();profileHeader=null;
}
function rememberTab(){
 if(!perfil||perfil.tab!==tab)return;
 tabMemory.set(tab,{groups:new Set(selection),picked,cache,
  fields:Object.fromEntries(['content','since','until','limit','order'].map(k=>[k,id(k).value]))});
}
function restoreTab(){
 const saved=tabMemory.get(tab);
 if(!saved||!perfil)return;
 picked=saved.picked;cache=saved.cache;
 for(const [key,value] of Object.entries(saved.fields))id(key).value=value;
 for(const b of all('.highlight-item'))if(saved.groups.has(b.lastElementChild.textContent))b.click();
 filterProfile();
}
function inspect(screen,refresh=true){
 const input=inputFor(screen);
 if(screen==='perfil'&&refresh)forgetProfile();
 if(screen==='perfil'&&individualLink(input.value.trim())){
  send('clear',{screen});input.nextElementSibling.disabled=false;
  selectTab(1);showProfile(null,'Este link abre uma publicação individual. Quer verificá-la em Vídeos e posts?');
  id('unavailableBox').append(btn('Abrir em Vídeos e posts',()=>{
   const target=inputFor('video');
   target.value=input.value.trim();target.oninput();input.value='';input.oninput();
   go('video');inspect('video');
  }));
  return;
 }
 if(screen==='video'){
  let u;
  try{u=new URL(input.value.trim())}catch{}
  if(u&&/^(www\.|m\.)?instagram\.com$/i.test(u.hostname)&&
    (/^\/stories\//.test(u.pathname)||/^\/(?!reel\/|p\/|tv\/|explore\/|accounts\/)[\w.]+\/?(?:reels\/?)?$/.test(u.pathname))){
   go('perfil');selectTab(1);
   id('profileUrl').value=input.value.trim();id('profileUrl').oninput();input.value='';input.oninput();
   inspect('perfil');return;
  }
 }
 const ready=screen==='perfil'&&readyTabs.has(tab);
 if(!ready)(screen==='video'?showVideo:showProfile)(null,'Consultando a fonte…');
 else id('profileAddQueueBtn').disabled=true;
 input.nextElementSibling.disabled=true;
 if(screen==='perfil'&&!ready){
  id('cancelProfile').hidden=false;
  id('unavailableBox').textContent=['','Consultando publicações…','Consultando destaques…','Consultando stories…'][tab];
 }
 send('inspect',{screen,url:input.value.trim(),tab,refresh,revision:profileRevision,browser:screen==='perfil'&&!id('igAccess').hidden?id('igSession').value:''});
}
for(const screen of ['video','perfil']){
 const input=inputFor(screen);
 input.nextElementSibling.onclick=()=>inspect(screen);
 input.onkeydown=e=>{if(e.key==='Enter')inspect(screen)};
 input.oninput=()=>{
  if(screen==='perfil'){
   forgetProfile();id('cancelProfile').hidden=true;
   let u;
   try{u=new URL(input.value.trim())}catch{}
   const instagram=!!u&&/^(www\.|m\.)?instagram\.com$/i.test(u.hostname);
   id('igAccess').hidden=id('storiesTab').hidden=!instagram;
   if(!instagram){id('igSession').value=config?.igBrowser||'';if(tab===3)selectTab(1)}
   if(instagram&&u.pathname.startsWith('/stories/'))selectTab(u.pathname.startsWith('/stories/highlights/')?2:3);
  }
  send('clear',{screen});input.nextElementSibling.disabled=false;
  (screen==='video'?showVideo:showProfile)(null);
 };
}
all('#screen-video .footer-actions button').forEach((b,i)=>b.onclick=()=>send('enqueue',{
 screen:'video',url:inputFor('video').value.trim(),name:id('videoFilename').readOnly?video.title:id('videoFilename').value,dest:id('videoDest').value,
 privacy:id('privacyLevelSelect').value,fmt,quality:id('qualitySelect').value,now:i===1
}));
id('cancelProfile').onclick=()=>{
 forgetProfile();send('clear',{screen:'perfil'});
 id('profileUrl').nextElementSibling.disabled=false;
 showProfile(null,'Consulta cancelada.');
};
let picked=null,draftPick=new Set(),eligible=[],pageNo=0,pageToken=0;
let cache=new Map();const pageSize=12;
function pickCount(){
 const limit=Number(id('limit').value);
 id('pickStatus').textContent=draftPick.size+' de '+eligible.length+' marcados'+(limit&&draftPick.size>limit?' · Apenas os primeiros '+limit+' entrarão na fila':'');
 id('applyPick').disabled=!draftPick.size;
}
function renderPage(){
 const grid=id('tiles'),page=++pageToken;
 const chunk=eligible.slice(pageNo*pageSize,(pageNo+1)*pageSize);
 grid.replaceChildren();grid.scrollTop=0;
 id('prevPage').disabled=pageNo===0;id('nextPage').disabled=(pageNo+1)*pageSize>=eligible.length;
 id('pageNumber').textContent=(pageNo+1)+' / '+Math.ceil(eligible.length/pageSize);
 for(const i of chunk){
  const x=perfil.items[i],tile=el('button','tile'),img=el('div','tile-image'),mark=el('b','');
  const label=x.date?x.date.split('-').reverse().join('/'):'Item '+(i+1);
  img.id='cover-'+i;img.append(el('span','',x.photo?'Foto':'Vídeo'),mark);
  tile.append(img,el('div','tile-label',label+' · '+x.title));
  tile.title=x.title;tile.dataset.index=i;
  function update(){
   tile.setAttribute('aria-pressed',draftPick.has(i));mark.textContent=draftPick.has(i)?'✓':'';
  }
  tile.onclick=()=>{draftPick.has(i)?draftPick.delete(i):draftPick.add(i);update();pickCount()};
  update();grid.append(tile);
  if(cache.get(i))cover(img,cache.get(i));else img.append(el('small','','Carregando…'));
 }
 pickCount();
 const missing=chunk.filter(i=>!cache.has(i));
 if(missing.length)send('covers',{indices:missing,page});
}
id('pick').onclick=()=>{
 draftPick=new Set(eligible.filter(i=>picked?.has(i)));pageNo=0;
 renderPage();id('picker').showModal();
};
function markAll(checked){
 draftPick=new Set(checked?eligible:[]);
 for(const tile of all('.tile')){
  tile.setAttribute('aria-pressed',checked);tile.querySelector('b').textContent=checked?'✓':'';
 }
 pickCount();
}
id('pickAll').onclick=()=>markAll(true);
id('pickNone').onclick=()=>markAll(false);
id('prevPage').onclick=()=>{pageNo--;renderPage()};
id('nextPage').onclick=()=>{pageNo++;renderPage()};
id('applyPick').onclick=()=>{picked=new Set(draftPick);id('picker').close();filterProfile()};
id('cancelPick').onclick=()=>id('picker').close();
id('picker').onclose=()=>{pageToken++;send('stopCovers')};
id('clearPick').onclick=()=>{picked=null;filterProfile()};
function showProfile(m,msg){
 id('cancelProfile').hidden=true;
 perfil=m;selection.clear();picked=null;cache=new Map();pageToken++;
 if(id('picker').open)id('picker').close();
 if(m)profileHeader=m;
 const header=m||profileHeader;
 $('.avatar').textContent=header?.thumb?'':header?.author?.slice(0,2).toUpperCase()||'';
 cover($('.avatar'),header?.thumb);
 $('.avatar+div div').textContent=header?.author||'Verifique um perfil';
 const stats=header?[header.source]:[];
 if(header?.fullname&&header.fullname!==header.author)stats.push(header.fullname);
 if(header?.followers!=null)stats.push(header.followers.toLocaleString('pt-BR')+' seguidores');
 if(header?.posts!=null)stats.push(header.posts.toLocaleString('pt-BR')+' publicações');
 if(m)stats.push(m.items.length+' itens disponíveis');
 $('.avatar+div div+div').textContent=stats.join(' · ');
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
 id('unavailableBox').textContent=msg||m?.notice||(m&&!m.items.length?'Nenhum item disponível.':'');
 id('unavailableBox').classList.toggle('visible',!!id('unavailableBox').textContent);
 if(m&&m.source!=='Instagram'&&m.items.length&&!m.items.some(x=>x.photo)){
  id('content').selectedIndex=2;id('content').disabled=true;
 }else{
  if(id('content').disabled)id('content').selectedIndex=0;
  id('content').disabled=false;
 }
 if(!id('igAccess').hidden&&!id('igSession').value&&
   ((tab===1&&m?.notice?.includes('parcial'))||(tab===2&&msg&&!msg.startsWith('Consult')&&!msg.includes('cancelada')))){
  const box=id('unavailableBox');
  const reason=tab===1?'A prévia pública mostra '+m.items.length+(m.posts?' de '+m.posts:'')+' publicações.':'O Instagram não mostrou destaques no acesso público.';
  box.replaceChildren(el('span','',reason+' Use uma sessão conectada para consultar o perfil completo.'),
    btn('Tentar com Firefox',()=>{id('igSession').value='firefox';refreshProfile()}));
  box.classList.add('visible');
 }
 if(!id('igAccess').hidden&&tab===3&&!id('igSession').value&&
    (msg?.startsWith('Stories indisponíveis')||msg?.startsWith('Nenhum story')||(m&&!m.items.length))){
  const box=id('unavailableBox');
  box.replaceChildren(el('span','','O Instagram não mostrou stories em modo público. Se você já entrou no Firefox, tente com essa sessão ou escolha outro navegador acima. '),
   btn('Tentar com Firefox',()=>{id('igSession').value='firefox';refreshProfile()}));
  box.classList.add('visible');
 }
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
 eligible=indices;
 id('pick').disabled=!eligible.length;
 id('clearPick').hidden=picked===null;
 if(picked)indices=eligible.filter(i=>picked.has(i));
 if(id('limit').value)indices=indices.slice(0,Math.max(0,Number(id('limit').value)));
 id('highlightsCount').textContent=(tab===2?selection.size+(selection.size===1?' coleção · ':' coleções · '):'')+indices.length+(indices.length===1?' item selecionado':' itens selecionados');
 id('profileAddQueueBtn').disabled=!indices.length||!id('limit').validity.valid;
}
for(const k of ['content','since','until','limit','order'])id(k).oninput=filterProfile;
function selectTab(i){
 tab=i;all('.seg-btn').forEach((b,n)=>{b.classList.toggle('active',n+1===tab);b.setAttribute('aria-pressed',n+1===tab)});
 id('content').selectedIndex=0;
}
selectTab(1);
function refreshProfile(refresh=true){
 if(id('profileUrl').value.trim())inspect('perfil',refresh);else showProfile(null);
}
id('igSession').onchange=()=>refreshProfile();
all('.seg-btn').forEach((b,i)=>b.onclick=()=>{
 if(tab===i+1&&(readyTabs.has(tab)||id('profileUrl').nextElementSibling.disabled))return;
 rememberTab();selectTab(i+1);
 if(!tabMemory.has(tab)&&(readyTabs.size||profileHeader)){
  for(const key of ['since','until','limit'])id(key).value='';
  id('order').selectedIndex=0;
 }
 refreshProfile(false);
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
id('igBrowser').replaceChildren(...Array.from(id('igSession').options,o=>new Option(o.text,o.value)));
id('openInstagram').onclick=()=>send('openInstagram',{browser:id('igBrowser').value});
function browserChanged(){
 id('openInstagram').disabled=!id('igBrowser').value;
}
const switches=['motion','organize','reveal'];
function draft(){
 const d={sites,igBrowser:id('igBrowser').value,theme:id('theme').value,dest:id('dest').value,parallel:Number(id('parallel').value),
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
 for(const k of ['theme','dest','parallel','igBrowser'])id(k).value=d[k];
 browserChanged();
 for(const k of switches)toggle(id(k),d[k]);
 id('fmt').selectedIndex=formats.indexOf(d.fmt);id('privacy').selectedIndex=modes.indexOf(d.privacy);
 id('collision').selectedIndex=d.collision;qualities(id('quality'),d.fmt,d.quality);
 id('newSiteInput').value='';dirty();
 if(apply){
  if(id('igSession').value!==d.igBrowser){
   id('igSession').value=d.igBrowser;
   if(!id('igAccess').hidden){
    send('clear',{screen:'perfil'});showProfile(null);
    id('profileUrl').nextElementSibling.disabled=false;
   }
  }
  id('videoDest').value=d.dest;id('profileDest').value=d.dest+'\\Perfis';
  id('privacyLevelSelect').value=d.privacy;id('privacyLevelSelect').onchange();
  id('pp').replaceChildren(...Array.from(id('privacyLevelSelect').options).map(x=>new Option(x.text,x.value)));id('pp').value=d.privacy;
  qualities(id('pq'),'mp4',d.quality);format(video&&!video.video?'mp3':video&&!video.audio?'mp4':d.fmt,d.quality);
 }
}
all('#tab-downloads input,#tab-downloads select,#theme,#igBrowser').forEach(x=>x.oninput=()=>{
 if(x.id==='igBrowser')browserChanged();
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
 case 'settings':
  if(config&&(config.igBrowser!==e.cfg.igBrowser||JSON.stringify(config.sites)!==JSON.stringify(e.cfg.sites))){
   forgetProfile();showProfile(null);inputFor('perfil').nextElementSibling.disabled=false;
  }
  optional=e.optional;config=e.cfg;defaults=e.defaults;prefs(config,true);break;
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
 case 'profileReady':
  if(e.revision===profileRevision)readyTabs.add(e.tab);
  break;
 case 'perfil':
  if(e.revision!==profileRevision)break;
  readyTabs.add(e.tab);
  if(e.tab!==tab)break;
  inputFor('perfil').nextElementSibling.disabled=false;
  showProfile(e.error?null:e.value,e.error);restoreTab();break;
 case 'video':
  inputFor('video').nextElementSibling.disabled=false;
  showVideo(e.error?null:e.value,e.error);break;
 case 'covers':
  if(e.error){toast('Não foi possível carregar as capas.');break}
  if(e.value.page===pageToken){
   for(const [i,data] of Object.entries(e.value.pictures)){
    const img=id('cover-'+i);
    if(data){
     if(cache.size>=72)cache.delete(cache.keys().next().value);
     cache.set(Number(i),data);
     if(img){img.querySelector('small')?.remove();cover(img,data)}
    }else if(img)img.querySelector('small').textContent='Sem capa';
   }
  }
  break;
 case 'queue':queue(e.value);break;
 case 'added':
  if(e.screen==='video'){
   const input=id('videoUrlInput');
   input.value='';input.nextElementSibling.disabled=false;showVideo(null);
   if(!e.now)input.focus();
  }
  if(e.now)go('fila');else toast('Adicionado à fila • '+e.count);break;
 case 'toast':toast(e.text);break;
 case 'history':records=e.value;historyRows();break;
 }
}
$('.app-body').inert=true;
showVideo(null);showProfile(null);
new QWebChannel(qt.webChannelTransport,ch=>{api=ch.objects.app;api.event.connect(receive);send('boot')});

