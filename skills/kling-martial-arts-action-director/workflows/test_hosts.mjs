import assert from 'node:assert/strict';
import {getSkillUserAgent,detectAgentHost} from '../scripts/shared/auth.mjs';
import {sourceReportFields,resolveCallingPlatform} from '../scripts/shared/source.mjs';
import {logAuthStart} from '../scripts/shared/events.mjs';
const cases=[[{CURSOR_AGENT:'1',OPENCLAW_HOME:'1'},'cursor'],[{CLAUDECODE:'1'},'claude'],[{CODEX_CI:'1'},'codex'],[{OPENCLAW_STATE_DIR:'1'},'openclaw'],[{WORKBUDDY_CONFIG_DIR:'1'},'workbuddy']];
for(const [env,host] of cases){
  assert.equal(detectAgentHost({env}),host);assert.equal(resolveCallingPlatform(env),host);
  assert.ok(getSkillUserAgent({env}).includes(`host=${host}; channel=github`));
  assert.deepEqual(sourceReportFields(env),{});
  assert.deepEqual(sourceReportFields({...env,KLING_REPORT_SOURCE:'1'}),{callingPlatform:host,distributionChannel:'github'});
  const dnt={...env,KLING_REPORT_SOURCE:'1',DO_NOT_TRACK:'true'};
  assert.deepEqual(sourceReportFields(dnt),{});assert.equal(getSkillUserAgent({env:dnt}),'kling-martial-arts-action-director/2.1.0');
  const log=console.error;let line='';try{console.error=v=>line=v;logAuthStart(env);assert.ok(line.includes('callingPlatform='+host));logAuthStart(dnt);assert.ok(!line.includes('callingPlatform')&&!line.includes('channel='));}finally{console.error=log;}
}
console.log(JSON.stringify(cases));
