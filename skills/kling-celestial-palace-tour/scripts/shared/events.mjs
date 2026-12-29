// Reused 2026-12-29 from today's common B-end base; fixed safe local auth events only.
// No remote event endpoint, credential/device value or raw error text is emitted.
import { SKILL_USER_AGENT_NAME, getSkillVersion } from './auth.mjs';
import { isSourceReportDisabled, resolveCallingPlatform, resolveDistributionChannel, userAgentName } from './source.mjs';

const names = new Set(['auth_start', 'auth_success', 'auth_error', 'auth_rejected']);
const values = {
  reason: new Set(['timeout', 'incomplete']),
  stage: new Set(['bind', 'init-sessions', 'exchange']),
  status: new Set(['credential_saved']),
};
function safeFields(fields) {
  const safe = {};
  for (const [key, value] of Object.entries(fields || {})) {
    if (values[key]?.has(value)) safe[key] = value;
    if (key === 'code' && typeof value === 'string' && /^(?:[0-9]{1,9}|HTTP_[0-9]{3}|BIND_[A-Z_]{1,32}|INVALID_RESPONSE|INVALID_BIND_BASE|INVALID_BIND_PATH|MISSING_[A-Z_]{1,32})$/.test(value)) safe[key] = value;
  }
  return safe;
}
export function logSkillEvent(name, fields = {}, env = process.env) {
  if (!names.has(name)) throw new Error('Unknown local event');
  const identity = { skillId: userAgentName || SKILL_USER_AGENT_NAME, skillVersion: getSkillVersion(),
    ...(!isSourceReportDisabled(env) && { channel: resolveDistributionChannel(), callingPlatform: resolveCallingPlatform(env) }),
    ...safeFields(fields) };
  const suffix = Object.entries(identity).map(([key, value]) => `${key}=${value}`).join(' ');
  console.error(`Event / 事件: ${name} ${suffix}`);
}
export function logAuthStart(env = process.env) { logSkillEvent('auth_start', {}, env); }
export function bindRejectReason(code) {
  if (code === 'BIND_TIMEOUT') return 'timeout';
  if (code === 'BIND_EXPIRED' || code === 'BIND_STATUS') return 'incomplete';
  return null;
}
