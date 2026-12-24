import { decodeHistory, encodeHistory } from './history-storage.js';

export function listeningHistory(key, storage=localStorage) {
  const raw=storage.getItem(key+'-history');
  if(!raw)return [];
  let entries;
  try { entries=decodeHistory(raw); } catch { throw Error('听力历史记录损坏，原记录未覆盖。请先导出备份。'); }
  if(!Array.isArray(entries))throw Error('听力历史记录格式异常，原记录未覆盖。');
  return entries;
}

function snapshot(state,paper,layouts) {
  return {id:state.attemptId,submitted:state.submitted,session:structuredClone(state),
    paper:structuredClone(paper),layouts:structuredClone(layouts),capturedAt:new Date().toISOString()};
}

export function archiveListening(key,state,paper,layouts,storage=localStorage) {
  const entries=listeningHistory(key,storage);
  if(entries.some(e=>e.id===state.attemptId))return;
  storage.setItem(key+'-history',encodeHistory([snapshot(state,paper,layouts),...entries]));
}

// Web Storage has no multi-key transaction. Restore the previous archive when
// the current-session write fails, so a failed submission can be retried.
export function submitListening(key,state,paper,layouts,{storage=localStorage,archive=true}={}) {
  const next={...structuredClone(state),attemptId:state.attemptId||crypto.randomUUID(),submitted:new Date().toISOString()};
  if(!archive){storage.setItem(key,JSON.stringify(next));return next;}
  const historyKey=key+'-history',previous=storage.getItem(historyKey);
  const entries=listeningHistory(key,storage);
  const history=entries.some(e=>e.id===next.attemptId)?entries:[snapshot(next,paper,layouts),...entries];
  storage.setItem(historyKey,encodeHistory(history));
  try { storage.setItem(key,JSON.stringify(next)); }
  catch(error) {
    try { if(previous===null)storage.removeItem(historyKey);else storage.setItem(historyKey,previous); }
    catch { throw Error('提交保存失败，历史回滚也未完成。请保留页面并导出答题记录。'); }
    throw error;
  }
  return next;
}
