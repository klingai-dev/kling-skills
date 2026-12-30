// Modified 2026-12-29: unified skillId/skillVersion + channel; only stderr, never a telemetry request.
/** Fixed local events are not backend receipts, registrations, landing visits or payments. */
import { SKILL_USER_AGENT_NAME, getSkillVersion } from './auth.mjs';
import { isSourceReportDisabled, resolveCallingPlatform, resolveDistributionChannel, userAgentName, packageSkillId } from './source.mjs';

export function logSkillEvent(name, fields = {}, env = process.env) {
  const safe = Object.fromEntries(Object.entries(fields).filter(([key]) => ['reason', 'code', 'stage', 'status'].includes(key)));
  const identity = { skillId: packageSkillId || SKILL_USER_AGENT_NAME, skillVersion: getSkillVersion(),
    ...(!isSourceReportDisabled(env) && { channel: resolveDistributionChannel(), callingPlatform: resolveCallingPlatform(env) }),
    ...safe };
  const suffix = Object.entries(identity).filter(([, value]) => value != null && String(value) !== '')
    .map(([key, value]) => `${key}=${String(value).replace(/\s+/g, '_')}`).join(' ');
  console.error(`Event / 事件: ${name} ${suffix}`);
}

export function logAuthStart(env = process.env) { logSkillEvent('auth_start', {}, env); }

export function bindRejectReason(code) {
  if (code === 'BIND_TIMEOUT') return 'timeout';
  if (code === 'BIND_EXPIRED' || code === 'BIND_STATUS') return 'incomplete';
  return null;
}
