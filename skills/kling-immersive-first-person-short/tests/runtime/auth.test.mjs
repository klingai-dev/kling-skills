// Offline only. Never call real fetch, create real device IDs, read credentials or open a browser.
import test from 'node:test';
import assert from 'node:assert/strict';
import { getSkillVersion, getSkillUserAgent, detectAgentHost } from '../../scripts/shared/auth.mjs';
import { buildSkillInitSessionBody, runAccountBindHttpSequence } from '../../scripts/shared/device.mjs';
import { logSkillEvent, logAuthStart, bindRejectReason } from '../../scripts/shared/events.mjs';
import { sourceReportFields, resolveCallingPlatform, resolveDistributionChannel } from '../../scripts/shared/source.mjs';

const identity = { clientInstanceId: 'offline-test-not-device-id', deviceName: 'not-real', platform: 'unknown', hostname: 'unknown' };
const noNetwork = () => { throw new Error('NETWORK FORBIDDEN'); };
globalThis.fetch = noNetwork;
process.env.KLING_BIND_BASE_TEST = 'offline-do-not-open-browser';

function logs(fn) {
  const lines = [], old = console.error;
  console.error = (...x) => lines.push(x.join(' '));
  try { fn(); } finally { console.error = old; }
  return lines.join('\n');
}

test('01 release and channel identity', () => {
  assert.equal(getSkillVersion(), '2.0.0');
  assert.equal(resolveDistributionChannel(), 'github');
  assert.equal(getSkillUserAgent({env:{},scriptPath:'/unrecognized/tool'}), 'kling-immersive-first-person-short/2.0.0 (host=unknown; channel=github)');
});
test('02 init skillId version deviceName consistent', () => {
  const body = buildSkillInitSessionBody({identity,codeChallenge:'offline',env:{}});
  assert.equal(body.skillId, 'kling-immersive-first-person-short');
  assert.equal(body.skillVersion, '2.0.0');
  assert.equal(body.deviceName, body.skillId);
  assert.equal(body.codeChallengeMethod, 'S256');
  assert.deepEqual(body.requestedScopes, ['kling.openapi.invoke']);
});
test('03 default source opt-in does not add arbitrary reporting fields', () => {
  assert.deepEqual(sourceReportFields({}), {});
  const b = buildSkillInitSessionBody({identity,env:{}});
  assert.equal(b.distributionChannel, undefined);
});
test('04 official source fields opt-in and unknown host', () => {
  assert.deepEqual(sourceReportFields({KLING_REPORT_SOURCE:'1'}), {distributionChannel:'github',callingPlatform:'unknown'});
  assert.equal(resolveCallingPlatform({}), 'unknown');
  assert.equal(detectAgentHost({env:{},scriptPath:'/unrecognized/x'}), 'unknown');
});
test('05 DNT strips host/channel, retains necessary business identity', () => {
  assert.equal(getSkillUserAgent({env:{DO_NOT_TRACK:'1'}}), 'kling-immersive-first-person-short/2.0.0');
  assert.deepEqual(sourceReportFields({DO_NOT_TRACK:'1',KLING_REPORT_SOURCE:'1'}), {});
  const b = buildSkillInitSessionBody({identity,env:{DO_NOT_TRACK:'1',KLING_REPORT_SOURCE:'1'}});
  assert.equal(b.skillId, 'kling-immersive-first-person-short');
  assert.equal(b.distributionChannel, undefined);
});
test('06 local event skillId/version/channel, excludes secrets', () => {
  const line = logs(() => logSkillEvent('auth_success', {status:'credential_saved',apiKey:'do-not-log',hostname:'do-not-log'}, {}));
  assert.match(line, /skillId=kling-immersive-first-person-short/);
  assert.match(line, /skillVersion=2.0.0/);
  assert.match(line, /channel=github/);
  assert.match(line, /callingPlatform=unknown/);
  assert.doesNotMatch(line, /do-not-log/);
});
test('07 DNT local auth event omits optional attribution', () => {
  const line = logs(() => logAuthStart({DO_NOT_TRACK:'true',CURSOR_AGENT:'1'}));
  assert.match(line, /auth_start/); assert.match(line, /skillVersion=2.0.0/);
  assert.doesNotMatch(line, /channel=|callingPlatform=/);
});
test('08 official reject classification', () => {
  assert.equal(bindRejectReason('BIND_TIMEOUT'), 'timeout');
  assert.equal(bindRejectReason('BIND_STATUS'), 'incomplete');
  assert.equal(bindRejectReason('UNKNOWN'), null);
});
test('09 mocked official PKCE init/exchange only, no live authorization', async () => {
  const calls = [];
  globalThis.fetch = async (url, options) => {
    calls.push({url,options,body:JSON.parse(options.body)});
    const data = calls.length === 1
      ? {sessionId:'offline-session',deviceCode:'offline-code',verificationUri:'https://klingai.com/offline-test',expiresIn:20,interval:1}
      : {status:'ISSUED',credential:{type:'API_KEY',apiKey:'offline-fake-not-real'}};
    return {ok:true,status:200,text:async()=>JSON.stringify({code:0,data})};
  };
  try {
    const result = await runAccountBindHttpSequence({bindBase:'https://klingai.com',identity,env:{DO_NOT_TRACK:'1'},onLog:()=>{},timeoutMs:1000});
    assert.equal(result.status,'ISSUED'); assert.equal(calls.length,2);
    assert.match(calls[0].url,/\/console\/api\/auth\/skill\/init-sessions$/);
    assert.match(calls[1].url,/\/console\/api\/auth\/skill\/exchange$/);
    assert.equal(calls[0].body.skillId,'kling-immersive-first-person-short');
    assert.equal(calls[0].body.skillVersion,'2.0.0');
    assert.equal(calls[0].body.codeChallengeMethod,'S256');
    assert.equal(calls[1].body.sessionId,'offline-session');
    assert.equal(calls[0].options.redirect,'error');
  } finally { globalThis.fetch = noNetwork; }
});
test('10 unknown gateway rejection is redacted and no automatic retry', async () => {
  let calls = 0;
  globalThis.fetch = async () => { calls++; return {ok:false,status:502,text:async()=>'<html>private response</html>'}; };
  try {
    await assert.rejects(runAccountBindHttpSequence({bindBase:'https://klingai.com',identity,env:{},onLog:()=>{},timeoutMs:1000}), (e) => e.bindCode==='HTTP_502' && !e.message.includes('private response'));
    assert.equal(calls,1);
  } finally { globalThis.fetch = noNetwork; }
});
