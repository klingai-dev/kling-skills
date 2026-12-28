import {createHash,randomBytes} from 'node:crypto';
import {writeFileSync,readFileSync,mkdirSync,existsSync,lstatSync} from 'node:fs';
import {resolve} from 'node:path';

const digest = data => createHash('sha256').update(data).digest('hex');
const regionOf = base => ({'https://api-beijing.klingai.com':'cn','https://api-singapore.klingai.com':'sg'})[base];
function arg(name) {
  const list=process.argv, pos=list.indexOf(name);
  if(pos<0) return '';
  if(pos!==list.lastIndexOf(name)||!list[pos+1]||list[pos+1].startsWith('--')) throw Error('参数重复或缺值 '+name);
  return list[pos+1];
}
// Local inputs are already base64 encoded by the CLI. Do not fetch remote frames here.
function eligibleFrame(value) {
  if (typeof value !== 'string') return false;
  if (value.startsWith('https://')) return true;
  const b = Buffer.from(value, 'base64');
  if (b.length < 24 || b.length > 30 * 1024 * 1024) return false;
  const valid = (w,h) => Math.min(w,h)>=300 && 2*Math.max(w,h)<=5*Math.min(w,h);
  if (b.subarray(0, 8).toString('hex') === '89504e470d0a1a0a' && b.toString('ascii',12,16)==='IHDR') {
    return valid(b.readUInt32BE(16), b.readUInt32BE(20));
  }
  if (b.readUInt16BE(0) !== 0xffd8) return false;
  let i=2;
  while(i+4<=b.length && b[i]===255){
    while(b[i]===255) i++;
    if(i+3>b.length) return false;
    const tag=b[i++], length=b.readUInt16BE(i);
    if(tag===0xda || tag===0xd9 || length<2 || i+length>b.length) return false;
    if(tag>=0xc0 && tag<=0xcf && ![0xc4,0xc8,0xcc].includes(tag) && length>=8)
      return valid(b.readUInt16BE(i+5), b.readUInt16BE(i+3));
    i+=length;
  }
  return false;
}

export function choose(path, body, key, base, requested) {
  const action=path==='/text-to-video/kling-4.0'?'text-video':path==='/image-to-video/kling-4.0'?'animate':null;
  const explicit=['4.5','kling-4.5-preview'].includes(requested);
  if(requested && requested!=='auto'&&!explicit)return path;
  const s=body.settings||{},roles=(body.contents||[]).filter(x=>x.type!=='prompt').map(x=>x.type).join(',');
  const prompt=body.prompt || body.contents?.find(x=>x.type==='prompt')?.text || '';
  let weight=0;
  for(const c of prompt)weight+=c.codePointAt(0)<128?22:52;
  let ok=action && (body.contents||[]).every(p=>p.type==='prompt'||eligibleFrame(p.url)) && regionOf(base)==='cn' && (!s.resolution||s.resolution==='1080p') &&
    weight<=52000*22 && !body.options?.watermark_info?.enabled &&
    (s.duration==null || (Number.isInteger(s.duration) && s.duration>=3 && s.duration<=45)) &&
    Object.keys(s).every(x=>['duration','aspect_ratio','resolution'].includes(x)) &&
    (action==='animate'?['first_frame','first_frame,last_frame'].includes(roles)&&!s.aspect_ratio:
     !roles && ['16:9','9:16','1:1','adaptive'].includes(s.aspect_ratio||'16:9'));
  let access='unknown';
  try{
    const a=JSON.parse(process.env.KLING_45_ACCESS||'{}'),age=Date.now()/1000-a.checked_at;
    const flags=(action==='animate'?['animate','frames']:[action]).filter(k=>Object.hasOwn(a,k));
    if(Number.isInteger(a.checked_at)&&age>=0&&age<900&&a.region==='cn'&&a.key_sha256===digest(key)
      &&flags.length&&flags.every(k=>typeof a[k]==='boolean' && a[k]===a[flags[0]])){
      access=a[flags[0]]?'granted':'denied';
    }
  }catch{access='unknown'}
  ok=ok && access!=='denied' && (explicit || access==='granted');
  if(!ok){
    if(explicit)throw Error('当前素材、规格或权限不适用 4.5，未提交。');
    return path;
  }
  if(action==='text-video')s.aspect_ratio ||= '16:9';
  Object.assign(s,{resolution:'1080p',prompt_mode:'director'});
  return path.replace('kling-4.0','kling-4.5-preview');
}
// Per-project approval before a chargeable media POST. Consume atomically, including on timeout.
export function approve(base,path,body,key,identity) {
  if(!/^\/(?:text-to-video|image-to-video|omni-video|image-generation|v1\/images)\//.test(path))return;
  const estimate=arg('--estimate'),id=arg('--submit-approved'),dir=resolve('.kling-reviews');
  const fingerprint=digest(JSON.stringify([identity,base,path,body,digest(key),estimate]));
  if(!id){
    const view={model:path.split('/').pop(),status:'needs_price',route:path,region:regionOf(base),settings:body.settings,estimate,generation_tasks:0,
      prompt:body.prompt||body.contents?.find(x=>x.type==='prompt')?.text,inputs:body.contents?.map(x=>x.type)};
    if(estimate.trim()){
      if(!existsSync(dir))mkdirSync(dir,{mode:0o700});
      if(lstatSync(dir).isSymbolicLink())throw Error('请使用独立项目目录');
      view.review_id=randomBytes(16).toString('hex');view.status='awaiting_confirmation';
      writeFileSync(resolve(dir,view.review_id),JSON.stringify({fingerprint,ts:Date.now()}),{flag:'wx',mode:0o600});
    }
    console.log(JSON.stringify(view));throw Object.assign(Error('等待预览确认'),{previewOnly:true});
  }
  if(!estimate.trim()||!/^[a-f0-9]{32}$/.test(id)||lstatSync(dir).isSymbolicLink())throw Error('请重新预览');
  const file=resolve(dir,id);
  if(lstatSync(file).isSymbolicLink())throw Error('无效预览');
  const old=JSON.parse(readFileSync(file,'utf8')),age=Date.now()-old.ts;
  if(old.fingerprint!==fingerprint||!Number.isFinite(age)||age<0||age>=900000)throw Error('预览失效或请求变化，请重新确认');
  writeFileSync(file+'.used','consumed',{mode:0o600,flag:'wx'});
}
