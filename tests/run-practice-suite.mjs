import {spawn} from 'node:child_process';
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const server=spawn(process.execPath,['backend/server.js'],{env:{...process.env,PORT:'4173'},windowsHide:true,stdio:'ignore'});
const supported=['practice-browser.mjs','mock-browser.mjs','audio-correspondence-browser.mjs','words-browser.mjs','study-connections-browser.mjs'];
const selected=process.argv.slice(2).length?process.argv.slice(2):supported;
let launchError;server.on('error',e=>{launchError=e;});
try {
 let ready=false;
 for(let i=0;i<100;i++){
  if(launchError)throw launchError;
  try{if((await fetch('http://127.0.0.1:4173/api/catalog.json')).ok){ready=true;break;}}catch{}
  await sleep(100);
 }
 if(!ready)throw Error('Local test server did not start');
 for(const file of selected){
  if(!supported.includes(file))throw Error('Unsupported browser check: '+file);
  console.log('RUN:',file);
  const child=spawn(process.execPath,[`tests/${file}`],{windowsHide:true,stdio:'inherit'});
  const code=await new Promise((resolve,reject)=>{child.on('error',reject);child.on('exit',resolve);});
  if(code!==0)throw Error(`${file} exited ${code}`);
 }
 console.log('PASS: '+selected.join(', '));
} finally {server.kill();}
