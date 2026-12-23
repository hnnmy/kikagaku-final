'use strict';
const $ = id => document.getElementById(id);
const node = (kind, txt, cls) => {
  const e = document.createElement(kind);
  if (txt !== undefined) e.textContent = txt;
  if (cls) e.className = cls;
  return e;
};
const messages = {
  size:'ファイルが大きすぎます。5 MiB以内のWAVを選んでください。',
  duration:'音が長すぎます。10秒以内に切り出してください。',
  short:'音が短すぎます。0.1秒以上のWAVを選んでください。',
  silent:'音が聞き取れません。無音や左右の打ち消しがないか確認してください。',
  wav:'WAVを読み取れません。ファイルの形式や破損を確認してください。',
  format:'この形式には対応していません。44.1 kHz・16ビットPCMのWAVをお試しください。',
  range:'音量が範囲外です。音量を下げてPCMのWAVとして書き出してください。',
  busy:'ほかの音を解析中です。少し待ってからもう一度お試しください。',
  timeout:'通信がタイムアウトしました。もう一度お試しください。',
  full:'一度に比較できるのは8件までです。不要なテイクを消去してから追加してください。',
  one:'一度に選べるのはWAVファイル1つです。',
  origin:'正しいアプリのURLから開き直してください。',
  internal:'解析できませんでした。接続を確認してもう一度お試しください。'
};
const maximum = 5 * 1024 * 1024;
const audio = new Audio();
const sampleButtons = [...document.querySelectorAll('[data-sound]')];
let takes = [], current, labels, busy = false, pending, serial = 0;
const normalize = t => t.normalize('NFKC').trim().toLowerCase().replaceAll('_',' ');
const seconds = n => n.toFixed(1)+' 秒';
function notice(text, type='') {
  $('notice').textContent = text;
  $('notice').className = type;
  $('notice').hidden = !text;
}
function fail(key) { throw new Error(key); }
function four(view, pos) {
  return String.fromCharCode(...new Uint8Array(view.buffer, pos, 4));
}

// ファイル名や録音時のメモを外し、音声と再生に必要な情報だけを送る。
function cleanWav(buffer) {
  const dv = new DataView(buffer), n = buffer.byteLength;
  const u32 = p => dv.getUint32(p,true);
  const u16 = p => dv.getUint16(p,true);
  if (n > maximum) fail('size');
  if (n<44 || four(dv,0)!=='RIFF' || four(dv,8)!=='WAVE' || u32(4)!==n-8) fail('wav');
  let fmt, start, size, kind, chunks=0;
  for (let p=12;p<n;) {
    if (++chunks > 128 || p+8>n) fail('wav');
    const code=four(dv,p), len=u32(p+4);
    p+=8;
    if (len>n-p) fail('wav');
    if (code==='fmt ') {
      if (fmt || len<16 || len>64) fail('wav');
      fmt=p;
      kind=u16(fmt);
      if (kind===65534) {
        const tail=[0,0,0,0,16,0,128,0,0,170,0,56,155,113];
        if (len!==40 || u16(fmt+16)<22 || tail.some((v,i)=>dv.getUint8(fmt+26+i)!==v)) fail('format');
        kind=u16(fmt+24);
      }
    }
    if (code==='data') {
      if (!fmt || start || !len) fail('wav');
      start=p;
      size=len;
    }
    p+=len;
    if (p<n) p+=len%2;
  }
  if (!fmt || !start) fail('wav');
  const rate=u32(fmt+4), channels=u16(fmt+2), bits=u16(fmt+14), stride=u16(fmt+12);
  if (![1,2].includes(channels) || ![8,16,24,32].includes(bits) ||
      ![8000,11025,12000,16000,22050,24000,32000,44100,48000,88200,96000,176400,192000].includes(rate)
      || !(kind===1 || (kind===3 && bits===32))) fail('format');
  if (stride!==channels*bits/8 || size%stride || u32(fmt+8)!==rate*stride) fail('wav');
  const frames = size/stride;
  if (frames>rate*10) fail('duration');
  if (frames*10<rate) fail('short');
  const out = new Uint8Array(44+size+size%2);
  const view = new DataView(out.buffer);
  out.set(new TextEncoder().encode('RIFF....WAVEfmt '));
  view.setUint32(4,out.length-8,true);
  view.setUint32(16,16,true);
  out.set(new Uint8Array(buffer,fmt,16),20);
  view.setUint16(20,kind,true);
  out.set(new TextEncoder().encode('data'),36);
  view.setUint32(40,size,true);
  out.set(new Uint8Array(buffer,start,size),44);
  const peaks = new Float32Array(340);
  for(let i=0;i<frames;i+=Math.max(1,Math.floor(frames/45000))) {
    const pos=start+i*stride;
    let v=0;
    for (let ch=0;ch<channels;ch++) {
      const p=pos+ch*bits/8;
      v+=kind===3 ? dv.getFloat32(p,true) : bits===8 ? (dv.getUint8(p)-128)/128 :
        bits===16 ? dv.getInt16(p,true)/32768 : bits===24 ?
        (dv.getInt8(p+2)*65536+u16(p))/8388608 : dv.getInt32(p,true)/2147483648;
    }
    const k=Math.floor(i*peaks.length/frames);
    peaks[k]=Math.max(peaks[k],Math.abs(v)/channels);
  }
  return {body:new Blob([out],{type:'audio/wav'}),peaks};
}

function canvasContext(c) {
  const w=c.clientWidth, h=c.clientHeight;
  if (!w || !h) return null;
  const dpr = Math.min(window.devicePixelRatio||1,3);
  c.width=Math.round(w*dpr);
  c.height=Math.round(h*dpr);
  const ctx=c.getContext('2d');
  ctx.scale(dpr,dpr);
  return {ctx,w,h};
}
function bars(ctx, x, y, height, width, color) {
  ctx.strokeStyle=color;
  ctx.lineWidth=width;
  ctx.lineCap='round';
  ctx.beginPath();ctx.moveTo(x,y-height/2);ctx.lineTo(x,y+height/2);ctx.stroke();
}
function drawCover() {
  const box = canvasContext($('cover'));
  if (!box) return;
  const {ctx,w,h}=box, big=h>125, center=big?h*.47:h*.5;
  const left=big?24:12, extent=w-2*left, cursor=left+extent*.61;
  for(let i=0;i<=30;i++) {
    const x=left+i*extent/30;
    bars(ctx,x,big?25:10,i%5?3:7,1,'#83b39e');
    if (big && !(i%10)) {
      const time=['0:00','0:03','0:06','0:09'][i/10];
      ctx.font='11px ui-monospace,monospace';
      ctx.fillStyle='#406e58';ctx.textAlign='center';ctx.fillText(time,x,46);
    }
  }
  ctx.fillStyle='#e5ffab';
  ctx.beginPath();ctx.roundRect(left+extent*.45,center-h*.227,extent*.16,h*.455,5);ctx.fill();
  const n=Math.floor(extent/(big?5:4));
  for (let i=0;i<n;i++) {
    const t=i/(n-1), x=left+t*extent;
    const env=[[.115,.041,.52],[.224,.018,.25],[.31,.048,.77],[.397,.014,.21],[.49,.022,.47],
      [.55,.035,1],[.658,.016,.42],[.742,.031,.68],[.833,.024,.29],[.922,.017,.17]]
      .reduce((v,[m,s,k])=>v+k*Math.exp(-.5*((t-m)/s)**2),.025);
    const amp=env*(.35+.42*Math.abs(Math.sin(4.31*i))+.25*Math.abs(Math.cos(2.6*i)));
    bars(ctx,x,center,Math.max(1,h*(big?.43:.55)*amp),big?3:2.2,x<cursor?'#145941':'#66a485');
  }
  bars(ctx,cursor,center,h*.5,1.5,'#125139');
  ctx.fillStyle='#125139';ctx.beginPath();
  ctx.moveTo(cursor-5,center-h*.25);ctx.lineTo(cursor+5,center-h*.25);ctx.lineTo(cursor,center-h*.25+7);
  ctx.closePath();ctx.fill();
}
function drawPlayer() {
  if (!current) return;
  const box=canvasContext($('wave'));
  if(!box) return;
  const {ctx,w,h}=box, progress = (audio.currentTime||0)/current.seconds;
  const n=Math.max(1,Math.floor(w/4)), peaks=current.peaks, max=Math.max(...peaks,.00001);
  for(let i=0;i<n;i++) {
    const amp=Math.max(...peaks.subarray(Math.floor(i*peaks.length/n),Math.ceil((i+1)*peaks.length/n)));
    bars(ctx,(i+.5)*w/n,h/2,Math.max(1,amp/max*(h-6)),2.5,i/n<progress?'#0f573e':'#64a089');
  }
  $('clock').textContent=(audio.paused ? current.seconds : audio.currentTime).toFixed(1)+'s';
}
function updatePlayer() {
  $('toggle').setAttribute('aria-label',audio.paused?'再生':'一時停止');
  $('toggle').querySelector('use').setAttribute('href',audio.paused?'#play':'#pause');
  drawPlayer();
}
for (const e of ['timeupdate','play','pause','ended']) audio.addEventListener(e,updatePlayer);
$('toggle').onclick=async()=>{
  if (!current) return;
  if (!audio.paused) audio.pause();
  else {
    try { await audio.play(); }
    catch { notice('このブラウザーでは再生できません。タグの候補は引き続き確認できます。','error'); }
  }
};
function unload() {
  audio.pause();
  audio.removeAttribute('src');
  audio.load();
  current=null;
  const c=$('wave'); c.width=c.width;
  $('current').textContent=''; $('ranking').replaceChildren(); $('clock').textContent='';
  $('detail').hidden=true;
}
function select(take) {
  if (current!==take) {
    unload();
    current=take;
    $('detail').hidden=!take;
    if (take) {
      $('current').textContent=take.name;
      audio.src=take.url;
      $('weak').hidden=take.scores[take.top[0]]>=take.threshold;
      for(const idx of take.top) {
        const score=take.scores[idx], tag=labels[idx];
        const li=node('li',undefined,score>=take.threshold?'match':'');
        const text=node('span',tag.ja,'tag');
        text.title=tag.label.replaceAll('_',' ');
        const bar=node('progress');
        bar.value=score; bar.max=1; bar.setAttribute('aria-hidden','true');
        li.append(text,bar,node('span',score.toFixed(3),'score'));
        $('ranking').append(li);
      }
      updatePlayer();
    }
  }
  [...$('list').children].forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.id===String(take?.id))));
}

// 画面には上位 5 件を表示する。検索では全 200 タグの日本語名と英語名を調べる。
function render(preferred=current) {
  const q=normalize($('query').value);
  const matches = q && labels ? labels.flatMap((r,i)=>
    normalize(r.ja+' '+r.label).includes(q)?[i]:[]) : [];
  const found=[];
  for(const t of takes) {
    // 基準を満たすタグの中で、いちばん高いスコアを使う。ファイル名だけが一致した録音も一覧に残す。
    let best = -1;
    for(const k of matches) if (t.scores[k]>=t.threshold && (best<0 || t.scores[k]>t.scores[best])) best=k;
    if (!q || best>=0 || normalize(t.name).includes(q)) found.push({t,best,value:t.scores[best]||0});
  }
  if (q) found.sort((a,b)=>b.value-a.value);
  $('list').replaceChildren();
  for(const {t,best} of found) {
    const b=node('button'), caption=node('span');
    b.dataset.id=t.id;
    const summary = best<0 ? t.top.slice(0,2).map(idx=>labels[idx].ja).join('・') :
      labels[best].ja+' '+t.scores[best].toFixed(3);
    caption.append(node('b',t.name),node('small',seconds(t.seconds)+'　'+summary));
    b.append(node('span',String(t.id).padStart(2,'0'),'tile'),caption);
    b.onclick=()=>select(t);
    $('list').append(b);
  }
  document.body.classList.toggle('active',!!takes.length);
  $('library').hidden=!takes.length;
  $('count').textContent=(q?found.length+' / ':'')+takes.length;
  $('empty').hidden=!!found.length;
  select(found.find(x=>x.t===preferred)?.t || found[0]?.t || null);
  if (!takes.length) { serial=0; drawCover(); }
}
$('query').oninput=()=>render(null);
function lock(value) {
  busy=value;
  for(const b of [...sampleButtons,$('choose'),$('remove'),$('clear')]) b.disabled=value;
  $('zone').setAttribute('aria-busy',String(value));
}
async function analyze(input) {
  if (busy) return;
  if (takes.length>=8) {notice(messages.full,'error');return;}
  audio.pause();
  lock(true);
  notice('音を解析しています…','wait');
  const controller=new AbortController();
  pending=controller;
  const opts={signal:controller.signal,cache:'no-store',credentials:'omit'};
  const timeout=setTimeout(()=>controller.abort(),30000);
  try {
    let name, content;
    if (input instanceof File) {
      if (input.size>maximum) fail('size');
      name=input.name;
      content=await input.arrayBuffer();
    } else {
      name=input.textContent.trim();
      const response=await fetch('/examples/'+input.dataset.sound+'.wav',opts);
      if (!response.ok) fail('internal');
      content=await response.arrayBuffer();
    }
    // 手元のファイルも合成音も、ここから先は同じ経路で毎回解析する。
    const {body,peaks}=cleanWav(content);
    if(!labels) {
      const labelReply=await fetch('/labels.json',opts);
      if(!labelReply.ok) fail('internal');
      labels=await labelReply.json();
    }
    const response=await fetch('/api/classify',{...opts, method:'POST',
      headers:{'Content-Type':'audio/wav','X-Takecho':'1'}, body});
    if (response.status===429) fail('busy');
    if (response.status===413) fail('size');
    const data=await response.json();
    if(!response.ok) fail(data.error||'internal');
    if (data.scores.length!==labels.length || !data.scores.every(Number.isFinite)) fail('internal');
    if (controller.signal.aborted) fail('timeout');
    // 予測の列番号をキーに、labels.json の同じ位置からタグ名を引く。
    const top=data.scores.map((_,i)=>i).sort((a,b)=>data.scores[b]-data.scores[a]).slice(0,5);
    const fresh={...data,top,name,peaks,id:++serial,url:URL.createObjectURL(body)};
    takes.unshift(fresh);
    $('query').value='';
    notice('');
    render(fresh);
    $('list').scrollLeft=0;
    $('current').focus({preventScroll:true});
    if ($('detail').getBoundingClientRect().bottom>window.innerHeight)
      $('library').scrollIntoView({block:'start'});
  } catch(e) {
    if (pending===controller) notice(controller.signal.aborted?messages.timeout:messages[e.message]||messages.internal,'error');
  } finally {
    clearTimeout(timeout);
    if (pending===controller) { pending=null; lock(false); }
  }
}
for (const button of sampleButtons) button.onclick=()=>analyze(button);
$('choose').onclick=()=>$('file').click();
$('file').onchange=()=>{
  const file=$('file').files[0];
  $('file').value='';
  if(file) analyze(file);
};
for(const eventName of ['dragover','drop']) document.addEventListener(eventName,e=>e.preventDefault());
$('zone').ondragover=()=>{ if(!busy) $('dropNotice').hidden=false; };
$('zone').ondragleave=e=>{ if(!$('zone').contains(e.relatedTarget)) $('dropNotice').hidden=true; };
$('zone').ondrop=e=>{
  $('dropNotice').hidden=true;
  if (busy) return;
  const files=e.dataTransfer.files;
  if (files.length!==1) { notice(messages.one,'error'); return; }
  analyze(files[0]);
};
function clearAll() {
  if(pending) {pending.abort();pending=null;lock(false);}
  unload();
  for (const t of takes) URL.revokeObjectURL(t.url);
  takes=[];
  $('file').value=''; $('query').value='';
  notice('');
  render();
}
$('clear').onclick=()=>{ clearAll(); $('choose').focus(); };
window.addEventListener('pagehide',clearAll);
$('remove').onclick=()=>{
  if(!current || busy) return;
  const old=current;
  unload();
  URL.revokeObjectURL(old.url);
  takes=takes.filter(t=>t!==old);
  $('query').value='';
  notice(''); render();
  (current?$('current'):$('choose')).focus({preventScroll:true});
};
function guide(about) {
  $('guide-title').textContent=about?'モデルとデータについて':'使い方';
  $('helptext').hidden=about; $('modeltext').hidden=!about;
  $('guide').showModal();
  $('guide').scrollTop=0;
}
$('how').onclick=()=>guide(false);
$('about').onclick=()=>guide(true);
$('dismiss').onclick=()=>$('guide').close();
const resize=new ResizeObserver(()=>{drawCover();drawPlayer();});
resize.observe($('art'));
resize.observe($('wave'));
drawCover();
