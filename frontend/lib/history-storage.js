// Practice histories keep the full paper of every attempt, which is highly repetitive text.
// They are stored losslessly: repeated parts once, then LZW over UTF-8 with one UTF-16 unit per
// code, so that a browser's ~5M-character quota lasts. Plain JSON from earlier versions is still read.
// Format: h1:<encoded id and date of each entry>:<packed text>
const HEADER=/^h1:([^:]*):/;
const LIMIT=0xD7FF-0x20; // highest code stays below the surrogate range

export function pack(text){
  const bytes=new TextEncoder().encode(text),table=new Map(),out=[];
  if(!bytes.length)return '';
  let next=256,current=bytes[0];
  for(let i=1;i<bytes.length;i++){
    const key=current*256+bytes[i],code=table.get(key);
    if(code!==undefined){current=code;continue;}
    out.push(current);
    if(next<=LIMIT)table.set(key,next++);
    current=bytes[i];
  }
  out.push(current);
  let result='';
  for(let i=0;i<out.length;i+=8192)result+=String.fromCharCode(...out.slice(i,i+8192).map(code=>code+0x20));
  return result;
}

export function unpack(packed){
  if(!packed)return '';
  // Entry n is entry parent[n] followed by the byte last[n].
  const parent=new Uint16Array(LIMIT+1),last=new Uint8Array(LIMIT+1),length=new Uint32Array(LIMIT+1),first=new Uint8Array(LIMIT+1);
  for(let i=0;i<256;i++){last[i]=first[i]=i;length[i]=1;}
  let next=256,previous=-1,size=0,bytes=new Uint8Array(packed.length*6);
  for(let i=0;i<packed.length;i++){
    const code=packed.charCodeAt(i)-0x20;
    const known=code>=0&&code<next;
    if(!known&&!(code===next&&previous>=0&&next<=LIMIT))throw Error('Corrupt packed text');
    if(previous>=0&&next<=LIMIT){
      parent[next]=previous;first[next]=first[previous];length[next]=length[previous]+1;
      last[next]=known?first[code]:first[previous];next++;
    }
    const end=size+length[code];
    if(end>bytes.length){const larger=new Uint8Array(end*2);larger.set(bytes.subarray(0,size));bytes=larger;}
    for(let at=end-1,c=code;at>=size;at--){bytes[at]=last[c];c=parent[c];}
    size=end;previous=code;
  }
  return new TextDecoder('utf-8',{fatal:true}).decode(bytes.subarray(0,size));
}

// Repeated subtrees (the same paper in two attempts, the same transcript segment in two questions)
// are kept once in `nodes`; "\u0001n" refers to node n, which only refers to earlier nodes.
const MARK='\u0001',SHARE=120;
function share(root){
  const nodes=[],index=new Map();
  const visit=value=>{
    let copy=value;
    if(typeof value==='string'){if(value.startsWith(MARK))throw Error('Reserved character in history');}
    else if(Array.isArray(value))copy=value.map(visit);
    else if(value&&typeof value==='object')copy=Object.fromEntries(Object.entries(value).map(([k,v])=>[k,visit(v)]));
    else return value;
    const text=JSON.stringify(copy);
    if(text.length<SHARE)return copy;
    if(!index.has(text)){index.set(text,nodes.length);nodes.push(copy);}
    return MARK+index.get(text);
  };
  return {root:visit(root),nodes};
}
function unshare({root,nodes}){
  const expand=value=>{
    if(typeof value==='string')return value.startsWith(MARK)?expand(nodes[Number(value.slice(1))]):value;
    if(Array.isArray(value))return value.map(expand);
    if(value&&typeof value==='object')return Object.fromEntries(Object.entries(value).map(([k,v])=>[k,expand(v)]));
    return value;
  };
  return expand(root);
}

// Returns null when nothing is stored; throws when the stored text cannot be read.
export function decodeHistory(raw){
  if(!raw)return null;
  const header=HEADER.exec(raw);
  return header?unshare(JSON.parse(unpack(raw.slice(header[0].length)))):JSON.parse(raw);
}
export function encodeHistory(entries){
  const text=JSON.stringify(entries);
  const raw=`h1:${encodeURIComponent(JSON.stringify(entries.map(({id,submitted})=>({id,submitted}))))}:${pack(JSON.stringify(share(JSON.parse(text))))}`;
  if(JSON.stringify(decodeHistory(raw))!==text)throw Error('练习历史压缩校验失败，原记录未覆盖。');
  return raw;
}
// Id and date of each entry without unpacking the papers: the library page asks for every paper at once.
export function historySummary(raw){
  const header=HEADER.exec(raw||'');
  try{const entries=JSON.parse(header?decodeURIComponent(header[1]):raw||'[]');return Array.isArray(entries)?entries:[];}
  catch{return [];}
}

// Compress histories saved by earlier versions. Unreadable ones are left untouched.
export function compactHistories(storage=localStorage){
  const keys=Array.from({length:storage.length},(_,i)=>storage.key(i));
  for(const key of keys){
    if(!/^ielts-(c\d+-t\d+-import-preview-v1|practice-v1-).*-history$/.test(key))continue;
    const raw=storage.getItem(key);
    if(!raw?.startsWith('[{'))continue;
    try{const next=encodeHistory(JSON.parse(raw));if(next.length<raw.length)storage.setItem(key,next);}catch{}
  }
}
