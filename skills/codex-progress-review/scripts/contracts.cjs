'use strict';
// Read-only desktop contracts. Authority is supplied by the host.
const DAY = 86400000;
const MAX = Object.freeze({threads:10, perThread:2500, total:20000, seconds:180,
  parallel:2, pages:8, requests:24, turnsPerPage:2, items:32, summary:300});
function check(test, key) {
  if (!test) throw new Error('invalid: ' + key); // never interpolate input values
}
function exact(obj, keys) {
  const names=keys.split(' ');
  check(obj && Object.getPrototypeOf(obj)===Object.prototype &&
    Object.keys(obj).length===names.length && names.every(k=>Object.hasOwn(obj,k)), 'fields');
}
const id = x => typeof x==='string' && /^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$/.test(x);
const stamp = x => Number.isSafeInteger(x) && x>=1e12 && x<1e13; // epoch milliseconds
const privateText = /(?:https?:\/\/|[A-Za-z]:[\\/]|\/(?:home|Users|root)\/|[\w.+-]+@[\w.-]+\.\w+|(?:password|passwd|secret|token|api[_ -]?key|密码|密钥|令牌)\s*[:=：]|bearer\s+\S|(?:gh[pousr]_|sk-|github_pat_)[A-Za-z0-9_-]{8,}|-----BEGIN |[A-Za-z0-9+/=_-]{48,}|(?<!\d)\d{11,18}[Xx]?(?!\d))/i;
function safe(s,n) {
  return typeof s==='string' && s.trim().length>0 && s.length<=2*n &&
    [...s].length<=n && !/[\u0000-\u001f\u007f\u202a-\u202e\u2066-\u2069]|~~~|\x60\x60\x60/.test(s) && !privateText.test(s);
}
function policy(p) {
  exact(p,'issue run start end');
  check(id(p.issue)&&id(p.run)&&stamp(p.start)&&stamp(p.end)&&p.end-p.start===7*DAY,'window');
  check((p.start+8*3600000)%DAY===0,'Shanghai midnight');
}
function grant(g,p) {
  exact(g,'issue run thread source scope approvedAt expiresAt');
  check(g.issue===p.issue && g.run===p.run && id(g.thread) &&
    g.source==='local-codex' && g.scope==='progress-only','permission');
  check(stamp(g.approvedAt)&&stamp(g.expiresAt)&&g.expiresAt>g.approvedAt &&
    g.expiresAt<=g.approvedAt+DAY && g.approvedAt>=p.end &&
    g.expiresAt<=p.end+7*DAY,'expiry');
}
module.exports={check,DAY,MAX,id,stamp,safe,policy,grant,exact};
